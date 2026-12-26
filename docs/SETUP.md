# Ubac Setup & Developer Guide

This guide covers both installing Ubac on an Ubuntu desktop and building the `.deb` package or running tests from source.

## 1. End-User Setup (Ubuntu 24.04 LTS and Newer)

### Install the Package
1. Download `ubac_1.0.0_all.deb` from the [GitHub Releases](https://github.com/uzairshahidgithub/Ubac/releases) page (or build it from source below).
2. Install it using `apt` so all system dependencies resolve automatically:
   ```bash
   sudo apt update
   sudo apt install ./ubac_1.0.0_all.deb
   ```

### First-Time Setup Flow
1. Open **Ubac** from the Ubuntu application grid (or run `ubac` in a terminal).
2. Pick **Light**, **Dark**, or **Auto**, choose an accent color, and pick a speed profile (**Balanced**, **Fastest**, or **Minimal**).
3. Click **Install Now**. Ubac saves a restore point of your current GNOME desktop before changing any setting.
4. On first setup, Ubac triggers a session logout so newly enabled GNOME Shell extensions load cleanly on Wayland.
5. Sign back in. Ubac opens the `Ubac 1.0` welcome card. Click **Continue** to open your main dashboard.

### Restoring Ubuntu Defaults or Removing Ubac
* To return to stock Ubuntu inside the app: open **Appearance** -> **Remove Ubac & Restore Defaults** (located in the top card). Ubac restores your original theme, icons, extensions, and browser font overrides, then logs out cleanly.
* To uninstall the package completely:
  ```bash
  sudo apt remove ubac
  ```

---

## 2. Developer Setup (Running from Source)

### Install System Dependencies
```bash
sudo apt update
sudo apt install -y \
  build-essential debhelper dh-python dpkg-dev imagemagick \
  python3-all python3-gi python3-pil python3-numpy python3-fonttools \
  gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-gtop-2.0 gsettings-desktop-schemas dconf-cli \
  libglib2.0-bin pkexec zstd fontconfig
```

### Run the Native GTK4 App Locally
```bash
./system-integration/ubac
# Or inspect a specific view directly:
./system-integration/ubac --dashboard
./system-integration/ubac --edit-controls
./system-integration/ubac --about
./system-integration/ubac --wizard
```

---

## 3. Tests & Building the `.deb`

### Automated GTK4, Font & Backend Tests
```bash
pytest -v tests/test_ubac.py tests/test_rpc_bridge.py
```

### Package a Clean `.deb`
From the repository root:
```bash
dpkg-buildpackage -us -uc -b -d
```
The compiled package is written to `../ubac_1.0.0_all.deb` (and you can inspect it with `dpkg -I ../ubac_1.0.0_all.deb` or `sha256sum ../ubac_1.0.0_all.deb`).

---

## 4. Troubleshooting

* **Blank window in headless Xvfb**: Run `GSK_RENDERER=cairo ubac`. Ubac enables this automatically when `DISPLAY` starts with `:99` or when `UBAC_HEADLESS=1` is set.
* **Blur in apps vs IDEs and browsers**: On the **Balanced** profile, Ubac enables `blur-my-shell` application window blur for all desktop apps while excluding IDEs and web browsers (such as Antigravity, VS Code, Cursor, JetBrains, Chrome, Brave, Firefox, and Zen) so editors and browser text stay sharp. Switch to **Fastest / Performance** to disable blur entirely, or customize the exclusion list in **Extensions -> Blur my Shell -> Windows**.
* **Dock blur and rounded edges**: Dock blur is rendered directly by Ubac's custom Ubuntu Dock blur engine (`ubuntu-dock@ubuntu.com/dockBlur.js`) aligned strictly inside the rounded `.dash-background` corners (`blur-my-shell.dash-to-dock` stays disabled to prevent outside-edge blur bleed). Log out and sign back in after upgrading `.deb` packages so GNOME Shell loads the updated Dock extension cleanly.
* **Control Center customization & Separate Notification Layer**: Click **Edit Controls…** at the bottom of GNOME Quick Settings (or run `ubac --edit-controls`) to open **Appearance -> Edit Controls** inside Ubac, reorder or resize Quick Settings controls, add Shortcuts or Installed App Actions, and choose whether the separate **Notification Stack Layer** floats below Control Center or Calendar (up to half-screen height for 4–5 stacks).
* **Shell top bar or dock changes do not appear right away**: Wayland loads freshly installed GNOME Shell extensions after signing out and signing back in.
* **Tray icon missing in top bar**: Make sure `gnome-shell-extension-appindicator` (Ubuntu AppIndicators) is enabled in **Desktop Features** or Ubuntu Extensions.
* **Privileged Actions**: Installing system fonts or applying/removing system-wide Ubac integration prompts once using the native Ubuntu PolicyKit password window.
* **Need help?**: Visit [github.com/uzairshahidgithub](https://github.com/uzairshahidgithub), open an issue in [Ubac](https://github.com/uzairshahidgithub/Ubac/issues), or email **iuztech@proton.me**.
