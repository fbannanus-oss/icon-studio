# Changelog

All notable changes to Icon Studio are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [1.0.0] – 2026-12-01

First public release.

### Added
- Icon Studio window (PySide6) to style app icons like macOS 26 *Icon & widget style*:
  **Default, Dark, Clear (Light/Dark), Tinted (Light/Dark) and Liquid Glass (Light/Dark)**.
- Icon Composer-style glass controls: Specular, Blur, Translucency, Dark, Shadow.
- Per-app overrides: look, tint colour, artwork (PNG, SVG, JPG, WEBP), transparency, blur, brightness, colour.
- Three generated icon themes – `MacPNG-Clear`, `MacPNG-Dark`, `MacPNG-Light` – that cover every installed app,
  restyling apps that have no macOS-style artwork from their own icon.
- Optional folder of your own PNG icons (`Clear/`, `Dark/`, `Light/`, `Custom/`), matched by name.
- Every icon is scaled to the same tile size, so the Dock looks even.
- Command line: `icon-studio build`, `icon-studio use THEME`, `icon-studio themes`.
- `install.sh` / `uninstall.sh` for a per-user install without root.

[1.0.0]: https://github.com/fbannanus-oss/icon-studio/releases/tag/v1.0.0
