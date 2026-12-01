# SPDX-License-Identifier: GPL-3.0-or-later
"""Icon Studio core: find app artwork, apply macOS 26 icon looks, build the icon themes.

Rendering uses the icon toolset of the macOS Tahoe Liquid KDE theme
(https://github.com/lestercorderomurillo/macos-tahoe-liquid-kde), so every look matches
the rest of that desktop. Settings live in ~/.config/icon-studio/settings.json.
"""
from __future__ import annotations

import copy
import functools
import glob
import json
import os
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

from . import glass

HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "icon-studio"
DATA_HOME = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share"))
CACHE = Path(os.environ.get("XDG_CACHE_HOME", HOME / ".cache")) / "icon-studio"
SETTINGS = CONFIG / "settings.json"
CUSTOM_IMAGES = CONFIG / "images"
ICONS = DATA_HOME / "icons"


def _read_settings_file() -> dict:
    try:
        return json.loads(SETTINGS.read_text())
    except (OSError, ValueError):
        return {}


_boot = _read_settings_file()
PNG_ROOT = Path(os.path.expanduser(os.environ.get("ICON_STUDIO_PNG_DIR")
                                   or _boot.get("png_dir") or DATA_HOME / "icon-studio/pngs"))
TAHOE_REPO = Path(os.path.expanduser(os.environ.get("ICON_STUDIO_TAHOE_REPO")
                                     or _boot.get("tahoe_repo") or HOME / "macos-tahoe-liquid-kde"))

# ---------------------------------------------------------------- toolset (GPL-3.0, imported at runtime)
M = T = digest = None
TOOLSET_ERROR: str | None = None


def _load_toolset() -> None:
    global M, T, digest, TOOLSET_ERROR
    scripts = TAHOE_REPO / "src/scripts"
    if not (scripts / "icon_materials.py").is_file():
        TOOLSET_ERROR = (f"The macOS Tahoe Liquid KDE theme was not found in {TAHOE_REPO}.\n"
                         "Clone https://github.com/lestercorderomurillo/macos-tahoe-liquid-kde there, "
                         "or set \"tahoe_repo\" in ~/.config/icon-studio/settings.json "
                         "(or the ICON_STUDIO_TAHOE_REPO environment variable).")
        return
    sys.path.insert(0, str(scripts))
    try:
        import icon_materials as _m
        import icon_toolset as _t
        from icon_sources import digest as _d
    except Exception as error:  # incompatible toolset version
        TOOLSET_ERROR = f"Could not load the icon toolset from {scripts}: {error}"
        return
    M, T, digest = _m, _t, _d
    original_raster = M.raster

    def raster_fit(source: Path, size: int) -> Image.Image:
        """Like the toolset's raster(), but small PNGs are scaled up to fill the canvas."""
        if source.suffix.lower() == ".svg":
            return original_raster(source, size)
        with Image.open(source) as opened:
            image = opened.convert("RGBA")
        scale = size / max(image.width, image.height)
        image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))),
                             Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (size, size))
        canvas.alpha_composite(image, ((size - image.width) // 2, (size - image.height) // 2))
        return canvas

    M.raster = raster_fit  # prepare_source() looks raster up at call time


_load_toolset()


def require_toolset() -> None:
    if TOOLSET_ERROR:
        raise RuntimeError(TOOLSET_ERROR)


APP_DIRS = [
    Path("/usr/share/applications"),
    DATA_HOME / "applications",
    Path("/var/lib/flatpak/exports/share/applications"),
    DATA_HOME / "flatpak/exports/share/applications",
]
ICON_SEARCH = [
    DATA_HOME / "icons/hicolor", Path("/usr/share/icons/hicolor"),
    Path("/var/lib/flatpak/exports/share/icons/hicolor"),
    DATA_HOME / "flatpak/exports/share/icons/hicolor", Path("/usr/share/pixmaps"),
]

# theme folder -> (display name, PNG style, parent theme, default look)
THEMES = {
    "MacPNG-Clear": ("macOS PNG (Clear)", "clear", "MacTahoeLiquidKde-Icons-dark", "clear-light"),
    "MacPNG-Dark": ("macOS PNG (Dark)", "dark", "MacTahoeLiquidKde-Icons-dark", "dark"),
    "MacPNG-Light": ("macOS PNG (Light)", "light", "MacTahoeLiquidKde-Icons", "default"),
}
# PNG style -> folder names looked for inside the PNG folder (first one that exists wins)
STYLE_DIRS = {"clear": ["Clear", "Clear.BAK"], "dark": ["Dark"], "light": ["Light"]}
STYLE_DIRS.update({k: [v] if isinstance(v, str) else v for k, v in _boot.get("png_folders", {}).items()})

LOOKS = {  # key -> label, as in macOS 26 "Icon & widget style"
    "asis": "As is",
    "default": "Default",
    "dark": "Dark",
    "clear-light": "Clear Light",
    "clear-dark": "Clear Dark",
    "tinted-light": "Tinted Light",
    "tinted-dark": "Tinted Dark",
    "liquid-light": "Liquid Glass Light",
    "liquid-dark": "Liquid Glass Dark",
}
GLASS_LOOKS = ("clear", "liquid")
TINTS = ["#007aff", "#a550a7", "#f74f9e", "#ff5257", "#f7821b", "#ffc600", "#62ba46", "#8c8c8c"]

# Generated artwork borrowed from another app: icon name -> artwork name in the theme
ALIASES = {
    "com.rtosta.zapzap": "whatsapp", "zapzap": "whatsapp",
    "org.vinegarhq.Sober": "roblox", "sober": "roblox",
    "claude-desktop": "claude",
}
ALIASES.update(_boot.get("aliases", {}))

# Your PNG file name (without .png) -> icon names apps ask for (first name is the main one)
MAPPING = {
    "Finder": ["org.kde.dolphin", "system-file-manager", "dolphin"],
    "Apps": ["view-app-grid"],
    "App Store": ["plasmadiscover", "org.kde.discover"],
    "Calculator": ["accessories-calculator", "org.kde.kcalc", "kcalc"],
    "Calendar": ["korganizer", "org.kde.korganizer"],
    "Contacts": ["kaddressbook", "org.kde.kaddressbook"],
    "Mail": ["kmail", "kmail2", "org.kde.kmail2"],
    "Photos": ["gwenview", "org.kde.gwenview"],
    "Music": ["elisa", "org.kde.elisa"],
    "Quicktime": ["dragonplayer", "org.kde.dragonplayer"],
    "Preview": ["okular", "org.kde.okular"],
    "System Settings": ["preferences-system", "systemsettings", "org.kde.systemsettings"],
    "Terminal": ["utilities-terminal", "org.kde.konsole", "konsole", "kitty"],
    "TextEdit": ["kwrite", "org.kde.kwrite", "accessories-text-editor"],
    "Photo Booth": ["kamoso", "org.kde.kamoso"],
    "Phone": ["kdeconnect", "org.kde.kdeconnect", "org.kde.kdeconnect.app"],
    "Messages": ["org.kde.neochat"],
    "News": ["akregator", "org.kde.akregator"],
    "Passwords": ["kwalletmanager", "org.kde.kwalletmanager"],
    "Numbers": ["libreoffice-calc"],
    "Pages": ["libreoffice-writer"],
    "Keynote": ["libreoffice-impress"],
    "Freeform": ["libreoffice-draw"],
    "Notes": ["knotes", "org.kde.knotes"],
    "Clock": ["kclock", "org.kde.kclock"],
    "Tips": ["help-browser", "khelpcenter", "org.kde.khelpcenter"],
    "Screenshot": ["spectacle", "org.kde.spectacle"],
    "Screen Sharing": ["krdc", "org.kde.krdc"],
    "System Information": ["hwinfo", "org.kde.kinfocenter"],
    "Dictionary": ["accessories-dictionary"],
    "Games": ["applications-games"],
    "Custom/Zed": ["dev.zed.Zed", "zed"],
    "Custom/Spotify": ["com.spotify.Client", "spotify-client", "spotify"],
    "Trash": ["user-trash"],
    "Trash Full": ["user-trash-full"],
}
MAPPING.update(_boot.get("mapping", {}))
PLACES = {"user-trash", "user-trash-full"}
EXTRA_ITEMS = [("Launchpad", "view-app-grid"), ("Trash", "user-trash"), ("Trash (full)", "user-trash-full")]

INDEX = """[Icon Theme]
Name={name}
Comment=Built by Icon Studio
Inherits={parent},MacTahoeLiquidKde-Icons,hicolor,breeze
Directories=256x256/apps,256x256/places

[256x256/apps]
Size=256
Context=Applications
Type=Scalable
MinSize=16
MaxSize=512

[256x256/places]
Size=256
Context=Places
Type=Scalable
MinSize=16
MaxSize=512
"""

DEFAULT_APP = {"source": "auto", "look": "theme", "tint": None,
               "opacity": 1.0, "brightness": 1.0, "saturation": 1.0, "frost": 0.0,
               "specular": 0.8, "translucency": 0.5, "shadow": 0.5, "dark": 0.0}
GLASS_KEYS = ("specular", "translucency", "shadow", "dark")
SOURCE_LABELS = {"macos": "macOS artwork", "png:clear": "My PNG – Clear", "png:dark": "My PNG – Dark",
                 "png:light": "My PNG – Light", "custom": "Custom image", "own": "App's own icon"}


# ---------------------------------------------------------------- settings
def load_settings() -> dict:
    data = _read_settings_file()
    themes = data.setdefault("themes", {})
    for folder, (_, _, _, look) in THEMES.items():
        t = themes.setdefault(folder, {})
        t.setdefault("look", look)
        t.setdefault("tint", TINTS[0])
        t.setdefault("use_pngs", True)
        t.setdefault("apps", {})
        g = t.setdefault("glass", {})
        for k in GLASS_KEYS + ("frost",):
            g.setdefault(k, DEFAULT_APP[k])
    return data


def save_settings(data: dict) -> None:
    CONFIG.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True))
    tmp.replace(SETTINGS)


def set_png_dir(path: Path, data: dict) -> None:
    global PNG_ROOT
    PNG_ROOT = Path(path)
    data["png_dir"] = str(PNG_ROOT)
    save_settings(data)


def app_settings(data: dict, theme: str, icon: str) -> dict:
    merged = copy.deepcopy(DEFAULT_APP)
    merged.update(data["themes"][theme]["apps"].get(main_name(icon), {}))
    return merged


# ---------------------------------------------------------------- discovery
_ALIAS_GROUPS = {name: names for names in MAPPING.values() for name in names}


def main_name(icon: str) -> str:
    return _ALIAS_GROUPS.get(icon, [icon])[0]


def names_for(icon: str) -> list[str]:
    return list(_ALIAS_GROUPS.get(icon, [icon]))


def style_dir(style: str) -> Path | None:
    for name in STYLE_DIRS.get(style, []):
        if (PNG_ROOT / name).is_dir():
            return PNG_ROOT / name
    return None


def user_png(icon: str, style: str) -> Path | None:
    folder = style_dir(style)
    if folder is None:
        return None
    for png, names in MAPPING.items():
        if icon in names:
            path = folder / f"{png}.png"
            return path if path.is_file() else None
    return None


def discover_apps() -> list[tuple[str, str]]:
    """Visible installed apps as (display name, icon name), one row per icon."""
    seen: dict[str, str] = {}
    for folder in APP_DIRS:
        for desktop in sorted(folder.glob("*.desktop")):
            try:
                text = desktop.read_text(errors="ignore")
            except OSError:
                continue
            if "\nNoDisplay=true" in text:
                continue
            name = icon = None
            in_main = False
            for line in text.splitlines():
                if line.startswith("["):
                    in_main = line.strip() == "[Desktop Entry]"
                elif in_main and line.startswith("Name=") and name is None:
                    name = line[5:].strip()
                elif in_main and line.startswith("Icon=") and icon is None:
                    icon = line[5:].strip()
            if icon and name and not icon.startswith("/"):
                seen.setdefault(main_name(icon), name)
    for label, icon in EXTRA_ITEMS:
        seen.setdefault(icon, label)
    return sorted(((n, i) for i, n in seen.items()), key=lambda x: x[0].lower())


_base_lock = threading.Lock()
_base_entries: dict[str, Path] | None = None


def base_entries() -> dict[str, Path]:
    """Icon name -> MacTahoe source artwork (unpacked once into the cache)."""
    global _base_entries
    require_toolset()
    with _base_lock:
        if _base_entries is not None:
            return _base_entries
        archive = TAHOE_REPO / "src/offline/icons" / f"{T.BASE}.tar.zst"
        stamp = CACHE / "base.stamp"
        root = CACHE / "base"
        key = f"{archive.stat().st_mtime_ns}:{archive.stat().st_size}"
        if not (stamp.is_file() and stamp.read_text() == key and root.is_dir()):
            shutil.rmtree(root, ignore_errors=True)
            root.mkdir(parents=True)
            subprocess.run(["tar", "--zstd", "-xf", str(archive), "-C", str(root)], check=True)
            stamp.write_text(key)
        entries = {}
        apps = root / T.BASE / "apps/scalable"
        for path in sorted(apps.iterdir(), key=lambda p: (p.suffix.lower() == ".svg", p.suffix == p.suffix.lower(), p.name)):
            if path.suffix.lower() in (".svg", ".png") and path.is_file():
                entries[path.stem] = path
        for name in ("user-trash", "user-trash-full"):
            p = root / T.BASE / "places/scalable" / f"{name}.svg"
            if p.is_file():
                entries[name] = p
        _base_entries = entries
        return entries


@functools.lru_cache(maxsize=None)
def own_icon(icon: str) -> Path | None:
    """The app's original icon file (hicolor / pixmaps), biggest available."""
    best, best_size = None, -1
    for root in ICON_SEARCH:
        if not root.is_dir():
            continue
        for ext in (".svg", ".png"):
            for path in root.glob(f"**/{icon}{ext}"):
                size = 10_000 if ext == ".svg" else next(
                    (int(p.split("x")[0]) for p in path.parts if "x" in p and p.split("x")[0].isdigit()), 48)
                if size > best_size:
                    best, best_size = path, size
    return best


def sources_for(icon: str) -> dict[str, Path]:
    """All artwork a user can pick for an icon: key -> file."""
    out = {}
    base = base_entries()
    art = ALIASES.get(icon, icon)
    if art in base and art not in T.SYSTEM_MENU_ICONS:
        out["macos"] = base[art]
    for style in STYLE_DIRS:
        p = user_png(icon, style)
        if p:
            out[f"png:{style}"] = p
    custom = CUSTOM_IMAGES / f"{main_name(icon)}.png"
    if custom.is_file():
        out["custom"] = custom
    own = own_icon(icon)
    if own:
        out["own"] = own
    return out


def resolve(data: dict, theme: str, icon: str) -> tuple[Path | None, str, str, dict]:
    """Effective (source file, look, tint, parameters) for an icon in a theme."""
    t = data["themes"][theme]
    s = app_settings(data, theme, icon)
    srcs = sources_for(icon)
    style = THEMES[theme][1]
    source_key = s["source"]
    look_now = t["look"] if s["look"] == "theme" else s["look"]
    if look_now.startswith("clear"):
        style = "clear"
    elif look_now.startswith(("liquid", "tinted", "default")):
        style = "light"
    elif look_now == "dark":
        style = "dark"
    if source_key == "auto":
        # Your own design wins: the matching style first, then your Light (colour) design,
        # which Clear/Tinted/Liquid Glass can be made from, like macOS does.
        fallbacks = [f"png:{style}"] + (["png:light", "png:dark"] if style != "dark" else [])
        mine = next((k for k in fallbacks if k in srcs), None) if t["use_pngs"] else None
        if mine:
            source_key = mine
        elif "macos" in srcs:
            source_key = "macos"
        elif t["use_pngs"] and "png:light" in srcs:
            source_key = "png:light"
        elif "own" in srcs:
            source_key = "own"
        else:
            source_key = next(iter(srcs), None)
    look = s["look"]
    params = dict(s)
    if look == "theme":
        look = t["look"]
        if look.split("-")[0] in GLASS_LOOKS:
            params.update(t["glass"])
        if s["source"] == "auto" and look in ("default", "dark") and source_key == f"png:{style}":
            look = "asis"  # your PNG already is exactly this design
    tint = s["tint"] or t["tint"]
    path = srcs.get(source_key) if source_key else None
    if path is not None:
        params["_clear_png"] = source_key == "png:clear"
    return path, look, tint, params


# ---------------------------------------------------------------- rendering
_prep_cache: dict = {}
_prep_lock = threading.Lock()
_dark_art = None


def _prepared(path: Path, size: int, regular: bool):
    if size > 256:  # full-size builds: no cache, keeps memory low
        return M.prepare_source(path, size, clean_rim=regular, regular_only=regular)
    key = (str(path), path.stat().st_mtime_ns, size, regular)
    with _prep_lock:
        if key in _prep_cache:
            return _prep_cache[key]
    prepared = M.prepare_source(path, size, clean_rim=regular, regular_only=regular)
    with _prep_lock:
        if len(_prep_cache) > 60:
            _prep_cache.clear()
        _prep_cache[key] = prepared
    return prepared


def _dark_override(path: Path) -> Path | None:
    global _dark_art
    if _dark_art is None:
        try:
            _dark_art = T.installer_dark_sources()
        except Exception:
            _dark_art = {}
    try:
        return _dark_art.get(digest(path.resolve()))
    except OSError:
        return None


def render_look(path: Path, look: str, tint: str, size: int = 512, params: dict | None = None) -> Image.Image:
    require_toolset()
    rgb = T.color(tint) if tint else (0, 122, 255)
    params = params or DEFAULT_APP
    gp = {k: params.get(k, DEFAULT_APP[k]) for k in GLASS_KEYS}
    gp["blur"] = params.get("frost", 0.0)
    if look.startswith("clear-"):
        mode = look.split("-")[1]
        if params.get("_clear_png"):
            shape, logo = glass.clear_mask_from_luminance(M.raster(path, size))
        else:
            shape, logo = glass.clear_mask_from_layers(_prepared(path, size, False))
        return glass.render_clear(shape, logo, mode, gp)
    if look.startswith("liquid-"):
        return glass.render_liquid(_prepared(path, size, False), look.split("-")[1], gp)
    if look == "asis":
        return M.raster(path, size)
    if look == "default":
        return _prepared(path, size, True)[0].copy()
    if look == "dark":
        override = _dark_override(path) if path.suffix.lower() == ".svg" else None
        if override is not None:
            return M.raster(override, size)
        prepared = _prepared(path, size, True)
        if prepared[2] == "vector-light":
            return M.render_installer(prepared, "regular", "dark", rgb)
        return _darken(prepared[0])
    style, mode = look.split("-")
    style = "glass" if style == "tinted" else "clear"
    return M.render_installer(_prepared(path, size, False), style, mode, rgb)


def _darken(image: Image.Image) -> Image.Image:
    """Dark look for artwork without reviewed dark art: turn a light plate dark."""
    rgb = image.convert("RGB")
    lum = rgb.convert("L")
    light_plate = lum.point(lambda v: 255 if v > 200 else 0).filter(ImageFilter.GaussianBlur(2))
    dark = ImageEnhance.Brightness(rgb).enhance(0.18)
    out = Image.composite(dark, rgb, light_plate).convert("RGBA")
    out.putalpha(image.getchannel("A"))
    return out


def adjust(image: Image.Image, s: dict) -> Image.Image:
    """Per-app sliders: frost, brightness, colour (saturation), transparency."""
    img = image
    if s.get("frost", 0) > 0:
        radius = s["frost"] * img.width / 40
        blurred = img.convert("RGBa").filter(ImageFilter.GaussianBlur(radius)).convert("RGBA")
        mixed = Image.blend(img, blurred, min(1.0, 0.35 + s["frost"] * 0.65))
        milk = Image.new("RGBA", img.size, (255, 255, 255, 0))
        milk.putalpha(img.getchannel("A").point(lambda a: round(a * 0.18 * s["frost"])))
        img = Image.alpha_composite(mixed, milk)
        img.putalpha(image.getchannel("A"))
    if s.get("brightness", 1) != 1:
        a = img.getchannel("A")
        img = ImageEnhance.Brightness(img.convert("RGB")).enhance(s["brightness"]).convert("RGBA")
        img.putalpha(a)
    if s.get("saturation", 1) != 1:
        a = img.getchannel("A")
        img = ImageEnhance.Color(img.convert("RGB")).enhance(s["saturation"]).convert("RGBA")
        img.putalpha(a)
    if s.get("opacity", 1) < 1:
        img = img.copy()
        img.putalpha(img.getchannel("A").point(lambda a: round(a * s["opacity"])))
    return img


def _after(look: str, s: dict) -> dict:
    """Frost is the glass Blur for Clear/Liquid Glass, so don't blur twice."""
    return {**s, "frost": 0.0} if look.split("-")[0] in GLASS_LOOKS else s


TILE = 0.875  # every icon's tile fills 87.5% of the square, like the MacTahoe artwork


def normalize(image: Image.Image, fill: float = TILE) -> Image.Image:
    """Scale and centre so the solid tile is the same size for every app."""
    alpha = image.getchannel("A")
    tile = alpha.point(lambda v: 255 if v > 60 else 0).getbbox()
    whole = alpha.point(lambda v: 255 if v > 4 else 0).getbbox()
    if not tile or not whole:
        return image
    size = image.width
    factor = fill * size / max(tile[2] - tile[0], tile[3] - tile[1])
    centred = abs((tile[0] + tile[2]) / 2 - size / 2) < 2 and abs((tile[1] + tile[3]) / 2 - size / 2) < 2
    if abs(factor - 1) < 0.01 and centred:
        return image
    part = image.crop(whole)
    part = part.resize((max(1, round(part.width * factor)), max(1, round(part.height * factor))),
                       Image.Resampling.LANCZOS)
    cx = (tile[0] + tile[2]) / 2 - whole[0]
    cy = (tile[1] + tile[3]) / 2 - whole[1]
    x = round(size / 2 - cx * factor)
    y = round(size / 2 - cy * factor)
    layer = Image.new("RGBA", (size * 3, size * 3), (0, 0, 0, 0))
    layer.alpha_composite(part, (x + size, y + size))
    return layer.crop((size, size, size * 2, size * 2))


def render_icon(data: dict, theme: str, icon: str, size: int = 512) -> Image.Image | None:
    path, look, tint, s = resolve(data, theme, icon)
    if path is None:
        return None
    return adjust(normalize(render_look(path, look, tint, size, s)), _after(look, s))


def render_custom(path: Path, look: str, tint: str, s: dict, size: int = 256) -> Image.Image:
    return adjust(normalize(render_look(path, look, tint, size, s)), _after(look, s))


# ---------------------------------------------------------------- building
def _write(theme: str, icon: str, image: Image.Image) -> None:
    out = ICONS / theme / "256x256"
    small = image.resize((256, 256), Image.Resampling.LANCZOS) if image.width != 256 else image
    for name in names_for(icon):
        sub = "places" if name in PLACES else "apps"
        (out / sub).mkdir(parents=True, exist_ok=True)
        small.save(out / sub / f"{name}.png")


def all_icons() -> list[str]:
    icons = {main_name(i) for _, i in discover_apps()}
    icons |= {names[0] for names in MAPPING.values()}
    return sorted(icons)


def build_icon(data: dict, theme: str, icon: str) -> bool:
    image = render_icon(data, theme, icon)
    if image is None:
        for name in names_for(icon):
            for sub in ("apps", "places"):
                (ICONS / theme / "256x256" / sub / f"{name}.png").unlink(missing_ok=True)
        return False
    _write(theme, icon, image)
    return True


def build_theme(data: dict, theme: str, progress=None) -> int:
    require_toolset()
    name, _style, parent, _ = THEMES[theme]
    out = ICONS / theme
    shutil.rmtree(out, ignore_errors=True)
    (out / "256x256/apps").mkdir(parents=True)
    (out / "256x256/places").mkdir(parents=True)
    base_entries()
    icons = all_icons()
    done = 0
    lock = threading.Lock()

    def job(icon):
        nonlocal done
        try:
            ok = build_icon(data, theme, icon)
        except Exception as error:  # one broken artwork must not stop the theme
            print(f"{theme}: {icon}: {error}", file=sys.stderr)
            ok = False
        with lock:
            done += 1
            if progress:
                progress(done, len(icons))
        return ok

    with ThreadPoolExecutor(max_workers=8) as pool:
        count = sum(pool.map(job, icons))
    (out / "index.theme").write_text(INDEX.format(name=name, parent=parent))
    refresh_cache(theme)
    return count


def build_all(themes: list[str] | None = None, verbose: bool = True) -> None:
    data = load_settings()
    save_settings(data)
    for theme in themes or list(THEMES):
        count = build_theme(data, theme)
        if verbose:
            print(f"{theme}: {count} icons -> {ICONS / theme}")


# ---------------------------------------------------------------- desktop integration (KDE Plasma)
def refresh_cache(theme: str) -> None:
    if shutil.which("gtk-update-icon-cache"):
        subprocess.run(["gtk-update-icon-cache", "-f", "-q", "-t", str(ICONS / theme)], check=False)
    (Path(os.environ.get("XDG_CACHE_HOME", HOME / ".cache")) / "icon-cache.kcache").unlink(missing_ok=True)


def current_theme() -> str:
    if shutil.which("kreadconfig6"):
        r = subprocess.run(["kreadconfig6", "--group", "Icons", "--key", "Theme"], capture_output=True, text=True)
        return r.stdout.strip()
    return ""


@functools.lru_cache(maxsize=1)
def _changeicons() -> str | None:
    found = shutil.which("plasma-changeicons")
    if found:
        return found
    for pattern in ("/usr/libexec/plasma-changeicons", "/usr/lib/*/libexec/plasma-changeicons",
                    "/usr/lib/libexec/plasma-changeicons", "/usr/lib64/libexec/plasma-changeicons"):
        hits = glob.glob(pattern)
        if hits:
            return hits[0]
    return None


def _set_icon_theme(theme: str) -> None:
    tool = _changeicons()
    if tool:
        subprocess.run([tool, theme], check=False, capture_output=True)
    elif shutil.which("kwriteconfig6"):
        subprocess.run(["kwriteconfig6", "--file", "kdeglobals", "--group", "Icons", "--key", "Theme", theme], check=False)


def activate(theme: str) -> None:
    refresh_cache(theme)
    _set_icon_theme(theme)


def reload_desktop_icons() -> None:
    theme = current_theme()
    if theme in THEMES:
        refresh_cache(theme)
        # Switching away and back makes Plasma and running apps drop cached icons.
        _set_icon_theme(THEMES[theme][2])
        _set_icon_theme(theme)
