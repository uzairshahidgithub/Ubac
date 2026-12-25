# Ubac Technical Specification

**Product:** Ubac (`io.ubac.Desktop`)  
**Target Platform:** Ubuntu 24.04 LTS and newer (GNOME Shell 45–50+, Wayland-first, X11 fallback)  
**Runtime Stack:** Python 3.10+, PyGObject (`python3-gi`), GTK 4.14+, libadwaita 1.5+, `Gio.Settings` / `gsettings`, `dconf`, `Gio.DBusProxy`, Polkit (`pkexec`)  
**Packaging:** Architecture-independent Debian binary package (`ubac_<version>_all.deb`) built via `debhelper-compat (= 13)` and `dh_python3` (`dpkg-buildpackage`)

---

## 1. System Architecture & Design Invariants

Ubac is a single-package native GTK4/libadwaita controller that applies, tunes, and snapshots a macOS-inspired desktop experience on Ubuntu GNOME without maintaining shadow state or running background daemons.

```
ubac/
├── ubac-gui/
│   ├── main.py                  # Adw.Application entry point, CLI flags, CSS bootstrap
│   ├── window.py                # 4-tab Adw.NavigationSplitView dashboard (Appearance, Extensions, Performance, Restore Points)
│   ├── prefs.py                 # Ubac-only operational config (~/.config/ubac/preferences.json)
│   ├── errors.py                # Structured error taxonomy (UBAC-E1xx .. UBAC-E5xx)
│   ├── wizard/
│   │   ├── __init__.py
│   │   ├── get_started.py       # Post-wizard "Get Started" completion screen
│   │   └── wizard_window.py     # 6-page transactional first-run Adw.NavigationView wizard
│   ├── modules/
│   │   ├── __init__.py
│   │   ├── backup.py            # Scoped dconf + content-addressed directory snapshots & pruning
│   │   ├── extensions_manager.py # 10 Ubac-required GNOME Shell extensions & schema controls
│   │   ├── theme_engine.py      # Canonical Ubac GTK/Shell/accent/color-scheme orchestration
│   │   ├── icon_manager.py      # Ubac-Icons-Dark & Ubac-Icons-Light packs + rollback
│   │   ├── wallpaper_manager.py # Repo-only MacOS-26-Gnome wallpapers & async thumbnail pool
│   │   └── performance.py       # Balanced/Performance/Minimal profiles + per-action undo journal
│   └── system/
│       ├── __init__.py
│       ├── gsettings_ctl.py     # Typed Gio.Settings read/write + immediate read-back verification
│       ├── dconf_backup.py      # Scoped dconf dump/load/diff & extension key fallback
│       ├── dbus_theme.py        # org.gnome.Shell & org.gnome.Shell.Extensions D-Bus client
│       ├── sysinfo.py           # OS, GNOME Shell, Wayland/X11, GPU PCI vendor, RAM, extensions probe
│       └── privileged.py        # Async Gio.Subprocess wrapper for pkexec system-scope helper
├── assets/
│   ├── themes/Ubac/             # Staged canonical Ubac GTK3/GTK4/Shell theme
│   ├── icons/                   # Ubac-Icons-Dark, Ubac-Icons-Light, Ubac-Icons-Base, hicolor ubac.png
│   ├── cursors/Ubac-Cursors/    # Staged macOS cursor theme
│   ├── extensions/              # Bundled Ubac-required GNOME Shell extensions + schemas
│   └── wallpapers/macos26/      # Offline MacOS-26-Gnome wallpapers + MANIFEST + CREDITS
├── system-integration/
│   ├── ubac                     # /usr/bin/ubac executable launcher
│   ├── ubac-privileged-helper   # Narrowly scoped root helper invoked exclusively via pkexec
│   ├── ubac.desktop             # Primary Freedesktop application launcher (StartupWMClass=ubac)
│   ├── io.ubac.Desktop.desktop  # DBus-ID desktop alias (NoDisplay=true) for Wayland Dock matching
│   ├── io.ubac.Desktop.metainfo.xml
│   └── io.ubac.Desktop.policy   # Polkit policy definition
└── debian/                      # Debian source & binary packaging metadata
```

### Core Architectural Invariants
1. **Native Truth, Never Parallel Truth:** Ubac stores **zero** appearance state of its own. Every UI widget reflects live values read directly from `Gio.Settings` / `gsettings`. `~/.config/ubac/preferences.json` stores strictly operational preferences (`wizard_completed`, `max_restore_points`, `keep_only_latest_restore_point`, `pair_wallpapers_with_mode`, `use_single_wallpaper_both_modes`, `create_restore_before_next_change`, `watch_external_changes`).
2. **Write -> Sync -> Read-Back Consistency:** Every mutation through `GSettingsController` executes `set_*` -> `Gio.Settings.sync()` -> immediate `get_*` read-back. Any discrepancy raises a non-blocking read-back mismatch warning (`UBAC-E204`) surfaced in the UI banner with a one-click **Re-apply** action.
3. **Failure Isolation:** Appearance layers are isolated (`restore_point` -> `asset_copy` -> `gtk_theme` -> `accent_color` -> `icon_theme` -> `wallpaper` -> `shell_theme`). If GNOME Shell D-Bus theme reload fails or requires Wayland re-login, GTK theme, accent, icon, and wallpaper mutations remain applied and the exact degraded layer is reported. During the first-run **Installer Wizard**, any hard failure in file installation or `gsettings` write aborts and rolls back the entire wizard transaction automatically.
4. **Pull-Based Lifecycle & Strict Resource Budget:** No background daemon runs. External settings watchers are disabled by default; when enabled in Preferences, Ubac attaches event-driven `Gio.Settings.connect("changed", ...)` signals (zero polling). Gallery previews use bounded asynchronous thumbnail caches (`~/.cache/ubac/{wallpapers,icons}/`) and release `Gdk.Texture` references when unmapped (`< 120 MB` RSS, `< 1.5 s` cold start).

---

## 2. Authoritative GSettings, dconf, and D-Bus Contract

| Subsystem | Authority / Interface | Key / Method | Type & Valid Values | GNOME 45–50 Compatibility & Fallback |
|---|---|---|---|---|
| **GTK Theme** | `org.gnome.desktop.interface` | `gtk-theme` | `s` (theme directory name) | Installed to `~/.local/share/themes/<name>` (user scope) before write. |
| **Icon Theme** | `org.gnome.desktop.interface` | `icon-theme` | `s` (`[Icon Theme] Name` from `index.theme`) | Reads internal `Name` from `index.theme`; ensures `~/.local/share/icons/<Name>` resolves cleanly for `GtkIconTheme`. |
| **Cursor Theme** | `org.gnome.desktop.interface` | `cursor-theme` | `s` | Optional preset step; untouched on *Ubac Minimal*. |
| **Color Scheme** | `org.gnome.desktop.interface` | `color-scheme` | `s` enum: `'default'`, `'prefer-dark'`, `'prefer-light'` | Synchronizes paired wallpaper URIs when `pair_wallpapers_with_mode` is enabled. |
| **Accent Color** | `org.gnome.desktop.interface` | `accent-color` | `s` (`blue`, `teal`, `green`, `yellow`, `orange`, `red`, `pink`, `purple`, `slate`, plus Ubuntu `brown`) | **GNOME 47+ / Ubuntu 24.10+:** Native GSettings string-backed enum; Ubac introspects `schema.has_key('accent-color')` and `key.get_range()` dynamically. **GNOME 45/46 fallback:** If schema key is absent or active GTK theme lacks `@accent_bg_color` dynamic accent support, switches `gtk-theme` to matching `<Base>-<Accent>` variant automatically. |
| **Animations** | `org.gnome.desktop.interface` | `enable-animations` | `b` (`true` / `false`) | `true` on *Balanced*, `false` on *Performance*, untouched on *Minimal*. |
| **Window Controls** | `org.gnome.desktop.wm.preferences` | `button-layout` | `s` (`':minimize,maximize,close'`) | Applied on *Balanced*/*Performance*; untouched on *Minimal*. |
| **Wallpaper (Light)** | `org.gnome.desktop.background` | `picture-uri` | `s` (`'file:///abs/path'`) | Always written as RFC 8089 `file://` URI (`GLib.filename_to_uri`). |
| **Wallpaper (Dark)** | `org.gnome.desktop.background` | `picture-uri-dark` | `s` (`'file:///abs/path'`) | Receives dark pair URI or identical single-image URI. Immediate reflection in GNOME Settings. |
| **Wallpaper Style** | `org.gnome.desktop.background` | `picture-options` | `s` enum (`'zoom'`, `'scaled'`, `'stretched'`, `'centered'`, `'spanned'`, `'wallpaper'`, `'none'`) | Read and mutated directly via `org.gnome.desktop.background`. |
| **Shell Theme Key** | `org.gnome.shell.extensions.user-theme` | `name` | `s` (theme name) | Loaded via system `Gio.SettingsSchemaSource` or extension-local `schemas/`; falls back to `dconf write /org/gnome/shell/extensions/user-theme/name`. |
| **Extension Mgmt** | D-Bus `org.gnome.Shell.Extensions` (`/org/gnome/Shell/Extensions`) | `ListExtensions()`, `GetExtensionInfo(s)`, `EnableExtension(s)`, `DisableExtension(s)`, `ReloadExtension(s)` | Session bus D-Bus calls | Fallback when headless/D-Bus unavailable: mutates `org.gnome.shell` `enabled-extensions` (`as`) and `disabled-extensions` (`as`). |
| **Shell Theme Reload** | D-Bus `org.gnome.Shell` (`/org/gnome/Shell`) | `Eval("Main.loadTheme();")` -> `(b, s)` | Session bus D-Bus call | **Important GNOME 45–50 Security Constraint:** Upstream GNOME Shell disables `Eval` (`unsafe_mode = false`) by default, returning `(false, '')`. However, when `user-theme@gnome-shell-extensions.gcampax.github.com` is active in-session, mutating `org.gnome.shell.extensions.user-theme` `name` triggers the extension's internal GSettings `changed::name` listener, which executes `Main.setThemeStylesheet()` and `Main.loadTheme()` inside GNOME Shell without `unsafe_mode`. Ubac writes the key, calls `Eval("Main.loadTheme();")`, verifies extension active state via `GetExtensionInfo`, and if D-Bus is unreachable or the extension requires Wayland session initialization, informs the user that a re-login may be required while keeping GTK/icon changes applied. |
| **Blur Tuning** | `org.gnome.shell.extensions.blur-my-shell` | `sigma`, `brightness`, `power-saver` | `i`, `d`, `b` (plus `/org/gnome/shell/extensions/blur-my-shell/` dconf keys) | *Performance* disables `blur-my-shell@aunetx`; "Reduce blur radius" sets `sigma = 4`, `power-saver = true`. |
| **Scoped Backups** | `dconf` CLI | `dconf dump` / `dconf load` | `/org/gnome/desktop/interface/`, `/org/gnome/desktop/background/`, `/org/gnome/shell/` | Captured atomically before every wizard run, theme/icon/wallpaper transaction, or manual snapshot. |
| **Privileged Install** | Polkit + `pkexec` | `/usr/libexec/ubac/ubac-privileged-helper` | Polkit action `io.ubac.Desktop.install-system-asset` | Only invoked if user explicitly selects system-wide installation into `/usr/share/themes` or `/usr/share/icons`. |

---

## 3. Restore Point Data Model & Pruning Rules

Restore points reside under `~/.local/share/ubac/restore-points/<point_id>/`, backed by a deduplicated Content-Addressed Store (CAS) at `~/.local/share/ubac/cas/<sha256>.tar.zst` (falling back to `.tar.gz` only if `zstd` is unavailable).

### Directory Structure
```
~/.local/share/ubac/
├── cas/
│   └── <sha256>.tar.zst              # Deduplicated directory trees (themes/icons replaced)
├── restore-points/
│   └── 20261208T032500Z-a1b2c3d4/
│       ├── manifest.json             # Metadata, key diffs, icon history, CAS pointers
│       └── dconf/
│           ├── interface.dconf       # dconf dump /org/gnome/desktop/interface/
│           ├── background.dconf      # dconf dump /org/gnome/desktop/background/
│           └── shell.dconf           # dconf dump /org/gnome/desktop/shell/
└── performance-journal.json          # Per-lever reversible history for Performance module
```

### `manifest.json` Schema (Version 1)
```json
{
  "schema_version": 1,
  "id": "20261208T032500Z-a1b2c3d4",
  "created_at": "2026-12-08T03:25:00.124891+00:00",
  "trigger": "icon",
  "description": "Switch icon theme to Ubac-Icons-Dark",
  "pinned": false,
  "dconf_dumps": {
    "/org/gnome/desktop/interface/": "dconf/interface.dconf",
    "/org/gnome/desktop/background/": "dconf/background.dconf",
    "/org/gnome/shell/": "dconf/shell.dconf"
  },
  "keys_before": {
    "org.gnome.desktop.interface:icon-theme": "Yaru"
  },
  "keys_after": {
    "org.gnome.desktop.interface:icon-theme": "Ubac-Icons-Dark"
  },
  "changed_keys_summary": [
    "org.gnome.desktop.interface icon-theme: 'Yaru' -> 'Ubac-Icons-Dark'"
  ],
  "icon_state": {
    "previous_icon_theme": "Yaru",
    "previous_icon_dir": "/usr/share/icons/Yaru"
  },
  "directories": [
    {
      "role": "icons",
      "name": "Ubac-Icons-Dark",
      "original_path": "/home/user/.local/share/icons/Ubac-Icons-Dark",
      "existed_before": true,
      "cas_sha256": "",
      "cas_archive": ""
    }
  ]
}
```

### Retention, Pruning, Rollback, and Portable Archives
1. **Atomic Creation:** Snapshots are written to a staging directory `.tmp-<uuid>`, flushed, and atomically renamed into `restore-points/<point_id>/`.
2. **Pruning Policy:** Pruning executes **only after** a new restore point is durably committed. Points with `"pinned": true` are **never** pruned. Among unpinned points sorted by `created_at` descending:
   - Default mode retains the latest `N` unpinned restore points (`max_restore_points = 5`, configurable `1..50`).
   - When *"Keep only the latest restore point"* is enabled in Preferences, retains `1` unpinned restore point.
   - Orphaned CAS blobs unreferenced by any surviving `manifest.json` are garbage-collected after manifest deletion.
3. **Missing Directory Recovery:** During restore, if a recorded directory existed prior to modification (`existed_before: true`), Ubac restores it from CAS (or verifies `original_path` for read-only `/usr/share/*` paths). If neither CAS nor `original_path` exists, Ubac raises `MissingDirectoryWarning` (`UBAC-E403`), allowing the user to confirm **"Restore GSettings Keys Only"**.
4. **`.tar.zst` Export / Import:** Export bundles `manifest.json`, `dconf/*.dconf`, and any referenced CAS archives into a single zstd-compressed tarball. Import inspects every tar header prior to extraction—rejecting absolute paths, `..` traversal, symlink/hardlink escapes, unknown `schema_version`, or missing dconf dumps (`UBAC-E405`).

---

## 4. Error Code Taxonomy

| Code | Layer | Meaning & Recovery |
|---|---|---|
| `UBAC-E101` | System Check | Required GSettings schema (`org.gnome.desktop.interface` / `background`) missing. |
| `UBAC-E201` | GSettings | Schema or key missing on target GNOME version. |
| `UBAC-E202` | GSettings | Value rejected by schema range/type check. |
| `UBAC-E203` | GSettings | Write operation failed (`Gio.Settings` / `gsettings` non-zero exit). Triggers wizard rollback. |
| `UBAC-E204` | GSettings | Post-write read-back mismatch (e.g., locked dconf policy or memory backend). Surfaces **Re-apply** banner. |
| `UBAC-E301` | Assets / Icons | Invalid icon theme folder (missing `index.theme`, missing `Name`, or missing `places/` & `apps/`). |
| `UBAC-E302` | Assets / Wallpaper | Unsupported image format or unreadable file (accepted: PNG, JPEG, WebP). |
| `UBAC-E303` | Privileged Helper | `pkexec` authorization cancelled or helper failed. User-scope path unaffected. |
| `UBAC-E401` | Backup / Dconf | `dconf dump` or `dconf load` failed; transaction aborted before mutating live desktop. |
| `UBAC-E403` | Restore | Recorded asset directory no longer exists; offers GSettings-only restore fallback. |
| `UBAC-E405` | Archive Import | Corrupt or unsafe `.tar.zst` restore archive rejected before extraction. |
| `UBAC-E501` | Shell D-Bus | `org.gnome.Shell` unreachable or shell theme requires Wayland logout/login (isolated warning). |

---

## 5. Focused Ubac Experience & Extensions Architecture

1. **Canonical Application Icon & Wayland Dock Integration (`ubac`):** `Ubac Icon.png` is preserved verbatim (or transparency-padded without scaling) into `assets/icons/ubac.png`. `debian/rules` generates `16, 24, 32, 48, 64, 128, 256, 512` px and `scalable/apps/ubac.png` under `/usr/share/icons/hicolor/`, with runtime `~/.local/share/icons/hicolor/` fallback (`ensure_user_hicolor_icons()`). `ubac-gui/main.py` sets `GLib.set_prgname("ubac")` alongside `APPLICATION_ID = "io.ubac.Desktop"`, and packages both `ubac.desktop` and `io.ubac.Desktop.desktop` (`NoDisplay=true`, `Icon=ubac`, `StartupWMClass=ubac`).
2. **Compact Non-Resizable Onboarding & Get Started Auto-Logout (`wizard/wizard_window.py`, `wizard/get_started.py`, `system/session_ctl.py`):**
   - `UbacWizardWindow` (`520x460`, `resizable=False`) presents a blurred upper cover with a clickable top-left `ubac.png` logo, typewriter `"Ubac"` wordmark, and an unnumbered `BlueCircleTickWidget` checklist paired with an unblurred footer containing right-aligned semi-bold status/percentage text and the bottom `SparkLoadingBar`. Runs a fast sequential animation when Ubac is already installed (never skipping items).
   - Crossfades into `GetStartedScreen`, where clicking **Get Started** marks onboarding complete and invokes `request_session_logout()` (`org.gnome.SessionManager.Logout(1)`).
3. **Hero Suite Card, Reset-to-Ubuntu Flow & Responsive Split View (`window.py`, `controller.py`, `widgets/status_widgets.py`):**
   - **Hero Suite Card:** At the top of **Appearance**, displays the `Ubac macOS Experience` square card with a medium-font `BlueCircleTickWidget` modification list, solid **Applied** status pill, **Apply Ubac / Reapply** action, and **Remove** flow (`pkexec` `--action schedule-uninstall` -> `reset_to_ubuntu_defaults()` -> `request_session_logout()`).
   - **Folder-Grouped Wallpaper Gallery:** Two-level `Adw.NavigationView` inside **Appearance** (`Open Wallpaper Gallery`) organizing collections strictly by folder name (`Add Wallpaper Group`, `Add Repo` fetching wallpaper folders by folder name, plus per-folder `Credits` and `Apply All` native GNOME XML slideshow inside opened folders).
   - **Flexible Window & Animated Sidebar Toggle:** Uses `Adw.OverlaySplitView` (`min_sidebar_width=180`) with a custom top-left `AnimatedSidebarIcon` button that morphs and bounces on press.
4. **Dedicated `Extensions` Tab (`modules/extensions_manager.py`):**
   - Manages strictly the 10 extensions bundled and required by Ubac (`user-theme`, `ubuntu-dock`, `blur-my-shell`, `global-menu`, `kiwimenu`, `just-perfection-desktop`, `ripple`, `grid-desktop`, `notification-banner-re-reloaded`, `ubuntu-appindicators`).
   - Discovers each extension's real `Gio.SettingsSchema` keys at runtime (`b`, `i`, `d`, `s`, `as`) for authentic toggle/spin/entry controls plus native Preferences launch via `org.gnome.Shell.Extensions.OpenExtensionPrefs`, without custom fake presets or `Gtk.MediaFile` widgets.

