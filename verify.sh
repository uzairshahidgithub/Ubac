#!/usr/bin/env bash
# ==============================================================================
#  Ubac verify — read-only check of an installed Ubac desktop
# ==============================================================================
#  Confirms that themes, icons, fonts, extensions, extension settings,
#  terminal palette and the shell prompt match the captured configuration.
#  Changes nothing. Exit code 0 = every check passed.
#
#  Usage:  bash verify.sh [--checksums]
# ==============================================================================
set -uo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE="$SCRIPT_DIR/Ubac-backup"
CHECKSUM=0
[ "${1:-}" = "--checksums" ] && CHECKSUM=1

C_GRN=$'\033[1;32m'; C_RED=$'\033[1;31m'; C_YEL=$'\033[1;33m'; C_RST=$'\033[0m'
PASS=0; FAIL=0; SKIP=0

pass() { printf '  %sPASS%s  %s\n' "$C_GRN" "$C_RST" "$*"; PASS=$((PASS+1)); }
fail() { printf '  %sFAIL%s  %s\n' "$C_RED" "$C_RST" "$*"; FAIL=$((FAIL+1)); }
skip() { printf '  %sSKIP%s  %s\n' "$C_YEL" "$C_RST" "$*"; SKIP=$((SKIP+1)); }

# gsettings comparison helper (strips GVariant quotes)
gs_chk() {
  local schema="$1" key="$2" want="$3" got
  got="$(gsettings get "$schema" "$key" 2>/dev/null | sed "s/^'//; s/'$//")"
  if [ "$got" = "$want" ]; then pass "$schema $key = $want"
  else fail "$schema $key = '${got:-<missing>}' (want '$want')"; fi
}

# dconf comparison helper
dc_chk() {
  local path="$1" want="$2" got
  got="$(dconf read "$path" 2>/dev/null | sed "s/^'//; s/'$//")"
  if [ "$got" = "$want" ]; then pass "${path##*/} = $want"
  else fail "${path##*/} = '${got:-<missing>}' (want '$want')"; fi
}

have() { [ -e "$1" ]; }

echo "Ubac verification — $(date '+%Y-%m-%d %H:%M:%S')"
echo

# ------------------------------------------------------------------ appearance
echo "Appearance"
gs_chk org.gnome.desktop.interface gtk-theme          'Ubac'
gs_chk org.gnome.desktop.interface icon-theme         'MacOS-Like-Dark'
gs_chk org.gnome.desktop.interface cursor-theme       'MacTahoe-dark'
gs_chk org.gnome.desktop.interface color-scheme       'prefer-dark'
gs_chk org.gnome.desktop.interface accent-color       'blue'
gs_chk org.gnome.desktop.interface font-name          'SF Pro Display 11'
gs_chk org.gnome.desktop.wm.preferences button-layout ':minimize,maximize,close'
echo

# ---------------------------------------------------------------------- assets
echo "Assets"
for d in \
  "$HOME/.themes/Ubac" \
  "$HOME/.local/share/themes/Ubac" \
  "$HOME/.local/share/icons/MacOS-Like-Dark" \
  "$HOME/.local/share/icons/MacTahoe" \
  "$HOME/.local/share/icons/MacTahoe-dark"; do
  have "$d" && pass "${d/#$HOME/~}" || fail "missing ${d/#$HOME/~}"
done
have "$HOME/.config/gtk-4.0/gtk.css" && pass "GTK4 override present" || fail "GTK4 override missing"
have "$HOME/.local/share/fonts/JetBrainsMonoNerd/JetBrainsMonoNerdFont-Regular.ttf" \
  && pass "JetBrainsMono Nerd Font present" || fail "JetBrainsMono Nerd Font missing"
have "$HOME/.local/share/backgrounds/MacBook-Pro.jpg" \
  && pass "wallpaper present" || fail "wallpaper missing"
echo

# ------------------------------------------------------------------ extensions
echo "Extensions"
enabled="$(gsettings get org.gnome.shell enabled-extensions 2>/dev/null)"
for u in \
  user-theme@gnome-shell-extensions.gcampax.github.com \
  blur-my-shell@aunetx \
  ripple@nick-redwill \
  just-perfection-desktop@just-perfection \
  global-menu@unmade.space \
  kiwimenu@kemma \
  grid-desktop@pelach.github.com \
  notification-banner-re-reloaded@chrhuang \
  ubuntu-dock@ubuntu.com \
  ubuntu-appindicators@ubuntu.com; do
  if printf '%s' "$enabled" | grep -q "'$u'"; then pass "enabled: $u"
  else fail "not enabled: $u"; fi
  if [ -d "$HOME/.local/share/gnome-shell/extensions/$u" ] || \
     [ -d "/usr/share/gnome-shell/extensions/$u" ]; then :; else fail "not installed: $u"; fi
done
gs_chk org.gnome.shell.extensions.user-theme name 'Ubac'
echo

# ------------------------------------------------------------- blur / effects
echo "Blur my Shell (live blur, no shader pipeline)"
dc_chk /org/gnome/shell/extensions/blur-my-shell/panel/static-blur          false
dc_chk /org/gnome/shell/extensions/blur-my-shell/popup/static-blur          false
dc_chk /org/gnome/shell/extensions/blur-my-shell/applications/static-blur   false
dc_chk /org/gnome/shell/extensions/blur-my-shell/dash-to-dock/static-blur   false
dc_chk /org/gnome/shell/extensions/blur-my-shell/applications/opacity       240
dc_chk /org/gnome/shell/extensions/blur-my-shell/power-saver                true
pipelines="$(dconf read /org/gnome/shell/extensions/blur-my-shell/pipelines 2>/dev/null || true)"
if printf '%s' "$pipelines" | grep -qiE 'liquid|refraction|glass'; then
  fail "a Liquid Glass / refraction pipeline is stored"
else
  pass "no Liquid Glass / refraction pipeline stored"
fi
echo

echo "Ripple"
dc_chk /org/gnome/shell/extensions/ripple/popup-effects      "['iris']"
dc_chk /org/gnome/shell/extensions/ripple/wallpaper-effects  "['glitch']"
dc_chk /org/gnome/shell/extensions/ripple/lockscreen-effects "['zoom blur']"
dc_chk /org/gnome/shell/extensions/ripple/general-disable-on-battery true
echo

echo "Dock"
dc_chk /org/gnome/shell/extensions/dash-to-dock/dock-position       'BOTTOM'
dc_chk /org/gnome/shell/extensions/dash-to-dock/dash-max-icon-size  61
dc_chk /org/gnome/shell/extensions/dash-to-dock/intellihide-mode    'ALL_WINDOWS'
echo

# -------------------------------------------------------------------- terminal
echo "Terminal"
if gsettings list-schemas 2>/dev/null | grep -qx org.gnome.Terminal.ProfilesList; then
  prof="$(gsettings get org.gnome.Terminal.ProfilesList default 2>/dev/null | tr -d "'")"
  if [ -n "$prof" ] && [ "$prof" != "@as []" ]; then
    base="/org/gnome/terminal/legacy/profiles:/:$prof"
    dc_chk "$base/background-color" 'rgb(30,30,30)'
    dc_chk "$base/font"             'JetBrainsMono Nerd Font 13'
    palette="$(dconf read "$base/palette" 2>/dev/null || true)"
    # gnome-terminal stores the palette as rgb() triples in dconf.
    if printf '%s' "$palette" | grep -qE '#FC5FA3|rgb\(252,95,163\)'; then
      pass "macOS Homebrew palette"
    else
      fail "macOS Homebrew palette not found"
    fi
  else
    fail "no default gnome-terminal profile"
  fi
else
  skip "gnome-terminal not installed"
fi
echo

# ---------------------------------------------------------------------- prompt
echo "Shell prompt"
prompt_marker='ubac macos prompt|macOS-style prompt \(added'
if grep -qE "$prompt_marker" "$HOME/.zshrc" 2>/dev/null; then pass "zsh prompt installed"
else fail "zsh prompt missing"; fi
if grep -qE "$prompt_marker" "$HOME/.bashrc" 2>/dev/null; then pass "bash prompt installed"
else fail "bash prompt missing"; fi
if grep -qE '^[[:space:]]*(source|\.)[^#]*p10k' "$HOME/.zshrc" 2>/dev/null; then
  fail "Powerlevel10k is still sourced (it overrides the prompt)"
else
  pass "Powerlevel10k not sourced"
fi
echo

# ------------------------------------------------------------------- checksums
if [ "$CHECKSUM" = 1 ]; then
  echo "Backup integrity"
  if command -v sha256sum >/dev/null 2>&1 && [ -f "$BUNDLE/checksums.sha256" ]; then
    if ( cd "$BUNDLE" && sha256sum -c --quiet checksums.sha256 ); then
      pass "bundle checksums match"
    else
      fail "bundle checksums do not match"
    fi
  else
    skip "checksums.sha256 not available"
  fi
  echo
fi

printf 'Result: %s%d passed%s, %s%d failed%s, %s%d skipped%s\n' \
  "$C_GRN" "$PASS" "$C_RST" "$C_RED" "$FAIL" "$C_RST" "$C_YEL" "$SKIP" "$C_RST"
[ "$FAIL" -eq 0 ]
