"""macOS System Settings -> General -> About replica view for Ubac."""

from __future__ import annotations

import json
import threading
from typing import Callable

import gi

gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from controller import UbacController  # noqa: E402
from prefs import asset_path  # noqa: E402
from system.apple_icons import (  # noqa: E402
    make_sf_image,
    resolve_macos_icon_path,
    resolve_ubac_device_svg,
    sf_icon_name,
)
from system.sysinfo import (  # noqa: E402
    GITHUB_PROFILE_URL,
    GITHUB_REPO_URL,
    SUPPORT_EMAIL,
    check_github_updates,
    probe_about_info,
)


def _open_uri(uri: str, toast_cb: Callable[[str], None]) -> None:
    try:
        Gio.AppInfo.launch_default_for_uri(uri, None)
    except Exception as exc:
        toast_cb(f"Could not open link: {exc}")


def _make_kv_row(label_text: str, value_text: str) -> Adw.PreferencesRow:
    """Create a macOS About key-value row with left label and muted right-aligned value."""
    box = Gtk.Box(
        orientation=Gtk.Orientation.HORIZONTAL,
        spacing=16,
        margin_top=8,
        margin_bottom=8,
        margin_start=14,
        margin_end=14,
    )
    lbl = Gtk.Label(
        label=label_text,
        xalign=0.0,
        hexpand=True,
        valign=Gtk.Align.CENTER,
        css_classes=["body"],
    )
    val = Gtk.Label(
        label=value_text,
        xalign=1.0,
        halign=Gtk.Align.END,
        wrap=True,
        max_width_chars=40,
        selectable=False,
        can_focus=False,
        valign=Gtk.Align.CENTER,
        css_classes=["dim-label", "ubac-about-value"],
    )
    box.append(lbl)
    box.append(val)
    return Adw.PreferencesRow(activatable=False, child=box)


class AboutModuleView(Adw.PreferencesPage):
    """macOS-style About screen with hardware summary, OS/Ubac version, Displays, Storage, and Developer links."""

    def __init__(
        self,
        controller: UbacController,
        toast_cb: Callable[[str], None],
        version: str = "1.0.0",
    ) -> None:
        super().__init__()
        self._ctl = controller
        self._toast = toast_cb
        self._version = version
        self._checking_updates = False
        self._release_url = f"{GITHUB_REPO_URL}/releases"
        self._about_data = probe_about_info(self._ctl.dbus)
        self._live = self._ctl.gsettings.snapshot_live_appearance()

        # 1. Floating Device Hero (exact macOS About style: unboxed icon + bold name + subtle subtitle)
        hero_group = Adw.PreferencesGroup()
        hero_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=3,
            halign=Gtk.Align.CENTER,
            margin_top=4,
            margin_bottom=6,
        )
        laptop_svg = resolve_ubac_device_svg("computer-laptop")
        macbook_png = resolve_macos_icon_path("macbook-pro")
        if laptop_svg is not None:
            dev_icon = Gtk.Picture.new_for_filename(str(laptop_svg))
            dev_icon.set_content_fit(Gtk.ContentFit.CONTAIN)
            dev_icon.set_size_request(80, 58)
        elif macbook_png is not None:
            dev_icon = Gtk.Image.new_from_file(str(macbook_png))
            dev_icon.set_pixel_size(72)
        else:
            dev_icon = Gtk.Image.new_from_file(str(asset_path("icons/ubac.png")))
            dev_icon.set_pixel_size(64)
        dev_icon.set_halign(Gtk.Align.CENTER)
        hero_box.append(dev_icon)

        device_name = str(self._about_data.get("deviceName") or "Ubuntu Desktop")
        os_name = str(self._about_data.get("osName") or "Ubuntu Linux")
        arch = str(self._about_data.get("architecture") or "x86_64")

        hero_box.append(
            Gtk.Label(
                label=device_name,
                halign=Gtk.Align.CENTER,
                wrap=True,
                margin_top=4,
                css_classes=["ubac-about-device-title"],
            )
        )
        hero_box.append(
            Gtk.Label(
                label=f"{os_name}, {arch}",
                halign=Gtk.Align.CENTER,
                css_classes=["caption", "dim-label"],
            )
        )
        hero_group.add(hero_box)
        self.add(hero_group)

        # 2. System Spec List Card (exact macOS hairline key-value rows)
        spec_group = Adw.PreferencesGroup()
        ram_gb = float(self._about_data.get("memoryGb") or 0.0)
        ram_txt = f"{ram_gb:.1f} GB" if ram_gb > 0 else "Unknown"
        cores = int(self._about_data.get("cores") or 1)
        chip = str(self._about_data.get("chip") or "Processor")
        chip_txt = f"{chip} ({cores} {'core' if cores == 1 else 'cores'})"
        gnome_ver = str(self._about_data.get("gnomeVersion") or "Unknown")
        session_type = str(self._about_data.get("sessionType") or "Wayland")
        theme_txt = f"{self._live.get('gtk_theme', 'Adwaita')} / {self._live.get('icon_theme', 'Adwaita')}"

        for key_lbl, val_txt in (
            ("Name", str(self._about_data.get("hostname") or "ubuntu")),
            ("Processor", chip_txt),
            ("Graphics", str(self._about_data.get("graphics") or "Integrated Graphics")),
            ("Memory", ram_txt),
            ("Desktop", f"GNOME {gnome_ver} ({session_type})"),
            ("Look & Icons", theme_txt),
        ):
            spec_group.add(_make_kv_row(key_lbl, val_txt))

        details_row = Adw.ActionRow(title="Theme &amp; Setup Status")
        details_btn = Gtk.Button(
            label="Details...",
            valign=Gtk.Align.CENTER,
            css_classes=["ubac-macos-btn"],
        )
        details_btn.connect("clicked", lambda _b: self._show_system_report_dialog())
        details_row.add_suffix(details_btn)
        spec_group.add(details_row)
        self.add(spec_group)

        # 3. Ubac Version Row (uses official Ubac icon matching user request)
        os_group = Adw.PreferencesGroup(title="Ubac")
        os_row = Adw.ActionRow(title="Ubac Desktop")
        os_icon_path = asset_path("icons/ubac.png")
        if os_icon_path.is_file():
            os_img = Gtk.Image.new_from_file(str(os_icon_path))
            os_img.set_pixel_size(28)
            os_row.add_prefix(os_img)

        self._version_label = Gtk.Label(
            label=f"Version {self._version}",
            valign=Gtk.Align.CENTER,
            css_classes=["dim-label", "ubac-about-value"],
        )
        os_row.add_suffix(self._version_label)

        self._release_link_btn = Gtk.Button(
            label="Download...",
            valign=Gtk.Align.CENTER,
            visible=False,
            css_classes=["ubac-macos-btn"],
        )
        self._release_link_btn.connect("clicked", lambda _b: _open_uri(self._release_url, self._toast))
        os_row.add_suffix(self._release_link_btn)

        self._check_btn = Gtk.Button(
            label="Updates...",
            valign=Gtk.Align.CENTER,
            css_classes=["ubac-macos-btn"],
        )
        self._check_btn.connect("clicked", lambda _b: self._start_update_check())
        os_row.add_suffix(self._check_btn)
        os_group.add(os_row)
        self.add(os_group)

        # 4. Displays Section (matching macOS Displays card)
        displays = list(self._about_data.get("displays") or [])
        disp_group = Adw.PreferencesGroup(title="Displays")
        for disp in displays:
            d_row = Adw.ActionRow(title=GLib.markup_escape_text(str(disp.get("name") or "Display")))
            d_icon = make_sf_image("display", size=20)
            d_row.add_prefix(d_icon)
            d_row.add_suffix(
                Gtk.Label(
                    label=str(disp.get("resolution") or "Detected"),
                    valign=Gtk.Align.CENTER,
                    css_classes=["dim-label", "ubac-about-value"],
                )
            )
            disp_group.add(d_row)
        self.add(disp_group)

        # 5. Storage Section (matching macOS Storage -> Macintosh HD)
        storage = dict(self._about_data.get("storage") or {})
        stor_group = Adw.PreferencesGroup(title="Storage")
        stor_row = Adw.ActionRow(title=GLib.markup_escape_text(str(storage.get("name") or "Ubuntu Root")))
        hd_path = resolve_macos_icon_path("macintosh-hd")
        if hd_path is not None and hd_path.is_file():
            hd_img = Gtk.Image.new_from_file(str(hd_path))
            hd_img.set_pixel_size(24)
            stor_row.add_prefix(hd_img)
        avail_gb = float(storage.get("availGb") or 0.0)
        total_gb = float(storage.get("totalGb") or 0.0)
        stor_txt = (
            f"{avail_gb:.1f} GB available of {total_gb:.1f} GB"
            if total_gb > 0
            else "Root Filesystem"
        )
        stor_row.add_suffix(
            Gtk.Label(
                label=stor_txt,
                valign=Gtk.Align.CENTER,
                css_classes=["dim-label", "ubac-about-value"],
            )
        )
        stor_group.add(stor_row)
        self.add(stor_group)

        # 6. Developer & Support Rows (clean macOS grouped rows with SF disclosure chevron, no cluttered buttons)
        dev_group = Adw.PreferencesGroup(title="Developer")

        author_row = Adw.ActionRow(
            title="Developer",
            activatable=True,
        )
        author_row.add_suffix(
            Gtk.Label(
                label="Muhammad Uzair (@uzairshahidgithub)",
                valign=Gtk.Align.CENTER,
                css_classes=["dim-label", "ubac-about-value"],
            )
        )
        author_row.add_suffix(make_sf_image("chevron-right", size=14))
        author_row.connect("activated", lambda _r: _open_uri(GITHUB_PROFILE_URL, self._toast))
        dev_group.add(author_row)

        repo_row = Adw.ActionRow(
            title="Repository",
            activatable=True,
        )
        repo_row.add_suffix(
            Gtk.Label(
                label="github.com/uzairshahidgithub/Ubac",
                valign=Gtk.Align.CENTER,
                css_classes=["dim-label", "ubac-about-value"],
            )
        )
        repo_row.add_suffix(make_sf_image("chevron-right", size=14))
        repo_row.connect("activated", lambda _r: _open_uri(GITHUB_REPO_URL, self._toast))
        dev_group.add(repo_row)

        support_row = Adw.ActionRow(
            title="Support",
            activatable=True,
        )
        support_row.add_suffix(
            Gtk.Label(
                label=SUPPORT_EMAIL,
                valign=Gtk.Align.CENTER,
                css_classes=["dim-label", "ubac-about-value"],
            )
        )
        support_row.add_suffix(make_sf_image("chevron-right", size=14))
        support_row.connect("activated", lambda _r: self._open_support_dialog())
        dev_group.add(support_row)
        self.add(dev_group)

        # 7. macOS Bottom Centered System Report & Copyright / License Links
        footer_group = Adw.PreferencesGroup()
        footer_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            halign=Gtk.Align.CENTER,
            margin_top=2,
            margin_bottom=10,
        )
        report_btn = Gtk.Button(
            label="System Report...",
            halign=Gtk.Align.CENTER,
            css_classes=["ubac-macos-btn"],
        )
        report_btn.connect("clicked", lambda _b: self._show_system_report_dialog())
        footer_box.append(report_btn)

        footer_box.append(
            Gtk.Label(
                label="GNU General Public License v3.0 · Source & Contributions on GitHub\nMuhammad Uzair · Ubuntu GNOME",
                justify=Gtk.Justification.CENTER,
                css_classes=["caption", "dim-label"],
            )
        )
        footer_group.add(footer_box)
        self.add(footer_group)

    def _open_support_dialog(self) -> None:
        win = self.get_root()
        dlg = Adw.AlertDialog(
            heading="Support & Feedback",
            body=f"Report bugs on GitHub or reach out via email at {SUPPORT_EMAIL}.",
        )
        dlg.add_response("cancel", "Close")
        dlg.add_response("copy", "Copy Email")
        dlg.add_response("issues", "Open GitHub Issues")
        dlg.add_response("email", "Email Support")
        dlg.set_response_appearance("email", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("cancel")

        def _on_resp(_d: Adw.AlertDialog, resp: str) -> None:
            if resp == "issues":
                _open_uri(f"{GITHUB_REPO_URL}/issues", self._toast)
            elif resp == "email":
                _open_uri(f"mailto:{SUPPORT_EMAIL}", self._toast)
            elif resp == "copy":
                display = Gdk.Display.get_default()
                if display is not None:
                    display.get_clipboard().set(SUPPORT_EMAIL)
                self._toast(f"Copied {SUPPORT_EMAIL}")

        dlg.connect("response", _on_resp)
        if isinstance(win, Gtk.Window):
            dlg.present(win)

    def _show_system_report_dialog(self) -> None:
        win = self.get_root()
        report_obj = {
            "app": f"Ubac {self._version}",
            **self._about_data,
            "appearance": self._live,
            "iconApiIcon": sf_icon_name("about"),
        }
        report_txt = json.dumps(report_obj, indent=2)
        dlg = Adw.AlertDialog(
            heading="System Report",
            body=report_txt,
        )
        dlg.add_response("close", "Done")
        dlg.add_response("copy", "Copy Report")
        dlg.set_response_appearance("copy", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("close")

        def _on_resp(_d: Adw.AlertDialog, resp: str) -> None:
            if resp == "copy":
                display = Gdk.Display.get_default()
                if display is not None:
                    display.get_clipboard().set(report_txt)
                self._toast("System report copied")

        dlg.connect("response", _on_resp)
        if isinstance(win, Gtk.Window):
            dlg.present(win)

    def _start_update_check(self) -> None:
        if self._checking_updates:
            return
        self._checking_updates = True
        self._check_btn.set_sensitive(False)
        self._version_label.set_text("Checking...")

        def _worker() -> None:
            res = check_github_updates(self._version)
            GLib.idle_add(lambda: (self._apply_update_result(res), GLib.SOURCE_REMOVE)[1])

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_update_result(self, res: dict) -> None:
        self._checking_updates = False
        self._check_btn.set_sensitive(True)
        status = str(res.get("status") or "offline")
        self._release_url = str(res.get("releaseUrl") or f"{GITHUB_REPO_URL}/releases")
        latest = str(res.get("latestVersion") or self._version)

        if status == "update_available":
            self._version_label.set_text(f"Update available ({latest})")
            self._release_link_btn.set_visible(True)
            self._toast(str(res.get("note") or f"Ubac {latest} available"))
        elif status == "up_to_date":
            self._version_label.set_text(f"Version {self._version} (Up to date)")
            self._release_link_btn.set_visible(False)
            self._toast(f"Ubac {self._version} is up to date")
        else:
            self._version_label.set_text(f"Version {self._version}")
            self._release_link_btn.set_visible(False)
            self._toast(str(res.get("note") or "Could not check for updates"), timeout=4)
