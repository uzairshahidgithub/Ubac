# Ubac Setup & Developer Guide

This guide covers both installing Ubac on an Ubuntu desktop and building the `.deb` package or running tests from source.

## 1. End-User Setup (Ubuntu 24.04 LTS and Newer)

### Install the Package
1. Download `ubac_1.0.0_amd64.deb` from the [GitHub Releases](https://github.com/uzairshahidgithub/Ubac/releases) page (or build it from source below).
2. Install it using `apt` so all system dependencies resolve automatically:
   ```bash
   sudo apt update
   sudo apt install ./ubac_1.0.0_amd64.deb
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
  build-essential debhelper dh-python dpkg-dev pkg-config imagemagick \
  python3-all python3-gi python3-pil python3-numpy python3-fonttools \
  gir1.2-gtk-4.0 gir1.2-adw-1 gsettings-desktop-schemas dconf-cli \
  libglib2.0-bin pkexec zstd fontconfig \
  libwebkit2gtk-4.1-dev libgtk-3-dev libayatana-appindicator3-dev \
  librsvg2-dev libsoup-3.0-dev libssl-dev
```
You also need **Node.js 20+** and **Rust** (`rustup` / `cargo`) for the desktop shell.

### Install Frontend Dependencies
```bash
cd ubac-app
npm install
```

### Run the Development Environment
Start the sandboxed Python RPC & loopback asset server in one terminal:
```bash
python3 ubac-gui/rpc_bridge.py --http-server --port 47821 --sandbox
```
Start the Vite frontend in a second terminal:
```bash
cd ubac-app
npm run dev
```
Open `http://127.0.0.1:4173` (or the port printed by Vite) to test onboarding (`?view=wizard`), the launch popup (`?view=get_started`), dashboard (`?view=dashboard`), or Storybook (`?view=storybook`).

### Run the Full Native Desktop App Locally
```bash
(cd ubac-app && npm run build)
cargo build --release --manifest-path ubac-app/src-tauri/Cargo.toml
./system-integration/ubac
```
If you prefer the GTK4 fallback interface, launch with:
```bash
UBAC_BACKEND_UI=gtk ./system-integration/ubac
```

---

## 3. Tests & Building the `.deb`

### Automated Backend & Font Tests
```bash
pytest -v tests/test_ubac.py tests/test_rpc_bridge.py
```

### TypeScript, Vite & Playwright UI Tests
```bash
cd ubac-app
npm run build
npx playwright test tests/e2e.spec.ts
```

### Package a Clean `.deb`
From the repository root:
```bash
dpkg-buildpackage -us -uc -b
```
The compiled package is written to `../ubac_1.0.0_amd64.deb` (and you can move or inspect it with `dpkg -I ../ubac_1.0.0_amd64.deb`).

---

## 4. Troubleshooting

* **Blank or black window in VMs or headless Xvfb**: Run `WEBKIT_DISABLE_DMABUF_RENDERER=1 ubac`. Ubac enables this automatically when `DISPLAY` starts with `:99` or when `UBAC_HEADLESS=1` is set.
* **Shell top bar or dock changes do not appear right away**: Wayland loads freshly installed GNOME Shell extensions after signing out and signing back in.
* **Tray icon missing in top bar**: Make sure `gnome-shell-extension-appindicator` (Ubuntu AppIndicators) is enabled in **Desktop Features** or Ubuntu Extensions.
* **Need help?**: Visit [github.com/uzairshahidgithub](https://github.com/uzairshahidgithub), open an issue in [Ubac](https://github.com/uzairshahidgithub/Ubac/issues), or email **iuztech@proton.me**.
