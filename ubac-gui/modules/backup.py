"""Content-addressed restore points, transactional rollback, pruning, and .tar.zst export/import."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
from typing import Any, Callable
import uuid

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402

from errors import (  # noqa: E402
    ArchiveValidationError,
    BackupError,
    MissingDirectoryWarning,
    UbacError,
)
from prefs import (  # noqa: E402
    PreferencesStore,
    get_cas_dir,
    get_restore_points_dir,
    get_xdg_data_home,
)
from system.dconf_backup import SCOPED_DCONF_TREES, DconfController  # noqa: E402
from system.gsettings_ctl import SCHEMA_INTERFACE, GSettingsController  # noqa: E402

MANIFEST_SCHEMA_VERSION = 1


@dataclass
class DirectoryRecord:
    role: str
    name: str
    original_path: str
    existed_before: bool
    cas_sha256: str = ""
    cas_archive: str = ""


@dataclass
class RestorePoint:
    schema_version: int
    id: str
    created_at: str
    trigger: str
    description: str
    pinned: bool = False
    dconf_dumps: dict[str, str] = field(default_factory=dict)
    keys_before: dict[str, Any] = field(default_factory=dict)
    keys_after: dict[str, Any] = field(default_factory=dict)
    changed_keys_summary: list[str] = field(default_factory=list)
    icon_state: dict[str, str] = field(default_factory=dict)
    directories: list[DirectoryRecord] = field(default_factory=list)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> RestorePoint:
        dirs = [
            DirectoryRecord(**d) if isinstance(d, dict) else d
            for d in raw.get("directories", [])
        ]
        return cls(
            schema_version=int(raw.get("schema_version", 1)),
            id=str(raw["id"]),
            created_at=str(raw["created_at"]),
            trigger=str(raw.get("trigger", "manual")),
            description=str(raw.get("description", "")),
            pinned=bool(raw.get("pinned", False)),
            dconf_dumps=dict(raw.get("dconf_dumps", {})),
            keys_before=dict(raw.get("keys_before", {})),
            keys_after=dict(raw.get("keys_after", {})),
            changed_keys_summary=list(raw.get("changed_keys_summary", [])),
            icon_state=dict(raw.get("icon_state", {})),
            directories=dirs,
        )

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["directories"] = [asdict(d) for d in self.directories]
        return payload


def _hash_directory_tree(root: Path) -> str:
    h = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        h.update(rel.encode("utf-8"))
        if path.is_symlink():
            h.update(b"S" + os.readlink(path).encode("utf-8"))
        elif path.is_file():
            h.update(b"F")
            with path.open("rb") as fh:
                while chunk := fh.read(65536):
                    h.update(chunk)
        elif path.is_dir():
            h.update(b"D")
    return h.hexdigest()


def _resolve_icon_directory(icon_theme_name: str) -> str:
    if not icon_theme_name:
        return ""
    search_roots = [
        get_xdg_data_home() / "icons",
        Path.home() / ".icons",
        Path("/usr/share/icons"),
    ]
    for root in search_roots:
        direct = root / icon_theme_name
        if direct.is_dir():
            return str(direct)
    # Fallback: match internal Name inside index.theme
    for root in search_roots:
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir()):
            idx = child / "index.theme"
            if idx.is_file():
                try:
                    for line in idx.read_text(encoding="utf-8", errors="ignore").splitlines():
                        if line.startswith("Name=") and line.split("=", 1)[1].strip() == icon_theme_name:
                            return str(child)
                except OSError:
                    continue
    return ""


class BackupManager:
    """Manages scoped dconf + content-addressed directory snapshots, rollback, and pruning."""

    def __init__(
        self,
        gsettings_ctl: GSettingsController,
        dconf_ctl: DconfController,
        prefs_store: PreferencesStore,
    ) -> None:
        self._gs = gsettings_ctl
        self._dconf = dconf_ctl
        self._prefs_store = prefs_store
        self._zstd_bin = shutil.which("zstd")

    @property
    def restore_root(self) -> Path:
        return get_restore_points_dir()

    @property
    def cas_root(self) -> Path:
        return get_cas_dir()

    # ------------------------------------------------------------------
    # Compression helpers (.tar.zst primary, .tar.gz fallback)
    # ------------------------------------------------------------------
    def _pack_dir_to_archive(self, source_dir: Path, archive_path: Path) -> None:
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        if self._zstd_bin and archive_path.name.endswith(".tar.zst"):
            with tempfile.NamedTemporaryFile(suffix=".tar", delete=False) as tmp_tar:
                tmp_tar_path = Path(tmp_tar.name)
            try:
                with tarfile.open(tmp_tar_path, "w") as tf:
                    tf.add(source_dir, arcname=".")
                subprocess.run(
                    [self._zstd_bin, "-q", "-f", "-T0", str(tmp_tar_path), "-o", str(archive_path)],
                    check=True,
                    capture_output=True,
                    timeout=30,
                )
            finally:
                tmp_tar_path.unlink(missing_ok=True)
        else:
            with tarfile.open(archive_path, "w:gz") as tf:
                tf.add(source_dir, arcname=".")

    def _unpack_archive_to_dir(self, archive_path: Path, dest_dir: Path) -> None:
        if not archive_path.is_file():
            raise BackupError(f"CAS archive missing: {archive_path}")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tar_source = archive_path
            if archive_path.name.endswith(".tar.zst"):
                if not self._zstd_bin:
                    raise BackupError("zstd is required to extract .tar.zst archives")
                decompressed = Path(tmp_dir) / "payload.tar"
                subprocess.run(
                    [self._zstd_bin, "-q", "-d", "-f", str(archive_path), "-o", str(decompressed)],
                    check=True,
                    capture_output=True,
                    timeout=30,
                )
                tar_source = decompressed

            with tarfile.open(tar_source, "r:*") as tf:
                self._validate_tar_members(tf)
                if dest_dir.exists():
                    if dest_dir.is_symlink() or dest_dir.is_file():
                        dest_dir.unlink()
                    else:
                        shutil.rmtree(dest_dir)
                dest_dir.mkdir(parents=True, exist_ok=True)
                tf.extractall(dest_dir, filter="data")

    @staticmethod
    def _validate_tar_members(tf: tarfile.TarFile) -> list[tarfile.TarInfo]:
        members = tf.getmembers()
        if not members:
            raise ArchiveValidationError("Archive is empty")
        for m in members:
            norm = os.path.normpath(m.name)
            if m.name.startswith("/") or norm.startswith("..") or "/../" in f"/{m.name}/":
                raise ArchiveValidationError(f"Unsafe path traversal in archive member: {m.name}")
            if m.issym() or m.islnk():
                link_norm = os.path.normpath(os.path.join(os.path.dirname(norm), m.linkname))
                if m.linkname.startswith("/") or link_norm.startswith(".."):
                    raise ArchiveValidationError(
                        f"Archive member '{m.name}' contains escaping link target '{m.linkname}'"
                    )
            if m.isdev() or m.ischr() or m.isblk() or m.isfifo():
                raise ArchiveValidationError(f"Special device file rejected in archive: {m.name}")
        return members

    def _store_directory_in_cas(self, directory: Path) -> tuple[str, str]:
        digest = _hash_directory_tree(directory)
        ext = ".tar.zst" if self._zstd_bin else ".tar.gz"
        archive_name = f"{digest}{ext}"
        archive_path = self.cas_root / archive_name
        if not archive_path.is_file():
            tmp_archive = self.cas_root / f".tmp-{uuid.uuid4().hex}{ext}"
            self._pack_dir_to_archive(directory, tmp_archive)
            os.replace(tmp_archive, archive_path)
        return digest, archive_name

    # ------------------------------------------------------------------
    # Create, finalize, list, pin, and prune restore points
    # ------------------------------------------------------------------
    def create_restore_point(
        self,
        trigger: str,
        description: str,
        target_directories: list[tuple[str, str, Path]] | None = None,
        record_user_icon_backup: bool = False,
    ) -> RestorePoint:
        """Create an atomic restore point with dconf dumps and CAS directory backups."""
        self.restore_root.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc)
        short_token = uuid.uuid4().hex[:8]
        point_id = f"{now.strftime('%Y%m%dT%H%M%SZ')}-{short_token}"

        staging_dir = self.restore_root / f".staging-{point_id}"
        final_dir = self.restore_root / point_id
        staging_dir.mkdir(parents=True, exist_ok=True)

        try:
            dconf_map = self._dconf.dump_scoped_trees(staging_dir)
            live_before = self._gs.snapshot_live_appearance()

            current_icon = str(live_before.get("icon_theme", ""))
            current_icon_dir = _resolve_icon_directory(current_icon)
            icon_state = {
                "previous_icon_theme": current_icon,
                "previous_icon_dir": current_icon_dir,
            }

            dir_records: list[DirectoryRecord] = []
            dirs_to_record: list[tuple[str, str, Path]] = list(target_directories or [])

            # If backing up icons in user scope, archive user-installed icon dir into CAS too
            if record_user_icon_backup and current_icon_dir:
                icon_p = Path(current_icon_dir)
                if icon_p.is_dir() and not str(icon_p).startswith("/usr/"):
                    already = any(p.resolve() == icon_p.resolve() for _, _, p in dirs_to_record if p.exists())
                    if not already:
                        dirs_to_record.append(("icons", current_icon, icon_p))

            for role, name, path in dirs_to_record:
                existed = path.exists()
                cas_sha, cas_file = "", ""
                if existed and path.is_dir() and not path.is_symlink() and not str(path.resolve()).startswith("/usr/"):
                    cas_sha, cas_file = self._store_directory_in_cas(path)
                dir_records.append(
                    DirectoryRecord(
                        role=role,
                        name=name,
                        original_path=str(path),
                        existed_before=existed,
                        cas_sha256=cas_sha,
                        cas_archive=cas_file,
                    )
                )

            rp = RestorePoint(
                schema_version=MANIFEST_SCHEMA_VERSION,
                id=point_id,
                created_at=now.isoformat(),
                trigger=trigger,
                description=description,
                pinned=False,
                dconf_dumps=dconf_map,
                keys_before=live_before,
                keys_after={},
                changed_keys_summary=[],
                icon_state=icon_state,
                directories=dir_records,
            )

            manifest_path = staging_dir / "manifest.json"
            manifest_path.write_text(
                json.dumps(rp.to_dict(), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            os.replace(staging_dir, final_dir)
        except Exception as exc:
            shutil.rmtree(staging_dir, ignore_errors=True)
            if isinstance(exc, UbacError):
                raise
            raise BackupError("Failed creating restore point", str(exc)) from exc

        # Prune older unpinned restore points ONLY after the new point is safely committed.
        self.prune_restore_points()
        return rp

    def finalize_restore_point(self, point_id: str) -> RestorePoint | None:
        """Record post-change key snapshot and human-readable changed-keys summary."""
        point_dir = self.restore_root / point_id
        manifest_file = point_dir / "manifest.json"
        if not manifest_file.is_file():
            return None

        rp = RestorePoint.from_dict(json.loads(manifest_file.read_text(encoding="utf-8")))
        live_after = self._gs.snapshot_live_appearance()
        rp.keys_after = live_after

        diffs: list[str] = []
        for tree_path, rel_dump in rp.dconf_dumps.items():
            dump_file = point_dir / rel_dump
            if dump_file.is_file():
                before_txt = dump_file.read_text(encoding="utf-8")
                try:
                    after_txt = self._dconf.dump_tree(tree_path)
                    diffs.extend(DconfController.diff_dumps(tree_path, before_txt, after_txt))
                except BackupError:
                    pass

        if not diffs:
            for k, b_val in rp.keys_before.items():
                a_val = live_after.get(k)
                if b_val != a_val:
                    diffs.append(f"{k}: {b_val!r} -> {a_val!r}")

        rp.changed_keys_summary = diffs
        tmp = manifest_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(rp.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, manifest_file)
        return rp

    def list_restore_points(self) -> list[RestorePoint]:
        if not self.restore_root.is_dir():
            return []
        points: list[RestorePoint] = []
        for child in self.restore_root.iterdir():
            if not child.is_dir() or child.name.startswith("."):
                continue
            manifest = child / "manifest.json"
            if not manifest.is_file():
                continue
            try:
                raw = json.loads(manifest.read_text(encoding="utf-8"))
                points.append(RestorePoint.from_dict(raw))
            except (OSError, json.JSONDecodeError, KeyError):
                continue
        points.sort(key=lambda p: p.created_at, reverse=True)
        return points

    def get_restore_point(self, point_id: str) -> RestorePoint:
        manifest = self.restore_root / point_id / "manifest.json"
        if not manifest.is_file():
            raise BackupError(f"Restore point '{point_id}' does not exist")
        return RestorePoint.from_dict(json.loads(manifest.read_text(encoding="utf-8")))

    def get_previous_icon_restore_point(self) -> RestorePoint | None:
        """Return the latest icon-scoped restore point for the 'Restore previous icons' header action."""
        current_icon = self._gs.get_string(SCHEMA_INTERFACE, "icon-theme")
        for rp in self.list_restore_points():
            prev_icon = rp.icon_state.get("previous_icon_theme", "")
            if rp.trigger == "icon" and prev_icon:
                return rp
            if prev_icon and prev_icon != current_icon:
                return rp
        return None

    def set_pinned(self, point_id: str, pinned: bool) -> RestorePoint:
        point_dir = self.restore_root / point_id
        manifest = point_dir / "manifest.json"
        if not manifest.is_file():
            raise BackupError(f"Restore point '{point_id}' not found")
        rp = RestorePoint.from_dict(json.loads(manifest.read_text(encoding="utf-8")))
        rp.pinned = bool(pinned)
        tmp = manifest.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(rp.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, manifest)
        return rp

    def delete_restore_point(self, point_id: str, force_unpin: bool = False) -> None:
        point_dir = self.restore_root / point_id
        if not point_dir.is_dir():
            return
        rp = self.get_restore_point(point_id)
        if rp.pinned and not force_unpin:
            raise BackupError(f"Cannot delete pinned restore point '{point_id}'")
        shutil.rmtree(point_dir)
        self._gc_unused_cas_blobs()

    def prune_restore_points(self) -> list[str]:
        """Retain last N unpinned restore points (or 1 when keep_only_latest is active); never prune pinned."""
        prefs = self._prefs_store.load()
        limit = prefs.effective_retention_limit
        unpinned = [p for p in self.list_restore_points() if not p.pinned]
        pruned_ids: list[str] = []
        for stale in unpinned[limit:]:
            stale_dir = self.restore_root / stale.id
            shutil.rmtree(stale_dir, ignore_errors=True)
            pruned_ids.append(stale.id)
        if pruned_ids:
            self._gc_unused_cas_blobs()
        return pruned_ids

    def _gc_unused_cas_blobs(self) -> None:
        if not self.cas_root.is_dir():
            return
        referenced: set[str] = set()
        for rp in self.list_restore_points():
            for d in rp.directories:
                if d.cas_archive:
                    referenced.add(d.cas_archive)
        for blob in self.cas_root.iterdir():
            if blob.name.startswith("."):
                continue
            if blob.name not in referenced:
                blob.unlink(missing_ok=True)

    # ------------------------------------------------------------------
    # Restore & Transactional Execution
    # ------------------------------------------------------------------
    def restore(self, point_id: str, keys_only: bool = False) -> RestorePoint:
        """Restore scoped dconf dumps and recorded theme/icon/wallpaper directories."""
        point_dir = self.restore_root / point_id
        if not point_dir.is_dir():
            raise BackupError(f"Restore point '{point_id}' does not exist")
        rp = self.get_restore_point(point_id)

        if not keys_only:
            missing: list[str] = []
            for d in rp.directories:
                orig = Path(d.original_path)
                if d.existed_before:
                    if d.cas_archive and (self.cas_root / d.cas_archive).is_file():
                        continue
                    if not orig.exists():
                        missing.append(d.original_path)

            prev_icon_dir = rp.icon_state.get("previous_icon_dir", "")
            if prev_icon_dir:
                has_cas_for_icon = any(
                    d.original_path == prev_icon_dir
                    and d.cas_archive
                    and (self.cas_root / d.cas_archive).is_file()
                    for d in rp.directories
                )
                if not has_cas_for_icon and not Path(prev_icon_dir).exists():
                    if prev_icon_dir not in missing:
                        missing.append(prev_icon_dir)

            if missing:
                raise MissingDirectoryWarning(missing)

            for d in rp.directories:
                orig = Path(d.original_path)
                if d.existed_before and d.cas_archive:
                    self._unpack_archive_to_dir(self.cas_root / d.cas_archive, orig)
                elif not d.existed_before and orig.exists() and not str(orig).startswith("/usr/"):
                    if orig.is_symlink() or orig.is_file():
                        orig.unlink()
                    else:
                        shutil.rmtree(orig)

        self._dconf.restore_scoped_trees(point_dir, rp.dconf_dumps)
        Gio.Settings.sync()
        return rp

    def run_transaction(
        self,
        trigger: str,
        description: str,
        operation: Callable[[RestorePoint], Any],
        target_directories: list[tuple[str, str, Path]] | None = None,
        record_user_icon_backup: bool = False,
        always_create_point: bool = True,
    ) -> tuple[RestorePoint | None, Any]:
        """Execute `operation` inside an atomic restore-point transaction with auto-rollback on error."""
        prefs = self._prefs_store.load()
        should_snapshot = always_create_point or prefs.create_restore_before_next_change
        rp: RestorePoint | None = None
        if should_snapshot:
            rp = self.create_restore_point(
                trigger=trigger,
                description=description,
                target_directories=target_directories,
                record_user_icon_backup=record_user_icon_backup,
            )

        try:
            result = operation(rp)  # type: ignore[arg-type]
            if rp is not None:
                rp = self.finalize_restore_point(rp.id) or rp
            return rp, result
        except Exception:
            if rp is not None:
                try:
                    self.restore(rp.id, keys_only=False)
                except MissingDirectoryWarning:
                    self.restore(rp.id, keys_only=True)
            raise

    # ------------------------------------------------------------------
    # Export / Import (.tar.zst portable archives)
    # ------------------------------------------------------------------
    def export_archive(self, point_id: str, output_path: Path) -> Path:
        point_dir = self.restore_root / point_id
        if not point_dir.is_dir():
            raise BackupError(f"Restore point '{point_id}' does not exist")
        rp = self.get_restore_point(point_id)

        with tempfile.TemporaryDirectory() as staging:
            stage_root = Path(staging)
            shutil.copytree(point_dir, stage_root / "point")
            cas_stage = stage_root / "cas"
            cas_stage.mkdir(exist_ok=True)
            for d in rp.directories:
                if d.cas_archive:
                    src_blob = self.cas_root / d.cas_archive
                    if src_blob.is_file():
                        shutil.copy2(src_blob, cas_stage / d.cas_archive)

            final_out = output_path
            if not final_out.name.endswith(".tar.zst") and self._zstd_bin:
                final_out = final_out.with_name(final_out.name + ".tar.zst")
            self._pack_dir_to_archive(stage_root, final_out)
            return final_out

    def import_archive(self, archive_path: Path) -> RestorePoint:
        """Validate archive structure strictly before importing restore point and CAS blobs."""
        if not archive_path.is_file():
            raise ArchiveValidationError(f"Archive file does not exist: {archive_path}")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tar_source = archive_path
            if archive_path.name.endswith(".tar.zst"):
                if not self._zstd_bin:
                    raise ArchiveValidationError("zstd is not installed; cannot verify .tar.zst archive")
                decompressed = Path(tmp_dir) / "archive.tar"
                proc = subprocess.run(
                    [self._zstd_bin, "-q", "-d", "-f", str(archive_path), "-o", str(decompressed)],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if proc.returncode != 0:
                    raise ArchiveValidationError(f"Corrupt zstd stream: {proc.stderr.strip()}")
                tar_source = decompressed

            try:
                tf = tarfile.open(tar_source, "r:*")
            except tarfile.TarError as exc:
                raise ArchiveValidationError(f"Invalid tar archive: {exc}") from exc

            with tf:
                members = self._validate_tar_members(tf)
                names = {m.name.lstrip("./") for m in members}
                if "point/manifest.json" not in names:
                    raise ArchiveValidationError("Missing required 'point/manifest.json' in archive")

                # Inspect manifest JSON in-memory before extracting to disk
                manifest_member = next(m for m in members if m.name.lstrip("./") == "point/manifest.json")
                fobj = tf.extractfile(manifest_member)
                if fobj is None:
                    raise ArchiveValidationError("Unreadable 'point/manifest.json'")
                try:
                    raw_manifest = json.loads(io.TextIOWrapper(fobj, encoding="utf-8").read())
                except json.JSONDecodeError as exc:
                    raise ArchiveValidationError(f"Malformed manifest JSON: {exc}") from exc

                if int(raw_manifest.get("schema_version", 0)) != MANIFEST_SCHEMA_VERSION:
                    raise ArchiveValidationError(
                        f"Unsupported manifest schema_version: {raw_manifest.get('schema_version')!r}"
                    )

                for tree_path, rel_dump in SCOPED_DCONF_TREES.items():
                    expected_member = f"point/{rel_dump}"
                    if expected_member not in names:
                        raise ArchiveValidationError(
                            f"Missing required dconf dump '{expected_member}' for {tree_path}"
                        )

                extracted = Path(tmp_dir) / "extracted"
                extracted.mkdir()
                tf.extractall(extracted, filter="data")

            rp = RestorePoint.from_dict(raw_manifest)
            self.restore_root.mkdir(parents=True, exist_ok=True)
            self.cas_root.mkdir(parents=True, exist_ok=True)

            # Avoid colliding with an existing restore point ID
            if (self.restore_root / rp.id).exists():
                rp.id = f"{rp.id}-imp-{uuid.uuid4().hex[:6]}"
                (extracted / "point" / "manifest.json").write_text(
                    json.dumps(rp.to_dict(), indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )

            cas_in = extracted / "cas"
            if cas_in.is_dir():
                for blob in cas_in.iterdir():
                    if blob.is_file():
                        dest_blob = self.cas_root / blob.name
                        if not dest_blob.exists():
                            shutil.copy2(blob, dest_blob)

            dest_point = self.restore_root / rp.id
            shutil.copytree(extracted / "point", dest_point)
            return rp
