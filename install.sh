#!/usr/bin/env bash
# ==============================================================================
#  Ubac installer — macOS-style GNOME 50 desktop
# ==============================================================================
#  Reproduces the exact desktop captured in ./Ubac-backup on this machine:
#
#    Appearance
#      • Theme        : Ubac                   (single metatheme)
#      • Applications : MacTahoe-Dark-alt GTK  (merged into Ubac)
#      • Shell        : WhiteSur-Dark shell    (merged into Ubac)
#      • Icons        : MacOS-Like-Dark        (inherits MacTahoe)
#      • Cursors      : MacTahoe-dark
#      • Fonts        : SF Pro Display/Text, JetBrainsMono Nerd Font
#      • Wallpaper    : MacBook-Pro.jpg
#      • Layout       : dark, blue accent, 12h clock, macOS window buttons
#
#    Extensions (installed from this bundle, no network needed)
#      • user-theme                 load ~/.themes shell themes
#      • blur-my-shell              live (real-content) blur, no shaders
#      • ripple                     popup / wallpaper / lockscreen effects
#      • just-perfection             panel + overview tweaks
#      • global-menu                macOS app menu in the top panel
#      • kiwimenu                    macOS-style application menu
#      • grid-desktop                desktop icons/widgets
#      • notification-banner-re-reloaded
#      • ubuntu-dock                 bottom dock (bundled for non-Ubuntu too)
#      • ubuntu-appindicators        system tray (bundled for non-Ubuntu too)
#      • snapd-prompting / snapd-search-provider  (only if already installed)
#
#    Terminal / shell
#      • gnome-terminal: macOS "Homebrew" palette, #1E1E1E, Nerd Font 13
#      • zsh + bash: macOS-style  user@host  ~/path  (branch)  %  prompt
#      • Powerlevel10k is disabled (config kept), keybindings untouched
#
#  Everything is USER-LEVEL: no sudo, no apt, no network. The only writes are
#  inside $HOME. Designed for GNOME Shell 50.x on any distribution; Ubuntu-only
#  pieces (dock, appindicators) are bundled so they work elsewhere too.
#
#  Usage
#      bash install.sh                 normal install
#      bash install.sh --dry-run       show every action, change nothing
#      bash install.sh --help          all options
#
#  Before changing anything it snapshots your current config to
#      ~/.config/ubac-backups/<timestamp>/
#  (dotfiles, GTK overrides, dconf dumps, replaced extension dirs).
#
#  After it finishes: log out and back in (Wayland cannot reload GNOME Shell
#  in place), then open a new terminal tab to see the new prompt.
# ==============================================================================
set -euo pipefail

VERSION="1.1"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE="$SCRIPT_DIR/Ubac-backup"
TS="$(date +%Y%m%d-%H%M%S)"
BACKUP_ROOT="$HOME/.config/ubac-backups"
BACKUP_DIR="$BACKUP_ROOT/$TS"

DRY_RUN=0
FORCE=0
SKIP_EXTENSIONS=0
SKIP_SETTINGS=0
SKIP_TERMINAL=0
SKIP_PROMPT=0
MERGE_EXTENSIONS=0

C_BLUE=$'\033[1;34m'; C_YEL=$'\033[1;33m'; C_RED=$'\033[1;31m'
C_GRN=$'\033[1;32m'; C_RST=$'\033[0m'
log()  { printf '%s[ubac]%s %s\n' "$C_BLUE" "$C_RST" "$*"; }
ok()   { printf '%s[ ok ]%s %s\n'   "$C_GRN"  "$C_RST" "$*"; }
warn() { printf '%s[warn]%s %s\n'   "$C_YEL"  "$C_RST" "$*" >&2; }
die()  { printf '%s[error]%s %s\n'  "$C_RED"  "$C_RST" "$*" >&2; exit 1; }

usage() {
cat <<EOF
Ubac installer v$VERSION — macOS-style GNOME 50 setup (user-level, offline)

Usage: bash install.sh [options]

Options:
  --dry-run             show what would be done, change nothing
  --force               continue on non-GNOME-50 systems / extensions
  --skip-extensions     do not install or enable extensions
  --skip-settings       do not apply gsettings/dconf (theme + assets only)
  --skip-terminal       do not configure gnome-terminal
  --skip-prompt         do not modify ~/.zshrc / ~/.bashrc
  --merge-extensions    keep the device's existing enabled extensions too
  -h, --help            this help

Installs: themes, icons, cursors, fonts, wallpaper, GTK overrides,
10 GNOME extensions + their settings, terminal palette and shell prompt.
No sudo and no network are used.

After it finishes, log out and back in, then open a new terminal tab.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run)           DRY_RUN=1 ;;
    --force)             FORCE=1 ;;
    --skip-extensions)   SKIP_EXTENSIONS=1 ;;
    --skip-settings)     SKIP_SETTINGS=1 ;;
    --skip-terminal)     SKIP_TERMINAL=1 ;;
    --skip-prompt)       SKIP_PROMPT=1 ;;
    --merge-extensions)  MERGE_EXTENSIONS=1 ;;
    -h|--help)           usage; exit 0 ;;
    *) die "unknown option: $1 (use --help)" ;;
  esac
  shift
done

# Run a command, or print it in dry-run mode.
run() {
  if [ "$DRY_RUN" = 1 ]; then
    printf '[dry-run] %s\n' "$*"
  else
    "$@"
  fi
}

# Mirror a directory tree. Prefers rsync; falls back to rm+cp so the script
# also works on a minimal GNOME 50 system without rsync installed.
treesync() {
  local src="$1" dst="$2"
  if [ "$DRY_RUN" = 1 ]; then
    if command -v rsync >/dev/null 2>&1; then
      printf '[dry-run] rsync -a --delete %q %q\n' "$src/" "$dst/"
    else
      printf '[dry-run] rm -rf %q && cp -a %q/. %q\n' "$dst" "$src" "$dst"
    fi
    return 0
  fi
  if command -v rsync >/dev/null 2>&1; then
    mkdir -p "$dst"
    rsync -a --delete "$src/" "$dst/"
  else
    rm -rf "$dst"
    mkdir -p "$dst"
    cp -a "$src/." "$dst/"
  fi
}

# True when a gsettings schema exposes a key (keeps the script safe on builds
# where an optional key does not exist).
gkey_exists() {
  gsettings list-keys "$1" 2>/dev/null | grep -qx "$2"
}

# Set a gsettings key only if both schema and key exist.
set_key() {
  local schema="$1" key="$2" value="$3"
  if gkey_exists "$schema" "$key"; then
    run gsettings set "$schema" "$key" "$value"
  else
    warn "skipping $schema $key (key not present on this system)"
  fi
}

# Load a dconf dump, rewriting the capture machine's home directory to $HOME
# (grid-desktop stores absolute desktop-icon paths).
load_dconf() {
  local file="$1" path="$2"
  [ -s "$file" ] || return 0
  if [ "$DRY_RUN" = 1 ]; then
    printf '[dry-run] dconf load %s < %s\n' "$path" "$(basename "$file")"
    return 0
  fi
  local tmp
  tmp="$(mktemp)"
  python3 - "$file" "$tmp" "$HOME" <<'PY'
import os, sys
src, dst, home = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(src, encoding="utf-8").read().replace("/home/uzairserver", home)
# The captured desktop home icon is labelled with the old account name.
# Relabel it to the new account's home directory name.
text = text.replace('"name":"uzairserver"', '"name":%s' % ('"' + os.path.basename(home) + '"'))
open(dst, "w", encoding="utf-8").write(text)
PY
  dconf load "$path" < "$tmp"
  rm -f "$tmp"
}

# ==============================================================================
# 0. Pre-flight
# ==============================================================================
for bin in gsettings dconf python3 glib-compile-schemas; do
  command -v "$bin" >/dev/null 2>&1 || die "required command not found: $bin"
done
[ -d "$BUNDLE" ] || die "bundle not found: $BUNDLE (run install.sh from the Ubac folder)"
[ -f "$BUNDLE/snippets/zsh-prompt.zsh" ] || die "bundle incomplete: missing snippets"
command -v rsync >/dev/null 2>&1 || warn "rsync not found — using cp fallback"

GS_VER="$(LC_ALL=C gnome-shell --version 2>/dev/null | awk '{print $3}' || true)"
GNOME_MAJOR="${GS_VER%%.*}"
if [ "${GNOME_MAJOR:-0}" != "50" ]; then
  warn "GNOME Shell version is '${GS_VER:-unknown}', expected 50.x."
  if [ "$FORCE" != 1 ]; then
    die "Refusing to continue on a non-GNOME-50 system. Re-run with --force to override."
  fi
fi

case "${XDG_CURRENT_DESKTOP:-}" in
  *GNOME*) : ;;
  *) warn "XDG_CURRENT_DESKTOP='${XDG_CURRENT_DESKTOP:-unknown}' does not look like GNOME." ;;
esac

log "Ubac $VERSION — GNOME ${GS_VER:-unknown} on $(. /etc/os-release 2>/dev/null && printf '%s' "$PRETTY_NAME" || printf 'unknown')"
if [ "$DRY_RUN" = 1 ]; then
  log "DRY RUN — nothing will be changed"
fi

# List the UUIDs of every extension shipped in the bundle.
print_ext_uuids() {
  local d
  for d in "$BUNDLE/extensions"/*; do
    [ -d "$d" ] && basename "$d"
  done
}

# ==============================================================================
# 1. Snapshot the current configuration
# ==============================================================================
if [ "$DRY_RUN" = 0 ]; then
  mkdir -p "$BACKUP_DIR/extensions"
  log "Backing up current configuration to $BACKUP_DIR"

  for f in .zshrc .bashrc .p10k.zsh; do
    [ -f "$HOME/$f" ] && cp -a "$HOME/$f" "$BACKUP_DIR/"
  done
  for d in .config/gtk-4.0 .config/gtk-3.0; do
    [ -d "$HOME/$d" ] && cp -a "$HOME/$d" "$BACKUP_DIR/$(basename "$d")"
  done
  dconf dump /org/gnome/shell/                         > "$BACKUP_DIR/shell.dconf"      2>/dev/null || true
  dconf dump /org/gnome/shell/extensions/              > "$BACKUP_DIR/extensions.dconf" 2>/dev/null || true
  dconf dump /org/gnome/terminal/legacy/profiles:/     > "$BACKUP_DIR/terminal.dconf"   2>/dev/null || true
  gsettings list-recursively org.gnome.desktop.interface > "$BACKUP_DIR/interface.gsettings" 2>/dev/null || true
  gsettings list-recursively org.gnome.desktop.background> "$BACKUP_DIR/background.gsettings" 2>/dev/null || true
  gsettings list-recursively org.gnome.desktop.wm.preferences > "$BACKUP_DIR/wm.gsettings"   2>/dev/null || true

  for uuid in $(print_ext_uuids); do
    for base in "$HOME/.local/share/gnome-shell/extensions" "/usr/share/gnome-shell/extensions"; do
      if [ -d "$base/$uuid" ]; then
        cp -a "$base/$uuid" "$BACKUP_DIR/extensions/$uuid" 2>/dev/null || true
        break
      fi
    done
  done
  ok "Snapshot saved"
fi

# ==============================================================================
# 2. Themes (GTK + GNOME Shell)
# ==============================================================================
log "Installing themes (Ubac, MacTahoe-Dark-alt, WhiteSur-Dark, MacTahoe-Dark)…"
run mkdir -p "$HOME/.themes" "$HOME/.local/share/themes"
for src in "$BUNDLE/themes"/*; do
  [ -d "$src" ] || continue
  name="$(basename "$src")"
  treesync "$src" "$HOME/.themes/$name"
  treesync "$src" "$HOME/.local/share/themes/$name"
done

# ==============================================================================
# 3. Icons and cursors
# ==============================================================================
log "Installing icons and cursors…"
run mkdir -p "$HOME/.local/share/icons"
for src in "$BUNDLE/icons"/*; do
  [ -d "$src" ] || continue
  name="$(basename "$src")"
  treesync "$src" "$HOME/.local/share/icons/$name"
  if [ -f "$HOME/.local/share/icons/$name/index.theme" ]; then
    if [ "$DRY_RUN" = 1 ]; then
      printf '[dry-run] gtk-update-icon-cache %s\n' "$HOME/.local/share/icons/$name"
    else
      gtk-update-icon-cache -f -t -q "$HOME/.local/share/icons/$name" 2>/dev/null || true
    fi
  fi
done

# ==============================================================================
# 4. Fonts
# ==============================================================================
log "Installing fonts (SF Pro, JetBrainsMono Nerd Font)…"
run mkdir -p "$HOME/.local/share/fonts"
run cp -a "$BUNDLE/fonts/." "$HOME/.local/share/fonts/"
if [ "$DRY_RUN" = 1 ]; then
  printf '[dry-run] fc-cache -f %s\n' "$HOME/.local/share/fonts"
else
  fc-cache -f "$HOME/.local/share/fonts" >/dev/null 2>&1 || true
fi

# ==============================================================================
# 5. GTK overrides (libadwaita + GTK3 settings)
# ==============================================================================
log "Installing GTK overrides…"
run mkdir -p "$HOME/.config/gtk-4.0" "$HOME/.config/gtk-3.0"
run cp -a "$BUNDLE/gtk-4.0/." "$HOME/.config/gtk-4.0/"
[ -f "$BUNDLE/gtk-3.0/settings.ini" ] && run cp -a "$BUNDLE/gtk-3.0/settings.ini" "$HOME/.config/gtk-3.0/settings.ini"

# ==============================================================================
# 6. Wallpaper (same path the live setup uses)
# ==============================================================================
log "Installing wallpaper…"
run mkdir -p "$HOME/.local/share/backgrounds"
run cp -a "$BUNDLE/backgrounds/MacBook-Pro.jpg" "$HOME/.local/share/backgrounds/MacBook-Pro.jpg"

# ==============================================================================
# 7. Extensions
# ==============================================================================
EXT_DIR="$HOME/.local/share/gnome-shell/extensions"
INSTALLED_EXT=()

install_one_ext() {
  local src="$1" uuid meta compatible
  uuid="$(basename "$src")"
  meta="$src/metadata.json"
  compatible="yes"
  if [ -f "$meta" ]; then
    compatible="$(python3 - "$meta" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    print("yes" if "50" in [str(x) for x in d.get("shell-version", [])] else "no")
except Exception:
    print("no")
PY
)"
  fi
  if [ "$compatible" != "yes" ]; then
    if [ "$FORCE" != 1 ]; then
      warn "skipping $uuid — it does not declare GNOME 50 support (use --force)"
      return 0
    fi
    warn "installing $uuid despite missing GNOME 50 declaration (--force)"
  fi
  treesync "$src" "$EXT_DIR/$uuid"
  if [ -d "$EXT_DIR/$uuid/schemas" ]; then
    if [ "$DRY_RUN" = 1 ]; then
      printf '[dry-run] glib-compile-schemas %s\n' "$EXT_DIR/$uuid/schemas"
    else
      glib-compile-schemas "$EXT_DIR/$uuid/schemas" 2>/dev/null || warn "schema compile failed: $uuid"
    fi
  fi
  INSTALLED_EXT+=("$uuid")
}

if [ "$SKIP_EXTENSIONS" = 0 ]; then
  log "Installing bundled extensions…"
  run mkdir -p "$EXT_DIR"
  for src in "$BUNDLE/extensions"/*; do
    [ -d "$src" ] || continue
    install_one_ext "$src"
  done

  # Ubuntu snap helpers are not bundled (they are distro packages); enable
  # them only when already present.
  for u in snapd-prompting@canonical.com snapd-search-provider@canonical.com; do
    if [ -d "$EXT_DIR/$u" ] || [ -d "/usr/share/gnome-shell/extensions/$u" ]; then
      INSTALLED_EXT+=("$u")
    fi
  done

  # Deduplicate while preserving order.
  if [ ${#INSTALLED_EXT[@]} -gt 0 ]; then
    mapfile -t INSTALLED_EXT < <(printf '%s\n' "${INSTALLED_EXT[@]}" | awk '!seen[$0]++')
  fi

  gvariant_list() {
    [ $# -eq 0 ] && { printf '[]'; return; }
    local out="" u
    for u in "$@"; do out+="'$u', "; done
    printf '[%s]' "${out%, }"
  }

  if [ ${#INSTALLED_EXT[@]} -gt 0 ]; then
    if [ "$MERGE_EXTENSIONS" = 1 ]; then
      existing="$(gsettings get org.gnome.shell enabled-extensions 2>/dev/null || printf '[]')"
      merged="$(python3 - "$existing" "${INSTALLED_EXT[@]}" <<'PY'
import ast, sys
try:
    cur = ast.literal_eval(sys.argv[1]) if sys.argv[1].strip() not in ("", "@as []") else []
except Exception:
    cur = []
vals = sorted(set(list(cur) + sys.argv[2:]))
print("[" + ", ".join("'%s'" % v for v in vals) + "]")
PY
)"
      run gsettings set org.gnome.shell enabled-extensions "$merged"
    else
      run gsettings set org.gnome.shell enabled-extensions "$(gvariant_list "${INSTALLED_EXT[@]}")"
    fi
  else
    warn "No extensions installed; leaving enabled-extensions untouched."
  fi

  # Extensions that must stay off (conflict with the active stack, upstream
  # bugs, or superseded by the ones above). Missing UUIDs are harmless.
  DISABLED_EXT=(
    tiling-assistant@ubuntu.com
    dash-to-dock@micxgx.gmail.com
    cupertino-dock-lite@rinzler69-wastaken.github.com
    macos-dock@vinnytherobot.github.io
    rounded-window-corners@fxgn
    org.waywallen.gnome@waywallen.io
    fildemGMenu@gonza.com
    logomenu@aryan_k
    ding@rastersoft.com
    liquid-glass@thinkingcoding1231.gmail.com
    appindicatorsupport@rgcjonas.gmail.com
    web-search-provider@ubuntu.com
    gnomeglass-lockscreen@gnomeglass
    globalmenu@ShiroOSL.github.io
    wack-lockscreen-clock@rinzler69-wastaken.github.com
    compiz-alike-magic-lamp-effect@hermes83.github.com
    compiz-windows-effect@hermes83.github.com
  )
  DISABLED_FINAL=()
  for u in "${DISABLED_EXT[@]}"; do
    keep=1
    for e in "${INSTALLED_EXT[@]}"; do [ "$u" = "$e" ] && { keep=0; break; }; done
    [ "$keep" = 1 ] && DISABLED_FINAL+=("$u")
  done
  run gsettings set org.gnome.shell disabled-extensions "$(gvariant_list "${DISABLED_FINAL[@]}")"

  # User-level copies of the dock + app-indicator schemas. They make the
  # bundled Ubuntu dock work on distributions that do not ship those schemas.
  if [ -d "$BUNDLE/schemas" ]; then
    run mkdir -p "$HOME/.local/share/glib-2.0/schemas"
    run cp -a "$BUNDLE/schemas/." "$HOME/.local/share/glib-2.0/schemas/"
    if [ "$DRY_RUN" = 1 ]; then
      printf '[dry-run] glib-compile-schemas %s\n' "$HOME/.local/share/glib-2.0/schemas"
    else
      glib-compile-schemas "$HOME/.local/share/glib-2.0/schemas" 2>/dev/null || warn "schema compile failed (bundled dock schemas)"
    fi
  fi

  # Ask the running shell to load them now. On Wayland a relogin finishes the
  # job; failures here are expected and non-fatal.
  if [ "$DRY_RUN" = 0 ]; then
    for u in "${INSTALLED_EXT[@]}"; do
      gnome-extensions enable "$u" >/dev/null 2>&1 || true
    done
  fi
fi

# ==============================================================================
# 8. GNOME settings + extension dconf
# ==============================================================================
if [ "$SKIP_SETTINGS" = 0 ]; then
  log "Applying GNOME settings…"

  # --- interface -------------------------------------------------------------
  set_key org.gnome.desktop.interface gtk-theme           'Ubac'
  set_key org.gnome.desktop.interface icon-theme          'MacOS-Like-Dark'
  set_key org.gnome.desktop.interface cursor-theme        'MacTahoe-dark'
  set_key org.gnome.desktop.interface font-name           'SF Pro Display 11'
  set_key org.gnome.desktop.interface document-font-name  'SF Pro Text 11'
  set_key org.gnome.desktop.interface monospace-font-name 'Ubuntu Sans Mono 11'
  set_key org.gnome.desktop.interface color-scheme        'prefer-dark'
  set_key org.gnome.desktop.interface accent-color        'blue'
  set_key org.gnome.desktop.interface clock-format        '12h'
  set_key org.gnome.desktop.interface enable-animations   true
  set_key org.gnome.desktop.interface text-scaling-factor 1.0

  # --- window decorations / wallpaper ---------------------------------------
  set_key org.gnome.desktop.wm.preferences button-layout ':minimize,maximize,close'
  set_key org.gnome.desktop.background picture-uri      "file://$HOME/.local/share/backgrounds/MacBook-Pro.jpg"
  set_key org.gnome.desktop.background picture-uri-dark "file://$HOME/.local/share/backgrounds/MacBook-Pro.jpg"
  set_key org.gnome.desktop.background picture-options  'zoom'

  # --- user shell theme ------------------------------------------------------
  if gsettings list-schemas 2>/dev/null | grep -qx org.gnome.shell.extensions.user-theme; then
    run gsettings set org.gnome.shell.extensions.user-theme name 'Ubac'
  else
    warn "user-theme schema missing — shell theme not applied"
  fi

  # --- extensions ------------------------------------------------------------
  load_dconf "$BUNDLE/dconf/blur-my-shell.conf"        /org/gnome/shell/extensions/blur-my-shell/
  load_dconf "$BUNDLE/dconf/ripple.conf"               /org/gnome/shell/extensions/ripple/
  load_dconf "$BUNDLE/dconf/dash-to-dock.conf"         /org/gnome/shell/extensions/dash-to-dock/
  load_dconf "$BUNDLE/dconf/just-perfection.conf"      /org/gnome/shell/extensions/just-perfection/
  load_dconf "$BUNDLE/dconf/global-menu.conf"          /org/gnome/shell/extensions/global-menu/
  load_dconf "$BUNDLE/dconf/kiwimenu.conf"             /org/gnome/shell/extensions/kiwimenu/
  load_dconf "$BUNDLE/dconf/grid-desktop.conf"         /org/gnome/shell/extensions/grid-desktop/
  load_dconf "$BUNDLE/dconf/notification-banner.conf"  /org/gnome/shell/extensions/notification-banner-re-reloaded/
  load_dconf "$BUNDLE/dconf/user-theme.conf"           /org/gnome/shell/extensions/user-theme/
  load_dconf "$BUNDLE/dconf/favourites.conf"           /org/gnome/shell/
fi

# ==============================================================================
# 9. gnome-terminal profile
# ==============================================================================
if [ "$SKIP_TERMINAL" = 0 ]; then
  if gsettings list-schemas 2>/dev/null | grep -qx org.gnome.Terminal.ProfilesList; then
    log "Configuring gnome-terminal…"
    profile="$(gsettings get org.gnome.Terminal.ProfilesList default 2>/dev/null | tr -d "'" || true)"
    if [ -z "${profile:-}" ] || [ "$profile" = "@as []" ]; then
      if command -v uuidgen >/dev/null 2>&1; then
        profile="$(uuidgen)"
      else
        profile="$(cat /proc/sys/kernel/random/uuid)"
      fi
      run gsettings set org.gnome.Terminal.ProfilesList default "'$profile'"
      if [ "$DRY_RUN" = 0 ]; then
        list="$(gsettings get org.gnome.Terminal.ProfilesList list)"
        newlist="$(python3 - "$list" "$profile" <<'PY'
import ast, sys
try:
    cur = ast.literal_eval(sys.argv[1]) if sys.argv[1].strip() else []
except Exception:
    cur = []
if sys.argv[2] not in cur:
    cur.append(sys.argv[2])
print("[" + ", ".join("'%s'" % v for v in cur) + "]")
PY
)"
        gsettings set org.gnome.Terminal.ProfilesList list "$newlist"
      fi
    fi
    if [ -s "$BUNDLE/dconf/terminal-profile.conf" ]; then
      if [ "$DRY_RUN" = 1 ]; then
        printf '[dry-run] dconf load /org/gnome/terminal/legacy/profiles:/:%s/ < terminal-profile.conf\n' "$profile"
      else
        dconf load "/org/gnome/terminal/legacy/profiles:/:$profile/" < "$BUNDLE/dconf/terminal-profile.conf"
      fi
    fi
    ok "Terminal palette applied to profile $profile"
  else
    warn "gnome-terminal schema not found — skipping terminal palette."
  fi
fi

# ==============================================================================
# 10. Shell prompt (macOS style, keybindings untouched)
# ==============================================================================
install_prompt_block() {
  local file="$1" snippet="$2"
  if [ ! -f "$file" ]; then
    if [ "$DRY_RUN" = 1 ]; then printf '[dry-run] create %s\n' "$file"; return; fi
    : > "$file"
  fi
  # Detect both the block written by this installer ("ubac macos prompt")
  # and the equivalent block written by the original manual setup
  # ("macOS-style prompt (added ...)") so re-running never duplicates it.
  if grep -qE "ubac macos prompt|macOS-style prompt \(added" "$file" 2>/dev/null; then
    log "Prompt already present in $file (skipping)"
    return 0
  fi
  if [ "$DRY_RUN" = 1 ]; then
    printf '[dry-run] append %s to %s\n' "$(basename "$snippet")" "$file"
    return 0
  fi
  printf '\n' >> "$file"
  cat "$snippet" >> "$file"
  ok "Prompt added to $file"
}

neutralize_p10k() {
  local z="$HOME/.zshrc"
  [ -f "$z" ] || return 0
  # Only touch lines that actually load Powerlevel10k; leave everything else.
  if ! grep -qE '^[[:space:]]*(source|\.)[^#]*p10k|^[[:space:]]*ZSH_THEME="?powerlevel10k' "$z"; then
    return 0
  fi
  if [ "$DRY_RUN" = 1 ]; then
    printf '[dry-run] comment out Powerlevel10k lines in %s\n' "$z"
    return 0
  fi
  cp -a "$z" "$z.bak-ubac-$TS"
  sed -i -E 's|^([[:space:]]*(source|\.)[^#]*p10k[^#]*)$|# [ubac] \1|' "$z"
  sed -i -E 's|^([[:space:]]*ZSH_THEME="?powerlevel10k[^"]*"?.*)$|    ZSH_THEME=""   # [ubac] macOS prompt|' "$z"
  ok "Powerlevel10k neutralised in $z (backup: $z.bak-ubac-$TS)"
}

if [ "$SKIP_PROMPT" = 0 ]; then
  log "Installing macOS-style shell prompt…"
  install_prompt_block "$HOME/.zshrc"  "$BUNDLE/snippets/zsh-prompt.zsh"
  install_prompt_block "$HOME/.bashrc" "$BUNDLE/snippets/bash-prompt.sh"
  neutralize_p10k
fi

# ==============================================================================
# Summary
# ==============================================================================
echo
ok "Done."
cat <<EOF

Next steps
----------
1. Log out and back in (Wayland cannot restart GNOME Shell in place).
   New extensions, the shell theme and the dock load at login.
2. Open a new terminal tab (or run: exec zsh) to see the macOS prompt.
3. Verify:
     gsettings get org.gnome.desktop.interface gtk-theme         # Ubac
     gsettings get org.gnome.desktop.interface icon-theme        # MacOS-Like-Dark
     gsettings get org.gnome.shell.extensions.user-theme name    # Ubac
     gnome-extensions list --enabled

Snapshot of your previous config: ${BACKUP_DIR}
Bundle used:                      ${BUNDLE}
EOF
