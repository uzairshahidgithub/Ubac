"""Wallpaper Manager: ships ONLY upstream MacOS-26-Gnome repo wallpapers
(offline under /usr/share/ubac/wallpapers/macos26), with non-blocking background
thumbnail generation (~/.cache/ubac/wallpapers/macos26/) and direct GNOME background updates."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Callable
from urllib.parse import urlparse
from xml.sax.saxutils import escape as xml_escape

import gi

gi.require_version("GLib", "2.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GLib, GdkPixbuf  # noqa: E402

from errors import InvalidWallpaperError  # noqa: E402
from modules.backup import BackupManager, RestorePoint  # noqa: E402
from prefs import asset_path, get_ubac_cache_dir, get_ubac_data_dir  # noqa: E402
from system.gsettings_ctl import (  # noqa: E402
    SCHEMA_BACKGROUND,
    SCHEMA_INTERFACE,
    GSettingsController,
    WriteResult,
)

ACCEPTED_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})
ACCEPTED_PIXBUF_FORMATS: frozenset[str] = frozenset({"png", "jpeg", "webp"})

PICTURE_OPTIONS: tuple[str, ...] = (
    "zoom",
    "scaled",
    "stretched",
    "centered",
    "spanned",
    "wallpaper",
    "none",
)

TIMESTAMP_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}-")
PAIR_SUFFIX_RE = re.compile(
    r"^(?P<base>.+?)[-_ .()]+(?P<mode>light|dark|day|night)\)?$",
    re.IGNORECASE,
)


@dataclass
class WallpaperItem:
    id: str
    title: str
    light_path: Path
    dark_path: Path | None
    scope: str  # "macos26" | "repo" | "user"
    collection_subtitle: str = ""
    folder_name: str = ""

    @property
    def is_paired(self) -> bool:
        return self.dark_path is not None and self.dark_path != self.light_path

    @property
    def effective_dark_path(self) -> Path:
        return self.dark_path if self.dark_path is not None else self.light_path


@dataclass
class WallpaperGroup:
    folder_name: str
    folder_path: Path
    scope: str  # "macos26" | "repo" | "user"
    items: list[WallpaperItem]
    credits_text: str = ""
    commit_sha: str = ""
    source_url: str = ""

    @property
    def has_credits(self) -> bool:
        return bool(self.credits_text.strip())


@dataclass
class WallpaperApplyResult:
    item_id: str
    light_uri: str
    dark_uri: str
    light_write: WriteResult | None
    dark_write: WriteResult | None
    restore_point: RestorePoint | None = None
    warnings: list[str] = field(default_factory=list)


def path_to_file_uri(path: Path) -> str:
    return GLib.filename_to_uri(str(path.resolve()), None)


def _humanize_wallpaper_stem(filename_stem: str) -> str:
    cleaned = TIMESTAMP_PREFIX_RE.sub("", filename_stem)
    cleaned = cleaned.replace("_", " ").replace("-", " ").strip()
    return " ".join(cleaned.split()).title() if cleaned else filename_stem


def detect_filename_pairs(image_files: list[Path]) -> tuple[list[tuple[str, Path, Path]], list[Path]]:
    """Group images with explicit light/dark or day/night filename conventions into pairs."""
    buckets: dict[str, dict[str, Path]] = {}
    unmatched: list[Path] = []

    for img in image_files:
        stem = TIMESTAMP_PREFIX_RE.sub("", img.stem)
        m = PAIR_SUFFIX_RE.match(stem)
        if not m:
            unmatched.append(img)
            continue
        base_raw = m.group("base").strip("-_ .")
        mode_raw = m.group("mode").lower()
        norm_key = base_raw.lower()
        slot = "light" if mode_raw in ("light", "day") else "dark"
        buckets.setdefault(norm_key, {})
        if slot not in buckets[norm_key] or TIMESTAMP_PREFIX_RE.match(buckets[norm_key][slot].stem):
            buckets[norm_key][slot] = img
            buckets[norm_key].setdefault("_title_stem", Path(base_raw))  # type: ignore[arg-type]

    pairs: list[tuple[str, Path, Path]] = []
    for norm_key, entry in sorted(buckets.items()):
        lp = entry.get("light")
        dp = entry.get("dark")
        if lp is not None and dp is not None:
            title_stem = str(entry.get("_title_stem", norm_key))
            pairs.append((_humanize_wallpaper_stem(title_stem), lp, dp))
        else:
            if lp is not None:
                unmatched.append(lp)
            if dp is not None:
                unmatched.append(dp)

    return pairs, unmatched


class WallpaperManager:
    """Manages MacOS-26-Gnome repo wallpapers, async thumbnail cache, and GNOME background keys."""

    def __init__(
        self,
        gsettings_ctl: GSettingsController,
        backup_mgr: BackupManager,
    ) -> None:
        self._gs = gsettings_ctl
        self._backup = backup_mgr
        self._thumb_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ubac-thumb")

    @property
    def user_wallpapers_dir(self) -> Path:
        return get_ubac_data_dir() / "wallpapers"

    @property
    def thumbnail_cache_dir(self) -> Path:
        return get_ubac_cache_dir() / "wallpapers"

    @property
    def slideshows_dir(self) -> Path:
        return get_ubac_data_dir() / "slideshows"

    @staticmethod
    def _sanitize_folder_name(name: str) -> str:
        clean = "".join(c if (c.isalnum() or c in "-_ .") else "-" for c in name.strip())
        clean = clean.strip(". ")
        return clean or "Wallpapers"

    @staticmethod
    def resolve_macos26_dir() -> Path:
        """Resolve `/usr/share/ubac/wallpapers/macos26` (installed) or `assets/wallpapers/macos26`."""
        override = os.environ.get("UBAC_ASSETS_DIR")
        if override:
            cand = Path(override) / "wallpapers" / "macos26"
            if cand.is_dir():
                return cand

        installed_direct = Path("/usr/share/ubac/wallpapers/macos26")
        if installed_direct.is_dir():
            return installed_direct

        return asset_path("wallpapers/macos26")

    def get_folder_credits(self, folder_path: Path) -> tuple[str, str, str]:
        """Return `(credits_text, commit_sha, source_url)` for a wallpaper folder."""
        credits_file = folder_path / "CREDITS"
        manifest_file = folder_path / "MANIFEST"
        commit_sha = ""
        source_url = ""
        if manifest_file.is_file():
            for line in manifest_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("upstream_commit:"):
                    commit_sha = line.split(":", 1)[1].strip()
                elif line.startswith("upstream_url:"):
                    source_url = line.split(":", 1)[1].strip()
        if credits_file.is_file():
            return credits_file.read_text(encoding="utf-8", errors="ignore").strip(), commit_sha, source_url
        if source_url:
            return f"Source: {source_url}", commit_sha, source_url
        return "", commit_sha, source_url

    def get_macos26_credits(self) -> tuple[str, str]:
        """Return `(credits_text, commit_sha)` from the bundled wallpaper collection."""
        m_dir = self.resolve_macos26_dir()
        credits_txt, commit_sha, _src = self.get_folder_credits(m_dir)
        if credits_txt:
            return credits_txt, commit_sha
        return (
            "Wallpapers Source: https://github.com/xnoviiq/MacOS-26-Gnome",
            commit_sha,
        )

    @staticmethod
    def validate_image_file(path: Path) -> str:
        """Verify extension and decode image header via GdkPixbuf (PNG, JPEG, WebP only)."""
        if not path.is_file():
            raise InvalidWallpaperError(str(path), "File does not exist.")
        ext = path.suffix.lower()
        if ext not in ACCEPTED_EXTENSIONS:
            raise InvalidWallpaperError(
                str(path),
                f"Extension '{ext}' is not supported. Accepted formats: PNG, JPEG, WebP.",
            )
        fmt, width, height = GdkPixbuf.Pixbuf.get_file_info(str(path))
        if fmt is None or width <= 0 or height <= 0:
            raise InvalidWallpaperError(str(path), "File is corrupt or not a valid raster image.")
        fmt_name = (fmt.get_name() or "").lower()
        if fmt_name not in ACCEPTED_PIXBUF_FORMATS:
            raise InvalidWallpaperError(
                str(path),
                f"Detected format '{fmt_name}' is not supported. Accepted formats: PNG, JPEG, WebP.",
            )
        return fmt_name

    def _thumbnail_cache_path(self, image_path: Path, width: int, height: int, subdir: str = "") -> Path:
        folder_key = subdir or self._sanitize_folder_name(image_path.parent.name)
        cache_dir = self.thumbnail_cache_dir / folder_key
        cache_dir.mkdir(parents=True, exist_ok=True)
        stat = image_path.stat()
        cache_key = hashlib.sha256(
            f"{image_path.resolve()}:{stat.st_mtime_ns}:{stat.st_size}:{width}x{height}".encode("utf-8")
        ).hexdigest()[:24]
        return cache_dir / f"{cache_key}.png"

    def get_or_create_thumbnail(
        self,
        image_path: Path,
        width: int = 320,
        height: int = 180,
        subdir: str = "",
    ) -> Path:
        """Return cached scaled PNG thumbnail, generating synchronously if missing."""
        thumb_path = self._thumbnail_cache_path(image_path, width, height, subdir=subdir)
        if thumb_path.is_file():
            return thumb_path

        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(image_path), width, height, True)
        if pixbuf is None:
            raise InvalidWallpaperError(str(image_path), "Failed generating thumbnail.")
        tmp_path = thumb_path.with_suffix(".png.tmp")
        pixbuf.savev(str(tmp_path), "png", [], [])
        os.replace(tmp_path, thumb_path)
        return thumb_path

    def get_or_create_thumbnail_async(
        self,
        image_path: Path,
        on_ready: Callable[[Path | None], None],
        width: int = 320,
        height: int = 180,
    ) -> None:
        """Non-blocking thumbnail lookup/generation so 8K repo images never stall the UI thread."""
        try:
            thumb_path = self._thumbnail_cache_path(image_path, width, height)
            if thumb_path.is_file():
                on_ready(thumb_path)
                return
        except OSError:
            on_ready(None)
            return

        def _worker() -> None:
            try:
                ready = self.get_or_create_thumbnail(image_path, width=width, height=height)
            except Exception:
                ready = None
            GLib.idle_add(lambda: (on_ready(ready), GLib.SOURCE_REMOVE)[1])

        self._thumb_pool.submit(_worker)

    def add_user_wallpaper(self, source_file: Path) -> WallpaperItem:
        """Validate, copy into ~/.local/share/ubac/wallpapers/, and generate cached thumbnail."""
        self.validate_image_file(source_file)
        self.user_wallpapers_dir.mkdir(parents=True, exist_ok=True)

        digest = hashlib.sha256(source_file.read_bytes()).hexdigest()[:8]
        stem = (
            "".join(c if (c.isalnum() or c in "-_") else "-" for c in source_file.stem).strip("-")
            or "wallpaper"
        )
        dest_name = f"{stem}-{digest}{source_file.suffix.lower()}"
        dest_path = self.user_wallpapers_dir / dest_name
        if not dest_path.is_file():
            shutil.copy2(source_file, dest_path)

        self.get_or_create_thumbnail(dest_path)
        return WallpaperItem(
            id=f"user:{dest_path.name}",
            title=source_file.stem.replace("-", " ").replace("_", " ").title(),
            light_path=dest_path,
            dark_path=None,
            scope="user",
            collection_subtitle="Custom Folder",
            folder_name="Custom",
        )

    def _build_items_for_directory(self, folder: Path, scope: str, folder_name: str) -> list[WallpaperItem]:
        """Enumerate images inside `folder` with optional MANIFEST SHA deduplication."""
        if not folder.is_dir():
            return []

        manifest_shas: dict[str, str] = {}
        manifest_file = folder / "MANIFEST"
        if manifest_file.is_file():
            for line in manifest_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                stripped = line.strip()
                if "  " in stripped and not stripped.startswith("#") and ":" not in stripped.split("  ", 1)[0]:
                    sha, fname = stripped.split("  ", 1)
                    manifest_shas[fname.strip()] = sha.strip()

        raw_images = [
            p
            for p in sorted(folder.iterdir())
            if p.is_file() and p.suffix.lower() in ACCEPTED_EXTENSIONS
        ]
        ordered = sorted(
            raw_images,
            key=lambda p: (1 if TIMESTAMP_PREFIX_RE.match(p.name) else 0, p.name.lower()),
        )
        seen_digests: set[str] = set()
        unique_images: list[Path] = []
        for img in ordered:
            sha = manifest_shas.get(img.name)
            if sha:
                if sha in seen_digests:
                    continue
                seen_digests.add(sha)
            unique_images.append(img)

        pairs, singles = detect_filename_pairs(unique_images)
        results: list[WallpaperItem] = []

        for title, lp, dp in pairs:
            slug = lp.stem.lower().replace(" ", "-")
            results.append(
                WallpaperItem(
                    id=f"{folder_name}:{slug}",
                    title=title,
                    light_path=lp,
                    dark_path=dp,
                    scope=scope,
                    collection_subtitle=f"{folder_name} · Light and Dark",
                    folder_name=folder_name,
                )
            )

        for img in sorted(singles, key=lambda p: _humanize_wallpaper_stem(p.stem).lower()):
            results.append(
                WallpaperItem(
                    id=f"{folder_name}:{img.name}",
                    title=_humanize_wallpaper_stem(img.stem),
                    light_path=img,
                    dark_path=None,
                    scope=scope,
                    collection_subtitle=f"{folder_name} · {img.suffix.lstrip('.').upper()}",
                    folder_name=folder_name,
                )
            )
        return results

    def add_local_wallpaper_group(self, source_folder: Path) -> WallpaperGroup:
        """Validate and import a local directory of images into a folder-named group."""
        if not source_folder.is_dir():
            raise InvalidWallpaperError(str(source_folder), "Selected path is not a folder.")

        valid_files: list[Path] = []
        for p in sorted(source_folder.iterdir()):
            if p.is_file() and p.suffix.lower() in ACCEPTED_EXTENSIONS:
                try:
                    self.validate_image_file(p)
                    valid_files.append(p)
                except InvalidWallpaperError:
                    continue

        if not valid_files:
            raise InvalidWallpaperError(
                str(source_folder),
                "Folder contains no valid PNG, JPEG, or WebP wallpaper images.",
            )

        folder_name = self._sanitize_folder_name(source_folder.name)
        dest_dir = self.user_wallpapers_dir / folder_name
        dest_dir.mkdir(parents=True, exist_ok=True)
        for src in valid_files:
            target = dest_dir / src.name
            if not target.exists():
                shutil.copy2(src, target)

        credits_src = source_folder / "CREDITS"
        if credits_src.is_file() and not (dest_dir / "CREDITS").exists():
            shutil.copy2(credits_src, dest_dir / "CREDITS")

        items = self._build_items_for_directory(dest_dir, scope="user", folder_name=folder_name)
        credits_txt, commit_sha, src_url = self.get_folder_credits(dest_dir)
        return WallpaperGroup(
            folder_name=folder_name,
            folder_path=dest_dir,
            scope="user",
            items=items,
            credits_text=credits_txt,
            commit_sha=commit_sha,
            source_url=src_url,
        )

    def add_images_to_group(self, files: list[Path], folder_name: str) -> WallpaperGroup:
        """Import individual image files into a named wallpaper folder group."""
        clean_name = self._sanitize_folder_name(folder_name)
        dest_dir = self.user_wallpapers_dir / clean_name
        dest_dir.mkdir(parents=True, exist_ok=True)

        imported = 0
        for src in files:
            self.validate_image_file(src)
            shutil.copy2(src, dest_dir / src.name)
            imported += 1

        if imported == 0:
            raise InvalidWallpaperError(clean_name, "No image files were provided.")

        items = self._build_items_for_directory(dest_dir, scope="user", folder_name=clean_name)
        return WallpaperGroup(
            folder_name=clean_name,
            folder_path=dest_dir,
            scope="user",
            items=items,
        )

    @staticmethod
    def parse_git_wallpaper_url(raw_url: str) -> tuple[str, str, str]:
        """Parse GitHub tree URL, git repo URL, or local git repo path -> `(clone_url, branch, subpath)`."""
        text = raw_url.strip()
        if not text:
            raise InvalidWallpaperError(raw_url, "Repository URL cannot be empty.")

        # Local directory / file:// URL support for local git mirrors and offline tests
        if text.startswith("file://") or Path(text).exists():
            return text, "", ""

        parsed = urlparse(text)
        if parsed.scheme not in ("https", "http", "git", "ssh"):
            raise InvalidWallpaperError(
                raw_url,
                "Unsupported repository URL. Enter an https:// GitHub or Git URL.",
            )

        # GitHub folder URL: https://github.com/owner/repo/tree/branch/path/to/Wallpapers
        gh_tree = re.match(
            r"^https?://github\.com/([^/]+)/([^/]+)/tree/([^/]+)(?:/(.*))?$",
            text.rstrip("/"),
        )
        if gh_tree:
            owner, repo, branch, subpath = gh_tree.groups()
            repo_clean = repo[:-4] if repo.endswith(".git") else repo
            return f"https://github.com/{owner}/{repo_clean}.git", branch, (subpath or "").strip("/")

        return text, "", ""

    def fetch_repo_wallpaper_groups(
        self,
        raw_url: str,
        on_progress: Callable[[str], None] | None = None,
    ) -> list[WallpaperGroup]:
        """Fetch wallpaper folder(s) from a Git/GitHub repository named strictly after each folder."""
        clone_url, branch, subpath = self.parse_git_wallpaper_url(raw_url)
        if on_progress:
            on_progress("Cloning wallpaper repository...")

        with tempfile.TemporaryDirectory(prefix="ubac-wp-repo-") as tmp:
            clone_dir = Path(tmp) / "repo"
            cmd = ["git", "clone", "--depth", "1"]
            if branch:
                cmd.extend(["--branch", branch])
            if subpath:
                cmd.extend(["--filter=blob:none", "--sparse"])
            cmd.extend([clone_url, str(clone_dir)])
            try:
                subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=120)
                if subpath:
                    subprocess.run(
                        ["git", "-C", str(clone_dir), "sparse-checkout", "set", subpath],
                        check=True,
                        capture_output=True,
                        text=True,
                        timeout=60,
                    )
            except (subprocess.SubprocessError, FileNotFoundError) as exc:
                err_msg = getattr(exc, "stderr", "") or str(exc)
                raise InvalidWallpaperError(raw_url, f"Could not fetch repository: {err_msg.strip()}") from exc

            commit_proc = subprocess.run(
                ["git", "-C", str(clone_dir), "rev-parse", "HEAD"],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )
            commit_sha = commit_proc.stdout.strip()

            scan_root = clone_dir / subpath if subpath else clone_dir
            if not scan_root.is_dir():
                raise InvalidWallpaperError(raw_url, f"Folder '{subpath}' was not found in repository.")

            # Find every folder inside scan_root containing wallpaper images (never naming after repo!)
            image_dirs: dict[Path, list[Path]] = {}
            for dirpath, dirnames, filenames in os.walk(scan_root):
                dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
                dpath = Path(dirpath)
                imgs = [
                    dpath / fn
                    for fn in sorted(filenames)
                    if Path(fn).suffix.lower() in ACCEPTED_EXTENSIONS
                ]
                if imgs:
                    image_dirs[dpath] = imgs

            if not image_dirs:
                raise InvalidWallpaperError(
                    raw_url,
                    "No PNG, JPEG, or WebP wallpaper images were found in that repository or folder.",
                )

            imported_groups: list[WallpaperGroup] = []
            for src_dir, candidate_files in image_dirs.items():
                if src_dir == clone_dir and not subpath:
                    raw_folder_name = "Wallpapers"
                else:
                    raw_folder_name = src_dir.name
                folder_name = self._sanitize_folder_name(raw_folder_name)

                dest_dir = self.user_wallpapers_dir / folder_name
                dest_dir.mkdir(parents=True, exist_ok=True)
                valid_entries: list[Path] = []
                for fpath in candidate_files:
                    try:
                        self.validate_image_file(fpath)
                        dest_file = dest_dir / fpath.name
                        shutil.copy2(fpath, dest_file)
                        valid_entries.append(dest_file)
                    except InvalidWallpaperError:
                        continue

                if not valid_entries:
                    continue

                # Copy upstream CREDITS/LICENSE if present, else write folder credits metadata
                credits_copied = False
                for cname in ("CREDITS", "CREDITS.md", "LICENSE", "LICENSE.md", "README.md"):
                    for check_dir in (src_dir, clone_dir):
                        cand = check_dir / cname
                        if cand.is_file():
                            content = cand.read_text(encoding="utf-8", errors="ignore").strip()
                            (dest_dir / "CREDITS").write_text(
                                f"{content}\n\nSource: {raw_url}\n",
                                encoding="utf-8",
                            )
                            credits_copied = True
                            break
                    if credits_copied:
                        break
                if not credits_copied:
                    (dest_dir / "CREDITS").write_text(
                        f"Wallpaper Folder: {folder_name}\nSource: {raw_url}\n",
                        encoding="utf-8",
                    )

                manifest_lines = [
                    f"upstream_url: {raw_url}",
                    f"folder_name: {folder_name}",
                ]
                if commit_sha:
                    manifest_lines.append(f"upstream_commit: {commit_sha}")
                for vf in valid_entries:
                    digest = hashlib.sha256(vf.read_bytes()).hexdigest()
                    manifest_lines.append(f"{digest}  {vf.name}")
                (dest_dir / "MANIFEST").write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")

                items = self._build_items_for_directory(dest_dir, scope="repo", folder_name=folder_name)
                if items:
                    credits_txt, csha, surl = self.get_folder_credits(dest_dir)
                    imported_groups.append(
                        WallpaperGroup(
                            folder_name=folder_name,
                            folder_path=dest_dir,
                            scope="repo",
                            items=items,
                            credits_text=credits_txt,
                            commit_sha=csha,
                            source_url=surl,
                        )
                    )

            if not imported_groups:
                raise InvalidWallpaperError(raw_url, "No valid images could be imported from repository.")
            return imported_groups

    def _load_macos26_wallpapers(self) -> list[WallpaperItem]:
        """Enumerate offline bundled wallpaper folder with SHA-256 deduplication."""
        m_dir = self.resolve_macos26_dir()
        return self._build_items_for_directory(m_dir, scope="macos26", folder_name=m_dir.name)

    def list_wallpaper_groups(self) -> list[WallpaperGroup]:
        """Return all wallpaper collections grouped strictly by folder name."""
        groups: list[WallpaperGroup] = []

        # 1. Bundled offline folder (named after its folder, e.g. 'macos26')
        m_dir = self.resolve_macos26_dir()
        m_items = self._load_macos26_wallpapers()
        if m_items:
            credits_txt, commit_sha, src_url = self.get_folder_credits(m_dir)
            groups.append(
                WallpaperGroup(
                    folder_name=m_dir.name,
                    folder_path=m_dir,
                    scope="macos26",
                    items=m_items,
                    credits_text=credits_txt,
                    commit_sha=commit_sha,
                    source_url=src_url or "https://github.com/xnoviiq/MacOS-26-Gnome",
                )
            )

        # 2. User / fetched repo folders under ~/.local/share/ubac/wallpapers/<FolderName>/
        if self.user_wallpapers_dir.is_dir():
            loose_files: list[Path] = []
            for entry in sorted(self.user_wallpapers_dir.iterdir(), key=lambda p: p.name.lower()):
                if entry.is_dir() and not entry.name.startswith("."):
                    scope = "repo" if (entry / "MANIFEST").is_file() else "user"
                    g_items = self._build_items_for_directory(
                        entry, scope=scope, folder_name=entry.name
                    )
                    if g_items:
                        credits_txt, commit_sha, src_url = self.get_folder_credits(entry)
                        groups.append(
                            WallpaperGroup(
                                folder_name=entry.name,
                                folder_path=entry,
                                scope=scope,
                                items=g_items,
                                credits_text=credits_txt,
                                commit_sha=commit_sha,
                                source_url=src_url,
                            )
                        )
                elif entry.is_file() and entry.suffix.lower() in ACCEPTED_EXTENSIONS:
                    loose_files.append(entry)

            if loose_files:
                custom_items = [
                    WallpaperItem(
                        id=f"user:{img.name}",
                        title=img.stem.rsplit("-", 1)[0].replace("-", " ").replace("_", " ").title(),
                        light_path=img,
                        dark_path=None,
                        scope="user",
                        collection_subtitle="Custom · Wallpaper",
                        folder_name="Custom",
                    )
                    for img in loose_files
                ]
                groups.append(
                    WallpaperGroup(
                        folder_name="Custom",
                        folder_path=self.user_wallpapers_dir,
                        scope="user",
                        items=custom_items,
                    )
                )
        return groups

    def list_wallpapers(self) -> list[WallpaperItem]:
        """List all wallpapers across bundled and user/repo folders."""
        items: list[WallpaperItem] = []
        for grp in self.list_wallpaper_groups():
            items.extend(grp.items)
        return items

    def get_active_slideshow_folder(self) -> str | None:
        """Return active wallpaper slideshow folder name if an Ubac XML slideshow is active."""
        cur_light, _cur_dark = self.get_current_uris()
        if not cur_light.startswith("file://") or not cur_light.endswith(".xml"):
            return None
        try:
            xml_path = Path(GLib.filename_from_uri(cur_light)[0])
        except Exception:
            return None
        if xml_path.parent.resolve() != self.slideshows_dir.resolve() or not xml_path.is_file():
            return None
        return xml_path.stem

    def apply_group_slideshow(
        self,
        group: WallpaperGroup,
        static_seconds: float = 300.0,
        transition_seconds: float = 3.0,
        create_snapshot: bool = False,
        strict: bool = False,
    ) -> WallpaperApplyResult:
        """Generate a native GNOME <background> XML slideshow cycling all wallpapers in `group`."""
        if not group.items:
            raise InvalidWallpaperError(group.folder_name, "Cannot create slideshow from empty group.")

        self.slideshows_dir.mkdir(parents=True, exist_ok=True)
        safe_name = self._sanitize_folder_name(group.folder_name)
        xml_path = self.slideshows_dir / f"{safe_name}.xml"

        image_paths = [str(it.light_path.resolve()) for it in group.items]
        lines: list[str] = [
            "<background>",
            "  <starttime>",
            "    <year>2024</year>",
            "    <month>01</month>",
            "    <day>01</day>",
            "    <hour>00</hour>",
            "    <minute>00</minute>",
            "    <second>00</second>",
            "  </starttime>",
        ]
        count = len(image_paths)
        for idx, img in enumerate(image_paths):
            nxt = image_paths[(idx + 1) % count]
            lines.extend(
                [
                    "  <static>",
                    f"    <duration>{static_seconds:.1f}</duration>",
                    f"    <file>{xml_escape(img)}</file>",
                    "  </static>",
                ]
            )
            if count > 1:
                lines.extend(
                    [
                        "  <transition>",
                        f"    <duration>{transition_seconds:.1f}</duration>",
                        f"    <from>{xml_escape(img)}</from>",
                        f"    <to>{xml_escape(nxt)}</to>",
                        "  </transition>",
                    ]
                )
        lines.append("</background>")
        xml_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        slideshow_uri = path_to_file_uri(xml_path)

        def _op(rp: RestorePoint | None) -> WallpaperApplyResult:
            lw = self._gs.set_string(SCHEMA_BACKGROUND, "picture-uri", slideshow_uri, strict=strict)
            dw = self._gs.set_string(SCHEMA_BACKGROUND, "picture-uri-dark", slideshow_uri, strict=strict)
            warnings: list[str] = []
            for w in (lw, dw):
                if w is not None and not w.matched and w.warning:
                    warnings.append(w.warning)
            return WallpaperApplyResult(
                item_id=f"slideshow:{group.folder_name}",
                light_uri=slideshow_uri,
                dark_uri=slideshow_uri,
                light_write=lw,
                dark_write=dw,
                restore_point=rp,
                warnings=warnings,
            )

        if create_snapshot:
            _rp, res = self._backup.run_transaction(
                trigger="wallpaper",
                description=f"Enable slideshow for wallpaper folder '{group.folder_name}'",
                operation=_op,
                always_create_point=True,
            )
            return res
        return _op(None)

    def find_active_wallpaper(self) -> WallpaperItem | None:
        cur_light, cur_dark = self.get_current_uris()
        for wp in self.list_wallpapers():
            l_uri = path_to_file_uri(wp.light_path)
            d_uri = path_to_file_uri(wp.effective_dark_path)
            if cur_light == l_uri or cur_dark == d_uri or cur_light == d_uri:
                return wp
        return None

    def get_current_uris(self) -> tuple[str, str]:
        return (
            self._gs.get_string(SCHEMA_BACKGROUND, "picture-uri"),
            self._gs.get_string(SCHEMA_BACKGROUND, "picture-uri-dark"),
        )

    def get_picture_options(self) -> str:
        return self._gs.get_string(SCHEMA_BACKGROUND, "picture-options", "zoom")

    def set_picture_options(self, option: str, strict: bool = False) -> WriteResult:
        if option not in PICTURE_OPTIONS:
            raise ValueError(f"Unsupported picture-options value: {option!r}")
        return self._gs.set_string(SCHEMA_BACKGROUND, "picture-options", option, strict=strict)

    def apply_wallpaper(
        self,
        item: WallpaperItem,
        use_for_both_modes: bool = True,
        create_snapshot: bool = False,
        strict: bool = False,
    ) -> WallpaperApplyResult:
        """Write picture-uri and picture-uri-dark directly to org.gnome.desktop.background."""
        light_uri = path_to_file_uri(item.light_path)
        dark_uri = path_to_file_uri(item.effective_dark_path)

        def _op(rp: RestorePoint | None) -> WallpaperApplyResult:
            warnings: list[str] = []
            lw: WriteResult | None = None
            dw: WriteResult | None = None

            if item.is_paired or use_for_both_modes:
                lw = self._gs.set_string(SCHEMA_BACKGROUND, "picture-uri", light_uri, strict=strict)
                dw = self._gs.set_string(SCHEMA_BACKGROUND, "picture-uri-dark", dark_uri, strict=strict)
            else:
                scheme = self._gs.get_string(SCHEMA_INTERFACE, "color-scheme", "default")
                if scheme == "prefer-dark":
                    dw = self._gs.set_string(SCHEMA_BACKGROUND, "picture-uri-dark", light_uri, strict=strict)
                    dark_target = light_uri
                    light_target = self._gs.get_string(SCHEMA_BACKGROUND, "picture-uri")
                else:
                    lw = self._gs.set_string(SCHEMA_BACKGROUND, "picture-uri", light_uri, strict=strict)
                    light_target = light_uri
                    dark_target = self._gs.get_string(SCHEMA_BACKGROUND, "picture-uri-dark")
                for w in (lw, dw):
                    if w is not None and not w.matched and w.warning:
                        warnings.append(w.warning)
                return WallpaperApplyResult(
                    item_id=item.id,
                    light_uri=light_target,
                    dark_uri=dark_target,
                    light_write=lw,
                    dark_write=dw,
                    restore_point=rp,
                    warnings=warnings,
                )

            for w in (lw, dw):
                if w is not None and not w.matched and w.warning:
                    warnings.append(w.warning)

            return WallpaperApplyResult(
                item_id=item.id,
                light_uri=light_uri,
                dark_uri=dark_uri,
                light_write=lw,
                dark_write=dw,
                restore_point=rp,
                warnings=warnings,
            )

        if create_snapshot:
            _rp, res = self._backup.run_transaction(
                trigger="wallpaper",
                description=f"Set wallpaper '{item.title}'",
                operation=_op,
                always_create_point=True,
            )
            return res
        return _op(None)

    def sync_for_color_scheme(self, color_scheme: str) -> bool:
        """Ensure paired light/dark background URIs match when user toggles Light/Dark mode."""
        cur_light, cur_dark = self.get_current_uris()
        for item in self.list_wallpapers():
            if not item.is_paired:
                continue
            l_uri = path_to_file_uri(item.light_path)
            d_uri = path_to_file_uri(item.effective_dark_path)
            if cur_light in (l_uri, d_uri) or cur_dark in (l_uri, d_uri):
                self._gs.set_string(SCHEMA_BACKGROUND, "picture-uri", l_uri)
                self._gs.set_string(SCHEMA_BACKGROUND, "picture-uri-dark", d_uri)
                return True
        return False
