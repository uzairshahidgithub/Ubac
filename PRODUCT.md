# Ubac 1.0 - Product Brief

## Vision
Ubac turns Ubuntu 24.04 LTS and newer (GNOME Shell 45+, Wayland-first) into a calm, responsive, high-fidelity Apple macOS desktop experience inside a single `.deb` application. A non-technical user opens Ubac, clicks once to set up their Mac-like desktop, logs back in to a crisp `Ubac 1.0` welcome card, and controls appearance, fonts, emojis, desktop features, speed, and backups from one native-feeling interface.

## Target Audience
- Everyday Ubuntu users who love macOS polish, typography, and simplicity without using the terminal or hunting for theme archives.
- Multilingual users (English, Urdu, Arabic, Persian, Indic, CJK, Thai, Hebrew, Cyrillic, Greek, and more) who need crisp unified fonts, real Bold weight, proper spacing, compact honorifics, and expressive color emojis across every app and browser.

## Core Principles
1. **Native Truth, Zero Shadow State**: Every visual change writes directly to authoritative GNOME GSettings/dconf keys (`org.gnome.desktop.interface`, `org.gnome.desktop.background`, `org.gnome.desktop.wm.preferences`, and extension schemas) so GNOME Settings always agrees with Ubac.
2. **Preview Before You Apply**: Inside the Typography & Emoji Studio, every dropdown option renders its own name and demo sample in its actual typeface or emoji face before the user selects it. Selecting updates a live editable demo stage in draft mode; nothing compiles or modifies the OS until the user clicks **Apply Fonts**.
3. **Effortless First-Time Flow**:
   - **Stage 1 (`wizard`)**: One-screen MacBook Setup Assistant (`680×540`) with Light/Dark/Auto mode, accent dots, speed preset, and a single **Set Up My Mac Experience** action. On completion it creates a restore snapshot, applies the suite, persists `wizard-applied.marker`, and triggers automatic GNOME session logout.
   - **Stage 2 (`get_started`)**: Re-opening Ubac after login shows the compact `Ubac 1.0` welcome popup (`680×540`) with interactive `<Heatwave />` backdrop, breathing emblem, staggered **"Ubac"** + **`1.0`** frosted release badge, and `<StarBorder />` **Continue** button. Clicking **Continue** opens Ubac Home (`1080×720`) and closes the popup without logging out.
4. **Atomic, Reversible, Safe**: Every destructive or apply operation creates a content-addressed restore point beforehand. Failed font compilation automatically reverts to the previously working `Ubac Sans` font and explains the recovery path.

## Surface Modes
- **Experience**: First-time Setup Assistant (`wizard`) and post-login `Ubac 1.0` Welcome Popup (`get_started`).
- **Operate**: Main System Settings Dashboard (`dashboard`) covering Appearance, Typography & Emojis, Desktop Features, Speed & Smoothness, and Backups.
- **Read**: Fullscreen Design System Storybook (`--storybook` / `?view=storybook` / `Ctrl+Shift+D`) and Wallpaper Credits popovers.
