<p align="center">
  <img
    src="docs/ubac-logo.png"
    alt="Ubac Logo"
    width="140"
  />
</p>

<h2 align="center">UBAC: macOS Desktop Experience for Ubuntu</h2>
<p align="center" style="max-width: 780px; margin: 0 auto;">
  A single Debian package that gives <strong>Ubuntu GNOME</strong> (45+ on Wayland) a clean,
  fast <strong>macOS-inspired desktop</strong> with native GTK/Shell theming, a live multi-language
  font studio, extensions, hardware performance profiles, and one-click restore points. Built for
  everyday desktop users and Linux developers without fragile scripts or hidden settings copies.
</p>
<br />

## Key Highlights
* One-click setup wizard with automatic hardware checks and session-safe apply
* Writes directly to GNOME GSettings and dconf so native Settings always stays in sync
* Live preview Typography and Emoji Studio with an all-in-one Ubuntu font compiler for Latin, Urdu (Nastaliq), Arabic, Indic, CJK, and Cyrillic scripts
* Bundled macOS 26 light and dark wallpapers, folder import, and desktop slideshows
* Built-in Desktop Features tab for Dock, Blur, Rounded Corners, Clipboard, and Emoji tools
* Balanced, Maximum Speed, and Minimal profiles that let you undo individual tweaks anytime
* About tab showing Mac-style system specs, GitHub update checks, and developer support links

## What Changed in Ubac 1.0
* Moved the desktop UI to Tauri 2 + React 18 with macOS Human Interface styling, frosted vibrancy, and spring transitions
* Added the Setup Assistant popup followed by automatic logout and a launch welcome screen (`Ubac 1.0` Continue popup)
* Added live preview font and emoji menus so you can see every option rendered before applying system-wide
* Compiled custom per-language font fallbacks into unified `Ubac Sans`, `Ubac Serif`, and `Ubac Mono` system fonts so browsers and desktop apps stay consistent
* Added Clipboard (`gnome-clipboard`) and Emoji (`emoji-copy`) extension controls under Desktop Features
* Added the About tab with processor, memory, GPU, GNOME, and kernel details plus one-click GitHub release checking
* Removed hard-coded em dashes across UI copy and scripts for cleaner readability

## Commands & Shortcuts
| Command / Shortcut | Action |
|---|---|
| `ubac` | Launch Ubac (opens Setup Assistant on first run, or Dashboard afterward) |
| `ubac --wizard` | Open the Setup Assistant popup |
| `ubac --get-started` | Open the `Ubac 1.0` welcome popup |
| `ubac --dashboard` | Open the main settings window |
| `ubac --storybook` | Inspect the UI components and color tokens |
| `ubac --reset-wizard` | Reset first-run markers and start setup again |
| `ubac --self-check` | Print OS, GNOME, theme, icon, wallpaper, and extension status in the terminal |
| `UBAC_BACKEND_UI=gtk ubac` | Launch the fallback GTK4/libadwaita interface |
| `Ctrl+1` .. `Ctrl+6` | Switch between Appearance, Fonts, Features, Speed, Backups, and About |
| `Ctrl+\` | Collapse or expand the left sidebar |

## Installation

### Option 1: Install the `.deb` package (Recommended)
```bash
sudo apt install ./ubac_1.0.0_amd64.deb
```
Open **Ubac** from your Ubuntu application grid, choose **Light** or **Dark**, click **Install Now**, and log back in when prompted.

### Option 2: Build from Source
```bash
git clone https://github.com/uzairshahidgithub/Ubac.git
cd Ubac
dpkg-buildpackage -us -uc -b
sudo apt install ../ubac_1.0.0_amd64.deb
```
Read the [Complete Setup & Build Guide](docs/SETUP.md) for full dependency lists, development servers, test commands, and Wayland tips.

## Compatibility
* Ubuntu 24.04 LTS, 24.10, 25.04, 26.04 LTS+
* GNOME Shell 45 through 50+ (Wayland preferred, X11 supported)
* Intel, AMD, NVIDIA, and VM graphics with automatic low-overhead profile selection
* Writes only to user paths and native GNOME schemas unless you explicitly trigger Polkit system install or removal

## Contributing & Development
Pull requests and bug reports are welcome. These areas currently need the most help:
* **macOS UI & Motion**: Tightening spacing, focus rings, Light/Dark contrast, and responsive layouts under `ubac-app/src/`
* **GNOME Shell Extensions**: Testing Dock, Blur My Shell, Rounded Corners, Clipboard, and Emoji Copy against newer GNOME releases (`ubac-gui/modules/extensions_manager.py`)
* **Fonts & Right-to-Left Scripts**: Refining Urdu Nastaliq, Arabic diacritics, honorific ligatures, and CJK fallback ordering inside `ubac-gui/modules/font_compiler.py`
* **Packaging & Hardware Testing**: Verifying `.deb` installs and graphics acceleration on clean Ubuntu VMs (`debian/` and `tests/`)

Before opening a pull request, run the test suite and frontend build (`docs/SETUP.md` has the exact setup steps):
```bash
pytest -v tests/test_ubac.py tests/test_rpc_bridge.py
(cd ubac-app && npm run build)
```

## [![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE) License
Released under the GNU General Public License v3.0 or later. See [LICENSE](LICENSE) for the full text.

## Author & Support
- [Muhammad Uzair](https://github.com/uzairshahidgithub)

For support or questions, open an issue on [GitHub](https://github.com/uzairshahidgithub/Ubac), visit [github.com/uzairshahidgithub](https://github.com/uzairshahidgithub), or email **iuztech@proton.me**.
