# Ubac Verification & Test Plan

**Target Package:** `ubac` (`io.ubac.Desktop`)  
**Target OS:** Ubuntu 24.04 LTS – 26.04 LTS (GNOME Shell 45–50+, Wayland primary, X11 secondary)  
**Test Runner:** Isolated `dbus-run-session` + `pytest` (`tests/test_ubac.py`) guaranteeing zero mutation of the developer's or CI host's live desktop `dconf` database.

---

## 1. Test Execution Architecture

Every integration scenario executes inside an isolated session D-Bus (`dbus-run-session`) with sandboxed `HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, and `XDG_CACHE_HOME`. This exercises **real** `Gio.Settings`, `gsettings`, and `dconf dump` / `dconf load` binaries against the authoritative GNOME schemas (`org.gnome.desktop.interface`, `org.gnome.desktop.background`, `org.gnome.desktop.wm.preferences`, `org.gnome.shell`) without touching live user state.

```bash
# Run the complete automated test suite in an isolated D-Bus/dconf session:
dbus-run-session -- env -u DCONF_PROFILE pytest -v tests/test_ubac.py
```

---

## 2. Core Test Matrix

### TC-01: Fresh Install & First-Run Wizard (`test_tc01_fresh_install_wizard`)
- **Preconditions:** Empty `$XDG_CONFIG_HOME/ubac`, `$XDG_DATA_HOME/ubac`, `$XDG_DATA_HOME/themes`, `$XDG_DATA_HOME/icons`; default GNOME `Adwaita` / `Yaru` baseline keys.
- **Steps:**
  1. Probe `preferences.json` (`wizard_completed == False`).
  2. Build and verify operation summary via `build_wizard_plan()` without mutating system state (cancel-safety check).
  3. Execute `execute_wizard()` with *Ubac Balanced*, `prefer-dark`, accent `teal`, `Ubac`, `Ubac-Icons-Dark`, and the first offline `MacOS-26-Gnome` wallpaper.
- **Pass Criteria:**
  - Pre-apply restore point exists under `~/.local/share/ubac/restore-points/<timestamp>/` containing `dconf/interface.dconf`, `dconf/background.dconf`, `dconf/shell.dconf`, and `manifest.json`.
  - `~/.local/share/themes/Ubac` and `~/.local/share/icons/Ubac-Icons-Dark` exist on disk.
  - Live `gsettings get` returns:
    - `org.gnome.desktop.interface gtk-theme` == `'Ubac'`
    - `org.gnome.desktop.interface color-scheme` == `'prefer-dark'`
    - `org.gnome.desktop.interface accent-color` == `'teal'` (when supported by GNOME 47+ schema)
    - `org.gnome.desktop.interface icon-theme` == `'Ubac-Icons-Dark'`
    - `org.gnome.desktop.interface enable-animations` == `true`
    - `org.gnome.desktop.background picture-uri` and `picture-uri-dark` point to the chosen `macos26` wallpaper.

### TC-02: Re-Run Wizard Idempotency & Profile Switching (`test_tc02_rerun_wizard_profiles`)
- **Preconditions:** Completed TC-01 installation.
- **Steps:**
  1. Re-run wizard with *Ubac Performance* profile.
  2. Re-run wizard with *Ubac Minimal* profile (`enable-animations` preset to `true` beforehand to verify *Minimal* leaves it untouched).
- **Pass Criteria:**
  - *Performance* run sets `gtk-theme` to `'Ubac'` and `enable-animations` to `false`.
  - *Minimal* run applies only `Ubac` theme and icon theme without altering `enable-animations`, window buttons, or `org.gnome.shell enabled-extensions`.
  - Repeated runs never corrupt existing theme/icon directories or fail on already-installed assets.

### TC-03: Ubac Icon Packs (Dark & Light), Scrubbed Metadata, Pruning & Rollback (`test_tc03_ubac_icon_packs_and_rollback`)
- **Preconditions:** Baseline icon theme `'Adwaita'` active.
- **Steps:**
  1. Verify `list_ubac_icon_packs()` exposes strictly `Ubac-Icons-Dark` and `Ubac-Icons-Light`, and `Ubac-Icons-Dark/index.theme` has zero leftover `MacOS-Like-Dark` / `MacTahoe` references.
  2. Reject invalid empty icon folders with `InvalidIconThemeError` (`UBAC-E301`).
  3. Apply `Ubac-Icons-Dark`, verifying `Ubac-Icons-Base` dependency installation and `icon-theme` write.
  4. Apply 6 consecutive icon switches with `max_restore_points = 5` and one pinned restore point.
  5. Invoke `restore_previous_icons()`.
- **Pass Criteria:**
  - Only `Ubac-Icons-Dark` and `Ubac-Icons-Light` are listed in Appearance -> Ubac Icon Pack.
  - Restore point `manifest.json` records `icon_state.previous_icon_theme` and `previous_icon_dir`.
  - Pinned snapshots survive pruning; unpinned count matches `N = 5`.
  - `restore_previous_icons()` cleanly restores `'Ubac-Icons-Light'`.

### TC-04: Repo-Only Wallpapers (`MacOS-26-Gnome`), User Import & Background Fit (`test_tc04_wallpaper_repo_only_and_import`)
- **Steps:**
  1. Verify all bundled wallpapers originate solely from `macos26` (no developer-created mock PNGs).
  2. Apply a `MacOS-26-Gnome` wallpaper and test single-mode vs paired updates.
  3. Import a user PNG wallpaper (`custom-lake.png`), verify copy into `~/.local/share/ubac/wallpapers/` and async thumbnail cache creation.
  4. Reject an invalid `.svg`/corrupt text file with `UBAC-E302`.
  5. Change `picture-options` from `'zoom'` to `'scaled'`.

### TC-05: Accent Color & Canonical Ubac Theme (`test_tc05_accent_color_and_ubac_theme`)
- **Steps:**
  1. Apply canonical `'Ubac'` theme.
  2. Switch accent colors (`'green'`, `'purple'`) via `ThemeEngine.apply_accent_color()`.
- **Pass Criteria:**
  - `gtk-theme` remains `'Ubac'` and `accent-color` updates immediately in `org.gnome.desktop.interface`.

### TC-06: Simulated GSettings Write Failure, Read-Back Mismatch & Archive Security (`test_tc06_simulated_gsettings_failure_and_rollback`)
- **Steps:**
  1. Configure baseline (`gtk-theme = 'Adwaita'`, `color-scheme = 'prefer-light'`, `icon-theme = 'Adwaita'`).
  2. Inject a simulated `GSettingsWriteError` (`UBAC-E203`) on `org.gnome.desktop.interface:icon-theme` (step 4 of the wizard, *after* `color-scheme` and `gtk-theme` have already been written and theme files copied!).
  3. Run `execute_wizard()`.
  4. Test non-blocking read-back mismatch (`UBAC-E204`) via `mismatch_hook` on dashboard apply.
  5. Test `.tar.zst` export/import round-trip and confirm malicious path-traversal archive (`../../evil`) is rejected with `UBAC-E405`.
- **Pass Criteria:**
  - Wizard raises `GSettingsWriteError` with code `UBAC-E203`.
  - **100% atomic rollback verified:** `gtk-theme` is back to `'Adwaita'`, `color-scheme` is back to `'prefer-light'`, `icon-theme` is `'Adwaita'`, and newly copied wizard theme directory is cleaned up!
  - Dashboard mismatch returns `WriteResult(matched=False)` with non-blocking warning message.
  - Malicious `.tar.zst` raises `ArchiveValidationError` (`UBAC-E405`) without writing any files.

---

## 3. Non-Functional & Packaging Verification Gates

| Gate | Target Threshold | Verification Method |
|---|---|---|
| **Cold Start Latency** | `< 1.5 s` | Timed `ubac --self-check` & `UbacController` initialization (`test_nf01_cold_start_and_memory_budget`) |
| **Memory Footprint** | `< 120 MB` RSS | `/proc/self/status` `VmRSS` measured after loading all modules, assets, and thumbnail generator |
| **User-Scope Apply Latency** | `< 2.0 s` | Wall-clock timing of full theme + accent + icon + wallpaper apply transaction |
| **Wayland Purity** | Zero X11 CLI dependencies | Static check ensuring zero references to `xdotool`, `wmctrl`, `xrandr`, or `xprop` across `ubac-gui/` |
| **Debian Package Build** | Clean `.deb` via `dpkg-buildpackage` | `dpkg-buildpackage -us -uc` + `dpkg-deb --info` & `dpkg-deb --contents` validation |

---

## 4. Streamlined UI, Extensions & Onboarding Test Cases (`test_v2_01` – `test_v2_04`)

- **`test_v2_01_icon_hicolor_and_desktop_entry`:** Verifies square power-of-two `assets/icons/ubac.png`, `16..512` + `scalable` hicolor generation, `~/.local/share/icons/hicolor/` fallback, and `system-integration/{ubac.desktop,io.ubac.Desktop.desktop}` (`StartupWMClass=ubac`, `Icon=ubac`).
- **`test_v2_02_get_started_animations_gradient_and_theme_button`:** Instantiates `GetStartedScreen` with `enable-animations` `true` and `false`, validates entrance + breathing loop, verifies accent changes recompute the two-color ambient gradient, and checks theme primary button classes.
- **`test_v2_03_onboarding_stage_crash_safety_and_transition`:** Validates 3-stage onboarding transitions (`wizard` -> `get_started` -> `dashboard`), crash recovery before Get Started completion, and `--reset-wizard` behavior.
- **`test_v2_04_extensions_tab_only_ubac_and_authentic_schemas`:** Verifies `list_ubac_extensions()` returns strictly the 10 Ubac-required extensions, installs missing extensions into the sandbox, compiles their GSettings schemas, enumerates authentic schema keys (`Gio.SettingsSchema`), and verifies transactional `set_extension_key` + rollback.
- **`test_v3_01_onboarding_typewriter_fast_sequence_logout_and_no_dashes`:** Verifies zero em/en-dashes in UI code and theme metadata, compact `520x460` non-resizable onboarding popup, sequential fast animation without skipping ticks when pre-applied, typewriter `"Ubac"` header, `SparkLoadingBar`, and `request_session_logout()` hook on Get Started.
- **`test_v3_02_hero_suite_card_and_reset_to_ubuntu_defaults`:** Verifies `get_suite_modification_status()`, full suite apply, and `reset_to_ubuntu_defaults()` restoring Ubuntu schema defaults and removing Ubac user files.
- **`test_v3_03_wallpaper_gallery_groups_repo_folder_fetch_and_slideshow`:** Verifies folder-grouped wallpaper discovery, local folder import (`add_local_wallpaper_group`), local git repo fetch extracting wallpaper folder name (not repo name), and `apply_group_slideshow()` GNOME `<background>` XML generation.
