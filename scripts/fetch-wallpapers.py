#!/usr/bin/env python3
"""Build-time maintainer script to enumerate and stage all wallpapers from
`https://github.com/xnoviiq/MacOS-26-Gnome/tree/main/wallpapers` into
`assets/wallpapers/macos26/` without hardcoding individual filenames.

Produces:
- `assets/wallpapers/macos26/<enumerated-images>`
- `assets/wallpapers/macos26/MANIFEST` (upstream URL, resolved commit SHA, per-file SHA-256)
- `assets/wallpapers/macos26/CREDITS` (upstream project attribution)

Offline Debian rebuild safety:
- If an existing `MANIFEST` and all listed files are already staged in the source
  package and match their SHA-256 digests, succeeds offline without network access.
"""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

UPSTREAM_REPO_URL = "https://github.com/xnoviiq/MacOS-26-Gnome.git"
UPSTREAM_TREE_URL = "https://github.com/xnoviiq/MacOS-26-Gnome/tree/main/wallpapers"
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp"})

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DEST = REPO_ROOT / "assets" / "wallpapers" / "macos26"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(131072):
            h.update(chunk)
    return h.hexdigest()


def verify_existing_manifest(dest_dir: Path) -> bool:
    """Verify an already-staged macos26 bundle for reproducible offline dpkg builds."""
    manifest = dest_dir / "MANIFEST"
    credits_file = dest_dir / "CREDITS"
    if not manifest.is_file() or not credits_file.is_file():
        return False

    entries: list[tuple[str, str]] = []
    commit_sha = ""
    for line in manifest.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("upstream_commit:"):
            commit_sha = stripped.split(":", 1)[1].strip()
        elif "  " in stripped and ":" not in stripped.split("  ", 1)[0]:
            digest, fname = stripped.split("  ", 1)
            entries.append((digest.strip(), fname.strip()))

    if not commit_sha or not entries:
        return False

    for expected_sha, fname in entries:
        fpath = dest_dir / fname
        if not fpath.is_file():
            return False
        if _sha256_file(fpath) != expected_sha:
            return False
    return True


def _locate_local_mirror() -> Path | None:
    candidates: list[Path] = []
    env_repo = os.environ.get("MACOS26_GNOME_REPO")
    if env_repo:
        candidates.append(Path(env_repo))
    candidates.append(Path.home() / "src" / "MacOS-26-Gnome")

    for cand in candidates:
        if (cand / "wallpapers").is_dir() and (cand / ".git").exists():
            return cand
    return None


def _resolve_git_commit(repo_dir: Path) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    return proc.stdout.strip()


def _enumerate_repo_wallpapers(repo_dir: Path) -> list[Path]:
    """Enumerate every tracked image inside `<repo>/wallpapers/` dynamically."""
    wp_dir = repo_dir / "wallpapers"
    if not wp_dir.is_dir():
        raise FileNotFoundError(f"Upstream repository has no wallpapers/ directory: {wp_dir}")

    # Prefer git ls-tree so untracked scratch files are excluded
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_dir), "ls-tree", "--name-only", "HEAD", "wallpapers/"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
        rel_paths = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        files = [
            repo_dir / rel
            for rel in sorted(rel_paths)
            if (repo_dir / rel).is_file() and Path(rel).suffix.lower() in IMAGE_EXTENSIONS
        ]
        if files:
            return files
    except subprocess.SubprocessError:
        pass

    return [
        p
        for p in sorted(wp_dir.iterdir())
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]


def stage_wallpapers(dest_dir: Path, source_repo: Path | None = None, force_fetch: bool = False) -> None:
    if not force_fetch and source_repo is None and verify_existing_manifest(dest_dir):
        print(f"Verified existing offline MacOS-26-Gnome wallpaper bundle in {dest_dir}")
        return

    mirror = source_repo or _locate_local_mirror()
    temp_clone_ctx = None
    try:
        if mirror is None:
            temp_clone_ctx = tempfile.TemporaryDirectory(prefix="ubac-macos26-fetch-")
            clone_dir = Path(temp_clone_ctx.name) / "MacOS-26-Gnome"
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    "--filter=blob:none",
                    "--sparse",
                    UPSTREAM_REPO_URL,
                    str(clone_dir),
                ],
                check=True,
                timeout=120,
            )
            subprocess.run(
                ["git", "-C", str(clone_dir), "sparse-checkout", "set", "wallpapers"],
                check=True,
                timeout=60,
            )
            mirror = clone_dir

        commit_sha = _resolve_git_commit(mirror)
        images = _enumerate_repo_wallpapers(mirror)
        if not images:
            raise RuntimeError(f"No supported wallpaper images found in {mirror / 'wallpapers'}")

        dest_dir.mkdir(parents=True, exist_ok=True)
        # Clean stale image files not present upstream
        expected_names = {img.name for img in images}
        for existing in dest_dir.iterdir():
            if existing.is_file() and existing.name not in expected_names and existing.name not in ("MANIFEST", "CREDITS"):
                existing.unlink()

        manifest_rows: list[str] = []
        for src_img in images:
            dst_img = dest_dir / src_img.name
            shutil.copy2(src_img, dst_img)
            digest = _sha256_file(dst_img)
            manifest_rows.append(f"{digest}  {src_img.name}")

        manifest_text = (
            "# Ubac MacOS-26-Gnome Wallpaper Bundle Manifest\n"
            f"upstream_url: {UPSTREAM_TREE_URL}\n"
            f"upstream_commit: {commit_sha}\n"
            f"file_count: {len(manifest_rows)}\n\n"
            + "\n".join(manifest_rows)
            + "\n"
        )
        (dest_dir / "MANIFEST").write_text(manifest_text, encoding="utf-8")

        credits_text = (
            "MacOS-26-Gnome Wallpaper Collection\n"
            "===================================\n\n"
            "Bundled wallpapers in this directory are sourced from the MacOS-26-Gnome project:\n"
            f"  Upstream Repository : https://github.com/xnoviiq/MacOS-26-Gnome\n"
            f"  Wallpaper Subtree   : {UPSTREAM_TREE_URL}\n"
            f"  Upstream Commit SHA : {commit_sha}\n\n"
            "All artwork remains credited to the MacOS-26-Gnome authors and original artists.\n"
            "Bundled by Ubac for offline first-class GNOME background integration.\n"
        )
        (dest_dir / "CREDITS").write_text(credits_text, encoding="utf-8")
        print(
            f"Staged {len(manifest_rows)} wallpapers from MacOS-26-Gnome@{commit_sha[:12]} into {dest_dir}"
        )
    finally:
        if temp_clone_ctx is not None:
            temp_clone_ctx.cleanup()


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch & stage MacOS-26-Gnome wallpapers")
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    parser.add_argument("--source-repo", type=Path, default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    stage_wallpapers(args.dest, source_repo=args.source_repo, force_fetch=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
