# SPDX-License-Identifier: GPL-3.0-or-later
"""macOS 26 Clear and Liquid Glass icon looks.

Clear: see-through glass tile (the wallpaper shows through), white logo, bright glass rim.
Liquid Glass: the app's own colours rendered as glass layers, like Apple's Icon Composer
(Specular, Blur, Translucency, Dark, Shadow).
"""
from __future__ import annotations

from PIL import Image, ImageChops, ImageFilter, ImageOps

DEFAULT_GLASS = {"specular": 0.8, "translucency": 0.5, "shadow": 0.5, "dark": 0.0, "blur": 0.0}


# ---------------------------------------------------------------- small helpers
def _shift(mask: Image.Image, dx: int, dy: int) -> Image.Image:
    out = Image.new(mask.mode, mask.size, 0)
    out.paste(mask, (dx, dy))
    return out


def _erode(mask: Image.Image, radius: float) -> Image.Image:
    if radius <= 0:
        return mask
    return mask.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: max(0, min(255, (v - 200) * 5)))


def _smooth(lo: float, hi: float, gamma: float = 1.0):
    def f(v):
        t = max(0.0, min(1.0, (v / 255 - lo) / max(1e-6, hi - lo)))
        t = t * t * (3 - 2 * t)
        return round(255 * t ** gamma)
    return f


def _scale(mask: Image.Image, factor: float) -> Image.Image:
    return mask.point(lambda v: max(0, min(255, round(v * factor))))


def _percentiles(lum: Image.Image, shape: Image.Image, lo: float, hi: float) -> tuple[int, int]:
    hist = lum.histogram(mask=shape.point(lambda a: 255 if a > 200 else 0))
    total = sum(hist) or 1
    acc, plo, phi = 0, 0, 255
    for value, count in enumerate(hist):
        prev = acc
        acc += count
        if prev < total * lo <= acc:
            plo = value
        if prev < total * hi <= acc:
            phi = value
    return plo, max(phi, plo + 1)


def _fill(size, rgb, alpha: Image.Image) -> Image.Image:
    layer = Image.new("RGBA", size, (*rgb, 0))
    layer.putalpha(alpha)
    return layer


def _rim(shape: Image.Image, width: float) -> Image.Image:
    """Specular rim: strong on the top-left edge, softer bottom-right, thin all round."""
    d = max(1, round(width))
    tl = ImageChops.subtract(shape, _shift(shape, d, d))
    br = ImageChops.subtract(shape, _shift(shape, -d, -d))
    ring = ImageChops.subtract(shape, _erode(shape, width * 0.8))
    rim = ImageChops.add(ImageChops.add(tl, _scale(br, 0.6)), _scale(ring, 0.35))
    rim = rim.filter(ImageFilter.GaussianBlur(width * 0.45))
    return ImageChops.multiply(rim, shape)


def _fresnel(shape: Image.Image, width: float) -> Image.Image:
    """Glass looks brighter near its edges (thickness seen at an angle)."""
    inner = _erode(shape, width).filter(ImageFilter.GaussianBlur(width * 0.8))
    return ImageChops.multiply(ImageChops.subtract(shape, inner), shape)


def _vertical(size, top: float, bottom: float, stop: float = 1.0) -> Image.Image:
    w, h = size
    col = Image.new("L", (1, h))
    for y in range(h):
        t = min(1.0, y / max(1, h * stop))
        col.putpixel((0, y), round(255 * (top + (bottom - top) * t)))
    return col.resize((w, h))


# ---------------------------------------------------------------- layers
def split_layers(prepared) -> tuple[Image.Image, Image.Image, Image.Image]:
    """(shape, plate, glyph) from the toolset's prepared artwork, or by colour if flat."""
    image, _mask, _cls, artwork, _ = prepared
    shape = image.getchannel("A")
    background = image.info.get("icon_background")
    if background is not None and artwork is not None:
        return shape, background, artwork
    # Flat picture: the tile is whatever matches the colour just inside the edge.
    ring = ImageChops.subtract(_erode(shape, image.width * 0.03), _erode(shape, image.width * 0.08))
    rgb = image.convert("RGB")
    ring_mask = ring.point(lambda v: 255 if v > 128 else 0)
    plate_rgb = []
    for ch in rgb.split():
        hist = ch.histogram(mask=ring_mask)
        total, acc, median = sum(hist) or 1, 0, 128
        for value, count in enumerate(hist):
            acc += count
            if acc >= total / 2:
                median = value
                break
        plate_rgb.append(median)
    diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, tuple(plate_rgb)))
    r, g, b = diff.split()
    dist = ImageChops.lighter(ImageChops.lighter(r, g), b)
    glyph_mask = ImageChops.multiply(dist.point(_smooth(0.10, 0.28)), shape)
    glyph = image.copy()
    glyph.putalpha(glyph_mask)
    plate = image.copy()
    return shape, plate, glyph


# ---------------------------------------------------------------- Clear
def _norm(lum: Image.Image, mask: Image.Image, lo_p=0.08, hi_p=0.985) -> tuple[Image.Image, int]:
    lo, hi = _percentiles(lum, mask, lo_p, hi_p)
    return lum.point(lambda v: max(0, min(255, round(255 * (v - lo) / (hi - lo))))), hi - lo


def clear_mask_from_luminance(base: Image.Image) -> tuple[Image.Image, Image.Image]:
    """For pictures that already are Clear icons (grey tile, white logo): brighter = more logo."""
    shape = base.getchannel("A")
    norm, _ = _norm(ImageOps.grayscale(base.convert("RGB")), shape)
    return shape, ImageChops.multiply(norm.point(_smooth(0.30, 0.85, 0.9)), shape)


def clear_mask_from_layers(prepared) -> tuple[Image.Image, Image.Image]:
    """Logo layer becomes white glass; a strongly two-tone tile keeps its light half (Finder)."""
    shape, plate, glyph = split_layers(prepared)
    ga = glyph.getchannel("A")
    lum_g = ImageOps.grayscale(glyph.convert("RGB"))
    norm, spread = _norm(lum_g, ga, 0.05, 0.95)
    mask = ImageChops.multiply(ga, norm.point(lambda v: round(185 + 70 * v / 255))) if spread > 70 else ga
    lum_p = ImageOps.grayscale(plate.convert("RGB"))
    pnorm, pspread = _norm(lum_p, ImageChops.multiply(shape, ImageOps.invert(ga)), 0.05, 0.95)
    if pspread > 90:
        mask = ImageChops.lighter(mask, ImageChops.multiply(_scale(pnorm.point(_smooth(0.55, 0.95)), 0.85), shape))
    return shape, ImageChops.multiply(mask, shape)


def render_clear(shape: Image.Image, glyph: Image.Image, mode: str, p: dict) -> Image.Image:
    """See-through tile + white logo. `glyph` = how much logo each pixel is (L mask)."""
    p = {**DEFAULT_GLASS, **p}
    size = shape.size
    w = shape.width
    if p["blur"] > 0:
        glyph = glyph.filter(ImageFilter.GaussianBlur(w * 0.004 * p["blur"]))

    light = mode != "dark"
    tr = p["translucency"]
    plate_alpha = (0.05 + 0.42 * (1 - tr)) if light else (0.18 + 0.55 * (1 - tr))
    plate_alpha = min(0.95, plate_alpha + 0.18 * p["blur"])
    dark = p["dark"]
    plate_rgb = tuple(round(c * (1 - dark)) for c in ((255, 255, 255) if light else (20, 22, 28)))
    glyph_rgb = (255, 255, 255) if light else (232, 235, 242)

    grad = _vertical(size, 1.25, 0.80)
    plate_a = ImageChops.multiply(_scale(shape, plate_alpha), grad)
    out = _fill(size, plate_rgb, plate_a)
    # milky glass is brighter along its edges
    out.alpha_composite(_fill(size, (255, 255, 255), _scale(_fresnel(shape, w * 0.05), 0.16 * p["specular"])))
    # logo floats a little above the glass
    if p["shadow"] > 0:
        shadow = _shift(glyph, 0, round(w * 0.012)).filter(ImageFilter.GaussianBlur(w * 0.016))
        shadow = ImageChops.multiply(_scale(shadow, (0.30 if light else 0.45) * p["shadow"]), shape)
        out.alpha_composite(_fill(size, (10, 20, 45), shadow))
    out.alpha_composite(_fill(size, glyph_rgb, _scale(glyph, 0.96 if light else 0.92)))
    # glass rim
    out.alpha_composite(_fill(size, (255, 255, 255), _scale(_rim(shape, w * 0.014), 0.95 * p["specular"])))
    return out


# ---------------------------------------------------------------- Liquid Glass
def render_liquid(prepared, mode: str, p: dict) -> Image.Image:
    p = {**DEFAULT_GLASS, **p}
    shape, plate, glyph = split_layers(prepared)
    size = plate.size
    w = plate.width
    dark = max(p["dark"], 0.55 if mode == "dark" else 0.0)
    tr = p["translucency"]

    plate = plate.convert("RGBA")
    if p["blur"] > 0:  # frosted: colours melt together like thick glass
        a = plate.getchannel("A")
        plate = plate.convert("RGBa").filter(ImageFilter.GaussianBlur(w * 0.03 * p["blur"])).convert("RGBA")
        plate.putalpha(a)
        plate.alpha_composite(_fill(size, (255, 255, 255), _scale(a, 0.18 * p["blur"])))
    if dark > 0:
        a = plate.getchannel("A")
        plate = Image.blend(plate, Image.new("RGBA", size, (8, 8, 12, 255)), dark * 0.85)
        plate.putalpha(a)
    plate.putalpha(_scale(plate.getchannel("A"), 1 - 0.45 * tr))

    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.alpha_composite(plate)
    # glossy top light and edge thickness
    gloss = ImageChops.multiply(_scale(shape, 0.30 * p["specular"]), _vertical(size, 1.0, 0.0, 0.55))
    out.alpha_composite(_fill(size, (255, 255, 255), gloss))
    out.alpha_composite(_fill(size, (255, 255, 255), _scale(_fresnel(shape, w * 0.05), 0.22 * p["specular"])))

    gmask = glyph.getchannel("A")
    if p["shadow"] > 0:
        shadow = _shift(gmask, 0, round(w * 0.014)).filter(ImageFilter.GaussianBlur(w * 0.02))
        out.alpha_composite(_fill(size, (0, 0, 10), ImageChops.multiply(_scale(shadow, 0.40 * p["shadow"]), shape)))
    # logo as a glass layer: a touch lighter and see-through
    g = glyph.convert("RGBA")
    ga = gmask
    g = Image.blend(g, Image.new("RGBA", size, (255, 255, 255, 255)), 0.10 + (0.25 if dark > 0.3 else 0.0))
    if dark > 0.3:
        g = Image.blend(g, Image.new("RGBA", size, (230, 232, 240, 255)), 0.15)
    g.putalpha(_scale(ga, 1 - 0.35 * tr))
    out.alpha_composite(g)
    # bevel on the logo: light catches the top-left edge, bottom-right sinks
    d = max(1, round(w * 0.008))
    hl = ImageChops.subtract(ga, _shift(ga, d, d)).filter(ImageFilter.GaussianBlur(d * 0.6))
    sh = ImageChops.subtract(ga, _shift(ga, -d, -d)).filter(ImageFilter.GaussianBlur(d * 0.6))
    out.alpha_composite(_fill(size, (255, 255, 255), _scale(hl, 0.85 * p["specular"])))
    out.alpha_composite(_fill(size, (0, 0, 20), _scale(sh, 0.25 * p["specular"])))
    # glass rim of the tile
    out.alpha_composite(_fill(size, (255, 255, 255), _scale(_rim(shape, w * 0.014), 0.9 * p["specular"])))
    out.putalpha(ImageChops.darker(out.getchannel("A"), shape))
    return out
