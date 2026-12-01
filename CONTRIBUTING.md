# Contributing

Thanks for wanting to help! Bug reports, ideas and pull requests are all welcome.

## Reporting a bug

Open an issue with the **Bug report** template and include:

- your distribution and Plasma version (`plasmashell --version`)
- the output of `icon-studio themes`
- what you did, what you expected, and what happened (a screenshot helps)

## Working on the code

```bash
git clone https://github.com/fbannanus-oss/icon-studio.git
cd icon-studio
python3 -m icon_studio            # run from the checkout, no install needed
python3 -m icon_studio build --no-reload
```

| File | What it does |
|---|---|
| `icon_studio/core.py` | finds each app's artwork, applies the looks, writes the icon themes |
| `icon_studio/glass.py` | the Clear and Liquid Glass rendering |
| `icon_studio/app.py` | the window |
| `icon_studio/__main__.py` | the command line |

Before opening a pull request:

```bash
python3 -m compileall -q icon_studio
bash -n install.sh uninstall.sh
```

## Rules

- **No Apple artwork or other icons you don't have the rights to.** The repository ignores `*.png` outside
  `docs/` for this reason. Screenshots in `docs/` are fine.
- Keep it working without root and on Plasma 6 / Wayland.
- By contributing you agree that your work is licensed under GPL-3.0-or-later.
