# Ubac — Ubuntu 26.04 + macOS-style GNOME desktop

> **Generated:** 2026-12-08
> **Host:** `uzairserver` (Intel i5-8365U, Intel UHD 620, 1920×1080)
> **Scope:** current live stack + complete setup history.
> **Authority:** values below were read live from `gsettings`/`dconf`/files on 2026-12-08.
> Where a live value differs from the historical log, the live value is documented and the
> difference is noted. Full change log: `~/desktop-stack-backup/20261207-033615/REPORT.md`
> (791 lines, sections 1–19).

---

## 1. System baseline

| Item | Value |
|---|---|
| OS | Ubuntu 26.04.1 LTS “Resolute Raccoon” |
| `VERSION_ID` / codename | `26.04` / `resolute` |
| Kernel | `7.0.0-44-generic` (x86_64) |
| Desktop | GNOME Shell **50.1** |
| Session | **Wayland** (`XDG_SESSION_TYPE=wayland`) |
| Desktop ID | `ubuntu:GNOME` (Ubuntu session) |
| Login shell | `/usr/bin/zsh` (zsh 5.9) |
| Other shell | bash 5.3.9 |
| CPU | Intel Core i5-8365U, 8 threads |
| GPU | Intel UHD Graphics 620 (WhiskeyLake-U GT2) |
| Display | `eDP-1` 1920×1080 (primary), external `HDMI-1` available |
| Scale | 1.0, text scaling 1.0 |

Package notes: no `sudo` was ever available (`SUDO_PASS` never present). All work is
`$HOME`-only. Flatpak and Snap are present:

- Flatpak apps: `com.github.wwmm.easyeffects`, `com.usebottles.bottles`
- Snap apps include: Firefox, Chromium, Brave, Discord, VS Code, Docker, etc.

---

## 2. Current desktop appearance (live)

| Setting | Value |
|---|---|
| Theme (metatheme) | **`Ubac`** (applied 2026-12-08) |
| GTK / application part | MacTahoe-Dark-alt (merged into `Ubac`) |
| GNOME Shell part | WhiteSur-Dark stock (merged into `Ubac`) |
| Icon theme | `MacOS-Like-Dark` |
| Cursor theme | `MacTahoe-dark` |
| UI font | `SF Pro Display 11` |
| Document font | `SF Pro Text 11` |
| Monospace font | `Ubuntu Sans Mono 11` |
| Accent colour | `blue` (the MacOS-26-Gnome preset used `pink`; changed afterwards) |
| Colour scheme | `prefer-dark` |
| Wallpaper | `~/.local/share/backgrounds/MacBook-Pro.jpg` (light + dark) |
| Window buttons | `:minimize,maximize,close` (left-of-title macOS order) |
| Clock | `12h` |
| Animations | enabled |

> **Current theme:** the single metatheme **`Ubac`** is active. Its GTK 3/4 part
> comes from **MacTahoe-Dark-alt**; its shell part (panel, control centre, popups)
> comes from stock **WhiteSur-Dark**. The source themes remain installed, but both
> `gtk-theme` and the user shell theme point at `Ubac`.

---

## 3. Installed themes, icons, cursors

### `~/.themes`
```
GNOMEGlass                 GNOMEGlass-Dark
MacTahoe-Dark              MacTahoe-Dark-alt
Tahoe-Dark.broken.20261014-021457
Ubac
WhiteSur-Dark              WhiteSur-Dark-Custom
macOS-Catalina-Dark-1.0-dark
```

### `~/.local/share/themes`
```
MacTahoe-Dark              MacTahoe-Dark-Custom      MacTahoe-Dark-alt
Orchis-Dark                Orchis-Dark-Compact       Orchis-Dark-Compact-hdpi
Orchis-Dark-Compact-xhdpi  Orchis-Dark-hdpi          Orchis-Dark-xhdpi
Orchis-Light               Orchis-Light-Compact      Orchis-Light-Compact-hdpi
Orchis-Light-Compact-xhdpi Orchis-Light-hdpi         Orchis-Light-xhdpi
Ubac                       WhiteSur-Dark
```

### Icons / cursors (`~/.local/share/icons`)
```
Fluent, Fluent-dark, Fluent-light
GNOMEGlass-Cursors
MacOS-26-Glass-Clear
MacOS-Like-Dark
MacTahoe, MacTahoe-dark
McMojave-circle, McMojave-circle-dark, McMojave-circle-light
Moga-Dark
Papirus
Tela, Tela-dark, Tela-light
```
Plus individual app SVG icons (Firefox, Liner, Motrix, Obsidian).

### Source checkouts kept
```
~/src/MacOS-26-Gnome        (macOS 26 "Liquid Glass" for Ubuntu GNOME)
~/src/Orchis-theme
~/src/Tela-icon-theme
```

---

## 4. GNOME extensions

### 4.1 Enabled (live)

| Extension | Version | Role |
|---|---|---|
| `user-theme@gnome-shell-extensions.gcampax.github.com` | 50.4 (79) | Load `~/.themes` shell theme |
| `blur-my-shell@aunetx` | 78 | Live (non-static) blur for panel/dock/popups/windows |
| `ubuntu-dock@ubuntu.com` | 105 | Bottom dock (Ubuntu Dock / Dash to Dock fork) |
| `ubuntu-appindicators@ubuntu.com` | — | Tray / status icons (Ubuntu fork) |
| `snapd-prompting@canonical.com` | — | Snap permission prompts |
| `snapd-search-provider@canonical.com` | — | Snap search provider |
| `ripple@nick-redwill` | 0.3.0 (4) | Ripple animations (popup / wallpaper / lockscreen) |
| `kiwimenu@kemma` | 1.6.8 (36) | macOS-style application menu |
| `notification-banner-re-reloaded@chrhuang` | 2 | Reworked notification banners |
| `grid-desktop@pelach.github.com` | 24 | Desktop icons + widgets grid |
| `global-menu@unmade.space` | 1.1.4 (5) | macOS global menu bar (app menu in top panel) |
| `just-perfection-desktop@just-perfection` | 37 | Panel / overview behaviour tweaks |

### 4.2 Installed but disabled / inactive

Disabled via `org.gnome.shell disabled-extensions` (files kept):

```
tiling-assistant@ubuntu.com            dash-to-dock@micxgx.gmail.com
cupertino-dock-lite@rinzler69-wastaken.github.com
macos-dock@vinnytherobot.github.io     rounded-window-corners@fxgn
org.waywallen.gnome@waywallen.io       fildemGMenu@gonza.com
logomenu@aryan_k                      ding@rastersoft.com
liquid-glass@thinkingcoding1231.gmail.com
appindicatorsupport@rgcjonas.gmail.com web-search-provider@ubuntu.com
gnomeglass-lockscreen@gnomeglass       globalmenu@ShiroOSL.github.io
wack-lockscreen-clock@rinzler69-wastaken.github.com
compiz-alike-magic-lamp-effect@hermes83.github.com
compiz-windows-effect@hermes83.github.com
```

Installed but `INITIALIZED` / `INACTIVE` (not in the enabled list):

```
gnome-clipboard@b00f.github.io   BinaryClock@zdyb.tk
updateindicator@aegirxx.googlemail.com
emoji-copy@felipeftn             silver-dock@simonlinuxcraft.github.io
copyous@boerdereinar.dev         dash2dock-lite@icedman.github.com
burn-my-windows@schneegans.github.com
disable-unredirect@exeos         liquidglass-widgets@local
rounded-windows@marcosgt.github.io
spotlight@nin                     ding@rastersoft.com
tiling-assistant@ubuntu.com
```

### 4.3 Known issues / why some stay disabled

| Extension | Reason |
|---|---|
| `appindicatorsupport@rgcjonas.gmail.com` | `TypeError: … "nameAcquired", this._watchDog is null` — upstream bug; `ubuntu-appindicators` provides the same feature and is active |
| `web-search-provider@ubuntu.com` | `TypeError: GLib.Error.matches: At least 2 arguments required` in `extension.js:44`; search works without it |
| `dash-to-dock@micxgx.gmail.com` | Deliberately replaced by `ubuntu-dock@ubuntu.com` |
| `gnomeglass-lockscreen@gnomeglass` | Installed but disabled, so the lock screen keeps the WhiteSur look |
| `globalmenu@ShiroOSL.github.io` | Superseded by `global-menu@unmade.space` |
| `compiz-*` effects | GPU/eyecandy; disabled for stability/performance |

### 4.4 Install locations

```
~/.local/share/gnome-shell/extensions/<uuid>/     user extensions
/usr/share/gnome-shell/extensions/<uuid>/         system extensions (Ubuntu)
```

---

## 5. Extension configuration (live dconf)

### 5.1 Blur my Shell — `/org/gnome/shell/extensions/blur-my-shell`

Global:
```
brightness      0.6
sigma           5
power-saver     true      (blur pauses only when OS power profile = Power Saver)
debug           false
settings-version 10
```

Stored pipelines (no Liquid Glass / refraction / shader pipelines):

| Pipeline | Effects |
|---|---|
| `pipeline_default` | `dual_kawase_blur`, radius 30, brightness 0.6 |
| `pipeline_default_light` | `dual_kawase_blur` radius 30 brightness 1.0 + white `color` 50 % |
| `pipeline_panel` | `dual_kawase_blur`, radius 30, brightness 1.0 (no darkening) |

Per-component:

| Component | blur | static | pipeline | notes |
|---|---|---|---|---|
| `panel` | true | **false** | `pipeline_panel` | corner-radius 14, override-background true, override-background-dynamically false, brightness 1.0, rounded-corners 0, force-light-text false, gradient false, match-theme-in-overview false |
| `dash-to-dock` | true | **false** | `pipeline_default` | override-background true, style-dash-to-dock 3, sigma 5, unblur-in-overview false |
| `popup` | true | **false** | `pipeline_default` | blur-quick-settings / blur-notifications / blur-calendar true, screenshot-corner-radius 36, sigma 5 |
| `applications` | true | **false** | `pipeline_panel` | enable-all true, blacklist `['brave']`, opacity **240**, dynamic-opacity false, corner-radius 15, rounded-corners 0, corner-when-maximized false, unblur-when-fullscreen true, blur-on-overview false, blur-menus false |
| `overview` | true | — | `pipeline_default` | workspace-corner-radius 50 |
| `appfolder` | true | — | `pipeline_default` | — |
| `lockscreen` | true | — | `pipeline_default` | no `static-blur` key; wallpaper blur only |
| `window-list` | false | — | `pipeline_default` | — |
| `coverflow-alt-tab` | false | — | `pipeline_default` | — |
| `screenshot` | false | — | `pipeline_default` | — |

Key semantics (learned during setup):

- `static-blur = true` blurs a `Meta.BackgroundGroup` of the **wallpaper** (blur never sees windows).
- `static-blur = false` uses `DynamicPipeline` + `BackdropCaptureEffect` to sample the **live framebuffer**.
- Current stack: **everything visible is live (`static-blur=false`)**.
- `applications/opacity 255` = fully opaque (blur visible only through theme alpha);
  `240` ≈ 94 % opaque (subtle frosted); lower = more see-through.
- `applications/enable-all=true` means every window is tracked; `blacklist=['brave']` excludes Brave.

### 5.2 Ripple — `/org/gnome/shell/extensions/ripple`

```
popup-enabled        true    popup-effects       ['iris']       popup-duration        300
wallpaper-enabled    true    wallpaper-effects   ['glitch']     wallpaper-duration    900
lockscreen-enabled   true    lockscreen-effects  ['zoom blur']  lockscreen-duration   900
lockscreen-animate-unlock true
wallpaper-animate-new      true
general-disable-on-battery true
```

> Historical: the first configuration pinned the signature `ripple` effect on all three
> targets (section 12 of the report). The current values (`iris` / `glitch` / `zoom blur`)
> were chosen afterwards. An **empty** effect list means “random effect”.

### 5.3 Ubuntu Dock — `/org/gnome/shell/extensions/dash-to-dock`

```
dock-position              BOTTOM
dash-max-icon-size         61
icon-size-fixed            true
always-center-icons        true
dock-fixed                 false
extend-height              false
height-fraction            0.88
intellihide                true
intellihide-mode           ALL_WINDOWS
autohide-in-fullscreen     true
multi-monitor              false
preferred-monitor          -2
preferred-monitor-by-connector  eDP-1
click-action               focus-or-appspread
scroll-action              switch-workspace
running-indicator-style    DOTS
show-favorites             true
show-running               true
show-mounts                true
show-mounts-network        true
show-mounts-only-mounted   true
show-trash                 true
show-show-apps-button      false
show-apps-at-top           false
apply-custom-theme         false
custom-theme-shrink        true
background-color           rgb(36,31,49)
background-opacity         0.80
custom-background-color    false
transparency-mode          DEFAULT
preview-size-scale         0.03
```

### 5.4 Just Perfection — `/org/gnome/shell/extensions/just-perfection`

```
activities-button               false
clock-menu-position             1
clock-menu-position-offset      9
panel-size                      0
panel-icon-size                 0
panel-button-padding-size       1
panel-indicator-padding-size    4
controls-manager-spacing-size   0
workspace-background-corner-size 0
keyboard-layout                 true
accent-color-icon               false
invert-calendar-column-items    false
```

### 5.5 Global Menu — `/org/gnome/shell/extensions/global-menu`

```
blur-popups               false
bold-app-name             true
enable-fallback-menu      true
hide-app-name             false
hide-workspace-indicator  true
```

### 5.6 Kiwi Menu — `/org/gnome/shell/extensions/kiwimenu`

```
custom-menu-enabled  false
icon                 8
macos-accelerators   false
```

### 5.7 Grid Desktop — `/org/gnome/shell/extensions/grid-desktop`

```
show-desktop-icons          true
show-grid                   false
desktop-icons-direction     vertical
desktop-icons-side          left
desktop-icons-show-home     true
desktop-icons-show-trash    true
desktop-icons-show-labels   true
desktop-icons-show-mounts   true
desktop-icons-show-networks true
grid-cell-size              96
grid-gap-size               12
follow-system-theme         true
accent-color-override-enabled false   (accent-color-override #c061cb)
weather-city                Lahore
weather-lat / lon           31.558 / 74.35071
```
Desktop widgets include: music, CPU/RAM, storage bar, and desktop icons for
`~/Desktop/Live Test`, `Trash`, `$HOME`, `AI Bug Bounty Research`, `VidBee`.

### 5.8 Notification Banner Re-ReLoaded

No explicit keys written — runs on its defaults.

### 5.9 User Theme

```
name = Ubac
```

---

## 6. Theme-level (CSS) modifications

### 6.1 Current

| Item | Detail |
|---|---|
| GTK4/libadwaita override | `~/.config/gtk-4.0/gtk.css` real file, **303,488 bytes**, md5 `cc34a01e…` |
| GTK3 user CSS | **absent** (`~/.config/gtk-3.0/` has only `bookmarks` + `settings.ini`) |
| Active theme | `~/.themes/Ubac` + `~/.local/share/themes/Ubac` (GTK from MacTahoe-Dark-alt, shell from WhiteSur-Dark) |
| GTK3 apps | use `gtk-theme = Ubac` (its own `gtk-3.0`) |
| Shell stylesheet | `~/.themes/Ubac/gnome-shell/gnome-shell.css`, md5 **`a34c941b49b670e5c657b60e7e9d69c4`** (stock WhiteSur shell) |
| GTK4 | `~/.themes/Ubac/gtk-4.0/gtk.css`, 9,398 lines |

### 6.2 Fixes applied to the installed GTK4 override

- The MacOS-26-Gnome project CSS used `!important` at line ~9482, which GTK CSS rejects.
  Fixed **only in the installed copy** (`~/.config/gtk-4.0/gtk.css`, `gtk-dark.css`);
  the repo file is untouched.
- Installed override parses with **0 errors** in `Gtk.CssProvider`.
- Project file md5 `fc1762c1…` vs installed `cc34a01e…` — difference is the `!important` fix.

### 6.3 Historical patches (no longer active)

| Theme | Patch | Status |
|---|---|---|
| Orchis-Dark/Light | `@define-color … var(--accent-bg-color)` → `@accent_bg_color`; `rgba(@accent_bg_color,0.65)` → `alpha(...)` | historical |
| `Orchis-Dark-Custom` | `#overviewGroup` and `.workspace-background` → `transparent` | historical (Orchis no longer active) |
| `WhiteSur-Dark-Custom` | overview transparency | historical; still exists on disk, not referenced |
| `WhiteSur-Dark` (stock) | `#overviewGroup` + `.workspace-background` transparent; popup alphas 0.92 → 0.60 | **reverted** by the MacOS-26-Gnome “as-is” apply; file is stock again (md5 `a34c…`) |
| `MacTahoe-Dark-Custom` | overview transparency | historical; kept in `~/.local/share/themes` |
| GNOMEGlass libadwaita override | wrong full-theme `gtk.css` replaced with `libadwaita.css` | superseded by MacTahoe override |

### 6.4 Known current caveat

The shell part of `Ubac` is stock WhiteSur-Dark, so
`#overviewGroup { background-color: #2a2a2a; }` is opaque. Blur my Shell's `overview`
and `appfolder` blur are enabled, but the shell theme can paint over the overview
backdrop. If the app grid looks flat instead of blurred, re-apply the two
transparency rules to `~/.themes/Ubac/gnome-shell/gnome-shell.css` (see §12).

### 6.5 GTK3 note

The MacOS-26-Gnome repo’s `configs/gtk-3.0/gtk.css` is GTK4 syntax; the GTK3 parser
rejects most of it. The project ships it that way. GTK3 apps therefore fall back to the
real GTK3 theme (`MacTahoe-Dark-alt/gtk-3.0`). The broken `~/.config/gtk-3.0/gtk.css`
was removed, so only `bookmarks` and `settings.ini` remain.

---

## 7. Terminal + shell prompt

### 7.1 gnome-terminal profile

Profile: `b1dcc9dd-5262-4d8d-a863-c897e6d979b9` (default)

| Key | Value |
|---|---|
| background | `#1E1E1E` (rgb 30,30,30) |
| foreground / bold | `#FFFFFF` |
| bold same as fg / bold-is-bright | true / true |
| cursor | white on `#1E1E1E` |
| selection | `#3A5F8A` background, white text |
| font | `JetBrainsMono Nerd Font 13` |
| use-theme-colors | false |
| transparency | off |

macOS “Homebrew” ANSI palette:

| # | Colour | # | Colour |
|---|---|---|---|
| 0 | `#000000` | 8 | `#6C6C6C` |
| 1 | `#FC5FA3` | 9 | `#FF7AB2` |
| 2 | `#A8CC8C` | 10 | `#B4E18C` |
| 3 | `#D0A843` | 11 | `#E9C062` |
| 4 | `#6BA4FF` | 12 | `#82AAFF` |
| 5 | `#C678DD` | 13 | `#D9A0F0` |
| 6 | `#66C2CD` | 14 | `#7FDBE0` |
| 7 | `#FFFFFF` | 15 | `#FFFFFF` |

### 7.2 zsh prompt (login shell)

Edits in `~/.zshrc`:

- Powerlevel10k instant-prompt block commented out.
- `ZSH_THEME="powerlevel10k/powerlevel10k"` → `ZSH_THEME=""`.
- `source ~/.p10k.zsh` commented out (config file **kept**, not deleted).
- Appended macOS prompt:

```
%F{green}%n@%m%f %F{blue}%~%f %F{yellow}(git-branch)%f %F{green}%#%f
```

Renders as: `user@host  ~/path  (branch)  %`.

### 7.3 bash prompt (Ubuntu default shell)

Appended the same style to `~/.bashrc`, interactive-only:

```
user@host  ~/path  (branch)  $
```

All **13 `bindkey` shortcut lines are untouched**.

### 7.4 Terminal/shell restore

```bash
bash ~/desktop-stack-backup/20261207-212708-shell-macos/restore-shell.sh
exec zsh
```

---

## 8. Setup history (chronological)

### 2026-12-07 — initial stack (03:36–03:50)

- Host: Ubuntu 26.04.1 LTS, GNOME 50.1, Wayland, kernel 7.0.0-44.
- Installed **Orchis** GTK themes and **Tela** icons (user-level, no apt).
- Installed/extended: **Ripple** (EGO v4), **Kiwi Menu** (v36),
  **Notification Banner Re-ReLoaded** (v2); `glib-compile-schemas` for the first two.
- Blur my Shell (v78) reconfigured; pipelines reduced to `pipeline_default` +
  `pipeline_default_light`.
- Patched Orchis CSS bugs (`var()` in `@define-color`, `rgba(@color, …)`).
- **Skipped (needs root):** apt packages (Papirus), Plymouth, GDM/login logos,
  the GDM extension. `SUDO_PASS` absent; no sudo executed.
- Quarantined the old macOS GTK3 override to the backup dir.
- Backups: `~/desktop-stack-backup/20261207-033615/` + `rollback.sh` + `REPORT.md`.

### 2026-12-07 — dock, panel, overview (section 11)

- Ubuntu Dock: icon size 128 → 48, fixed icon size, favourites/running/apps/mounts
  shown, `multi-monitor=false`, single dock on `eDP-1`, `click-action=focus-or-appspread`,
  `scroll-action=switch-workspace`, `apply-custom-theme=false`.
- Panel: `style-panel=0`, `corner-radius=19`, `pipeline_panel`
  (radius 30, brightness 1.0), `unblur-in-overview=false`, transparent background.
- `Orchis-Dark-Custom` created to make `#overviewGroup` and `.workspace-background`
  transparent for overview/app-grid blur.

### 2026-12-07 — Ripple pinned (section 12)

- Empty effect lists mean random; pinned `['ripple']` on popup, wallpaper and lockscreen.
- Durations 300 / 900 / 900; battery disable on.

### 2026-12-07 — real live blur + window blur (section 13)

- Root cause found: `static-blur=true` = wallpaper-only blur.
- Set panel/dock/popup/applications `static-blur=false` (live framebuffer).
- Enabled application-window blur (`enable-all=true`, opacity 225, corner radius 15).
- Verified via BMS debug log, then debug off.
- Created `WhiteSur-Dark-Custom` for overview transparency; `panel/corner-radius` → 14
  (WhiteSur panel is 28 px).

### 2026-12-07 — GNOMEGlass-Dark apps (section 14)

- `gtk-theme` → `GNOMEGlass-Dark`, `color-scheme=prefer-dark`, frosted window opacity 230.
- Shell stayed WhiteSur-Dark.

### 2026-12-07 — complete WhiteSur shell (section 15)

- Shell → stock `WhiteSur-Dark`; apps `GNOMEGlass-Dark`.
- Patched stock WhiteSur in place for overview transparency.

### 2026-12-07 — entire desktop on GNOMEGlass (section 16)

- Shell temporarily → `GNOMEGlass-Dark`; apps `GNOMEGlass-Dark`.

### 2026-12-07 — libadwaita override fix (section 17)

- Root cause: libadwaita override was the full theme `gtk.css` (with `@import Default`),
  so apps fell back to the “traditional” GTK look.
- Replaced with the real `GNOMEGlass/gtk-4.0/libadwaita.css` (984 lines, no `@import`).
- Accidentally overwrote the theme file via `cp` onto a symlink; restored and verified
  by md5. User CSS is now a real file.
- Flatpak override grants `filesystems=xdg-config/gtk-4.0:ro`.

### 2026-12-07 — shell back to WhiteSur + blurrable popups (section 18)

- Shell → `WhiteSur-Dark`; popup/notification/app-folder alphas 0.92–0.95 → 0.60–0.68
  so live blur shows through.

### 2026-12-07 — MacOS-26-Gnome applied as-is (section 19)

- Project `~/src/MacOS-26-Gnome` applied per its installer, without extra blur/shell
  experiments.
- GTK `MacTahoe-Dark-alt`, shell stock `WhiteSur-Dark` (md5 `a34c…`), icons
  `MacOS-Like-Dark`, cursor `MacTahoe-dark`, SF Pro fonts, `prefer-dark`.
- `themes/*` copied to `~/.themes` and `~/.local/share/themes`; `configs/gtk-4.0/*`
  to `~/.config/gtk-4.0/`.
- **Not loaded:** `configs/extensions.dconf` (contains `pipeline_liquid_glass`
  refraction shaders) and `configs/shell-root.dconf`.
- Fixed the `!important` issue only in the installed CSS.
- GTK3 project CSS known-broken (GTK4 syntax); GTK3 falls back to the real theme.

### 2026-12-07 21:27 — macOS terminal + shell prompt

- gnome-terminal → macOS “Homebrew” palette, `#1E1E1E`, JetBrainsMono Nerd Font 13.
- zsh Powerlevel10k disabled (files kept), macOS-style prompt added.
- bash prompt added; keybindings untouched.
- Backup: `~/desktop-stack-backup/20261207-212708-shell-macos/` + `restore-shell.sh`.

### After 21:27 — user adjustments (observed live 2026-12-08)

These differ from the historical log and are documented as current state:

- Accent colour `blue` (the preset used `pink`).
- Window buttons `:minimize,maximize,close` (the preset used `close,minimize,maximize:`).
- Dock icon size `61` (was 48), height fraction 0.88.
- Ripple effects changed to `iris` / `glitch` / `zoom blur`.
- `grid-desktop` and `global-menu` enabled; desktop widgets configured (Lahore weather).
- `applications/blacklist=['brave']` in Blur my Shell.
- Shell theme restored to **stock** WhiteSur-Dark (overview transparency patch gone).

> Note: `REPORT.md` contains two sections numbered “17” (one from the main session,
> one appended later). Both are preserved; the later one is the “final split” note.

### 2026-12-08 — rebrand to Ubac

- Project folder renamed `~/Ubumac` → `~/Ubac`; bundle renamed
  `Ubumac-backup` → `Ubac-backup`; all script/doc branding updated.
- Created a single metatheme **`Ubac`** = MacTahoe-Dark-alt GTK 3/4 + stock
  WhiteSur-Dark shell, installed in `~/.themes` and `~/.local/share/themes`.
- Applied it live: `gtk-theme='Ubac'`, `user-theme name='Ubac'`.
- Source themes (`MacTahoe-Dark-alt`, `WhiteSur-Dark`, `MacTahoe-Dark`) remain
  installed and are still shipped in the bundle as fallbacks.

---

## 9. Levels of modification

| Level | Scope | What was done | Reversible |
|---|---|---|---|
| **0 — System** | `/etc`, apt, GDM, Plymouth, initramfs | **Not modified** (no sudo). Plymouth, login/logout logos, GDM extension, Papirus apt package all skipped | n/a |
| **1 — User assets** | `~/.themes`, `~/.local/share/themes`, `~/.local/share/icons`, `~/.local/share/fonts`, `~/.local/share/backgrounds` | Themes/icons/cursors/fonts/wallpaper installed; MacOS-26-Gnome theme set applied | yes (delete dirs / restore backup) |
| **2 — GSettings** | `org.gnome.desktop.*`, `org.gnome.shell.*` | Theme, icons, cursor, fonts, accent, colour scheme, wallpaper, button layout, clock | yes (`gsettings reset` / rollback.sh) |
| **3 — Extensions** | `~/.local/share/gnome-shell/extensions`, dconf extension trees | Install/enable/disable and configure 12 active extensions | yes (disable + dconf reset) |
| **4 — Shell/GTK CSS** | `~/.themes/*/gnome-shell/gnome-shell.css`, `~/.config/gtk-4.0/*` | Overview transparency patches (historical), popup alpha (reverted), libadwaita override, `!important` fix | yes (backups) |
| **5 — Dotfiles** | `~/.zshrc`, `~/.bashrc`, `~/.p10k.zsh` (kept) | macOS prompt, p10k disabled, no keybinding changes | yes (`restore-shell.sh`) |
| **6 — Terminal** | gnome-terminal dconf profile | macOS Homebrew palette, font, cursor, selection | yes (`dconf load`) |

---

## 10. Backups and rollback

| Path | Contents |
|---|---|
| `~/desktop-stack-backup/20261207-033615/` | Main backup: `REPORT.md`, `rollback.sh`, `recon.txt`, `gsettings-all.txt`, `extensions*.txt`, 1.4 GB of directory copies (`dirs/`), and per-change snapshots (`pre-*`) |
| `~/desktop-stack-backup/20261207-212708-shell-macos/` | `.zshrc`, `.bashrc`, `.p10k.zsh`, `terminal-profiles.dconf`, `restore-shell.sh`, `README.md` |
| `~/desktop-stack-backup/LATEST` | Pointer file to the latest backup |
| `~/Ubac/Ubac-backup/` | Portable, self-contained copy of the live stack (themes, icons, fonts, GTK overrides, 10 extensions, all dconf values, schemas, wallpaper) + `checksums.sha256` |

Main rollback:

```bash
bash ~/desktop-stack-backup/20261207-033615/rollback.sh
```

Restores the pre-task GNOMEGlass/macOS stack, the exact extension lists, the old
Blur my Shell pipeline, and moves (does not delete) the added theme/extension dirs.

Terminal/shell rollback:

```bash
bash ~/desktop-stack-backup/20261207-212708-shell-macos/restore-shell.sh
exec zsh
```

---

## 11. Known limitations / caveats

1. **No sudo** — system-wide changes (Plymouth, GDM logos, apt packages, GDM dconf
   profile) were never applied.
2. **No Liquid Glass shader pipeline is stored or loaded.** The MacOS-26-Gnome
   `extensions.dconf` (which contains `pipeline_liquid_glass` refraction shaders) was
   deliberately not loaded. Stored BMS pipelines are only `dual_kawase_blur` (+ a white
   colour layer in the light pipeline).
3. **Snap apps** (Firefox, Chromium, Brave, Discord, VS Code) are confined and do not
   read the host GTK theme; they keep native styling. **Flatpak** apps can read
   `~/.config/gtk-4.0` via a user override.
4. **Screenshot verification is unavailable** in this session (`org.gnome.Shell.Screenshot`
   access denied, no `gnome-screenshot`), so visual checks are done by reading CSS and
   dconf state.
5. **GTK3 theme split** — the project’s GTK3 CSS is GTK4 syntax and is rejected; GTK3
   apps use the real `gtk-3.0` theme instead.
6. **Overview blur** may be painted over by stock WhiteSur’s opaque `#overviewGroup`.
7. `power-saver=true` pauses blur only when the OS power profile is **Power Saver**.

---

## 12. Quick tuning / maintenance commands

```bash
# Theme / icons / cursor
gsettings set org.gnome.desktop.interface gtk-theme   'Ubac'
gsettings set org.gnome.desktop.interface icon-theme  'MacOS-Like-Dark'
gsettings set org.gnome.desktop.interface cursor-theme 'MacTahoe-dark'
gsettings set org.gnome.shell.extensions.user-theme name 'Ubac'

# Blur strength / window see-through
dconf write /org/gnome/shell/extensions/blur-my-shell/applications/opacity 240
dconf write /org/gnome/shell/extensions/blur-my-shell/applications/blur false
dconf write /org/gnome/shell/extensions/blur-my-shell/power-saver false

# Make the overview actually show live blur with stock WhiteSur
python3 - <<'PY'
p='/home/uzairserver/.themes/Ubac/gnome-shell/gnome-shell.css'
s=open(p).read()
s=s.replace('#overviewGroup {\n  background-color: #2a2a2a;\n}',
            '#overviewGroup {\n  background-color: transparent;\n}')
s=s.replace('.workspace-background {\n  border-radius: 30px;\n  background-color: rgba(42, 42, 42, 0.96);',
            '.workspace-background {\n  border-radius: 30px;\n  background-color: transparent;')
open(p,'w').write(s)
PY
gsettings set org.gnome.shell.extensions.user-theme name 'GNOMEGlass-Dark'
gsettings set org.gnome.shell.extensions.user-theme name 'Ubac'

# Dock icon size
dconf write /org/gnome/shell/extensions/dash-to-dock/dash-max-icon-size 61

# Terminal palette / font
dconf write /org/gnome/terminal/legacy/profiles:/:b1dcc9dd-5262-4d8d-a863-c897e6d979b9/font "'JetBrainsMono Nerd Font 13'"

# Shell prompt
exec zsh
```

---

## 13. Portable backup + installer (`~/Ubac`)

The live desktop is packaged so it can be reproduced on any GNOME 50 machine
without sudo, apt or network.

### 13.1 Folder layout

```
~/Ubac/
├── details.md          this document
├── README.md           install / verify / rollback guide
├── install.sh          installer v1.1 (idempotent, user-level)
├── verify.sh           read-only state check (46 assertions)
└── Ubac-backup/      ~255 MB snapshot, 35,885 files
    ├── themes/         Ubac, MacTahoe-Dark-alt, WhiteSur-Dark, MacTahoe-Dark
    ├── icons/          MacOS-Like-Dark, MacTahoe, MacTahoe-dark
    ├── fonts/          SF Pro, liquid-glass widget fonts,
    │                   JetBrainsMonoNerdFont-{Regular,Bold,Italic,BoldItalic}
    ├── gtk-4.0/        libadwaita override (gtk.css, gtk-dark.css,
    │                   gtk-Dark.css, gtk-Light.css, settings.ini,
    │                   assets/, windows-assets/, thumbnail.png)
    ├── gtk-3.0/        settings.ini
    ├── backgrounds/    MacBook-Pro.jpg
    ├── extensions/     10 extensions (8 from EGO + Ubuntu Dock + AppIndicators)
    ├── schemas/        10 gschema XMLs (all bundled extensions + dock/tray)
    ├── dconf/          capture of every relevant setting
    ├── snippets/       zsh-prompt.zsh, bash-prompt.sh
    └── checksums.sha256
```

### 13.2 What the dconf capture contains

| File | Source path |
|---|---|
| `blur-my-shell.conf` | `/org/gnome/shell/extensions/blur-my-shell/` |
| `ripple.conf` | `/org/gnome/shell/extensions/ripple/` |
| `dash-to-dock.conf` | `/org/gnome/shell/extensions/dash-to-dock/` (monitor-neutralised) |
| `just-perfection.conf` | `/org/gnome/shell/extensions/just-perfection/` |
| `global-menu.conf` | `/org/gnome/shell/extensions/global-menu/` |
| `kiwimenu.conf` | `/org/gnome/shell/extensions/kiwimenu/` |
| `grid-desktop.conf` | `/org/gnome/shell/extensions/grid-desktop/` (`$HOME` rewritten) |
| `notification-banner.conf` | `/org/gnome/shell/extensions/notification-banner-re-reloaded/` |
| `user-theme.conf` | `/org/gnome/shell/extensions/user-theme/` |
| `favourites.conf` | `/org/gnome/shell/` (`favorite-apps`) |
| `terminal-profile.conf` | `/org/gnome/terminal/legacy/profiles:/:<uuid>/` |
| `interface.txt`, `desktop.txt` | human-readable gsettings snapshot |

The captured values are the **live** ones in §2 and §5 (blue accent, dock 61,
Ripple `iris`/`glitch`/`zoom blur`, Brave blacklisted, stock WhiteSur shell),
not the older values in the history sections.

### 13.3 What `install.sh` does

1. Snapshots the target’s current config to
   `~/.config/ubac-backups/<timestamp>/` (dotfiles, GTK overrides, shell /
   extension / terminal dconf, replaced extension dirs).
2. Mirrors the four themes into `~/.themes` **and**
   `~/.local/share/themes`.
3. Installs the three icon/cursor sets and refreshes icon caches.
4. Installs the fonts and runs `fc-cache`.
5. Copies the GTK4 override + GTK3 `settings.ini`.
6. Installs the wallpaper at `~/.local/share/backgrounds/MacBook-Pro.jpg`.
7. Installs 10 extensions, compiles their schemas, adds the 10 bundled gschema
   XMLs to `~/.local/share/glib-2.0/schemas`, enables the extensions and writes
   the same `disabled-extensions` block-list (§4.2).
8. Applies every gsettings key from §2 and `dconf load`s the §13.2 files.
9. Applies the terminal profile palette/font.
10. Appends the macOS prompt (idempotent) and neutralises Powerlevel10k;
    `~/.p10k.zsh` and all keybindings are left intact.

Flags: `--dry-run`, `--force`, `--skip-extensions`, `--skip-settings`,
`--skip-terminal`, `--skip-prompt`, `--merge-extensions`, `--help`.

### 13.4 Cross-device behaviour

| Concern | Handling |
|---|---|
| GNOME version | Refuses non-50 majors unless `--force` |
| No `rsync` | Falls back to `cp -a` |
| Non-Ubuntu | Ubuntu Dock + AppIndicators are bundled; their schemas are installed and compiled per-user |
| No `gnome-terminal` | Terminal step is skipped with a warning |
| Dock monitor | `preferred-monitor=-1`, connector cleared, so the dock follows the primary display |
| Home path | `/home/uzairserver` in `grid-desktop.conf` is rewritten to the target `$HOME`; the home icon label is renamed too |
| Snap apps | Still cannot read the host GTK theme (unchanged limitation) |
| No sudo / network | Nothing outside `$HOME` is touched |

### 13.5 Verification performed

- `bash install.sh --dry-run` — full action list, no changes.
- Full install into an isolated `HOME` under a private D-Bus session.
- `bash verify.sh` in that clean `HOME`: **46 passed, 0 failed, 0 skipped**.
- Byte-identical dconf dumps for Blur my Shell, Ripple, Just Perfection,
  Global Menu, Kiwi Menu, user-theme, and the gnome-terminal profile.
- Dock dump identical apart from the intentional monitor neutralisation.
- Stylesheet hashes match: `Ubac` shell `a34c941b49b670e5c657b60e7e9d69c4`,
  `Ubac` GTK4 `714fa4f27888d2e46cc4bcbb51fc7f99`, installed user override
  `cc34a01eedd286557a0289e53a580073`.
- `sha256sum -c checksums.sha256` over 35,885 files passes.
- On the source machine, `verify.sh` reports 46/46.

### 13.6 Restore

```bash
cd ~/Ubac
bash verify.sh --checksums
# rollback: see README.md “Rollback” and the snapshot printed by install.sh
```

---

*End of document.*
