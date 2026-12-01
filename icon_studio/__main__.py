# SPDX-License-Identifier: GPL-3.0-or-later
"""Command line: `icon-studio` opens the window, `icon-studio build` rebuilds the themes."""
from __future__ import annotations

import argparse
import sys

from . import __version__


def main() -> int:
    parser = argparse.ArgumentParser(prog="icon-studio", description=__doc__)
    parser.add_argument("--version", action="version", version=f"Icon Studio {__version__}")
    commands = parser.add_subparsers(dest="command")
    build = commands.add_parser("build", help="rebuild the icon themes (e.g. after installing apps)")
    build.add_argument("--theme", action="append", help="only this theme (MacPNG-Clear, MacPNG-Dark, MacPNG-Light)")
    build.add_argument("--no-reload", action="store_true", help="don't refresh the desktop's icons afterwards")
    use = commands.add_parser("use", help="switch the desktop to one of the themes")
    use.add_argument("theme")
    commands.add_parser("themes", help="list the themes and where your PNGs are read from")
    args = parser.parse_args()

    if args.command is None:
        from .app import main as gui
        return gui([sys.argv[0]])

    from . import core
    if core.TOOLSET_ERROR:
        print(core.TOOLSET_ERROR, file=sys.stderr)
        return 1
    if args.command == "build":
        unknown = set(args.theme or []) - set(core.THEMES)
        if unknown:
            parser.error(f"unknown theme: {', '.join(sorted(unknown))}")
        core.build_all(args.theme)
        if not args.no_reload and core.current_theme() in core.THEMES:
            core.reload_desktop_icons()
    elif args.command == "use":
        if args.theme not in core.THEMES:
            parser.error(f"unknown theme {args.theme!r}; choose from {', '.join(core.THEMES)}")
        core.activate(args.theme)
    elif args.command == "themes":
        active = core.current_theme()
        for key, (name, style, parent, look) in core.THEMES.items():
            folder = core.style_dir(style)
            print(f"{'*' if key == active else ' '} {key:14s} {name:20s} PNGs: {folder or '(none)'}")
        print(f"\nPNG folder:  {core.PNG_ROOT}\nTheme repo:  {core.TAHOE_REPO}\nSettings:    {core.SETTINGS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
