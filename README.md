<p align="center">
  <img
    src="docs/ubac-logo.png"
    alt="Ubac Logo"
    width="140"
  />
</p>

<h2 align="center">UBAC: macOS Desktop Experience for Ubuntu</h2>
<p align="center" style="max-width: 780px; margin: 0 auto;">
  A single architecture-independent Debian package that gives <strong>Ubuntu GNOME</strong> (45+ on Wayland) a clean,
  fast <strong>macOS-inspired desktop</strong> built natively in Python 3, GTK4, and libadwaita with GTK/Shell theming,
  live font and emoji previews, extensions, performance profiles, and restore points.
</p>
<br />

## Key Highlights
* One-click setup wizard with automatic hardware checks, Apply/Reapply progress screen, session-safe logout, and `Ubac 1.0` Heatwave + StarBorder welcome screen
* Writes directly to GNOME GSettings and dconf so native Settings always stays in sync
* Live preview Typography and Emoji Studio with an all-in-one Ubuntu font compiler for Latin, Urdu (Nastaliq), Arabic, Indic, CJK, and Cyrillic scripts
* Bundled macOS 26 light and dark wallpapers, folder import, GitHub folder fetching, and desktop slideshows
* Built-in **Ubac Control Center** (`ubac-control-center@ubac.app`) modifying native GNOME Quick Settings with Apple SF Crescent Moon Focus state, live Edit Controls workspace inside Appearance (`ubac --edit-controls` supporting Drag-to-Reorder, `1×`/`2×` tiles, Shortcuts, App Actions, and System Commands), and a **Separate Notification Stack Layer** that floats below Control Center or Calendar and expands up to half the screen for 4 to 5 stacked cards
* Built-in Extensions tab for 10 curated GNOME 45–50+ modules: Ubuntu Dock (macOS 26 floating glass with dedicated per-corner SDF backdrop blur, auto-hide, and fixed active app dots), Ubac Control Center, Logo Menu, Blur My Shell, Kiwi, Clipboard Indicator, System Monitor, User Themes, AppIndicators, and Emoji Copy
* Blurred GDM3 lock screen (`gdm3theme-blur`) with icon-only Ubac branding plus frosted Liquid Glass Light/Dark Quick Settings, Panel, and application window blur (enabled for all desktop apps with automatic exclusions for IDEs and web browsers)
* Styled native GTK4 GNOME Files (`Nautilus`), Terminal (`Ptyxis`), and `Text Editor` with the macOS 26 Tahoe Light/Dark skin and matching `Ubac-Icons-Light` / `Ubac-Icons-Dark` icon packs
* Live Icon Analyzer with `macosicons.com` API lookup alongside Polkit-protected system-wide font and asset installation
* Balanced, Maximum Speed, and Minimal profiles with optional compressed swap (`zram`), `earlyoom`, and `vm.swappiness` memory tuning
* About tab showing Mac-style system specs, GitHub release update checks, and developer support links

## What Changed in Ubac 1.0
* Redesigned native GTK4 + libadwaita desktop UI with macOS System Settings squircle navigation, visual Light/Dark/Auto mode cards, Light & Dark Dock icon packs, and frosted glass suite controls
* Added the MacBook-style Setup Assistant popup followed by automatic logout and the `Ubac 1.0` Heatwave + StarBorder welcome screen
* Replaced heavy third-party dock/CC shells with custom macOS 26 floating glass styling, fullscreen intellihide, and self-contained Dual-Kawase SDF rounded dock blur (`ubuntu-dock@ubuntu.com/dockBlur.js`) locked directly to `.dash-background` corners while disabling Blur my Shell's overall dock wrapper blur to eliminate outside-edge blur bleed
* Enabled per-window application frosted glass blur (`blur-my-shell.applications`) for all desktop apps while automatically blacklisting IDEs and web browsers for crisp coding and web browsing performance
* Built icon-only Ubac GDM3 lockscreen themes on `gdm3theme-blur` with blurred desktop wallpaper backdrops
* Upgraded Font Library & Picker with live upright Pango typography and emoji specimen previews across world scripts
* Compiled custom per-language font fallbacks into unified `Ubac Sans`, `Ubac Serif`, and `Ubac Mono` system fonts so browsers and desktop apps stay consistent
* Updated Extensions with 10 curated GNOME 45–50+ modules: Ubuntu Dock (macOS 26), Ubac Control Center, Logo Menu, Blur My Shell, Kiwi, Clipboard Indicator, official GNOME System Monitor, User Themes, AppIndicators, and Emoji Copy
* Added Control Center studio inside **Appearance** (macOS-style drag reordering, hover remove, width toggles, custom Shortcuts & App Actions) plus a separate Light/Dark frosted **Notification Stack Layer** below Control Center or Calendar and fixed Ubuntu Dock active-app dot persistence across Do Not Disturb toggles
* Styled native GTK4 GNOME Files, Terminal (Ptyxis), and Text Editor with frosted macOS 26 Tahoe Light/Dark visuals
* Eliminated embedded web views and localhost ports so Ubac launches strictly as a native GNOME desktop app

## Commands & Shortcuts
| Command / Shortcut | Action |
|---|---|
| `ubac` | Launch Ubac (opens Setup Assistant on first run, or Dashboard afterward) |
| `ubac --wizard` | Open the Setup Assistant popup |
| `ubac --get-started` | Open the `Ubac 1.0` welcome popup |
| `ubac --dashboard` | Open the main settings window |
| `ubac --edit-controls` | Jump directly to Appearance -> Edit Controls |
| `ubac --about` | Open the About hardware & support view |
| `ubac --reset-wizard` | Reset first-run markers and start setup again |
| `ubac --self-check` | Print OS, GNOME, theme, icon, wallpaper, and extension status in the terminal |
| `Ctrl+1` .. `Ctrl+6` | Switch between Appearance, Fonts & Emojis, Extensions, Performance, Restore Points, and About |
| `Ctrl+\` | Collapse or expand the left sidebar |

## Installation

### Option 1: Install the `.deb` package (Recommended)
Download `ubac_1.0.0_all.deb` from [Ubac Releases](https://github.com/uzairshahidgithub/Ubac/releases), then run:
```bash
sudo apt install ./ubac_1.0.0_all.deb
```
Open **Ubac** from your Ubuntu application grid, choose **Light** or **Dark**, click **Install Now**, and log back in when prompted.

### Option 2: Build from Source
```bash
git clone https://github.com/uzairshahidgithub/Ubac.git
cd Ubac
dpkg-buildpackage -us -uc -b -d
sudo apt install ../ubac_1.0.0_all.deb
```
Read the [Complete Setup & Build Guide](docs/SETUP.md) for full dependency lists, development servers, test commands, and Wayland tips.

## Compatibility
* Ubuntu 24.04 LTS, 24.10, 25.04, 26.04 LTS+
* GNOME Shell 45 through 50+ (Wayland preferred, X11 supported)
* Intel, AMD, NVIDIA, and VM graphics with automatic low-overhead profile selection
* Writes only to user paths and native GNOME schemas unless you explicitly trigger Polkit system install or removal

## Contributing & Development
Pull requests and bug reports are welcome. These areas currently need the most help:
* **Native GTK4 UI & Motion**: Tightening libadwaita cards, Cairo animations, focus rings, and Light/Dark contrast under `ubac-gui/` (`views/`, `widgets/`, `wizard/`, `style.css`)
* **GNOME Shell Extensions**: Testing Ubuntu Dock (macOS 26), Ubac Control Center, Logo Menu, Blur My Shell, Kiwi, Clipboard Indicator, System Monitor, User Themes, AppIndicators, and Emoji Copy against newer GNOME releases (`ubac-gui/modules/extensions_manager.py`)
* **Fonts & Right-to-Left Scripts**: Refining Urdu Nastaliq, Arabic diacritics, honorific ligatures, and CJK fallback ordering inside `ubac-gui/modules/font_compiler.py`
* **Packaging & Hardware Testing**: Verifying `.deb` installs and graphics acceleration on clean Ubuntu VMs (`debian/` and `tests/`)

Before opening a pull request, run the full GTK4 & backend test suite (`docs/SETUP.md` has the exact setup steps):
```bash
pytest -v tests/test_ubac.py tests/test_rpc_bridge.py
```

## [![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE) License
Released under the GNU General Public License v3.0 or later. See [LICENSE](LICENSE) for the full text.

## Author & Support
- [Muhammad Uzair](https://github.com/uzairshahidgithub)

For support or questions, open an issue on [GitHub](https://github.com/uzairshahidgithub/Ubac), visit [github.com/uzairshahidgithub](https://github.com/uzairshahidgithub), or email **iuztech@proton.me**.
