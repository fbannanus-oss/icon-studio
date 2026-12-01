#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Removes Icon Studio. With --purge also removes its settings, cache and the generated icon themes.
set -euo pipefail

data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$data_home/icon-studio/icon_studio"
rmdir "$data_home/icon-studio" 2>/dev/null || true
rm -f "$HOME/.local/bin/icon-studio" "$data_home/applications/icon-studio.desktop"
echo "Icon Studio removed."

if [[ "${1:-}" == "--purge" ]]; then
    rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/icon-studio" "${XDG_CACHE_HOME:-$HOME/.cache}/icon-studio"
    rm -rf "$data_home/icons/MacPNG-Clear" "$data_home/icons/MacPNG-Dark" "$data_home/icons/MacPNG-Light"
    echo "Settings, cache and the MacPNG icon themes removed. Pick another icon theme in System Settings."
else
    echo "Your settings and the MacPNG icon themes were kept (run with --purge to remove them too)."
fi
