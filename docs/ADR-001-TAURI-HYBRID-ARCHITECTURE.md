# ADR-001: Tauri 2 + React 18 Hybrid Architecture Over Python GNOME Engine

## Status
Accepted (2026-12-25)

## Context
Ubac 1.0 originally shipped a Python 3 + GTK4/libadwaita frontend (`ubac-gui/`) tightly integrated with Ubuntu's authoritative GNOME services (`gsettings`, `dconf`, `org.gnome.Shell.Extensions` D-Bus, Polkit privileged helper, and the multi-script `UnifiedFontCompiler` built on `fontTools`).

For the Apple HIG rebrand, the product requires:
1. Pixel-accurate macOS vibrancy, layered shadows, custom frameless 12px traffic-light window chrome, and spring-physics choreography (`60-120fps`).
2. **True per-option live font and emoji previews inside dropdown menus** (native GTK/HTML `<select>` menus strip per-option `font-family` on Linux WebKitGTK).
3. Interactive WebGL2 `<Heatwave />` shader backdrop and animated `<StarBorder />` `Continue` button on the post-login `Ubac 1.0` popup.
4. Automated visual regression testing (Playwright across Light/Dark, 1x/2x DPI, and `prefers-reduced-motion`) and a live Design System Storybook.
5. Fast startup, low `.deb` footprint, and zero rewrite risk to the proven Urdu/Arabic/Indic/CJK `UnifiedFontCompiler` and atomic restore-point logic.

## Decision
Adopt a **hybrid Tauri 2 (Rust) + React 18/TypeScript UI shell** communicating with the existing Python `UbacController` through a dedicated JSON-RPC + loopback asset-streaming bridge (`ubac-gui/rpc_bridge.py`).

### Key Boundaries
- **Rust (`ubac-app/src-tauri`)**: Owns frameless window management, `glib::set_prgname("ubac")` for Wayland/X11 dock identity, native system tray (`tray-icon` / Ayatana AppIndicator), native file/folder pickers, desktop notifications, CLI flag & URL-scheme forwarding (`--wizard`, `--get-started`, `--storybook`, `ubac://`), and supervising the Python bridge child process.
- **React 18 + Tailwind + Framer Motion + Radix UI + TanStack Virtual (`ubac-app/src`)**: Owns all Apple HIG surfaces, dynamic `@font-face` registry for live menu font previews, draft-then-apply typography editing, and Storybook.
- **Python (`ubac-gui/rpc_bridge.py` + `modules/*.py`)**: Remains the single authoritative backend for GSettings/dconf mutations, restore points, extension schemas, browser font sync, wallpaper fetching, and `UnifiedFontCompiler`. Streams font files & cached thumbnails solely over `127.0.0.1` ephemeral port with strict directory allow-lists.
- **Fallback**: `UBAC_BACKEND_UI=gtk /usr/bin/ubac` continues to launch the intact GTK4/libadwaita shell if a user ever needs a pure-GTK fallback, and all 18 existing `pytest` backend tests remain untouched and green.

## Alternatives Considered
1. **Electron + React**: Rejected due to ~150MB+ Chromium runtime bloat, higher memory footprint, and slower cold start compared to Tauri 2 using Ubuntu's system `libwebkit2gtk-4.1`.
2. **Pure GTK4/libadwaita rewrite**: Rejected because CSS `backdrop-filter` vibrancy, WebGL2 shaders, Framer Motion spring layout animations, Storybook, and Playwright screenshot diffs are far cleaner and faster to iterate in WebKitGTK/React.
3. **Full Rust rewrite of `fontTools` compiler**: Rejected as unnecessary risk; Python `fontTools` handles `CFF -> glyf`, `scale_upem`, `GSUB/GPOS` `LangSys` sanitization, contour emboldening, and Nastaliq optical scaling reliably.

## Consequences & macOS HIG Deviations Documented
- **Window Buttons Order**: Ubac renders traffic-light controls on the top-left (matching macOS HIG and user brief) while preserving standard GNOME window minimize/maximize/fullscreen semantics.
- **Keyboard Shortcuts**: Maps `Ctrl` directly to macOS `⌘` conventions (`Ctrl+1..5` navigation, `Ctrl+Shift+D` Storybook, `Ctrl+\` sidebar toggle, `Esc` dismiss sheet/popover).
- **Packaging**: Architecture changes from `all` to `amd64` (native compiled ELF `/usr/lib/ubac/ubac-desktop`), bundling WebKitGTK 4.1 runtime dependencies in `debian/control`.
