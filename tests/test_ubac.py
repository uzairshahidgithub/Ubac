"""End-to-end, UI, and unit test suite for Ubac covering core flows,
Ubac-only theme/icon identity, repo-only wallpapers, dedicated Extensions tab,
Get Started onboarding, Wayland dock icon matching, and crash-free budgets."""

from __future__ import annotations

import configparser
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
GUI_ROOT = REPO_ROOT / "ubac-gui"
if str(GUI_ROOT) not in sys.path:
    sys.path.insert(0, str(GUI_ROOT))

from controller import UbacController, WizardSelection  # noqa: E402
from errors import (  # noqa: E402
    ArchiveValidationError,
    GSettingsWriteError,
    InvalidIconThemeError,
    InvalidWallpaperError,
    MissingDirectoryWarning,
)
from prefs import PreferencesStore  # noqa: E402
from system.dbus_theme import GnomeShellDBusClient  # noqa: E402
from system.dconf_backup import DconfController  # noqa: E402
from system.gsettings_ctl import (  # noqa: E402
    SCHEMA_BACKGROUND,
    SCHEMA_INTERFACE,
    GSettingsController,
)


@pytest.fixture()
def sandbox_ctl(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> UbacController:
    """Reset isolated dconf subtrees and provide per-test data/cache/preferences dirs."""
    assert os.environ.get("UBAC_TEST_ISOLATED") == "1", "Must run inside isolated D-Bus sandbox"

    from prefs import get_xdg_config_home

    data = tmp_path / "xdg-data"
    cache = tmp_path / "xdg-cache"
    home_dir = tmp_path / "home"
    sys_ext = tmp_path / "sys-extensions"
    prefs_file = tmp_path / "ubac-config" / "preferences.json"
    data.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    home_dir.mkdir(parents=True, exist_ok=True)
    sys_ext.mkdir(parents=True, exist_ok=True)
    host_ubuntu_dock = Path("/usr/share/gnome-shell/extensions/ubuntu-dock@ubuntu.com")
    if host_ubuntu_dock.is_dir():
        (sys_ext / "ubuntu-dock@ubuntu.com").symlink_to(host_ubuntu_dock)

    # Note: keep shell's XDG_CONFIG_HOME intact so ca.desrt.dconf daemon and Gio.Settings
    # share the exact same isolated dconf database started with dbus-run-session.
    monkeypatch.setenv("HOME", str(home_dir))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls, h=home_dir: h))
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache))
    monkeypatch.setenv("UBAC_SYSTEM_EXTENSIONS_DIR", str(sys_ext))
    monkeypatch.setenv("UBAC_ASSETS_DIR", str(REPO_ROOT / "assets"))

    fc_dir = get_xdg_config_home() / "fontconfig"
    ubac_cfg = get_xdg_config_home() / "ubac"
    gtk4_cfg = get_xdg_config_home() / "gtk-4.0"
    gtk3_cfg = get_xdg_config_home() / "gtk-3.0"
    ghostty_cfg = get_xdg_config_home() / "ghostty"
    shutil.rmtree(fc_dir, ignore_errors=True)
    shutil.rmtree(ubac_cfg, ignore_errors=True)
    shutil.rmtree(gtk4_cfg, ignore_errors=True)
    shutil.rmtree(gtk3_cfg, ignore_errors=True)
    shutil.rmtree(ghostty_cfg, ignore_errors=True)

    subprocess.run(["dconf", "reset", "-f", "/org/gnome/desktop/interface/"], check=True)
    subprocess.run(["dconf", "reset", "-f", "/org/gnome/desktop/background/"], check=True)
    subprocess.run(["dconf", "reset", "-f", "/org/gnome/desktop/wm/preferences/"], check=True)
    subprocess.run(["dconf", "reset", "-f", "/org/gnome/shell/"], check=True)

    ctl = UbacController(
        gsettings_ctl=GSettingsController(),
        dconf_ctl=DconfController(),
        dbus_client=GnomeShellDBusClient(allow_dbus=False),
        prefs_store=PreferencesStore(config_path=prefs_file),
    )
    assert ctl.gsettings.set_string(SCHEMA_INTERFACE, "gtk-theme", "Adwaita").matched
    assert ctl.gsettings.set_string(SCHEMA_INTERFACE, "icon-theme", "Adwaita").matched
    assert ctl.gsettings.set_string(SCHEMA_INTERFACE, "color-scheme", "prefer-light").matched
    assert ctl.gsettings.set_boolean(SCHEMA_INTERFACE, "enable-animations", True).matched
    return ctl


def test_tc01_fresh_install_wizard(sandbox_ctl: UbacController) -> None:
    assert sandbox_ctl.prefs_store.load().wizard_completed is False
    wallpapers = sandbox_ctl.wallpapers.list_wallpapers()
    assert wallpapers
    first_wp = wallpapers[0]

    sel = WizardSelection(
        profile="balanced",
        color_scheme="prefer-dark",
        accent_color="teal",
        theme_name="Ubac",
        icon_theme="Ubac-Icons-Dark",
        wallpaper_id=first_wp.id,
    )

    # Cancel-safety: building plan never modifies live GNOME state
    plan = sandbox_ctl.build_wizard_plan(sel)
    assert len(plan) >= 6
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "gtk-theme") == "Adwaita"

    res = sandbox_ctl.execute_wizard(sel)

    cli_gtk = subprocess.check_output(
        ["gsettings", "get", SCHEMA_INTERFACE, "gtk-theme"], text=True
    ).strip()
    assert cli_gtk == "'Ubac'"
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "color-scheme") == "prefer-dark"
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "icon-theme") == "Ubac-Icons-Dark"
    assert sandbox_ctl.gsettings.get_boolean(SCHEMA_INTERFACE, "enable-animations") is True

    if sandbox_ctl.gsettings.supports_accent_color():
        assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "accent-color") == "teal"

    light_uri, dark_uri = sandbox_ctl.wallpapers.get_current_uris()
    assert light_uri.endswith(first_wp.light_path.name)
    assert dark_uri.endswith(first_wp.effective_dark_path.name)

    rp_dir = sandbox_ctl.backup.restore_root / res.restore_point.id
    assert (rp_dir / "manifest.json").is_file()
    assert (rp_dir / "dconf" / "interface.dconf").is_file()
    assert sandbox_ctl.prefs_store.load().wizard_completed is True


def test_tc02_rerun_wizard_profiles(sandbox_ctl: UbacController) -> None:
    perf_sel = WizardSelection(
        profile="performance",
        color_scheme="prefer-dark",
        accent_color="blue",
        theme_name="Ubac",
        icon_theme="Ubac-Icons-Dark",
    )
    sandbox_ctl.execute_wizard(perf_sel)
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "gtk-theme") == "Ubac"
    assert sandbox_ctl.gsettings.get_boolean(SCHEMA_INTERFACE, "enable-animations") is False

    min_sel = WizardSelection(
        profile="minimal",
        color_scheme="prefer-light",
        accent_color="blue",
        theme_name="Ubac",
        icon_theme="Ubac-Icons-Light",
    )
    sandbox_ctl.execute_wizard(min_sel)
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "gtk-theme") == "Ubac"
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "icon-theme") == "Ubac-Icons-Light"
    # Minimal does not touch enable-animations
    assert sandbox_ctl.gsettings.get_boolean(SCHEMA_INTERFACE, "enable-animations") is False


def test_tc03_ubac_icon_packs_and_rollback(
    sandbox_ctl: UbacController,
    tmp_path: Path,
) -> None:
    # 1. Strictly 2 Ubac icon packs appear cleanly (Dark and Light)
    packs = sandbox_ctl.icons.list_ubac_icon_packs()
    pack_names = [p.internal_name for p in packs]
    assert pack_names == ["Ubac-Icons-Dark", "Ubac-Icons-Light"]

    dark_idx = (REPO_ROOT / "assets" / "icons" / "Ubac-Icons-Dark" / "index.theme").read_text(encoding="utf-8")
    assert "MacOS-Like-Dark" not in dark_idx
    assert "MacTahoe" not in dark_idx

    light_readme = REPO_ROOT / "assets" / "icons" / "Ubac-Icons-Light" / "README.md"
    assert light_readme.is_file()

    # 2. Invalid folder validation
    empty_dir = tmp_path / "invalid-empty"
    empty_dir.mkdir()
    with pytest.raises(InvalidIconThemeError) as exc_info:
        sandbox_ctl.icons.import_icon_theme_folder(empty_dir)
    assert exc_info.value.code == "UBAC-E301"

    # 3. Apply Ubac-Icons-Dark -> copies Ubac-Icons-Dark & Ubac-Icons-Base, sets gsettings
    apply_res = sandbox_ctl.icons.apply_icon_theme("Ubac-Icons-Dark")
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "icon-theme") == "Ubac-Icons-Dark"
    assert (sandbox_ctl.icons.user_icons_dir / "Ubac-Icons-Base" / "index.theme").is_file()
    assert apply_res.restore_point is not None
    assert apply_res.restore_point.icon_state["previous_icon_theme"] == "Adwaita"
    assert sandbox_ctl.icons.has_previous_icon_restore_point() is True

    # Pin first restore point and verify N=5 pruning
    pinned_id = apply_res.restore_point.id
    sandbox_ctl.backup.set_pinned(pinned_id, True)
    for idx in range(6):
        pack = "Ubac-Icons-Light" if idx % 2 == 0 else "Ubac-Icons-Dark"
        sandbox_ctl.icons.apply_icon_theme(pack)
        time.sleep(0.01)

    all_points = sandbox_ctl.backup.list_restore_points()
    assert sum(1 for p in all_points if p.pinned) == 1
    assert sum(1 for p in all_points if not p.pinned) == 5

    # Restore previous icons (idx=5 applied Ubac-Icons-Dark over idx=4's Ubac-Icons-Light)
    sandbox_ctl.icons.restore_previous_icons()
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "icon-theme") == "Ubac-Icons-Light"

    # Missing directory fallback
    latest_unpinned = next(p for p in all_points if not p.pinned)
    manifest_path = sandbox_ctl.backup.restore_root / latest_unpinned.id / "manifest.json"
    raw_m = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_m["icon_state"]["previous_icon_dir"] = str(tmp_path / "missing-dir")
    manifest_path.write_text(json.dumps(raw_m), encoding="utf-8")

    with pytest.raises(MissingDirectoryWarning) as m_err:
        sandbox_ctl.backup.restore(latest_unpinned.id, keys_only=False)
    assert m_err.value.code == "UBAC-E403"
    sandbox_ctl.backup.restore(latest_unpinned.id, keys_only=True)


def test_tc04_wallpaper_repo_only_and_import(
    sandbox_ctl: UbacController,
    tmp_path: Path,
) -> None:
    from modules.wallpaper_manager import detect_filename_pairs

    items = sandbox_ctl.wallpapers.list_wallpapers()
    assert items
    # Strictly repo MacOS-26-Gnome wallpapers (no custom generated tahoe-coast/sequoia-dusk)
    assert all(w.scope == "macos26" for w in items)
    assert not (REPO_ROOT / "assets" / "wallpapers" / "tahoe-coast-light.png").exists()

    wp0 = items[0]
    res = sandbox_ctl.wallpapers.apply_wallpaper(wp0)
    l_uri, d_uri = sandbox_ctl.wallpapers.get_current_uris()
    assert l_uri == res.light_uri and d_uri == res.dark_uri

    # Pairing detection check
    pair_dir = tmp_path / "pair-check"
    pair_dir.mkdir()
    l_file = pair_dir / "Monterey-Light.png"
    d_file = pair_dir / "Monterey-Dark.png"
    s_file = pair_dir / "Ventura.png"
    for p in (l_file, d_file, s_file):
        shutil.copy2(wp0.light_path, p)
    pairs, singles = detect_filename_pairs([l_file, d_file, s_file])
    assert len(pairs) == 1 and pairs[0][0] == "Monterey"
    assert singles == [s_file]

    # Cache generation under ~/.cache/ubac/wallpapers/macos26/
    thumb = sandbox_ctl.wallpapers.get_or_create_thumbnail(wp0.light_path, 320, 180)
    assert thumb.is_file() and thumb.parent.name == "macos26"

    # Corrupt wallpaper rejection
    bad_file = tmp_path / "corrupt.png"
    bad_file.write_text("not-an-image", encoding="utf-8")
    with pytest.raises(InvalidWallpaperError) as w_err:
        sandbox_ctl.wallpapers.add_user_wallpaper(bad_file)
    assert w_err.value.code == "UBAC-E302"

    wr_opt = sandbox_ctl.wallpapers.set_picture_options("scaled")
    assert wr_opt.matched and sandbox_ctl.gsettings.get_string(SCHEMA_BACKGROUND, "picture-options") == "scaled"


def test_tc05_accent_color_and_ubac_theme(sandbox_ctl: UbacController) -> None:
    sandbox_ctl.themes.apply_theme("Ubac")
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "gtk-theme") == "Ubac"

    ac_res = sandbox_ctl.themes.apply_accent_color("purple")
    assert ac_res.variant_adjusted is False
    if sandbox_ctl.gsettings.supports_accent_color():
        assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "accent-color") == "purple"


def test_tc06_simulated_gsettings_failure_and_rollback(
    sandbox_ctl: UbacController,
    tmp_path: Path,
) -> None:
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "gtk-theme") == "Adwaita"
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "color-scheme") == "prefer-light"
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "icon-theme") == "Adwaita"

    def _fail_on_icon_write(schema: str, key: str, _val: object) -> Exception | None:
        if schema == SCHEMA_INTERFACE and key == "icon-theme":
            return GSettingsWriteError(schema, key, "Simulated dconf lock on icon-theme")
        return None

    failing_gs = GSettingsController(failure_injector=_fail_on_icon_write)
    failing_ctl = UbacController(
        gsettings_ctl=failing_gs,
        dconf_ctl=sandbox_ctl.dconf,
        dbus_client=sandbox_ctl.dbus,
        prefs_store=sandbox_ctl.prefs_store,
    )

    sel = WizardSelection(
        profile="balanced",
        color_scheme="prefer-dark",
        accent_color="orange",
        theme_name="Ubac",
        icon_theme="Ubac-Icons-Dark",
    )

    with pytest.raises(GSettingsWriteError) as err:
        failing_ctl.execute_wizard(sel)
    assert err.value.code == "UBAC-E203"

    # Full atomic rollback verified
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "gtk-theme") == "Adwaita"
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "color-scheme") == "prefer-light"
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "icon-theme") == "Adwaita"
    assert not (sandbox_ctl.themes.user_themes_dir / "Ubac").exists()

    # Non-blocking read-back mismatch check
    mismatch_gs = GSettingsController(mismatch_hook=lambda _s, _k, _a: "stale-locked-theme")
    wr = mismatch_gs.set_string(SCHEMA_INTERFACE, "gtk-theme", "Adwaita", strict=False)
    assert wr.matched is False and "Read-back mismatch" in wr.warning

    # Export / Import .tar.zst round-trip & malicious archive rejection
    rp = sandbox_ctl.backup.create_restore_point("manual", "Portable export test")
    archive_file = sandbox_ctl.backup.export_archive(rp.id, tmp_path / "exported.tar.zst")
    assert archive_file.is_file()
    imported_rp = sandbox_ctl.backup.import_archive(archive_file)
    assert imported_rp.description == "Portable export test"

    evil_tar = tmp_path / "evil.tar.gz"
    with tarfile.open(evil_tar, "w:gz") as tf:
        ti = tarfile.TarInfo(name="../../etc/passwd")
        payload = b"malicious"
        ti.size = len(payload)
        tf.addfile(ti, io.BytesIO(payload))
    with pytest.raises(ArchiveValidationError) as a_err:
        sandbox_ctl.backup.import_archive(evil_tar)
    assert a_err.value.code == "UBAC-E405"


def test_nf01_cold_start_and_memory_budget_and_purity(
    sandbox_ctl: UbacController,
) -> None:
    rss_probe = subprocess.check_output(
        [
            sys.executable,
            "-c",
            (
                "import sys, time\n"
                f"sys.path.insert(0, {str(GUI_ROOT)!r})\n"
                "t0 = time.perf_counter()\n"
                "from controller import UbacController\n"
                "from system.dbus_theme import GnomeShellDBusClient\n"
                "ctl = UbacController(dbus_client=GnomeShellDBusClient(allow_dbus=False))\n"
                "ctl.themes.get_ubac_theme()\n"
                "ctl.icons.list_ubac_icon_packs()\n"
                "ctl.wallpapers.list_wallpapers()\n"
                "ctl.extensions.list_ubac_extensions(include_schema_keys=False)\n"
                "elapsed_ms = (time.perf_counter() - t0) * 1000.0\n"
                "pss = priv = 0.0\n"
                "for line in open('/proc/self/smaps_rollup'):\n"
                "    if line.startswith('Pss:'):\n"
                "        pss = int(line.split()[1]) / 1024.0\n"
                "    elif line.startswith('Private_Dirty:'):\n"
                "        priv = int(line.split()[1]) / 1024.0\n"
                "print(f'{elapsed_ms:.1f} {pss:.1f} {priv:.1f}')\n"
            ),
        ],
        text=True,
    ).strip()
    proc_cold_ms, pss_mb, priv_mb = (float(x) for x in rss_probe.split())
    assert proc_cold_ms < 1500.0, f"Clean cold start took {proc_cold_ms:.1f} ms"
    assert 0.0 < pss_mb < 120.0, f"Ubac process PSS {pss_mb:.1f} MB exceeded 120 MB budget"
    assert 0.0 < priv_mb < 80.0, f"Ubac private dirty {priv_mb:.1f} MB exceeded 80 MB budget"

    # Individual performance action undo
    assert sandbox_ctl.performance.get_animations_enabled() is True
    entry = sandbox_ctl.performance.set_animations_enabled(False)
    assert sandbox_ctl.performance.get_animations_enabled() is False
    assert sandbox_ctl.performance.undo_journal_entry(entry.entry_id) is True
    assert sandbox_ctl.performance.get_animations_enabled() is True

    # Static purity check: zero X11 CLI tools and zero GStreamer MediaFile crash triggers
    forbidden = ("xdotool", "wmctrl", "xprop", "xrandr", "MediaFile")
    for py_file in GUI_ROOT.rglob("*.py"):
        src = py_file.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in src, f"Forbidden token '{token}' referenced in {py_file}"


def test_ui01_gtk4_libadwaita_views_construct(sandbox_ctl: UbacController) -> None:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gdk, Gtk

    if not Gtk.init_check() or Gdk.Display.get_default() is None:
        pytest.skip("No display server attached for GTK4 widget instantiation")

    Adw.init()
    from window import UbacMainWindow
    from wizard.wizard_window import ONBOARDING_ITEMS, UbacWizardWindow

    app = Adw.Application(application_id="io.ubac.Desktop.Test")
    app.register(None)
    wiz = UbacWizardWindow(app=app, controller=sandbox_ctl, on_finished=lambda: None, auto_start=False)
    assert wiz.get_resizable() is False
    assert wiz.install_now_button.get_label() == "Install Now"
    assert len(ONBOARDING_ITEMS) == 6
    for _k, head_txt, step_txt in ONBOARDING_ITEMS:
        assert not step_txt.startswith(("Step ", "1.", "2.", "3."))
        assert "Already" not in step_txt
        assert "thinking" not in head_txt.lower()
    assert wiz.spark_bar is not None
    assert wiz.thought_line is not None
    assert wiz.get_started_screen is not None
    wiz.close()

    win = UbacMainWindow(app=app, controller=sandbox_ctl, on_launch_wizard=lambda: None)
    assert win.get_resizable() is True
    assert win.sidebar_visible is True
    win.toggle_sidebar()
    assert win.sidebar_visible is False
    win.toggle_sidebar()
    assert win.sidebar_visible is True
    for section in ("appearance", "fonts", "extensions", "performance", "restore", "about"):
        win.switch_section(section)
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)
    win.close()


def test_v2_01_icon_hicolor_and_desktop_entry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PIL import Image
    from prefs import HICOLOR_SIZES, asset_path, ensure_user_hicolor_icons

    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import prepare_icon  # type: ignore[import-not-found]

    canonical = asset_path("icons/ubac.png")
    assert canonical.is_file()
    with Image.open(canonical) as im:
        w, h = im.size
        assert w == h and (w & (w - 1)) == 0

    hicolor_dest = tmp_path / "hicolor"
    prepare_icon.generate_hicolor_tree(canonical, hicolor_dest)
    for sz in HICOLOR_SIZES:
        p = hicolor_dest / f"{sz}x{sz}" / "apps" / "ubac.png"
        assert p.is_file()
    assert (hicolor_dest / "scalable" / "apps" / "ubac.png").is_file()

    xdg_data = tmp_path / "user-data"
    monkeypatch.setenv("XDG_DATA_HOME", str(xdg_data))
    monkeypatch.setenv("UBAC_FORCE_USER_HICOLOR", "1")
    user_sentinel = ensure_user_hicolor_icons()
    assert user_sentinel is not None and user_sentinel.is_file()

    # Verify desktop entry + Wayland app_id alias
    cp = configparser.RawConfigParser(interpolation=None)
    cp.optionxform = str  # type: ignore[assignment]
    cp.read(REPO_ROOT / "system-integration" / "ubac.desktop", encoding="utf-8")
    de = cp["Desktop Entry"]
    assert de["Icon"] == "ubac"
    assert de["Name"] == "Ubac"
    assert de["Exec"].split()[0] == "ubac"
    assert de["StartupWMClass"] == "ubac"

    cp2 = configparser.RawConfigParser(interpolation=None)
    cp2.optionxform = str  # type: ignore[assignment]
    cp2.read(REPO_ROOT / "system-integration" / "io.ubac.Desktop.desktop", encoding="utf-8")
    assert cp2["Desktop Entry"]["Icon"] == "ubac"
    assert cp2["Desktop Entry"]["NoDisplay"] == "true"


def test_v2_02_get_started_animations_gradient_and_theme_button(
    sandbox_ctl: UbacController,
) -> None:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gdk, Gtk

    if not Gtk.init_check() or Gdk.Display.get_default() is None:
        pytest.skip("No display server attached")
    Adw.init()

    from wizard.get_started import GetStartedScreen

    sandbox_ctl.gsettings.set_boolean(SCHEMA_INTERFACE, "enable-animations", True)
    screen = GetStartedScreen(theming=sandbox_ctl.theming, on_get_started=lambda: None)
    win = Adw.Window(default_width=760, default_height=640, content=screen)
    win.present()

    deadline = time.monotonic() + 0.9
    while time.monotonic() < deadline:
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)
        if screen.is_breathing_active:
            break
        time.sleep(0.02)

    assert screen.wordmark_label.get_text() == "Ubac"
    cta_classes = screen.get_started_button.get_css_classes()
    assert "suggested-action" in cta_classes and "pill" in cta_classes
    assert screen.is_breathing_active is True

    sandbox_ctl.gsettings.set_string(SCHEMA_INTERFACE, "accent-color", "blue")
    pair_blue = screen.update_for_accent()
    sandbox_ctl.gsettings.set_string(SCHEMA_INTERFACE, "accent-color", "purple")
    pair_purple = screen.update_for_accent()
    assert pair_blue.color_1_hex != pair_purple.color_1_hex

    sandbox_ctl.gsettings.set_boolean(SCHEMA_INTERFACE, "enable-animations", False)
    screen.start_choreography()
    assert screen.is_breathing_active is False
    assert abs(screen.logo_widget.scale - 1.0) < 1e-4
    win.close()


def test_v2_03_onboarding_stage_crash_safety_and_transition(
    sandbox_ctl: UbacController,
) -> None:
    assert sandbox_ctl.prefs_store.get_onboarding_stage() == "wizard"
    sel = WizardSelection(
        profile="balanced",
        color_scheme="prefer-dark",
        accent_color="blue",
        theme_name="Ubac",
        icon_theme="Ubac-Icons-Dark",
    )
    sandbox_ctl.execute_wizard(sel)
    assert sandbox_ctl.prefs_store.get_onboarding_stage() == "get_started"

    reopened = PreferencesStore(config_path=sandbox_ctl.prefs_store.path)
    assert reopened.get_onboarding_stage() == "get_started"
    sandbox_ctl.prefs_store.mark_get_started_completed()
    assert reopened.get_onboarding_stage() == "dashboard"
    reopened.reset_onboarding()
    assert reopened.get_onboarding_stage() == "wizard"


def test_v2_04_extensions_tab_only_ubac_and_authentic_schemas(
    sandbox_ctl: UbacController,
) -> None:
    from modules.extensions_manager import UBAC_REQUIRED_EXTENSIONS

    states = sandbox_ctl.extensions.list_ubac_extensions(include_schema_keys=False)
    assert len(states) == len(UBAC_REQUIRED_EXTENSIONS) == 10
    cc_pre = next(s for s in states if s.spec.uuid == "ubac-control-center@ubac.app")
    assert cc_pre.installed is False
    logo_pre = next(s for s in states if s.spec.uuid == "logomenu@aryan_k")
    assert logo_pre.installed is False
    kiwi_pre = next(s for s in states if s.spec.uuid == "kiwi@kemma")
    assert kiwi_pre.installed is False
    dock_pre = next(s for s in states if s.spec.uuid == "ubuntu-dock@ubuntu.com")
    assert dock_pre.installed is True
    clip_pre = next(s for s in states if s.spec.uuid == "clipboard-indicator@tudmotu.com")
    assert clip_pre.installed is False

    # Install all missing Ubac extensions into sandbox
    cnt, _msgs = sandbox_ctl.extensions.install_missing_ubac_extensions()
    assert cnt >= 1

    full_states = sandbox_ctl.extensions.list_ubac_extensions(include_schema_keys=True)
    assert all(s.installed for s in full_states)
    expected_schemas = {
        "ubuntu-dock@ubuntu.com": "org.gnome.shell.extensions.dash-to-dock",
        "logomenu@aryan_k": "org.gnome.shell.extensions.logo-menu",
        "kiwi@kemma": "org.gnome.shell.extensions.kiwi",
        "clipboard-indicator@tudmotu.com": "org.gnome.shell.extensions.clipboard-indicator",
        "system-monitor@gnome-shell-extensions.gcampax.github.com": "org.gnome.shell.extensions.system-monitor",
        "emoji-copy@felipeftn": "org.gnome.shell.extensions.emoji-copy",
    }
    for uid, expected_sid in expected_schemas.items():
        st = next(s for s in full_states if s.spec.uuid == uid)
        assert st.schema_id == expected_sid
        assert len(st.keys) >= 1

    # Mutate Logo Menu authentic GSettings key + verify read-back
    logo_st = next(s for s in full_states if s.spec.uuid == "logomenu@aryan_k")
    lmut = sandbox_ctl.extensions.set_extension_key(
        "logomenu@aryan_k",
        logo_st.schema_id,
        "menu-button-icon-image",
        5,
    )
    assert lmut.write_result.matched is True
    assert lmut.write_result.actual == 5

    # Mutate Kiwi authentic GSettings key + verify read-back
    kiwi_st = next(s for s in full_states if s.spec.uuid == "kiwi@kemma")
    mut = sandbox_ctl.extensions.set_extension_key(
        "kiwi@kemma",
        kiwi_st.schema_id,
        "hide-activities-button",
        True,
    )
    assert mut.write_result.matched is True
    assert mut.write_result.actual is True
    assert mut.restore_point is not None and mut.restore_point.trigger == "extension"

    # Mutate Blur my Shell authentic schema key
    blur_st = next(s for s in full_states if s.spec.uuid == "blur-my-shell@aunetx")
    assert blur_st.schema_id == "org.gnome.shell.extensions.blur-my-shell"
    bmut = sandbox_ctl.extensions.set_extension_key(
        "blur-my-shell@aunetx",
        blur_st.schema_id,
        "sigma",
        8,
    )
    assert bmut.write_result.matched and bmut.write_result.actual == 8


def test_v3_01_onboarding_typewriter_fast_sequence_logout_and_no_dashes(
    sandbox_ctl: UbacController,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("UBAC_DISABLE_LOGOUT", "1")
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gdk, Gtk

    from system.session_ctl import request_session_logout, set_logout_test_hook

    # 1. Static check: zero em-dashes / en-dashes across GUI & Ubac index.theme
    for py_file in GUI_ROOT.rglob("*.py"):
        txt = py_file.read_text(encoding="utf-8")
        assert "\u2014" not in txt and "\u2013" not in txt, f"Found dash in {py_file}"
    ubac_idx = REPO_ROOT / "assets" / "themes" / "Ubac" / "index.theme"
    if ubac_idx.is_file():
        idx_txt = ubac_idx.read_text(encoding="utf-8")
        assert "\u2014" not in idx_txt and "\u2013" not in idx_txt

    if not Gtk.init_check() or Gdk.Display.get_default() is None:
        pytest.skip("No display server attached")
    Adw.init()
    from wizard.wizard_window import UbacWizardWindow

    # Pre-apply Ubac so onboarding runs the fast animation mode without skipping ticks
    sandbox_ctl.themes.apply_theme("Ubac", create_snapshot=False, apply_shell=False)
    sandbox_ctl.icons.apply_icon_theme("Ubac-Icons-Dark", create_snapshot=False)
    assert sandbox_ctl.is_ubac_currently_applied() is True

    app = Adw.Application(application_id="io.ubac.Desktop.V3Test")
    app.register(None)
    wiz = UbacWizardWindow(app=app, controller=sandbox_ctl, on_finished=lambda: None, auto_start=True)
    wiz.present()

    deadline = time.monotonic() + 12.0
    while time.monotonic() < deadline:
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)
        if wiz._stack.get_visible_child_name() == "get_started":
            break
        time.sleep(0.02)

    assert wiz.wordmark_label.get_text() == "Ubac"
    assert len(wiz.thought_line.step_rows) == 6
    assert all(row.mark.is_done for row in wiz.thought_line.step_rows)
    assert "thinking" not in wiz.thought_line.headline.text.lower()
    assert wiz._stack.get_visible_child_name() == "get_started"
    assert abs(wiz.spark_bar.fraction - 1.0) < 1e-4

    logged_out = []
    set_logout_test_hook(lambda: logged_out.append(True))
    try:
        request_session_logout(delay_ms=0)
        assert logged_out == [True]
    finally:
        set_logout_test_hook(None)
    wiz.close()


def test_v3_02_hero_suite_card_and_reset_to_ubuntu_defaults(
    sandbox_ctl: UbacController,
) -> None:
    sandbox_ctl.apply_full_ubac_suite()
    status = sandbox_ctl.get_suite_modification_status()
    by_key = {item.key: item.applied for item in status.items}
    assert by_key["theme"] is True
    assert by_key["icons"] is True
    assert by_key["layout"] is True
    assert by_key["wallpaper"] is True

    actions = sandbox_ctl.reset_to_ubuntu_defaults()
    assert actions
    live = sandbox_ctl.gsettings.snapshot_live_appearance()
    assert live["gtk_theme"] != "Ubac"
    assert live["icon_theme"] not in ("Ubac-Icons-Dark", "Ubac-Icons-Light")
    assert not (sandbox_ctl.themes.user_themes_dir / "Ubac").exists()
    assert not (sandbox_ctl.icons.user_icons_dir / "Ubac-Icons-Dark").exists()


def test_v3_03_wallpaper_gallery_groups_repo_folder_fetch_and_slideshow(
    sandbox_ctl: UbacController,
    tmp_path: Path,
) -> None:
    from PIL import Image
    import xml.etree.ElementTree as ET

    # 1. Create a local Git repository named 'SomeCoolRepo' containing 'Wallpapers/NordicMist/peak.png'
    repo_dir = tmp_path / "SomeCoolRepo"
    wp_subdir = repo_dir / "Wallpapers" / "NordicMist"
    wp_subdir.mkdir(parents=True)
    Image.new("RGB", (64, 48), (40, 90, 140)).save(wp_subdir / "peak.png", format="PNG")
    Image.new("RGB", (64, 48), (20, 40, 70)).save(wp_subdir / "fjord.png", format="PNG")
    (repo_dir / "CREDITS").write_text("Photo credits: Nordic Test", encoding="utf-8")

    subprocess.run(["git", "init"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@ubac.io"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Ubac Test"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Add NordicMist wallpapers"], cwd=repo_dir, check=True, capture_output=True)

    # 2. Fetch repo -> saved folder MUST be named 'NordicMist', NEVER 'SomeCoolRepo'
    fetched = sandbox_ctl.wallpapers.fetch_repo_wallpaper_groups(str(repo_dir))
    assert len(fetched) == 1
    assert fetched[0].folder_name == "NordicMist"
    assert fetched[0].has_credits is True

    # 3. Also test local folder import
    local_dir = tmp_path / "DesertDunes"
    local_dir.mkdir()
    Image.new("RGB", (64, 48), (180, 120, 60)).save(local_dir / "dune.png", format="PNG")
    local_grp = sandbox_ctl.wallpapers.add_local_wallpaper_group(local_dir)
    assert local_grp.folder_name == "DesertDunes"

    groups = sandbox_ctl.wallpapers.list_wallpaper_groups()
    folder_names = {g.folder_name for g in groups}
    assert {"macos26", "NordicMist", "DesertDunes"} <= folder_names

    # 4. Test 'Apply All' GNOME XML slideshow generation
    res = sandbox_ctl.wallpapers.apply_group_slideshow(fetched[0])
    assert res.light_uri.endswith("NordicMist.xml")
    assert sandbox_ctl.wallpapers.get_active_slideshow_folder() == "NordicMist"
    xml_path = sandbox_ctl.wallpapers.slideshows_dir / "NordicMist.xml"
    assert xml_path.is_file()
    root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
    assert root.tag == "background"
    assert len(root.findall("static")) == 2


def test_v4_01_glass_hero_tile_live_gradient_arrow_reveal_and_minimal_cards(
    sandbox_ctl: UbacController,
) -> None:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gdk, Gtk

    if not Gtk.init_check() or Gdk.Display.get_default() is None:
        pytest.skip("No display server attached")
    Adw.init()

    # Apply light blue theme state first
    sandbox_ctl.themes.apply_color_scheme("prefer-light")
    sandbox_ctl.themes.apply_accent_color("blue")

    from window import UbacMainWindow

    app = Adw.Application(application_id="io.ubac.Desktop.V4Test")
    app.register(None)
    win = UbacMainWindow(app=app, controller=sandbox_ctl, on_launch_wizard=lambda: None)
    win.present()
    while GLib.MainContext.default().pending():
        GLib.MainContext.default().iteration(False)

    # 1. macOS chrome: top-left traffic lights inside sidebar, no bottom footer, < > navigation chevrons
    assert win.nav_back_button.get_sensitive() is False
    assert win.nav_forward_button.get_sensitive() is False
    win.switch_section("extensions")
    assert win.nav_back_button.get_sensitive() is True
    assert win.nav_forward_button.get_sensitive() is False
    win.nav_back_button.emit("clicked")
    while GLib.MainContext.default().pending():
        GLib.MainContext.default().iteration(False)
    assert win._active_section == "appearance"
    assert win.nav_forward_button.get_sensitive() is True

    # Bottom Ubac Desktop card uses clean native macOS buttons
    assert "ubac-macos-btn" in set(win.hero_apply_button.get_css_classes())
    assert "ubac-macos-btn" in set(win.hero_remove_button.get_css_classes())

    # 2. Live accent + mode changes update window theme classes cleanly
    assert "ubac-theme-light" in win.get_css_classes()
    sandbox_ctl.themes.apply_accent_color("purple")
    sandbox_ctl.themes.apply_color_scheme("prefer-dark")
    while GLib.MainContext.default().pending():
        GLib.MainContext.default().iteration(False)
    assert "ubac-theme-dark" in win.get_css_classes()

    # 3. Concise suite labels & zero em/en-dashes
    labels = [it.label for it in sandbox_ctl.get_suite_modification_status().items]
    assert labels == [
        "Ubac Theme",
        "Ubac Icons",
        "GNOME Extensions",
        "Dock and Controls",
        "Wallpapers",
        "Lock & GDM",
    ]
    win.close()


def test_v5_01_heatwave_shapeblur_thoughtline_and_tile_layout(
    sandbox_ctl: UbacController,
) -> None:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gdk, Gtk

    if not Gtk.init_check() or Gdk.Display.get_default() is None:
        pytest.skip("No display server attached")
    Adw.init()

    from widgets.heatwave import HeatwaveBackdrop
    from widgets.star_border import StarBorderButton
    from wizard.get_started import GetStartedScreen
    from wizard.wizard_window import UbacWizardWindow
    from main import UbacApplication
    from system.session_ctl import set_logout_test_hook

    # 1. GetStartedScreen integrates HeatwaveBackdrop + StarBorderButton
    sandbox_ctl.gsettings.set_boolean(SCHEMA_INTERFACE, "enable-animations", True)
    screen = GetStartedScreen(theming=sandbox_ctl.theming, on_get_started=lambda: None)
    assert isinstance(screen.backdrop, HeatwaveBackdrop)
    assert isinstance(screen.get_started_button, StarBorderButton)
    screen.get_started_button.trigger_hover_lap()
    screen.get_started_button.trigger_click_pulse(80.0, 22.0)
    assert len(screen.get_started_button._pulses) == 1
    screen.backdrop.handle_pointer_move(220.0, 200.0)
    screen.backdrop.trigger_click_wave()
    assert len(screen.backdrop._state.waves) == 1

    # 2. Onboarding interactive start: 680x540 MacBook layout + ShapeBlur + Install Now + ThoughtLine
    # When session logout is active on first apply, applying theme + setup logs out automatically
    # while preserving stage="get_started" so re-opening after login shows the Ubac 1.0 Continue popup.
    app = UbacApplication(application_id="io.ubac.Desktop.V5Test")
    app.register(None)
    app._controller = sandbox_ctl
    logout_fired: list[bool] = []
    set_logout_test_hook(lambda: logout_fired.append(True))
    try:
        wiz = UbacWizardWindow(
            app=app,
            controller=sandbox_ctl,
            on_finished=app._enter_home_from_popup,
            auto_start=False,
            on_first_apply_logout=app._logout_after_first_apply,
        )
        assert wiz.get_default_size()[0] >= 640 and wiz.get_default_size()[1] >= 500
        wiz.present()
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)

        assert wiz._body_stack.get_visible_child_name() == "ready"
        assert wiz.install_now_button.get_label() == "Install Now"
        assert abs(wiz.logo_widget.lens_power) < 1e-4

        # Hover over logo activates ShapeBlur lens effect smoothly
        wiz.logo_widget.set_hover_state(True, 0.42, 0.48, immediate=True)
        assert wiz.logo_widget.is_hover_active is True
        assert abs(wiz.logo_widget.lens_power - 1.0) < 1e-4
        assert wiz.logo_widget._frame_tex is not None
        wiz.logo_widget.set_hover_state(False, immediate=True)
        assert abs(wiz.logo_widget.lens_power) < 1e-4

        # Click Install Now -> ThoughtLine traces live installation steps -> auto-logout triggers
        wiz.install_now_button.emit("clicked")
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)
        assert wiz._body_stack.get_visible_child_name() == "installing"
        assert wiz.thought_line.is_working is True
        assert "thinking" not in wiz.thought_line.headline.text.lower()

        deadline = time.monotonic() + 12.0
        while time.monotonic() < deadline:
            while GLib.MainContext.default().pending():
                GLib.MainContext.default().iteration(False)
            if logout_fired:
                break
            time.sleep(0.02)

        assert logout_fired == [True]
        assert len(wiz.thought_line.step_rows) == 6
        assert all(row.mark.is_done for row in wiz.thought_line.step_rows)
        assert abs(wiz.spark_bar.fraction - 1.0) < 1e-4
        assert sandbox_ctl.prefs_store.get_onboarding_stage() == "get_started"
        wiz.close()
    finally:
        set_logout_test_hook(None)

    # 3. Re-opening Ubac after first-apply logout shows the Ubac 1.0 animated popup with Continue;
    # clicking Continue opens Home (UbacMainWindow) without logging out and closes the popup.
    from main import GetStartedWindow

    popup_logout_fired: list[bool] = []
    set_logout_test_hook(lambda: popup_logout_fired.append(True))
    try:
        app.do_activate()
        deadline = time.monotonic() + 2.5
        popup_win = next((w for w in app.get_windows() if isinstance(w, GetStartedWindow)), None)
        assert popup_win is not None
        container = popup_win.get_content()
        gs_screen = container.get_child() if isinstance(container, Gtk.Overlay) else container.get_content()
        assert isinstance(gs_screen, GetStartedScreen)
        while time.monotonic() < deadline:
            while GLib.MainContext.default().pending():
                GLib.MainContext.default().iteration(False)
            if gs_screen.version_badge.get_opacity() > 0.99 and gs_screen.continue_button.get_opacity() > 0.99:
                break
            time.sleep(0.02)

        assert gs_screen.wordmark_label.get_text() == "Ubac"
        assert gs_screen.version_badge.label.get_text() == "1.0"
        assert gs_screen.continue_button.get_label() == "Continue"

        gs_screen.continue_button.emit("clicked")
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)

        assert popup_logout_fired == []
        assert app._main_window is not None
        assert app._main_window.is_visible() is True
        assert not popup_win.is_visible()
        assert sandbox_ctl.prefs_store.get_onboarding_stage() == "dashboard"

        # 4. Clicking Apply / Reapply inside Dashboard launches apply popup -> loading -> auto-logout -> stage="get_started"
        reapply_logout: list[bool] = []
        set_logout_test_hook(lambda: reapply_logout.append(True))
        app._main_window.hero_apply_button.emit("clicked")
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)
        reapply_win = next(
            (w for w in app.get_windows() if isinstance(w, UbacWizardWindow) and w.is_visible()),
            None,
        )
        assert reapply_win is not None
        deadline = time.monotonic() + 12.0
        while time.monotonic() < deadline:
            while GLib.MainContext.default().pending():
                GLib.MainContext.default().iteration(False)
            if reapply_logout:
                break
            time.sleep(0.02)
        assert reapply_logout == [True]
        assert sandbox_ctl.prefs_store.get_onboarding_stage() == "get_started"
        reapply_win.close()

        # 5. Next launch after Reapply logout presents Ubac 1.0 Continue popup again cleanly
        app.do_activate()
        popup2 = next((w for w in app.get_windows() if isinstance(w, GetStartedWindow) and w.is_visible()), None)
        assert popup2 is not None
        popup2.close()
    finally:
        set_logout_test_hook(None)


def test_v6_01_font_changer_multilang_custom_import_open_store_and_browser_sync(
    sandbox_ctl: UbacController,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import hashlib
    import xml.etree.ElementTree as ET
    import zipfile

    from fontTools.ttLib import TTFont

    from errors import FontCompilationError, InvalidFontError
    from modules.font_compiler import COMPILED_MONO_FAMILY, COMPILED_SANS_FAMILY, COMPILED_SERIF_FAMILY
    from modules.font_manager import (
        CURATED_OPEN_FONTS,
        OpenFontCatalogEntry,
    )

    # 1. System font listing and GNOME font application with compiled unified Ubac font + restore point
    installed = sandbox_ctl.fonts.list_installed_fonts(force_refresh=True)
    assert len(installed) >= 5

    res = sandbox_ctl.fonts.apply_system_fonts(
        interface_family="DejaVu Sans",
        interface_size=12.0,
        document_family="DejaVu Serif",
        document_size=11.5,
        monospace_family="DejaVu Sans Mono",
        monospace_size=10.5,
        sync_browsers=False,
        create_snapshot=True,
    )
    assert res.restore_point is not None and res.restore_point.trigger == "font"
    assert res.fontconfig_path.is_file()
    assert res.compile_report is not None and res.compile_report.sans_regular.is_file()
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "font-name") == f"{COMPILED_SANS_FAMILY} 12"
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "monospace-font-name") == f"{COMPILED_MONO_FAMILY} 10.5"
    assert sandbox_ctl.fonts.get_system_font_profile().interface_family == "DejaVu Sans"

    # 2. Multi-language rules compiled directly into the SINGLE unified Ubac Sans font
    rules = sandbox_ctl.fonts.load_language_rules()
    assert rules[0].lang_code == "en" and rules[0].is_default() is True

    # Pick an installed Arabic font so single compiled Ubac Sans owns Latin + Arabic glyphs cleanly
    alt_font = next(
        (f.family for f in installed if "noto sans arabic" in f.family.lower()),
        "Liberation Serif" if any("liberation serif" in f.family.lower() for f in installed) else installed[-1].family,
    )
    sandbox_ctl.fonts.set_language_font_rule("ar", sans_family=alt_font)
    res2 = sandbox_ctl.fonts.apply_system_fonts(
        interface_family="DejaVu Sans",
        interface_size=11.0,
        sync_browsers=False,
        create_snapshot=True,
    )
    assert res2.compile_report is not None
    compiled_ttf = TTFont(str(res2.compile_report.sans_regular))
    try:
        cmap = compiled_ttf.getBestCmap() or {}
        assert 0x0041 in cmap  # Latin 'A'
        if "arabic" in alt_font.lower():
            assert 0x0633 in cmap  # Arabic SEEN baked inside Ubac Sans!
    finally:
        compiled_ttf.close()

    xml_root = ET.fromstring(res2.fontconfig_path.read_text(encoding="utf-8"))
    assert xml_root.tag == "fontconfig"
    fc_sans = subprocess.check_output(["fc-match", "--format=%{family[0]}", COMPILED_SANS_FAMILY], text=True).strip()
    assert fc_sans == COMPILED_SANS_FAMILY

    resolved_en = sandbox_ctl.fonts.resolve_font_for_language("en", "sans-serif")
    resolved_ar = sandbox_ctl.fonts.resolve_font_for_language("ar", "sans-serif")
    assert resolved_en != ""
    assert resolved_ar != ""

    # 2b. Atomic update & automatic fallback to previous working Ubac font when new compile fails
    working_sha = hashlib.sha256(res2.compile_report.sans_regular.read_bytes()).hexdigest()
    sandbox_ctl.fonts.compile_failure_injector = lambda stage: (
        (_ for _ in ()).throw(RuntimeError(f"Simulated compile failure at {stage}"))
    )
    try:
        with pytest.raises(FontCompilationError) as c_err:
            sandbox_ctl.fonts.apply_system_fonts(
                interface_family="DejaVu Serif",
                sync_browsers=False,
                create_snapshot=False,
            )
        assert c_err.value.code == "UBAC-E305"
    finally:
        sandbox_ctl.fonts.compile_failure_injector = None

    assert hashlib.sha256(res2.compile_report.sans_regular.read_bytes()).hexdigest() == working_sha
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "font-name") == f"{COMPILED_SANS_FAMILY} 11"
    st_err = sandbox_ctl.fonts.get_compile_status()
    assert st_err.last_compile_ok is False and "Simulated compile failure" in st_err.last_compile_error

    # Nonexistent custom base font also fails cleanly without breaking previous compiled font
    with pytest.raises(FontCompilationError) as missing_err:
        sandbox_ctl.fonts.apply_system_fonts(
            interface_family="MissingBrokenCustomFontXYZ",
            sync_browsers=False,
            create_snapshot=False,
        )
    assert missing_err.value.code == "UBAC-E305"
    assert hashlib.sha256(res2.compile_report.sans_regular.read_bytes()).hexdigest() == working_sha

    # 3. Direct custom font file & zip import + corrupt file rejection + removal
    bad_ttf = tmp_path / "broken.ttf"
    bad_ttf.write_bytes(b"NOT_A_FONT_HEADER")
    with pytest.raises(InvalidFontError) as f_err:
        sandbox_ctl.fonts.add_custom_font_files([bad_ttf])
    assert f_err.value.code == "UBAC-E304"

    # Use an existing real .ttf from the system wrapped inside a .zip to test end-to-end zip import
    sample_ttf = next(
        (f.sample_file for f in installed if f.sample_file.is_file() and f.sample_file.suffix.lower() == ".ttf"),
        None,
    )
    if sample_ttf is not None:
        zip_path = tmp_path / "CustomPack.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.write(sample_ttf, arcname="CustomUbacPack/PackFont.ttf")
        imported = sandbox_ctl.fonts.add_custom_font_files([zip_path])
        assert imported
        assert any(p.exists() for p in sandbox_ctl.fonts.user_fonts_root.rglob("*.ttf"))
        assert sandbox_ctl.fonts.remove_custom_font_family(imported[0].slug) is True

    # 4. Browser synchronization (Chrome + Snap Brave + Snap Firefox) and clean revert in isolated HOME
    fake_home = tmp_path / "fake-home"
    chrome_prof = fake_home / ".config" / "google-chrome" / "Default"
    chrome_prof.mkdir(parents=True)
    pref_file = chrome_prof / "Preferences"
    pref_file.write_text(json.dumps({"profile": {"name": "Test"}, "browser": {"show_home_button": True}}))

    brave_prof = fake_home / "snap" / "brave" / "current" / ".config" / "BraveSoftware" / "Brave-Browser" / "Default"
    brave_prof.mkdir(parents=True)
    brave_pref = brave_prof / "Preferences"
    brave_pref.write_text(json.dumps({"profile": {"name": "Brave"}}))

    ff_prof = fake_home / "snap" / "firefox" / "common" / ".mozilla" / "firefox" / "abcd.default"
    ff_prof.mkdir(parents=True)
    (ff_prof / "prefs.js").write_text('user_pref("browser.startup.homepage", "about:home");\n')
    user_js = ff_prof / "user.js"
    user_js.write_text('user_pref("custom.user.pref", true);\n')

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))
    rep = sandbox_ctl.fonts.sync_browser_fonts()
    assert len(rep.updated_profiles) == 3

    chrome_data = json.loads(pref_file.read_text(encoding="utf-8"))
    assert chrome_data["profile"]["name"] == "Test"
    assert chrome_data["webkit"]["webprefs"]["fonts"]["sansserif"]["Zyyy"] == COMPILED_SANS_FAMILY
    assert chrome_data["webkit"]["webprefs"]["fonts"]["fixed"]["Zyyy"] == COMPILED_MONO_FAMILY
    assert chrome_data["webkit"]["webprefs"]["fonts"]["sansserif"]["Arab"] == COMPILED_SANS_FAMILY

    brave_data = json.loads(brave_pref.read_text(encoding="utf-8"))
    assert brave_data["webkit"]["webprefs"]["fonts"]["sansserif"]["Zyyy"] == COMPILED_SANS_FAMILY

    ff_txt = user_js.read_text(encoding="utf-8")
    assert "BEGIN UBAC MANAGED FONTS" in ff_txt
    assert f'user_pref("font.name.sans-serif.x-western", "{COMPILED_SANS_FAMILY}")' in ff_txt
    assert 'user_pref("font.name.sans-serif.ar"' in ff_txt
    assert 'user_pref("custom.user.pref", true);' in ff_txt

    rev_count = sandbox_ctl.fonts.revert_browser_fonts()
    assert rev_count == 3
    assert "BEGIN UBAC MANAGED FONTS" not in user_js.read_text(encoding="utf-8")
    assert 'user_pref("custom.user.pref", true);' in user_js.read_text(encoding="utf-8")
    assert "fonts" not in json.loads(pref_file.read_text(encoding="utf-8"))["webkit"]["webprefs"]

    # 5. Open-Source Font Catalog + mock installer + FontsModuleView UI across all 3 sub-tabs
    open_list = sandbox_ctl.fonts.list_open_fonts(use_cache_only=True)
    assert len(open_list) >= len(CURATED_OPEN_FONTS)
    assert any("arabic" in e.subsets for e in open_list)

    if sample_ttf is not None:
        mock_entry = OpenFontCatalogEntry(
            id="mock-open-sans",
            family=sample_ttf.stem,
            category="sans-serif",
            license="OFL-1.1",
            subsets=("latin",),
            weights=(400,),
            source_type="other",
        )
        # Monkeypatch _resolve_open_font_download_urls to serve local file:// URL without touching network
        monkeypatch.setattr(
            sandbox_ctl.fonts,
            "_resolve_open_font_download_urls",
            lambda _ent: [(sample_ttf.name, sample_ttf.resolve().as_uri())],
        )
        inst_fam, inst_dir = sandbox_ctl.fonts.download_and_install_open_font(mock_entry)
        assert inst_dir.is_dir() and (inst_dir / "LICENSE.txt").is_file()
        sandbox_ctl.fonts.remove_custom_font_family(inst_fam.slug)

    # 6. Canonical 25-entry Ubac Default Font Library + Apple Color Emoji + Emoji Pack Catalog
    from modules.font_manager import UBAC_DEFAULT_LANGUAGE_FALLBACKS, EmojiPackEntry

    for lang_key in ("ur", "ar", "fa", "hi", "bn", "pa", "gu", "ta", "te", "kn", "ml", "zh-cn", "zh-tw", "zh-hk", "ja", "ko", "th", "he", "hy", "ka"):
        assert lang_key in UBAC_DEFAULT_LANGUAGE_FALLBACKS

    res_lib = sandbox_ctl.fonts.apply_ubac_default_font_library(
        sync_browsers=False,
        create_snapshot=True,
    )
    assert res_lib.restore_point is not None
    fc_lib_xml = res_lib.fontconfig_path.read_text(encoding="utf-8")
    assert "Apple Color Emoji" in fc_lib_xml
    assert "<family>emoji</family>" in fc_lib_xml
    assert "Noto Nastaliq Urdu" in fc_lib_xml

    emoji_fc = subprocess.run(
        ["fc-match", "emoji", "-f", "%{family[0]}"],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert emoji_fc.returncode == 0 and emoji_fc.stdout.strip() != ""

    emoji_packs = sandbox_ctl.fonts.list_emoji_packs()
    pack_families = {p.family for p in emoji_packs}
    assert {"Apple Color Emoji", "Twitter Color Emoji", "OpenMoji", "Blobmoji", "Noto Color Emoji", "Noto Emoji"}.issubset(pack_families)

    if sample_ttf is not None:
        mock_emoji_zip = tmp_path / "MockEmojiPack.zip"
        with zipfile.ZipFile(mock_emoji_zip, "w") as zf:
            zf.write(sample_ttf, arcname="MockEmoji/MockEmojiColor.ttf")
        mock_pack = EmojiPackEntry(
            id="mock-twemoji",
            family="Mock Emoji Pack",
            license="MIT / CC-BY-4.0",
            source_kind="github-release",
            repo_or_id="mock/emoji-repo",
            asset_pattern="MockEmojiPack.zip",
            description="Offline zip mock emoji pack test",
        )
        monkeypatch.setattr(
            sandbox_ctl.fonts,
            "_resolve_emoji_download_url",
            lambda _pk: ("MockEmojiPack.zip", mock_emoji_zip.resolve().as_uri()),
        )
        inst_emoji, inst_emoji_dir = sandbox_ctl.fonts.download_and_install_emoji_pack(mock_pack)
        assert inst_emoji_dir.is_dir()
        assert (inst_emoji_dir / "MockEmojiColor.ttf").is_file()
        assert (inst_emoji_dir / "LICENSE.txt").is_file()
        assert sandbox_ctl.fonts.load_emoji_family() == mock_pack.family
        assert inst_emoji.family == mock_pack.family
        shutil.rmtree(inst_emoji_dir, ignore_errors=True)

    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gdk, Gtk

    if Gtk.init_check() and Gdk.Display.get_default() is not None:
        Adw.init()
        from main import UbacApplication
        from window import UbacMainWindow

        app = UbacApplication(application_id="io.ubac.Desktop.V6Fonts")
        app.register(None)
        app._controller = sandbox_ctl
        win = UbacMainWindow(app=app, controller=sandbox_ctl, on_launch_wizard=lambda: None)
        win.switch_section("fonts")
        win.present()
        fonts_view = win._content_toolbar.get_content()
        for tab_slug in ("library", "store"):
            fonts_view._subtab = tab_slug  # type: ignore[attr-defined]
            fonts_view._rebuild_subtab_content()  # type: ignore[attr-defined]
            while GLib.MainContext.default().pending():
                GLib.MainContext.default().iteration(False)

        # Verify Reset button sits right next to Apply and triggers clean logout on reset
        from system.session_ctl import set_logout_test_hook

        assert fonts_view._reset_btn.get_parent() is win._header_actions_box  # type: ignore[attr-defined]
        assert fonts_view._apply_btn.get_parent() is win._header_actions_box  # type: ignore[attr-defined]
        logged_out_flag: list[bool] = []
        set_logout_test_hook(lambda: logged_out_flag.append(True))
        try:
            fonts_view._reset_btn.emit("clicked")  # type: ignore[attr-defined]
            deadline = time.monotonic() + 2.5
            while time.monotonic() < deadline and not logged_out_flag:
                while GLib.MainContext.default().pending():
                    GLib.MainContext.default().iteration(False)
                time.sleep(0.02)
            assert logged_out_flag == [True]
        finally:
            set_logout_test_hook(None)
        win.close()

    # Check compiled font vertical metrics, word spacing, honorifics & distinct Bold outlines
    if res_lib.compile_report is not None and res_lib.compile_report.sans_regular.is_file():
        san_ttf = TTFont(str(res_lib.compile_report.sans_regular))
        try:
            assert 2150 <= san_ttf["OS/2"].sTypoAscender < 2500
            assert san_ttf["OS/2"].sTypoDescender <= -680
            assert san_ttf["hhea"].ascent == san_ttf["OS/2"].sTypoAscender
            assert san_ttf["hmtx"]["space"][0] >= 540
            assert 0xFDFA in (san_ttf.getBestCmap() or {})
        finally:
            san_ttf.close()
        if res_lib.compile_report.sans_bold and res_lib.compile_report.sans_bold.is_file():
            bold_ttf = TTFont(str(res_lib.compile_report.sans_bold))
            reg_ttf = TTFont(str(res_lib.compile_report.sans_regular))
            try:
                assert bold_ttf["OS/2"].usWeightClass >= 700
                rcmap = reg_ttf.getBestCmap() or {}
                bcmap = bold_ttf.getBestCmap() or {}
                for cp in (ord("A"), 0x0633):
                    if cp in rcmap and cp in bcmap:
                        rcoords = reg_ttf["glyf"][rcmap[cp]].getCoordinates(reg_ttf["glyf"])[0]
                        bcoords = bold_ttf["glyf"][bcmap[cp]].getCoordinates(bold_ttf["glyf"])[0]
                        assert list(rcoords) != list(bcoords), f"Expected distinct Regular vs Bold outlines for U+{cp:04X}"
            finally:
                bold_ttf.close()
                reg_ttf.close()

    # Restore clean defaults
    sandbox_ctl.fonts.reset_all_to_defaults(remove_custom_fonts=True)


def test_v7_01_tahoe_skin_dock_blur_tiling_and_macos_icon_matcher(
    sandbox_ctl: UbacController,
    tmp_path: Path,
) -> None:
    import hashlib
    from PIL import Image

    from modules.macos_icon_matcher import (
        select_best_macos_hit,
        synthesize_squircle_icon,
    )

    # 1. Verify true Light vs Dark stylesheets + Tahoe Liquid Glass markers
    u_theme = REPO_ROOT / "assets" / "themes" / "Ubac"
    gtk4_light = (u_theme / "gtk-4.0" / "gtk.css").read_text(encoding="utf-8", errors="ignore")
    gtk4_dark = (u_theme / "gtk-4.0" / "gtk-dark.css").read_text(encoding="utf-8", errors="ignore")
    gtk3_light = (u_theme / "gtk-3.0" / "gtk.css").read_text(encoding="utf-8", errors="ignore")
    shell_css = (u_theme / "gnome-shell" / "gnome-shell.css").read_text(encoding="utf-8", errors="ignore")
    bms_css = (REPO_ROOT / "assets" / "extensions" / "blur-my-shell@aunetx" / "stylesheet.css").read_text(
        encoding="utf-8", errors="ignore"
    )
    assert "UBAC-TAHOE-SHELL-BEGIN" in shell_css
    assert "UBAC-TAHOE-SHELL-BEGIN" in bms_css
    assert "height: 30px !important;" in shell_css
    assert "icon-size: 16px !important;" in shell_css
    assert "width: 15px !important;" not in shell_css

    # Dock and Light overview pipelines use fast single-pass blur with lowest light veil
    from modules.desktop_skin import _build_tahoe_blur_pipelines_variant
    pipelines = _build_tahoe_blur_pipelines_variant().unpack()
    for pipe_key in ("pipeline_dock", "pipeline_dock_light", "pipeline_default_light"):
        fx_list = pipelines[pipe_key]["effects"]
        assert len(fx_list) == 1, f"{pipe_key} must use single-pass blur, got {fx_list}"
        assert fx_list[0]["type"] == "dual_kawase_blur"
    assert "background-color: rgba(255, 255, 255, 0.16) !important;" in bms_css

    # Kiwi window title strips "-- ..." / "— ..." subtitles cleanly & defaults show-window-subtitle=false
    kiwi_schema = (REPO_ROOT / "assets" / "extensions" / "kiwi@kemma" / "schemas" / "org.gnome.shell.extensions.kiwi.gschema.xml").read_text(encoding="utf-8")
    assert '<key name="show-window-subtitle" type="b">\n        <default>false</default>' in kiwi_schema
    kiwi_title_js = (REPO_ROOT / "assets" / "extensions" / "kiwi@kemma" / "apps" / "windowTitle.js").read_text(encoding="utf-8")
    assert "windowTitle.indexOf(' -- ')" in kiwi_title_js

    # Dock blur rounded corners avoid matrix/fwidth NaN and align strictly interior to dash-background
    kawase_js = (REPO_ROOT / "assets" / "extensions" / "blur-my-shell@aunetx" / "effects" / "blur" / "kawase_passes.js").read_text(encoding="utf-8")
    assert "bms_antialias_width" not in kawase_js.split("corner_coverage", 1)[1]
    assert "pipelineSynced" in (REPO_ROOT / "assets" / "extensions" / "blur-my-shell@aunetx" / "components" / "dock" / "dock_surface.js").read_text(encoding="utf-8")
    assert "_dock_has_straight_corners" in (REPO_ROOT / "assets" / "extensions" / "blur-my-shell@aunetx" / "components" / "dock" / "dock_targets.js").read_text(encoding="utf-8")

    # Verify Light <-> Dark mode switches Ubac-Icons-Light and Ubac-Icons-Dark automatically
    sandbox_ctl.themes.apply_theme("Ubac", create_snapshot=False, apply_shell=False)
    sandbox_ctl.themes.apply_color_scheme("prefer-light")
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "icon-theme") == "Ubac-Icons-Light"
    sandbox_ctl.themes.apply_color_scheme("prefer-dark")
    assert sandbox_ctl.gsettings.get_string(SCHEMA_INTERFACE, "icon-theme") == "Ubac-Icons-Dark"

    # Verify Light pack never inherits Dark pack and distinct Light vs Dark app icons exist
    light_idx_txt = (REPO_ROOT / "assets" / "icons" / "Ubac-Icons-Light" / "index.theme").read_text(encoding="utf-8")
    assert "Ubac-Icons-Dark" not in light_idx_txt
    for app_stem in ("org.gnome.Nautilus", "discord", "telegram", "firefox", "google-chrome", "brave", "virtualbox", "antigravity-ide"):
        l_png = REPO_ROOT / "assets" / "icons" / "Ubac-Icons-Light" / "apps" / "256" / f"{app_stem}.png"
        assert l_png.is_file(), f"Missing Light mode icon for {app_stem}"
        d_png = REPO_ROOT / "assets" / "icons" / "Ubac-Icons-Dark" / "apps" / "256" / f"{app_stem}.png"
        if d_png.is_file():
            assert hashlib.sha256(l_png.read_bytes()).digest() != hashlib.sha256(d_png.read_bytes()).digest(), (
                f"Expected distinct Light vs Dark icon for {app_stem}"
            )

    # 2. Verify Control Center Apple SF symbols, accurate Wi-Fi bars, Ubuntu emblem, & Tahoe folders
    shell_icons_root = u_theme / "gnome-shell" / "icons" / "scalable"
    shell_status = shell_icons_root / "status"
    for sym in (
        "network-wireless-signal-none-symbolic.svg",
        "network-wireless-signal-weak-symbolic.svg",
        "network-wireless-signal-ok-symbolic.svg",
        "network-wireless-signal-good-symbolic.svg",
        "network-wireless-signal-excellent-symbolic.svg",
        "network-wireless-disabled-symbolic.svg",
        "bluetooth-active-symbolic.svg",
        "audio-volume-high-symbolic.svg",
        "audio-volume-low-symbolic.svg",
        "view-more-symbolic.svg",
        "battery-level-100-symbolic.svg",
        "preferences-system-symbolic.svg",
        "emblem-system-symbolic.svg",
        "org.gnome.Settings-symbolic.svg",
    ):
        assert (shell_status / sym).is_file(), f"Missing Control Center SVG: {sym}"
    # Weak/Ok/Excellent Wi-Fi bars must be visually distinct (not identical paths)
    wifi_weak_txt = (shell_status / "network-wireless-signal-weak-symbolic.svg").read_text(encoding="utf-8")
    wifi_ok_txt = (shell_status / "network-wireless-signal-ok-symbolic.svg").read_text(encoding="utf-8")
    wifi_good_txt = (shell_status / "network-wireless-signal-good-symbolic.svg").read_text(encoding="utf-8")
    assert wifi_weak_txt != wifi_ok_txt and wifi_ok_txt != wifi_good_txt
    assert wifi_weak_txt.count('opacity="0.3"') == 2 and wifi_ok_txt.count('opacity="0.3"') == 1
    # Top-left panel logo must be Ubuntu Circle-of-Friends emblem, never Apple logo
    start_svg = (shell_icons_root / "places" / "start-here-symbolic.svg").read_text(encoding="utf-8")
    assert "10.176 10.551" in start_svg and "286.57" not in start_svg
    # Light-mode Quick Settings checked state & slider colors must be present in BMS stylesheet
    assert ".bms-popup-background-light .quick-toggle:checked" in bms_css
    assert ".bms-popup-background-light .slider" in bms_css

    for pack in ("Ubac-Icons-Light", "Ubac-Icons-Dark"):
        pdir = REPO_ROOT / "assets" / "icons" / pack
        assert (pdir / "places" / "scalable" / "folder.svg").is_file()
        assert (pdir / "places" / "scalable" / "user-trash.svg").is_file()
        assert (pdir / "apps" / "256" / "ubac.png").is_file()
        assert (
            (pdir / "apps" / "scalable" / "org.gnome.Nautilus.svg").is_file()
            or (pdir / "apps" / "256" / "org.gnome.Nautilus.png").is_file()
        )

    # 3. Verify DesktopSkinManager GTK4/GTK3 user Light/Dark live switching & cleanup
    from prefs import get_xdg_config_home

    skin_actions_l = sandbox_ctl.desktop_skin.sync_user_gtk_config("prefer-light")
    assert skin_actions_l
    cfg4 = get_xdg_config_home() / "gtk-4.0"
    assert "--window-bg-color: #f4f7fc;" in (cfg4 / "gtk.css").read_text(encoding="utf-8", errors="ignore")
    assert "gtk-application-prefer-dark-theme=0" in (cfg4 / "settings.ini").read_text(encoding="utf-8")

    sandbox_ctl.desktop_skin.sync_user_gtk_config("prefer-dark")
    assert "--window-bg-color: #1c1d21;" in (cfg4 / "gtk.css").read_text(encoding="utf-8", errors="ignore")
    assert "gtk-application-prefer-dark-theme=1" in (cfg4 / "settings.ini").read_text(encoding="utf-8")

    removed_gtk = sandbox_ctl.desktop_skin.reset_user_gtk_config()
    assert removed_gtk
    assert not (cfg4 / "gtk.css").exists()

    # 3b. Verify Blur my Shell Tahoe pipelines build & serialize cleanly with GLib.Variant("a{sa{sv}}")
    from modules.desktop_skin import (
        SCHEMA_BMS,
        SCHEMA_BMS_APPS,
        SCHEMA_BMS_DOCK,
        UBAC_APPS_BLUR_BLACKLIST,
        _build_tahoe_blur_pipelines_variant,
    )

    pv = _build_tahoe_blur_pipelines_variant()
    unpacked_pipelines = pv.unpack()
    for pname in (
        "pipeline_default",
        "pipeline_default_light",
        "pipeline_panel",
        "pipeline_panel_light",
        "pipeline_dock",
        "pipeline_dock_light",
        "pipeline_apps",
        "pipeline_apps_light",
    ):
        assert pname in unpacked_pipelines
    # Dock & Applications pipelines stay single-pass dual_kawase_blur so built-in SDF corners clip cleanly
    for single_pass_name in ("pipeline_dock", "pipeline_dock_light", "pipeline_apps", "pipeline_apps_light"):
        assert len(unpacked_pipelines[single_pass_name]["effects"]) == 1
        assert unpacked_pipelines[single_pass_name]["effects"][0]["type"] == "dual_kawase_blur"
    if sandbox_ctl.desktop_skin._gs.has_schema(SCHEMA_BMS, "pipelines"):
        sandbox_ctl.desktop_skin.configure_blur_my_shell(True, is_dark=False)
        saved_p = sandbox_ctl.desktop_skin._gs.get_settings(SCHEMA_BMS).get_value("pipelines").unpack()
        assert "pipeline_dock_light" in saved_p
        assert "pipeline_apps_light" in saved_p
        bms_dock_s = sandbox_ctl.desktop_skin._gs.get_settings(SCHEMA_BMS_DOCK)
        assert bms_dock_s.get_boolean("blur") is False
        assert bms_dock_s.get_boolean("override-background") is False
        assert bms_dock_s.get_int("style-dash-to-dock") == 1
        dock_blur_js = (REPO_ROOT / "assets" / "extensions" / "ubuntu-dock@ubuntu.com" / "dockBlur.js").read_text(encoding="utf-8")
        assert "UbacDockKawaseBlurEffect" in dock_blur_js
        assert "ubac_corner_coverage" in dock_blur_js
        dock_css = (REPO_ROOT / "assets" / "extensions" / "ubuntu-dock@ubuntu.com" / "stylesheet.css").read_text(encoding="utf-8")
        assert "ubac-dock-blur" in dock_css
        if sandbox_ctl.desktop_skin._gs.has_schema(SCHEMA_BMS_APPS, "blur"):
            apps_s = sandbox_ctl.desktop_skin._gs.get_settings(SCHEMA_BMS_APPS)
            assert apps_s.get_boolean("blur") is True
            assert apps_s.get_boolean("enable-all") is True
            assert apps_s.get_boolean("dynamic-opacity") is False
            assert apps_s.get_boolean("unblur-when-fullscreen") is True
            assert apps_s.get_int("corner-radius") == 22
            assert apps_s.get_string("pipeline-light") == "pipeline_apps_light"
            assert apps_s.get_string("pipeline-dark") == "pipeline_apps"
            bl = set(apps_s.get_strv("blacklist"))
            assert set(UBAC_APPS_BLUR_BLACKLIST).issubset(bl)
            assert {"antigravity*", "brave*", "code", "code_*", "google-chrome*", "firefox*", "jetbrains-*"}.issubset(bl)
            assert not any(a in bl for a in ("org.gnome.Nautilus", "org.gnome.Ptyxis", "org.gnome.Settings", "ubac"))

    # Verify Ubac Control Center extension + Kiwi DND conflict elimination + Dock UnityIndicator guard
    cc_dir = REPO_ROOT / "assets" / "extensions" / "ubac-control-center@ubac.app"
    assert (cc_dir / "metadata.json").is_file()
    assert (cc_dir / "extension.js").is_file()
    assert (cc_dir / "editController.js").is_file()
    assert (cc_dir / "controlsCatalog.js").is_file()
    assert (cc_dir / "schemas" / "gschemas.compiled").is_file()
    app_ind_js = (REPO_ROOT / "assets" / "extensions" / "ubuntu-dock@ubuntu.com" / "appIconIndicators.js").read_text(encoding="utf-8")
    assert "remoteModel?.lookupById" in app_ind_js

    from modules.desktop_skin import SCHEMA_KIWI_MAIN, SCHEMA_UBAC_CC
    sandbox_ctl.desktop_skin.configure_status_bar_and_tiling(True)
    if sandbox_ctl.desktop_skin._gs.has_schema(SCHEMA_KIWI_MAIN, "custom-dnd-button"):
        kiwi_s = sandbox_ctl.desktop_skin._gs.get_settings(SCHEMA_KIWI_MAIN)
        assert kiwi_s.get_boolean("custom-dnd-button") is False
        assert kiwi_s.get_boolean("keep-notification-panel") is True
        assert kiwi_s.get_boolean("dock-blur") is False
    if sandbox_ctl.desktop_skin._gs.has_schema(SCHEMA_UBAC_CC, "focus-tint"):
        cc_s = sandbox_ctl.desktop_skin._gs.get_settings(SCHEMA_UBAC_CC)
        assert cc_s.get_boolean("focus-tint") is True
        assert cc_s.get_boolean("use-symbolic-settings-icon") is True

    # 4. Verify macOS icons API selector & 4x supersampled squircle fallback synthesizer
    hits = [
        {"appName": "WhatsApp", "isDarkMode": False, "iOSUrl": "https://cdn/light.png", "downloads": 50},
        {"appName": "WhatsApp Dark", "isDarkMode": True, "iOSUrl": "https://cdn/dark.png", "downloads": 40},
    ]
    assert select_best_macos_hit("WhatsApp", hits, dark_mode=False)["iOSUrl"] == "https://cdn/light.png"
    assert select_best_macos_hit("WhatsApp", hits, dark_mode=True)["iOSUrl"] == "https://cdn/dark.png"

    out_png = tmp_path / "custom-app.png"
    synthesize_squircle_icon("Acme Studio", "acme-studio-test", out_png, dark_mode=True)
    assert out_png.is_file()
    with Image.open(out_png) as im:
        assert im.size == (256, 256)
        assert im.mode == "RGBA"


def test_v8_01_icon_api_popup_gating_and_core_apps_replacement(
    sandbox_ctl: UbacController,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Verify Icon API state starts disabled and gates on confirmation
    enabled, mode, _k = sandbox_ctl.icons.get_icon_api_state()
    assert enabled is False

    bad_ok, _bad_msg = sandbox_ctl.icons.configure_icon_api("custom", "short", verify_remote=False)
    assert bad_ok is False
    assert sandbox_ctl.icons.get_icon_api_state()[0] is False

    good_ok, _good_msg = sandbox_ctl.icons.configure_icon_api("custom", "valid-api-key-1234567890", verify_remote=False)
    assert good_ok is True
    assert sandbox_ctl.icons.get_icon_api_state()[:2] == (True, "custom")

    free_ok, _free_msg = sandbox_ctl.icons.configure_icon_api("free", "", verify_remote=False)
    assert free_ok is True
    assert sandbox_ctl.icons.get_icon_api_state()[:2] == (True, "free")

    sandbox_ctl.icons.disable_icon_api()
    assert sandbox_ctl.icons.get_icon_api_state()[0] is False

    # 2. CoreAppReplacer strips Beaver Notes / Mako / Ghostty and restores native GTK4 defaults
    monkeypatch.setattr(sandbox_ctl.apps, "is_nautilus_installed", staticmethod(lambda: True))
    monkeypatch.setattr(sandbox_ctl.apps, "is_ptyxis_installed", staticmethod(lambda: True))
    monkeypatch.setattr(sandbox_ctl.apps, "is_text_editor_installed", staticmethod(lambda: True))
    sandbox_ctl.gsettings.set_strv(
        "org.gnome.shell",
        "favorite-apps",
        [
            "org.gnome.Nautilus.Devel.desktop",
            "com.mitchellh.ghostty.desktop",
            "beaver-notes.desktop",
            "firefox_firefox.desktop",
        ],
        strict=False,
    )

    actions = sandbox_ctl.apps.restore_user_app_defaults()
    assert actions
    summary = sandbox_ctl.apps.get_summary()
    assert summary.all_installed and summary.all_defaults
    favs = sandbox_ctl.gsettings.get_strv("org.gnome.shell", "favorite-apps")
    assert "org.gnome.Nautilus.desktop" in favs
    assert "org.gnome.Ptyxis.desktop" in favs
    assert "org.gnome.TextEditor.desktop" in favs
    assert "org.gnome.Nautilus.Devel.desktop" not in favs
    assert "com.mitchellh.ghostty.desktop" not in favs
    assert "beaver-notes.desktop" not in favs

    ptyxis_actions = sandbox_ctl.desktop_skin.sync_ptyxis_and_editor_style("prefer-dark")
    assert isinstance(ptyxis_actions, list)

    # Polkit popup guards & privileged helper syntax check
    from system.privileged import is_privileged_popup_enabled, needs_root_system_setup

    assert is_privileged_popup_enabled() is False
    assert needs_root_system_setup() is False
    monkeypatch.setenv("UBAC_TEST_ISOLATED", "0")
    monkeypatch.setenv("UBAC_DISABLE_PKEXEC", "1")
    assert is_privileged_popup_enabled() is False
    monkeypatch.delenv("UBAC_DISABLE_PKEXEC", raising=False)
    assert isinstance(is_privileged_popup_enabled(), bool)
    monkeypatch.setenv("UBAC_TEST_ISOLATED", "1")

    # 3. Verify GTK4 Analyzer button sensitivity mirrors API confirmation when display available
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gtk

    if Gtk.init_check() and Gdk.Display.get_default() is not None:
        Adw.init()
        from window import UbacMainWindow

        app = Adw.Application(application_id="io.ubac.Desktop.ApiTest")
        app.register(None)
        win = UbacMainWindow(app=app, controller=sandbox_ctl, on_launch_wizard=lambda: None)
        assert win._icon_analyze_btn.get_sensitive() is False
        sandbox_ctl.icons.configure_icon_api("free", "", verify_remote=False)
        win._sync_icon_analyzer_controls()
        assert win._icon_analyze_btn.get_sensitive() is True
        win._open_icon_api_popup()
        assert getattr(win, "_icon_api_popup", None) is not None
        win._icon_api_popup.close()
        win.close()


def test_v9_01_gdm_lockscreen_monogram_and_gresource(sandbox_ctl: UbacController) -> None:
    from PIL import Image

    gdm_dir = REPO_ROOT / "assets" / "gdm"
    dark_svg = gdm_dir / "ubac-logo-text-dark.svg"
    light_svg = gdm_dir / "ubac-logo-text.svg"
    assert dark_svg.is_file() and light_svg.is_file()

    dark_txt = dark_svg.read_text(encoding="utf-8")
    light_txt = light_svg.read_text(encoding="utf-8")
    assert "#e95420" not in dark_txt
    assert "<path" not in dark_txt and "<path" not in light_txt
    assert "<text" not in dark_txt and "<text" not in light_txt
    assert 'aria-label="Ubac Logo"' in dark_txt and "data:image/png;base64," in dark_txt
    assert 'aria-label="Ubac Logo"' in light_txt and "data:image/png;base64," in light_txt
    assert "#ffffff" in dark_txt and "#1c1d21" in light_txt
    assert "ubuntu" not in dark_txt.lower() and "ubuntu" not in light_txt.lower()

    backdrop = REPO_ROOT / "assets" / "themes" / "Ubac" / "gnome-shell" / "assets" / "ubac-gdm-backdrop.jpg"
    assert backdrop.is_file()
    with Image.open(backdrop) as im:
        assert im.size == (1920, 1080)

    gres = gdm_dir / "gnome-shell-theme.gresource"
    assert gres.is_file()
    lst = subprocess.run(["gresource", "list", str(gres)], check=True, capture_output=True, text=True)
    res_paths = set(lst.stdout.splitlines())
    for required in (
        "/org/gnome/shell/theme/gdm.css",
        "/org/gnome/shell/theme/gnome-shell.css",
        "/org/gnome/shell/theme/Yaru/gnome-shell.css",
        "/org/gnome/shell/theme/Yaru/gnome-shell-dark.css",
        "/org/gnome/shell/theme/assets/ubac-gdm-backdrop.jpg",
        "/org/gnome/shell/theme/Yaru/assets/ubac-gdm-backdrop.jpg",
        "/org/gnome/shell/theme/gnome-shell-start.svg",
    ):
        assert required in res_paths, f"Missing {required} in compiled GDM gresource"

    gdm_css = subprocess.run(
        ["gresource", "extract", str(gres), "/org/gnome/shell/theme/gdm.css"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert "UBAC-GDM-LOCKSCREEN-BEGIN" in gdm_css
    assert "ubac-gdm-backdrop.jpg" in gdm_css
    assert "#06182c" not in gdm_css and "#101216" in gdm_css
    assert "gdm3theme-blur" in gdm_css
    assert ".unlock-dialog-clock" in gdm_css
    assert ".login-dialog-user-list-item" in gdm_css
    assert "width: 30px !important" not in gdm_css

    status = sandbox_ctl.get_suite_modification_status()
    assert any(item.key == "gdm" and item.label == "Lock & GDM" for item in status.items)

    sh_chk = subprocess.run(["sh", "-n", str(REPO_ROOT / "debian" / "prerm")], capture_output=True, text=True)
    assert sh_chk.returncode == 0, sh_chk.stderr


def test_v10_01_control_center_editor_and_extension_refactor(sandbox_ctl: UbacController) -> None:
    cc_dir = REPO_ROOT / "assets" / "extensions" / "ubac-control-center@ubac.app"
    edit_js = (cc_dir / "editController.js").read_text(encoding="utf-8")
    catalog_js = (cc_dir / "controlsCatalog.js").read_text(encoding="utf-8")
    notif_js = (cc_dir / "notificationLayer.js").read_text(encoding="utf-8")
    assert "ubac --edit-controls" in edit_js
    assert "Add Tab" not in edit_js
    assert "action:lock-screen" in catalog_js
    assert "action:screenshot" in catalog_js
    assert "UbacNotificationLayer" in notif_js
    assert "workArea.height * 0.50" in notif_js or "area.height * 0.50" in notif_js

    cc_mgr = sandbox_ctl.control_center
    assert cc_mgr.is_available() is True
    en, anchor = cc_mgr.get_notification_layer_config()
    assert en is True and anchor == "control-center"
    assert cc_mgr.set_notification_layer_anchor("calendar").actual == "calendar"
    assert cc_mgr.set_notification_layer_anchor("control-center").actual == "control-center"

    draft = cc_mgr.load_draft()
    active_ids_before = [c.id for c in draft.active_controls()]
    assert "do-not-disturb" in active_ids_before
    assert "ubac-media" in active_ids_before

    # Move, toggle width, remove to Available, and restore cleanly
    assert draft.move_control("do-not-disturb", "night-light") is True
    assert draft.toggle_width("do-not-disturb") is True
    assert draft.is_wide("do-not-disturb") is True

    assert draft.remove_to_available("ubac-caffeine") is True
    avail_ids = {c.id for c in draft.available_controls()}
    assert "ubac-caffeine" in avail_ids

    added_id = draft.add_from_available("ubac-caffeine")
    assert added_id == "ubac-caffeine"

    # Add custom shortcut & app action controls
    custom_sc = draft.add_custom_control(
        title="Screen Lock",
        command="action:lock-screen",
        icon_name="changes-prevent-symbolic",
        kind="shortcut",
        wide=False,
    )
    assert custom_sc.startswith("custom:")

    writes, _rp = cc_mgr.save_draft(draft, create_snapshot=False)
    assert all(w.matched for w in writes)

    reloaded = cc_mgr.load_draft()
    reloaded_ids = [c.id for c in reloaded.active_controls()]
    assert custom_sc in reloaded_ids
    assert reloaded.is_wide("do-not-disturb") is True

    wr_sw = cc_mgr.set_behavior_switch("backdrop-dim", False)
    assert wr_sw.matched and wr_sw.actual is False
    cc_mgr.set_behavior_switch("backdrop-dim", True)

    reset_d = cc_mgr.reset_defaults()
    assert custom_sc not in [c.id for c in reset_d.active_controls()]

    # Verify Ubac GTK4 Appearance mounts ControlCenterEditorSection cleanly
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gtk

    if Gtk.init_check() and Gdk.Display.get_default() is not None:
        Adw.init()
        from window import UbacMainWindow

        app = Adw.Application(application_id="io.ubac.Desktop.CcEditorTest")
        app.register(None)
        win = UbacMainWindow(app=app, controller=sandbox_ctl, on_launch_wizard=lambda: None)
        win.switch_section("appearance", focus_controls=True)
        ed = getattr(win, "_cc_editor", None)
        assert ed is not None
        assert ed._save_btn.get_sensitive() is False
        ed._select_tile("do-not-disturb")
        ed._toggle_selected_width()
        assert ed._dirty is True
        assert ed._save_btn.get_sensitive() is True
        ed._commit_draft()
        assert ed._dirty is False
        assert cc_mgr.load_draft().is_wide("do-not-disturb") is True
        cc_mgr.reset_defaults()
        win.close()



