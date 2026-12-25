#!/usr/bin/env python3
"""Stage the recommended GNOME 50 macOS-26 extensions into `assets/extensions/`
and prune obsolete replaced extensions cleanly.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_ROOT = REPO_ROOT / "assets" / "extensions"

OBSOLETE_EXTENSIONS: tuple[str, ...] = (
    "ubuntu-dock@ubuntu.com",
    "gnome-clipboard@b00f.github.io",
    "notification-banner-re-reloaded@chrhuang",
    "grid-desktop@pelach.github.com",
    "just-perfection-desktop@just-perfection",
    "global-menu@unmade.space",
    "ripple@nick-redwill",
    "kiwimenu@kemma",
)

NIRO_DOCK_BUILD = Path("/tmp/niro-dock-build/niro-control")


def _download_bytes(url: str, timeout: int = 45) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Ubac-Asset-Stager/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _extract_zip_clean(raw: bytes, dest: Path, strip_prefix: str = "") -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            rel = info.filename
            if strip_prefix and rel.startswith(strip_prefix):
                rel = rel[len(strip_prefix):]
            elif strip_prefix:
                continue
            rel = rel.lstrip("/")
            if not rel or ".." in Path(rel).parts:
                continue
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(info))


def _compile_schemas(ext_dir: Path) -> None:
    sdir = ext_dir / "schemas"
    if sdir.is_dir() and any(sdir.glob("*.gschema.xml")):
        glib = shutil.which("glib-compile-schemas")
        if glib:
            subprocess.run([glib, str(sdir)], check=True)


def stage_zip_extension(uuid: str, sources: tuple[tuple[str, str], ...]) -> None:
    last_err: Exception | None = None
    for url, strip_prefix in sources:
        try:
            print(f"Staging {uuid} from {url}...")
            raw = _download_bytes(url, timeout=60)
            dest = EXT_ROOT / uuid
            _extract_zip_clean(raw, dest, strip_prefix=strip_prefix)
            _compile_schemas(dest)
            meta = json.loads((dest / "metadata.json").read_text(encoding="utf-8"))
            assert meta.get("uuid") == uuid, f"UUID mismatch: {meta}"
            print(f"  OK {uuid} v{meta.get('version-name') or meta.get('version')}")
            return
        except Exception as exc:
            last_err = exc
            print(f"  Fallback triggered for {uuid}: {exc}")
    raise RuntimeError(f"Failed staging {uuid}: {last_err}")


def stage_niro_dock() -> None:
    uuid = "dock@niro.local"
    dest = EXT_ROOT / uuid
    src_repo = NIRO_DOCK_BUILD
    dock_src = src_repo / "shell" / "dock"
    if not (dock_src / "dist" / "extension.js").is_file():
        if src_repo.exists():
            shutil.rmtree(src_repo)
        src_repo.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--filter=blob:none",
                "--sparse",
                "https://github.com/nerufuyo/niro-control.git",
                str(src_repo),
            ],
            check=True,
        )
        subprocess.run(
            [
                "git",
                "-C",
                str(src_repo),
                "sparse-checkout",
                "set",
                "--no-cone",
                "shell/dock",
                "shell/shared/motionEngine.js",
                "package.json",
                "package-lock.json",
            ],
            check=True,
        )
        subprocess.run(["npm", "install", "--no-audit", "--no-fund", "--ignore-scripts"], cwd=str(src_repo), check=True)
        subprocess.run(["./node_modules/.bin/tsc", "-p", "shell/dock"], cwd=str(src_repo), check=True)

    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copytree(dock_src / "dist", dest, dirs_exist_ok=True)
    shutil.copy2(dock_src / "metadata.json", dest / "metadata.json")
    shutil.copy2(dock_src / "stylesheet.css", dest / "stylesheet.css")
    (dest / "shared").mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_repo / "shell" / "shared" / "motionEngine.js", dest / "shared" / "motionEngine.js")
    if (dock_src / "schemas").is_dir():
        shutil.copytree(dock_src / "schemas", dest / "schemas", dirs_exist_ok=True)
    _compile_schemas(dest)
    print(f"  OK {uuid} built from nerufuyo/niro-control")


def stage_system_monitor() -> None:
    uuid = "system-monitor@gnome-shell-extensions.gcampax.github.com"
    try:
        stage_zip_extension(
            uuid,
            (
                ("https://extensions.gnome.org/download-extension/system-monitor@gnome-shell-extensions.gcampax.github.com.shell-extension.zip?version_tag=75089", ""),
            ),
        )
        return
    except Exception as exc:
        print(f"  EGO fallback for {uuid} via Ubuntu archive: {exc}")

    # Clean fallback: extract official extension from Ubuntu apt package without requiring internet to EGO
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        subprocess.run(["apt-get", "download", "gnome-shell-extension-system-monitor"], cwd=tmp, check=True)
        deb = next(tmp_p.glob("gnome-shell-extension-system-monitor*.deb"))
        extract_dir = tmp_p / "ext"
        subprocess.run(["dpkg-deb", "-x", str(deb), str(extract_dir)], check=True)
        src = extract_dir / "usr" / "share" / "gnome-shell" / "extensions" / uuid
        dest = EXT_ROOT / uuid
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest, symlinks=True)
        # Include the schema if apt puts it into /usr/share/glib-2.0/schemas
        schema_xml = extract_dir / "usr" / "share" / "glib-2.0" / "schemas" / "org.gnome.shell.extensions.system-monitor.gschema.xml"
        if schema_xml.is_file():
            (dest / "schemas").mkdir(parents=True, exist_ok=True)
            shutil.copy2(schema_xml, dest / "schemas" / schema_xml.name)
            _compile_schemas(dest)
        print(f"  OK {uuid} extracted from Ubuntu official package")


def main() -> int:
    stage_zip_extension(
        "macos-control-center@keyunge.dev",
        (("https://github.com/Keyunge/MacOs-CC-Gnome/releases/download/v6.0.1/macos-control-center@keyunge.dev-v6.0.1.zip", ""),),
    )
    stage_niro_dock()
    stage_zip_extension(
        "kiwi@kemma",
        (
            ("https://extensions.gnome.org/download-extension/kiwi@kemma.shell-extension.zip?version_tag=80395", ""),
            ("https://github.com/kem-a/kiwi-kemma/archive/refs/heads/main.zip", "kiwi-kemma-main/"),
        ),
    )
    stage_zip_extension(
        "clipboard-indicator@tudmotu.com",
        (("https://github.com/Tudmotu/gnome-shell-extension-clipboard-indicator/archive/refs/heads/master.zip", "gnome-shell-extension-clipboard-indicator-master/"),),
    )
    stage_system_monitor()
    stage_zip_extension(
        "snaptile@muse83",
        (("https://github.com/muse83/SnapTile/releases/download/v1.1.6/snaptile@muse83.shell-extension.zip", ""),),
    )
    for old_uuid in OBSOLETE_EXTENSIONS:
        old_dir = EXT_ROOT / old_uuid
        if old_dir.exists():
            shutil.rmtree(old_dir)
            print(f"Removed obsolete extension: {old_uuid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
