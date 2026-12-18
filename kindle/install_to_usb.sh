#!/usr/bin/env zsh
# One-command Mac USB installer for Syrjälä Sanomat on a jailbroken Kindle running KOReader.
# Usage: ./kindle/install_to_usb.sh [https://your-github-username.github.io/syrjala-sanomat]

set -euo pipefail

KINDLE_MNT="/Volumes/Kindle"
SCRIPT_DIR="${0:A:h}"
PROJECT_DIR="${SCRIPT_DIR:h}"

if [[ ! -d "$KINDLE_MNT" ]]; then
  echo "Error: Kindle not mounted at $KINDLE_MNT. Plug your Kindle in via USB first."
  exit 1
fi

if [[ ! -d "$KINDLE_MNT/koreader" ]]; then
  echo "Error: $KINDLE_MNT/koreader not found. Unzip koreader-kindlehf-*.zip onto $KINDLE_MNT first."
  exit 1
fi

echo "[1/3] Installing morningpaper.koplugin -> $KINDLE_MNT/koreader/plugins/morningpaper.koplugin"
mkdir -p "$KINDLE_MNT/koreader/plugins/morningpaper.koplugin"
cp -f "$SCRIPT_DIR/morningpaper.koplugin/_meta.lua" "$KINDLE_MNT/koreader/plugins/morningpaper.koplugin/"
cp -f "$SCRIPT_DIR/morningpaper.koplugin/main.lua" "$KINDLE_MNT/koreader/plugins/morningpaper.koplugin/"

echo "[2/3] Creating $KINDLE_MNT/Newspaper directory and copying initial edition..."
mkdir -p "$KINDLE_MNT/Newspaper" "$KINDLE_MNT/koreader/screensaver"
if [[ -f "$PROJECT_DIR/dist/today.epub" ]]; then
  rm -rf "$KINDLE_MNT/Newspaper/today.sdr"
  cp -f "$PROJECT_DIR/dist/today.epub" "$KINDLE_MNT/Newspaper/today.epub"
fi
if [[ -f "$PROJECT_DIR/dist/cover.png" ]]; then
  cp -f "$PROJECT_DIR/dist/cover.png" "$KINDLE_MNT/Newspaper/cover.png"
  cp -f "$PROJECT_DIR/dist/cover.png" "$KINDLE_MNT/koreader/screensaver/cover.png"
fi

if [[ $# -ge 1 ]]; then
  echo "[3/3] Saving feed URL ($1) -> $KINDLE_MNT/Newspaper/url.txt"
  echo "$1" > "$KINDLE_MNT/Newspaper/url.txt"
else
  echo "[3/3] Tip: Once GitHub Pages is live, pass your URL to save it automatically:"
  echo "      ./kindle/install_to_usb.sh https://<your-username>.github.io/syrjala-sanomat"
fi

echo "Done! Safely eject your Kindle in Finder and launch KOReader via KUAL."
