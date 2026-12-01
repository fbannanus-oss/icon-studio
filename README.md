# Icon Studio

[![CI](https://github.com/fbannanus-oss/icon-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/fbannanus-oss/icon-studio/actions/workflows/ci.yml)
[![License: GPL v3+](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/fbannanus-oss/icon-studio)](https://github.com/fbannanus-oss/icon-studio/releases)

macOS 26 (Tahoe) style app icons for **KDE Plasma 6** – for the whole desktop or app by app.

![Every look, generated for the same apps](docs/looks.png)

Pick the same looks as macOS *Appearance → Icon & widget style*:

| Look | What it does |
|---|---|
| **Default** | The normal, colourful icon |
| **Dark** | Dark tile, coloured logo |
| **Clear** (Light / Dark) | See-through glass tile, white logo, bright glass rim – the wallpaper shows through |
| **Tinted** (Light / Dark) | One colour of your choice for every icon |
| **Liquid Glass** (Light / Dark) | The app's own colours as glass layers, like Apple's Icon Composer |

Clear and Liquid Glass come with Icon Composer's controls: **Specular, Blur, Translucency, Dark, Shadow**.
Every app can also get its own look, tint colour, artwork, transparency, brightness and colour.

![The Icon Studio window](docs/screenshot.png)

Icon Studio builds three icon themes – **macOS PNG (Clear)**, **(Dark)** and **(Light)** – and covers every
installed app, including ones that have no macOS-style artwork (their own icon is restyled). All icons are
scaled to the same tile size, so the Dock looks even.

## Requirements

- KDE Plasma 6
- The **[macOS Tahoe Liquid KDE](https://github.com/lestercorderomurillo/macos-tahoe-liquid-kde)** theme,
  cloned to `~/macos-tahoe-liquid-kde` (Icon Studio uses its icon artwork and renderer)
- Python 3.10+, Pillow, PySide6, `rsvg-convert`, `zstd`

| Distribution | Command |
|---|---|
| Fedora | `sudo dnf install python3-pillow python3-pyside6 librsvg2-tools zstd` |
| Debian / Ubuntu | `sudo apt install python3-pil python3-pyside6.qtwidgets librsvg2-bin zstd` |
| Arch | `sudo pacman -S python-pillow pyside6 librsvg zstd` |

## Install

```bash
git clone https://github.com/fbannanus-oss/icon-studio.git
cd icon-studio
./install.sh
```

Then open **Icon Studio** from the app menu, or run `icon-studio`. To remove it: `./uninstall.sh`
(add `--purge` to also delete settings and the generated themes).

## Using it

1. **Icon theme** (top right): choose which theme to edit – Clear, Dark or Light – and **Use this theme**.
2. **Icon & widget style**: the look for every app in that theme. **Apply to whole theme** rebuilds it (a few seconds).
3. **Apps**: pick an app to give it its own look, tint, artwork (**Choose image…** takes PNG, SVG, JPG, WEBP),
   and sliders. **Apply** saves it; tick **All three themes** to save it everywhere. Customised apps get a **•**.

After installing new apps, rebuild so they get icons too:

```bash
icon-studio build
```

Other commands: `icon-studio themes` (where things are read from), `icon-studio use MacPNG-Clear`.

## Your own PNG icons (optional)

Icon Studio ships **no** icon images. If you have your own icon pack, point **PNG folder…** at a folder like this:

```
Icons/
├── Clear/        (or Clear.BAK)
├── Dark/
└── Light/
    └── Custom/   extra icons, e.g. Custom/Spotify.png
```

Files are matched by name (`Finder.png`, `Mail.png`, …). Your PNGs are preferred over the generated artwork:
the matching style first, then your Light (colour) design, which Clear / Tinted / Liquid Glass are made from.

| PNG name | Used for |
|---|---|
| Finder | Dolphin |
| Apps | Launchpad button (`view-app-grid`) |
| App Store | Discover |
| Calculator | KCalc |
| Calendar | KOrganizer |
| Contacts | KAddressBook |
| Mail | KMail |
| Photos | Gwenview |
| Music | Elisa |
| Quicktime | Dragon Player |
| Preview | Okular |
| System Settings | System Settings |
| Terminal | Konsole, kitty |
| TextEdit | KWrite |
| Photo Booth | Kamoso |
| Phone | KDE Connect |
| Messages | NeoChat |
| News | Akregator |
| Passwords | KWalletManager |
| Pages / Numbers / Keynote / Freeform | LibreOffice Writer / Calc / Impress / Draw |
| Notes, Clock, Tips, Screenshot, Screen Sharing, System Information, Dictionary, Games | KNotes, KClock, Help Center, Spectacle, KRDC, Info Center, dictionary, games |
| Trash / Trash Full | the Dock's trash |
| Custom/Spotify, Custom/Zed | Spotify, Zed |

## Settings

`~/.config/icon-studio/settings.json` holds everything you set in the app, plus optional keys:

```json
{
  "png_dir": "~/Pictures/Icons",
  "tahoe_repo": "~/macos-tahoe-liquid-kde",
  "png_folders": {"clear": ["Clear", "Clear.BAK"]},
  "mapping": {"Custom/Obsidian": ["obsidian", "md.obsidian.Obsidian"]},
  "aliases": {"com.rtosta.zapzap": "whatsapp"}
}
```

- `mapping` – extra PNG names → icon names (an app's icon name is the `Icon=` line of its `.desktop` file)
- `aliases` – give an app another app's generated artwork (ZapZap → WhatsApp, Sober → Roblox, …)
- Environment variables `ICON_STUDIO_PNG_DIR` and `ICON_STUDIO_TAHOE_REPO` override the two paths.

## How it works

- Artwork and the Default / Dark / Tinted rendering come from the icon toolset of macOS Tahoe Liquid KDE.
  Its icons have the tile and the logo as separate layers.
- `icon_studio/glass.py` adds Clear and Liquid Glass: a translucent tile, a white or coloured glass logo,
  a specular rim, edge light (fresnel), a soft logo shadow and a top gloss. On macOS these looks are drawn
  live from each app's layered icon; Icon Studio draws them the same way, as static PNGs.
- Themes are written to `~/.local/share/icons/MacPNG-*` and inherit from `MacTahoeLiquidKde-Icons`,
  so anything not covered keeps the theme's icon.

Limits: icons are images, so the glass can't blur or refract the wallpaper live like macOS does; the Blur slider
gives a frosted look instead. Apps that are already running may keep their old icon until restarted.

## Contributing

Bug reports and pull requests are welcome – see [CONTRIBUTING.md](CONTRIBUTING.md) and the
[changelog](CHANGELOG.md).

## License

GPL-3.0-or-later – see [LICENSE](LICENSE). Icon Studio imports code from macOS Tahoe Liquid KDE
(© Lester Cordero Murillo, GPL-3.0-or-later) at runtime; it is not bundled here.

This project contains no Apple artwork. Apple, macOS, Finder and the other app names are trademarks of
Apple Inc.; this is an independent project, not affiliated with or endorsed by Apple or KDE. Only use icon
images you have the right to use.
