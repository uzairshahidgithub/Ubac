"""macOS 'About This Mac' style System Info, Software Update & Developer Support view."""

from __future__ import annotations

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


class AboutModuleView(Adw.PreferencesPage):
    """Native GTK4/libadwaita About view with hardware overview, update check, and support links."""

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
        self._about_data = probe_about_info(self._ctl.dbus)
        self._live = self._ctl.gsettings.snapshot_live_appearance()

        # 1. Classic Compact "About This Mac" Hero Hardware Header Card
        hero_group = Adw.PreferencesGroup()
        hero_card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=8,
            halign=Gtk.Align.FILL,
            css_classes=["ubac-suite-card", "ubac-about-hero"],
        )

        icon_box = Gtk.Box(
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
            hexpand=False,
            vexpand=False,
            css_classes=["ubac-about-icon-frame"],
        )
        icon_file = asset_path("icons/ubac.png")
        if icon_file.is_file():
            logo = Gtk.Image.new_from_file(str(icon_file))
            logo.set_pixel_size(56)
        else:
            logo = Gtk.Image.new_from_icon_name("ubac")
            logo.set_pixel_size(56)
        logo.set_halign(Gtk.Align.CENTER)
        logo.set_valign(Gtk.Align.CENTER)
        icon_box.append(logo)
        hero_card.append(icon_box)

        device_name = str(self._about_data.get("deviceName") or "Ubuntu Desktop")
        os_name = str(self._about_data.get("osName") or "Ubuntu Linux")
        arch = str(self._about_data.get("architecture") or "x86_64")

        hero_card.append(
            Gtk.Label(
                label=device_name,
                halign=Gtk.Align.CENTER,
                wrap=True,
                css_classes=["ubac-about-device-title"],
            )
        )
        meta_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
        )
        meta_row.append(
            Gtk.Label(
                label=f"{os_name} ({arch})",
                css_classes=["dim-label"],
            )
        )
        meta_row.append(
            Gtk.Label(
                label=f"Ubac {self._version}",
                css_classes=["ubac-pill", "ubac-pill-blue"],
            )
        )
        hero_card.append(meta_row)

        # Compact 2-column System Overview Grid right inside the Mac info card
        ram_gb = float(self._about_data.get("memoryGb") or 0.0)
        ram_txt = f"{ram_gb:.1f} GB" if ram_gb > 0 else "Unknown"
        cores = int(self._about_data.get("cores") or 1)
        chip = str(self._about_data.get("chip") or "Desktop Processor")
        chip_txt = f"{chip} ({cores} {'core' if cores == 1 else 'cores'})"
        gnome_ver = str(self._about_data.get("gnomeVersion") or "Unknown")
        session_type = str(self._about_data.get("sessionType") or "Wayland")
        desktop_txt = f"GNOME {gnome_ver} ({session_type})"
        theme_txt = f"{self._live.get('gtk_theme', 'Adwaita')} / {self._live.get('icon_theme', 'Adwaita')}"

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL, margin_top=6, margin_bottom=4)
        hero_card.append(sep)

        spec_grid = Gtk.Grid(
            column_homogeneous=True,
            column_spacing=20,
            row_spacing=8,
            margin_top=2,
        )
        specs = (
            ("Chip", chip_txt),
            ("Memory", ram_txt),
            ("Graphics", str(self._about_data.get("graphics") or "Integrated Graphics")),
            ("Desktop", desktop_txt),
            ("Kernel", str(self._about_data.get("kernel") or "Linux")),
            ("Look & Icons", theme_txt),
        )
        for idx, (lbl_txt, val_txt) in enumerate(specs):
            cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            cell.append(
                Gtk.Label(
                    label=lbl_txt,
                    xalign=0.0,
                    css_classes=["caption", "dim-label"],
                )
            )
            cell.append(
                Gtk.Label(
                    label=val_txt,
                    xalign=0.0,
                    wrap=True,
                    max_width_chars=38,
                    selectable=False,
                    can_focus=False,
                    css_classes=["heading"],
                )
            )
            spec_grid.attach(cell, idx % 2, idx // 2, 1, 1)
        hero_card.append(spec_grid)
        hero_group.add(hero_card)
        self.add(hero_group)

        # 2. Software Update Check Card
        upd_group = Adw.PreferencesGroup(title="Software Update")
        self._update_row = Adw.ActionRow(
            title=f"Ubac {self._version}",
            subtitle="Desktop customization utility for Ubuntu",
        )
        self._update_status_pill = Gtk.Label(
            label="Up to date",
            valign=Gtk.Align.CENTER,
            visible=False,
            css_classes=["ubac-pill"],
        )
        self._update_row.add_suffix(self._update_status_pill)

        self._release_link_btn = Gtk.Button(
            label="View Releases",
            valign=Gtk.Align.CENTER,
            visible=False,
            css_classes=self._ctl.theming.button_classes("secondary"),
        )
        self._release_url = f"{GITHUB_REPO_URL}/releases"
        self._release_link_btn.connect("clicked", lambda _b: _open_uri(self._release_url, self._toast))
        self._update_row.add_suffix(self._release_link_btn)

        self._check_btn = Gtk.Button(
            child=Adw.ButtonContent(icon_name="view-refresh-symbolic", label="Check for Updates"),
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("primary"),
        )
        self._check_btn.connect("clicked", lambda _b: self._start_update_check())
        self._update_row.add_suffix(self._check_btn)
        upd_group.add(self._update_row)
        self.add(upd_group)

        # 3. Developer Credit & Support List Card
        dev_group = Adw.PreferencesGroup(title="Developer &amp; Support")

        credit_row = Adw.ActionRow(
            title="Muhammad Uzair",
            subtitle="@uzairshahidgithub",
        )
        profile_btn = Gtk.Button(
            label="GitHub",
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("secondary"),
        )
        profile_btn.connect("clicked", lambda _b: _open_uri(GITHUB_PROFILE_URL, self._toast))
        credit_row.add_suffix(profile_btn)
        dev_group.add(credit_row)

        repo_row = Adw.ActionRow(
            title="Source Code",
            subtitle=GITHUB_REPO_URL,
        )
        repo_btn = Gtk.Button(
            label="Open",
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("secondary"),
        )
        repo_btn.connect("clicked", lambda _b: _open_uri(GITHUB_REPO_URL, self._toast))
        repo_row.add_suffix(repo_btn)
        dev_group.add(repo_row)

        support_row = Adw.ActionRow(
            title="Support",
            subtitle=f"{GITHUB_PROFILE_URL} | {SUPPORT_EMAIL}",
        )
        gh_sup_btn = Gtk.Button(
            label="Issues",
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("secondary"),
        )
        gh_sup_btn.connect("clicked", lambda _b: _open_uri(f"{GITHUB_REPO_URL}/issues", self._toast))
        support_row.add_suffix(gh_sup_btn)

        mail_btn = Gtk.Button(
            label="Email",
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("secondary"),
        )
        mail_btn.connect("clicked", lambda _b: _open_uri(f"mailto:{SUPPORT_EMAIL}", self._toast))
        support_row.add_suffix(mail_btn)

        copy_btn = Gtk.Button(
            icon_name="edit-copy-symbolic",
            tooltip_text=f"Copy {SUPPORT_EMAIL}",
            valign=Gtk.Align.CENTER,
            css_classes=["flat"],
        )
        copy_btn.connect("clicked", lambda _b: self._copy_email())
        support_row.add_suffix(copy_btn)
        dev_group.add(support_row)

        license_row = Adw.ActionRow(
            title="License",
            subtitle="GNU GPL v3.0+ · Python 3, GTK4, libadwaita",
        )
        dev_group.add(license_row)
        self.add(dev_group)

    def _copy_email(self) -> None:
        display = Gdk.Display.get_default()
        if display is not None:
            cb = display.get_clipboard()
            cb.set(SUPPORT_EMAIL)
        self._toast(f"Copied {SUPPORT_EMAIL}")

    def _start_update_check(self) -> None:
        if self._checking_updates:
            return
        self._checking_updates = True
        self._check_btn.set_sensitive(False)
        self._update_status_pill.set_visible(True)
        self._update_status_pill.set_text("Checking...")
        self._update_status_pill.set_css_classes(["ubac-pill", "ubac-pill-warn"])

        def _worker() -> None:
            res = check_github_updates(self._version)
            GLib.idle_add(lambda: (self._apply_update_result(res), GLib.SOURCE_REMOVE)[1])

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_update_result(self, res: dict[str, object]) -> None:
        self._checking_updates = False
        self._check_btn.set_sensitive(True)
        status = str(res.get("status") or "up_to_date")
        note = str(res.get("note") or "")
        self._release_url = str(res.get("releaseUrl") or f"{GITHUB_REPO_URL}/releases")

        self._update_row.set_subtitle(GLib.markup_escape_text(note))
        if status == "update_available":
            latest = str(res.get("latestVersion") or "")
            self._update_status_pill.set_text(f"v{latest} Available")
            self._update_status_pill.set_css_classes(["ubac-pill", "ubac-pill-blue"])
            self._release_link_btn.set_visible(True)
            self._toast(f"Ubac {latest} is available")
        elif status == "up_to_date":
            self._update_status_pill.set_text("Up to Date")
            self._update_status_pill.set_css_classes(["ubac-pill", "ubac-pill-green"])
            self._release_link_btn.set_visible(True)
            self._toast(f"Ubac {self._version} is up to date")
        else:
            self._update_status_pill.set_text("Offline" if status == "offline" else "Error")
            self._update_status_pill.set_css_classes(["ubac-pill", "ubac-pill-warn"])
            self._release_link_btn.set_visible(True)
            self._toast(note or "Could not check GitHub updates")
