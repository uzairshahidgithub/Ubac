# Ubac 1.0 - Linux Integration & Packaging Checklist

- [x] **Binary & Architecture**: `Architecture: amd64` in `debian/control`; compiled Tauri 2 release ELF installed at `/usr/lib/ubac/ubac-desktop` with thin launcher at `/usr/bin/ubac`.
- [x] **GTK / Wayland Identity**: `glib::set_prgname(Some("ubac"))` and `glib::set_application_name("Ubac")` invoked before GTK initialization; `StartupWMClass=ubac` in `/usr/share/applications/ubac.desktop`.
- [x] **Icons**: Canonical `Ubac Icon.png` processed at build time into `/usr/share/icons/hicolor/{16,24,32,48,64,128,256,512}x.../apps/ubac.png` and `scalable/apps/ubac.png`.
- [x] **Desktop & MIME Associations**: `ubac.desktop` registers `Categories=Settings;DesktopSettings;GTK;`, `MimeType=x-scheme-handler/ubac;application/x-ubac-backup;`, and `desktop-file-validate` passes cleanly.
- [x] **AppStream Metadata**: `/usr/share/metainfo/io.ubac.Desktop.metainfo.xml` validated via `appstreamcli validate --no-net`.
- [x] **Polkit Privilege Separation**: Zero raw `sudo` in GUI or Rust backend; system-wide writes and uninstall use `pkexec` via `/usr/libexec/ubac/ubac-privileged-helper` and `io.ubac.Desktop.policy`.
- [x] **Runtime Dependencies**: `libwebkit2gtk-4.1-0`, `libgtk-3-0t64 | libgtk-3-0`, `libayatana-appindicator3-1`, `python3 (>= 3.10)`, `python3-gi`, `python3-pil`, `python3-numpy`, `gsettings-desktop-schemas`, `dconf-cli`, `fontconfig`, `libglib2.0-bin`, `pkexec | policykit-1`.
- [x] **System Tray & Notifications**: Native Ayatana AppIndicator tray menu (`Open Ubac`, Light/Dark toggle, Speed Profile switch, `Quit`) and `tauri-plugin-notification` desktop notifications.
- [x] **Window Operations (Wayland & X11)**: Custom drag region (`data-tauri-drag-region`), resizable `1080×720` dashboard (`min 760×540`), fixed `680×540` onboarding & `Ubac 1.0` welcome popups, minimize/maximize/fullscreen/close traffic lights.
- [x] **Headless Safety**: Automatic `WEBKIT_DISABLE_DMABUF_RENDERER=1` when running under Xvfb (`DISPLAY=:99` or `UBAC_HEADLESS=1`).
- [x] **Clean Uninstall & Rollback**: `Restore Ubuntu Defaults…` resets GSettings/dconf, disables Ubac extensions, reverts browsers, clears user data, and triggers logout; `apt remove ubac` cleanly removes packaged binaries and assets.
- [ ] **Clean VM Release Gate (Manual)**: Before public release tag, smoke-test `.deb` installation/removal on fresh Ubuntu 22.04 and 24.04 VMs across both X11 and Wayland sessions (this host runs Ubuntu 26.04.1 LTS / Wayland).
