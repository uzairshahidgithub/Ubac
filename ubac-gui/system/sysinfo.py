"""Fast (<30 ms) host capability detector for the Ubac first-run wizard."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
from typing import Any
import urllib.error
import urllib.request

from prefs import get_xdg_data_home
from system.dbus_theme import USER_THEME_UUID, GnomeShellDBusClient

GITHUB_PROFILE_URL = "https://github.com/uzairshahidgithub"
GITHUB_REPO_URL = "https://github.com/uzairshahidgithub/Ubac"
SUPPORT_EMAIL = "iuztech@proton.me"

PCI_VENDOR_MAP: dict[str, str] = {
    "0x8086": "Intel Integrated Graphics",
    "0x1002": "AMD Radeon Graphics",
    "0x10de": "NVIDIA Graphics",
    "0x1af4": "VirtIO / Virtualized GPU",
    "0x15ad": "VMware SVGA",
    "0x106b": "Apple Silicon GPU",
}


@dataclass(frozen=True)
class SystemCheckItem:
    key: str
    title: str
    value: str
    status: str  # "pass" | "warn"
    detail: str


@dataclass(frozen=True)
class SystemReport:
    distro_name: str
    distro_version: str
    gnome_version: str
    session_type: str
    gpu_vendor: str
    ram_gb: float
    user_theme_available: bool
    blur_extension_available: bool
    checks: list[SystemCheckItem]

    @property
    def recommended_profile(self) -> str:
        low_ram = self.ram_gb > 0 and self.ram_gb < 6.0
        virtual_gpu = "VirtIO" in self.gpu_vendor or "VMware" in self.gpu_vendor
        if low_ram or virtual_gpu:
            return "performance"
        return "balanced"


def _parse_os_release() -> tuple[str, str]:
    path = Path("/etc/os-release")
    if not path.is_file():
        return "Linux", "Unknown"
    data: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip().strip('"')
    return data.get("PRETTY_NAME", data.get("NAME", "Ubuntu")), data.get("VERSION_ID", "0.0")


def _detect_gnome_version(dbus_client: GnomeShellDBusClient | None) -> str:
    if dbus_client is not None:
        ver = dbus_client.get_shell_version()
        if ver:
            return ver
    try:
        proc = subprocess.run(
            ["gnome-shell", "--version"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        out = proc.stdout.strip()
        if out.lower().startswith("gnome shell"):
            return out.split()[-1]
    except OSError:
        pass
    return "Unknown"


def _detect_gpu_vendor() -> str:
    drm = Path("/sys/class/drm")
    if drm.is_dir():
        for vendor_file in sorted(drm.glob("card*/device/vendor")):
            try:
                vid = vendor_file.read_text(encoding="utf-8").strip().lower()
                if vid in PCI_VENDOR_MAP:
                    return PCI_VENDOR_MAP[vid]
                return f"PCI GPU ({vid})"
            except OSError:
                continue
    return "Unknown / Software Renderer"


def _detect_ram_gb() -> float:
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("MemTotal:"):
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    return round(int(parts[1]) / (1024 * 1024), 1)
    return 0.0


def _extension_installed(uuid: str, dbus_client: GnomeShellDBusClient | None) -> bool:
    if dbus_client is not None:
        info = dbus_client.get_extension_info(uuid)
        if info:
            return True
    for root in (
        get_xdg_data_home() / "gnome-shell" / "extensions",
        Path("/usr/share/gnome-shell/extensions"),
    ):
        if (root / uuid).is_dir():
            return True
    return False


def probe_system(dbus_client: GnomeShellDBusClient | None = None) -> SystemReport:
    distro_name, distro_ver = _parse_os_release()
    gnome_ver = _detect_gnome_version(dbus_client)
    session_type = os.environ.get("XDG_SESSION_TYPE", "unknown").lower()
    gpu_vendor = _detect_gpu_vendor()
    ram_gb = _detect_ram_gb()
    has_user_theme = _extension_installed(USER_THEME_UUID, dbus_client)
    has_blur = _extension_installed("blur-my-shell@aunetx", dbus_client)

    checks: list[SystemCheckItem] = []

    # 1. Ubuntu version check (>= 24.04)
    try:
        major_minor = float(".".join(distro_ver.split(".")[:2]))
    except ValueError:
        major_minor = 0.0
    os_ok = "ubuntu" in distro_name.lower() and major_minor >= 24.04
    checks.append(
        SystemCheckItem(
            key="os",
            title="Operating System",
            value=distro_name,
            status="pass" if os_ok else "warn",
            detail="Ubuntu 24.04 LTS or newer detected." if os_ok else "Non-Ubuntu or pre-24.04 release; proceeding in compatible mode.",
        )
    )

    # 2. GNOME Shell (>= 45)
    try:
        g_major = int(gnome_ver.split(".")[0])
    except ValueError:
        g_major = 0
    g_ok = g_major >= 45
    checks.append(
        SystemCheckItem(
            key="gnome",
            title="GNOME Shell",
            value=f"GNOME {gnome_ver}" if gnome_ver != "Unknown" else "Unknown",
            status="pass" if g_ok else "warn",
            detail="GNOME Shell 45+ Wayland/D-Bus schemas supported." if g_ok else "Could not verify GNOME Shell 45+; user-scope GSettings will still apply.",
        )
    )

    # 3. Session Type (Wayland preferred)
    w_ok = session_type == "wayland"
    checks.append(
        SystemCheckItem(
            key="session",
            title="Display Session",
            value=session_type.upper() if session_type != "unknown" else "Unset",
            status="pass" if w_ok else "warn",
            detail="Wayland session active (zero X11 tools required)." if w_ok else "Non-Wayland session detected; D-Bus and GSettings remain supported.",
        )
    )

    # 4. GPU & Hardware
    gpu_ok = "Unknown" not in gpu_vendor
    ram_label = f"{ram_gb:.1f} GB RAM" if ram_gb > 0 else "RAM Unknown"
    checks.append(
        SystemCheckItem(
            key="hardware",
            title="Graphics and Memory",
            value=f"{gpu_vendor} · {ram_label}",
            status="pass" if gpu_ok else "warn",
            detail=(
                "Integrated or Virtualized GPU detected. Ubac Performance profile available for zero-blur speed."
                if ("Intel" in gpu_vendor or "VirtIO" in gpu_vendor)
                else "Hardware graphics acceleration detected."
            ),
        )
    )

    # 5. User Themes Extension
    checks.append(
        SystemCheckItem(
            key="extensions",
            title="User Themes Extension",
            value="Available" if has_user_theme else "Not Found",
            status="pass" if has_user_theme else "warn",
            detail=(
                "Shell top-bar themes can be switched directly."
                if has_user_theme
                else "GTK, accent, icon, and wallpaper changes work normally; install gnome-shell-extension-user-theme for top-bar shell styling."
            ),
        )
    )

    return SystemReport(
        distro_name=distro_name,
        distro_version=distro_ver,
        gnome_version=gnome_ver,
        session_type=session_type,
        gpu_vendor=gpu_vendor,
        ram_gb=ram_gb,
        user_theme_available=has_user_theme,
        blur_extension_available=has_blur,
        checks=checks,
    )


def _detect_cpu_model() -> tuple[str, int]:
    """Read human-friendly CPU model and logical thread count from /proc/cpuinfo."""
    cores = os.cpu_count() or 1
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.lower().startswith("model name"):
                _, raw = line.split(":", 1)
                clean = re.sub(r"\(R\)|\(TM\)|CPU\s+", "", raw, flags=re.IGNORECASE)
                clean = re.sub(r"\s+", " ", clean).strip()
                if clean:
                    return clean, cores
    arch = platform.machine() or "x86_64"
    return f"{arch} Processor", cores


def _detect_device_model() -> str:
    """Read hardware product model from DMI sysfs when exposed, falling back to hostname."""
    product_file = Path("/sys/devices/virtual/dmi/id/product_name")
    vendor_file = Path("/sys/devices/virtual/dmi/id/sys_vendor")
    if product_file.is_file():
        try:
            product = product_file.read_text(encoding="utf-8", errors="ignore").strip()
            vendor = vendor_file.read_text(encoding="utf-8", errors="ignore").strip() if vendor_file.is_file() else ""
            if product and product.lower() not in ("default string", "to be filled by o.e.m.", "system product name"):
                if vendor and vendor.lower() not in product.lower() and vendor.lower() not in ("default string", "to be filled by o.e.m."):
                    short_vendor = vendor.split(",")[0].strip()
                    return f"{short_vendor} {product}".strip()
                return product
        except OSError:
            pass
    return socket.gethostname() or "Ubuntu Desktop"


def _detect_displays() -> list[dict[str, str]]:
    """Inspect connected displays and primary mode from sysfs DRM without slow subprocesses."""
    displays: list[dict[str, str]] = []
    drm = Path("/sys/class/drm")
    if drm.is_dir():
        for status_f in sorted(drm.glob("card*-*/status")):
            try:
                if status_f.read_text(encoding="utf-8", errors="ignore").strip().lower() != "connected":
                    continue
                conn = status_f.parent.name.split("-", 1)[-1]
                modes_f = status_f.parent / "modes"
                mode = ""
                if modes_f.is_file():
                    lines = [ln.strip() for ln in modes_f.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
                    if lines:
                        mode = lines[0].replace("x", " x ")
                label = "Built-in Display" if conn.lower().startswith("edp") else f"Display ({conn})"
                displays.append({"name": label, "resolution": mode or "Detected"})
            except OSError:
                continue
    if not displays:
        displays.append({"name": "Primary Display", "resolution": "GNOME Display"})
    return displays


def _detect_root_storage() -> dict[str, object]:
    """Return root filesystem total and free space in decimal GB."""
    try:
        du = shutil.disk_usage("/")
        total_gb = round(du.total / 1e9, 2)
        avail_gb = round(du.free / 1e9, 2)
    except OSError:
        total_gb = 0.0
        avail_gb = 0.0
    return {"name": "Ubuntu Root", "totalGb": total_gb, "availGb": avail_gb}


def probe_about_info(dbus_client: GnomeShellDBusClient | None = None) -> dict[str, object]:
    """Gather macOS 'About' hardware, display, storage, and desktop metrics."""
    rep = probe_system(dbus_client)
    chip, cores = _detect_cpu_model()
    device_name = _detect_device_model()
    session_label = rep.session_type.capitalize() if rep.session_type and rep.session_type != "unknown" else "Wayland"
    return {
        "deviceName": device_name,
        "hostname": socket.gethostname() or "ubuntu",
        "chip": chip,
        "cores": cores,
        "memoryGb": rep.ram_gb,
        "graphics": rep.gpu_vendor,
        "osName": rep.distro_name,
        "osVersion": rep.distro_version,
        "gnomeVersion": rep.gnome_version,
        "sessionType": session_label,
        "kernel": platform.release(),
        "architecture": platform.machine() or "x86_64",
        "displays": _detect_displays(),
        "storage": _detect_root_storage(),
    }


def parse_semver(tag: str) -> tuple[int, ...]:
    nums: list[int] = []
    for part in tag.lstrip("vV").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        if digits:
            nums.append(int(digits))
        else:
            break
    return tuple(nums) or (0,)


def check_github_updates(current_version: str = "1.0.0") -> dict[str, Any]:
    """Query latest GitHub release tag safely with clean offline fallback."""
    checked_at = datetime.now(timezone.utc).isoformat()
    releases_url = f"{GITHUB_REPO_URL}/releases"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"Ubac/{current_version} (+{GITHUB_REPO_URL})",
    }
    try:
        req = urllib.request.Request(
            "https://api.github.com/repos/uzairshahidgithub/Ubac/releases/latest",
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        tag = str(payload.get("tag_name") or current_version)
        latest_ver = tag.lstrip("vV")
        is_newer = parse_semver(latest_ver) > parse_semver(current_version)
        deb_url = ""
        for asset in payload.get("assets") or []:
            name = str(asset.get("name") or "")
            if name.endswith(".deb"):
                deb_url = str(asset.get("browser_download_url") or "")
                break
        return {
            "status": "update_available" if is_newer else "up_to_date",
            "currentVersion": current_version,
            "latestVersion": latest_ver,
            "updateAvailable": is_newer,
            "releaseUrl": str(payload.get("html_url") or releases_url),
            "downloadUrl": deb_url,
            "releaseNotes": str(payload.get("body") or "").strip()[:800],
            "checkedAt": checked_at,
            "note": (
                f"Ubac {latest_ver} is ready to download."
                if is_newer
                else f"Ubac {current_version} is the newest release."
            ),
        }
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {
                "status": "up_to_date",
                "currentVersion": current_version,
                "latestVersion": current_version,
                "updateAvailable": False,
                "releaseUrl": releases_url,
                "downloadUrl": "",
                "releaseNotes": "",
                "checkedAt": checked_at,
                "note": f"Ubac {current_version} is up to date (no newer GitHub release yet).",
            }
        return {
            "status": "error",
            "currentVersion": current_version,
            "latestVersion": None,
            "updateAvailable": False,
            "releaseUrl": releases_url,
            "downloadUrl": "",
            "releaseNotes": "",
            "checkedAt": checked_at,
            "note": f"GitHub update check returned HTTP {exc.code}.",
        }
    except Exception:
        return {
            "status": "offline",
            "currentVersion": current_version,
            "latestVersion": None,
            "updateAvailable": False,
            "releaseUrl": releases_url,
            "downloadUrl": "",
            "releaseNotes": "",
            "checkedAt": checked_at,
            "note": "Could not reach GitHub right now. Check your internet connection or open the repository directly.",
        }
