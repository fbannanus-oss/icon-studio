#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Installs Icon Studio for the current user (no root needed).
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
prefix="$data_home/icon-studio"
bin_dir="$HOME/.local/bin"
apps_dir="$data_home/applications"
tahoe_repo="${ICON_STUDIO_TAHOE_REPO:-$HOME/macos-tahoe-liquid-kde}"

missing=()
python3 -c 'import PIL' 2>/dev/null || missing+=("Pillow (python3-pillow)")
python3 -c 'import PySide6' 2>/dev/null || missing+=("PySide6 (python3-pyside6)")
command -v rsvg-convert >/dev/null || missing+=("rsvg-convert (librsvg2-tools / librsvg2-bin)")
command -v zstd >/dev/null || missing+=("zstd")
command -v kreadconfig6 >/dev/null || missing+=("kreadconfig6 (KDE Plasma 6)")
if ((${#missing[@]})); then
    echo "Missing dependencies:"
    printf '  - %s\n' "${missing[@]}"
    echo
    echo "Fedora:        sudo dnf install python3-pillow python3-pyside6 librsvg2-tools zstd"
    echo "Debian/Ubuntu: sudo apt install python3-pil python3-pyside6.qtwidgets librsvg2-bin zstd"
    echo "Arch:          sudo pacman -S python-pillow pyside6 librsvg zstd"
    exit 1
fi

if [[ ! -f "$tahoe_repo/src/scripts/icon_materials.py" ]]; then
    echo "Note: the macOS Tahoe Liquid KDE theme was not found in $tahoe_repo."
    echo "Icon Studio needs it. Install it from"
    echo "  https://github.com/lestercorderomurillo/macos-tahoe-liquid-kde"
    echo "or point ICON_STUDIO_TAHOE_REPO (or \"tahoe_repo\" in ~/.config/icon-studio/settings.json) to it."
    echo
fi

mkdir -p "$prefix" "$bin_dir" "$apps_dir"
rm -rf "$prefix/icon_studio"
cp -r "$here/icon_studio" "$prefix/icon_studio"
find "$prefix/icon_studio" -name '__pycache__' -prune -exec rm -rf {} +

cat > "$bin_dir/icon-studio" <<EOF
#!/bin/sh
PYTHONPATH="$prefix\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m icon_studio "\$@"
EOF
chmod +x "$bin_dir/icon-studio"

sed "s|@EXEC@|$bin_dir/icon-studio|" "$here/data/icon-studio.desktop" > "$apps_dir/icon-studio.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$apps_dir" 2>/dev/null || true

echo "Icon Studio installed."
echo "  Open it from your app menu, or run: icon-studio"
echo "  Rebuild the themes after installing apps: icon-studio build"
case ":$PATH:" in *":$bin_dir:"*) ;; *) echo "  (add $bin_dir to your PATH to use the icon-studio command)";; esac
