#!/usr/bin/env python3
"""Astral Age — pilot for an 80s New Age space magic fantasy series.

Generates a 60 second vertical video (720x1280, 24 fps) entirely from code:
every visual is drawn procedurally with numpy/PIL and every sound is
synthesised with numpy. No borrowed footage, art, music or characters.

Structure: 8 shots x 7.5 s. A hooded traveller appears in shot 1 and returns
in the last shot. Run:  python3 generate_video.py  -> writes video.mp4
"""
import math
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 720, 1280
FPS = 24
DUR = 60.0
NFRAMES = int(DUR * FPS)
SHOT = DUR / 8.0

FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"

# ---------------------------------------------------------------- palette
INK = (11, 6, 32)        # deep indigo night
VIOLET = (88, 40, 160)
MAGENTA = (255, 94, 168)
CYAN = (89, 242, 255)
GOLD = (255, 210, 122)
PINK = (255, 150, 210)
SILVER = (210, 220, 235)


def clamp(a):
    return np.clip(a, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- backgrounds
def nebula(w, h, seed, top, bottom, blobs, tex_amt=16.0):
    """Soft airbrushed nebula sky: vertical gradient + gaussian colour blobs
    + fine cloud texture."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (yy / max(h - 1, 1))[..., None]
    img = np.array(top, dtype=np.float32) * (1 - t) + np.array(bottom, dtype=np.float32) * t
    for (cx, cy, r, color, strength) in blobs:
        d = ((xx - cx) ** 2 + (yy - cy) ** 2) / (2.0 * r * r)
        img += np.exp(-d)[..., None] * strength * np.array(color, dtype=np.float32)[None, None, :]
    small = rng.random((h // 10, w // 10)).astype(np.float32)
    tex = np.array(Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC),
                   dtype=np.float32) / 255.0
    img += ((tex - 0.5) * 2.0)[..., None] * np.array([tex_amt, tex_amt * 0.6, tex_amt * 1.4])[None, None, :]
    return clamp(img)


def star_layer(w, h, seed, n=420):
    """Transparent layer with scattered stars (some with cross flare)."""
    rng = np.random.default_rng(seed)
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for _ in range(n):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        r = rng.uniform(0.6, 2.1)
        b = int(rng.uniform(140, 255))
        col = (255, 255, 255, b) if rng.random() < 0.7 else (170, 225, 255, b)
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
        if r > 1.7 and rng.random() < 0.5:  # cross flare
            L = r * 5
            d.line([x - L, y, x + L, y], fill=(255, 255, 255, 90), width=1)
            d.line([x, y - L, x, y + L], fill=(255, 255, 255, 90), width=1)
    return lay


def glow_dot(layer, cx, cy, r, color, blur=18):
    """Soft radial glow dot on an RGBA layer."""
    g = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(g)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color + (255,))
    g = g.filter(ImageFilter.GaussianBlur(blur))
    layer.alpha_composite(g)


_GLOW_CACHE = {}


def glow_sprite(color, size=256):
    """Cached radial-gradient glow sprite (RGBA), cheap to paste scaled."""
    key = (color, size)
    if key in _GLOW_CACHE:
        return _GLOW_CACHE[key]
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    d = np.sqrt((xx - size / 2) ** 2 + (yy - size / 2) ** 2) / (size / 2)
    a = np.clip(1 - d, 0, 1) ** 2.2
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[..., 0], rgba[..., 1], rgba[..., 2] = color
    rgba[..., 3] = (a * 255).astype(np.uint8)
    spr = Image.fromarray(rgba, "RGBA")
    _GLOW_CACHE[key] = spr
    return spr


def paste_glow(img, cx, cy, r, color):
    spr = glow_sprite(color).resize((int(r * 2), int(r * 2)), Image.BICUBIC)
    img.alpha_composite(spr, (int(cx - r), int(cy - r)))


def rotated_variants(layer, count=36):
    """Pre-rotated copies of a square layer, one per count angles."""
    out = []
    for k in range(count):
        out.append(layer.rotate(k * 360.0 / count, resample=Image.BICUBIC,
                                center=(layer.width / 2, layer.height / 2)))
    return out


_VIGNETTE = None


def vignette():
    global _VIGNETTE
    if _VIGNETTE is None:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        _VIGNETTE = 1.0 - 0.22 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / 2
    return _VIGNETTE


def gradient_mask(mask, top_col, bot_col):
    """Fill a mask with a vertical gradient, return RGBA layer."""
    w, h = mask.size
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    top = np.array(top_col, dtype=np.float32)
    bot = np.array(bot_col, dtype=np.float32)
    grad = (top * (1 - yy) + bot * yy).astype(np.uint8)
    grad = np.repeat(grad, w, axis=1)
    rgba = np.dstack([grad, np.array(mask, dtype=np.uint8)])
    return Image.fromarray(rgba, "RGBA")


# ---------------------------------------------------------------- characters
def traveller_layer(scale_h, with_staff=False, rim=MAGENTA):
    """The hooded traveller, drawn as an original vector-style figure.
    Returns RGBA image of height ~scale_h (width ~0.52*scale_h)."""
    th = int(scale_h)
    tw = int(th * 0.52)
    lay = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    cx = tw / 2.0
    # --- cloak (mask -> vertical gradient) ---
    m = Image.new("L", (tw, th), 0)
    md = ImageDraw.Draw(m)
    md.polygon([
        (cx - tw * 0.16, th * 0.20), (cx + tw * 0.16, th * 0.20),
        (cx + tw * 0.20, th * 0.55), (cx + tw * 0.30, th * 0.97),
        (cx + tw * 0.10, th * 1.00), (cx - tw * 0.10, th * 1.00),
        (cx - tw * 0.30, th * 0.97), (cx - tw * 0.20, th * 0.55),
    ], fill=255)
    cloak = gradient_mask(m, (64, 32, 110), (14, 8, 40))
    lay.alpha_composite(cloak)
    # rim light on the cloak edge
    d.line([(cx - tw * 0.29, th * 0.96), (cx - tw * 0.19, th * 0.56),
            (cx - tw * 0.155, th * 0.21)], fill=rim + (200,), width=3)
    d.line([(cx + tw * 0.29, th * 0.96), (cx + tw * 0.19, th * 0.56),
            (cx + tw * 0.155, th * 0.21)], fill=CYAN + (140,), width=2)
    # gold sash
    d.line([(cx - tw * 0.17, th * 0.52), (cx + tw * 0.17, th * 0.62)],
           fill=GOLD + (230,), width=max(3, th // 90))
    # --- hood ---
    hr = tw * 0.27
    d.ellipse([cx - hr, th * 0.015, cx + hr, th * 0.015 + 2 * hr],
              fill=(52, 26, 96, 255))
    d.ellipse([cx - hr * 0.82, th * 0.03, cx + hr * 0.82, th * 0.03 + 2 * hr * 0.82],
              fill=(30, 14, 62, 255))
    # face void + glowing eyes
    fr = hr * 0.58
    d.ellipse([cx - fr, th * 0.055, cx + fr, th * 0.055 + 2 * fr], fill=(4, 2, 12, 255))
    ey, er = th * 0.115, max(2.5, th * 0.011)
    for s in (-1, 1):
        ex = cx + s * fr * 0.38
        d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(200, 250, 255, 255))
    # hood rim glow
    d.arc([cx - hr, th * 0.015, cx + hr, th * 0.015 + 2 * hr], 200, 340,
          fill=CYAN + (170,), width=3)
    if with_staff:
        sx = cx + tw * 0.34
        d.line([sx, th * 0.02, sx, th * 0.99], fill=(150, 120, 80, 255), width=max(4, th // 110))
        d.line([sx, th * 0.02, sx, th * 0.99], fill=(255, 220, 150, 160), width=2)
        glow_dot(lay, sx, th * 0.02, th * 0.055, CYAN, blur=10)
        d.ellipse([sx - th * 0.018, th * 0.002, sx + th * 0.018, th * 0.038],
                  fill=(230, 250, 255, 255))
    return lay


def sigil_layer(size, color=CYAN, accent=GOLD):
    """Glowing magic circle: rings, ticks, triangles, orbiting runes."""
    lay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = size / 2.0
    for r, wdt, col in ((0.48, 5, color), (0.40, 2, color), (0.30, 3, accent),
                        (0.20, 2, color)):
        d.ellipse([c - size * r, c - size * r, c + size * r, c + size * r],
                  outline=col + (220,), width=wdt)
    for k in range(24):
        a = math.radians(k * 15)
        r0, r1 = 0.40 * size, 0.48 * size
        d.line([c + r0 * math.cos(a), c + r0 * math.sin(a),
                c + r1 * math.cos(a), c + r1 * math.sin(a)],
               fill=color + (200,), width=3)
    for k in range(3):  # inner triangle
        a = math.radians(-90 + k * 120)
        b = math.radians(-90 + (k + 1) * 120)
        r = 0.30 * size
        d.line([c + r * math.cos(a), c + r * math.sin(a),
                c + r * math.cos(b), c + r * math.sin(b)], fill=accent + (230,), width=4)
    for k in range(8):  # rune dots on outer ring
        a = math.radians(k * 45 + 22)
        r = 0.44 * size
        x, y = c + r * math.cos(a), c + r * math.sin(a)
        d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=accent + (255,))
    glow = lay.filter(ImageFilter.GaussianBlur(size * 0.02))
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.alpha_composite(glow)
    out.alpha_composite(lay)
    return out


def pyramid_layer(w, h):
    """Chrome pyramid: two gradient faces + bright apex edge + reflection."""
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    apex = (w / 2, h * 0.06)
    bl, br, bc = (w * 0.06, h * 0.92), (w * 0.94, h * 0.92), (w / 2, h * 0.92)
    for pts, top_c, bot_c in (
            ([apex, bl, bc], (225, 235, 245), (70, 80, 110)),
            ([apex, bc, br], (255, 255, 255), (150, 160, 190))):
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).polygon(pts, fill=255)
        lay.alpha_composite(gradient_mask(m, top_c, bot_c))
    d.line([apex, bl], fill=(255, 255, 255, 230), width=3)
    d.line([apex, br], fill=(255, 255, 255, 230), width=3)
    d.line([apex, bc], fill=(120, 140, 170, 200), width=2)
    d.line([bl, br], fill=CYAN + (180,), width=3)
    return lay


def crystal(x, y, w, h, top_c, bot_c, angle=0):
    """One glowing crystal shard (elongated hexagon) as RGBA layer."""
    pad = 30
    lay = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    pts = [(pad + w / 2, pad), (pad + w, pad + h * 0.25), (pad + w * 0.82, pad + h),
           (pad + w * 0.18, pad + h), (pad, pad + h * 0.25)]
    m = Image.new("L", lay.size, 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    lay.alpha_composite(gradient_mask(m, top_c, bot_c))
    d.line(pts + [pts[0]], fill=(255, 255, 255, 200), width=2)
    d.line([(pad + w / 2, pad), (pad + w / 2, pad + h)], fill=(255, 255, 255, 120), width=2)
    if angle:
        lay = lay.rotate(angle, resample=Image.BICUBIC, expand=True)
    glow = lay.filter(ImageFilter.GaussianBlur(10))
    out = Image.new("RGBA", lay.size, (0, 0, 0, 0))
    out.alpha_composite(glow)
    out.alpha_composite(lay)
    return out, (x - out.width // 2, y - out.height // 2)


def planet_layer(d, band_cols):
    """Banded gas giant with atmosphere glow."""
    pad = 60
    s = d + 2 * pad
    lay = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    c = s / 2
    glow_dot(lay, c, c, d * 0.62, (150, 90, 255), blur=40)
    m = Image.new("L", (s, s), 0)
    ImageDraw.Draw(m).ellipse([pad, pad, pad + d, pad + d], fill=255)
    yy = np.linspace(0, 1, s, dtype=np.float32)[:, None]
    bands = np.zeros((s, s, 3), dtype=np.float32)
    for i, col in enumerate(band_cols):
        i0 = int(i * s / len(band_cols))
        i1 = int((i + 1) * s / len(band_cols))
        bands[i0:i1] = np.array(col, dtype=np.float32)
    # soft band edges
    bands = np.array(Image.fromarray(bands.astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(6)), dtype=np.float32)
    yy2 = np.linspace(-1, 1, s, dtype=np.float32)[None, :, None]
    bands *= (0.75 + 0.25 * (1 - yy2 ** 2))  # limb shading
    rgba = np.dstack([np.clip(bands, 0, 255).astype(np.uint8),
                      np.array(m, dtype=np.uint8)])
    lay.alpha_composite(Image.fromarray(rgba, "RGBA"))
    dr = ImageDraw.Draw(lay)
    dr.arc([pad, pad, pad + d, pad + d], 300, 60, fill=(255, 255, 255, 160), width=4)
    return lay


def draw_text_glow(img, cx, y, text, font, fill, glow_col, tracking=6):
    """Centred letterspaced text with a soft glow."""
    widths = [font.getlength(ch) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x = cx - total / 2
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for ch, wd in zip(text, widths):
        d.text((x, y), ch, font=font, fill=fill + (255,))
        x += wd + tracking
    glow = lay.filter(ImageFilter.GaussianBlur(6))
    glow_lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_lay)
    x = cx - total / 2
    for ch, wd in zip(text, widths):
        gd.text((x, y), ch, font=font, fill=glow_col + (255,))
        x += wd + tracking
    glow_lay = glow_lay.filter(ImageFilter.GaussianBlur(10))
    img.alpha_composite(glow_lay)
    img.alpha_composite(lay)


# ---------------------------------------------------------------- shot setup
def _title_layer():
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    f1 = ImageFont.truetype(FONT_B, 74)
    f2 = ImageFont.truetype(FONT_R, 30)
    draw_text_glow(lay, W // 2, 470, "ASTRAL AGE", f1, (255, 240, 200), GOLD)
    draw_text_glow(lay, W // 2, 565, "a pilot in star magic", f2, (210, 235, 255), CYAN)
    return lay


def _closing_layer():
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    f2 = ImageFont.truetype(FONT_R, 32)
    draw_text_glow(lay, W // 2, 1080, "the traveller remembers", f2,
                   (255, 240, 200), GOLD)
    return lay


def _fade(lay, a):
    out = lay.copy()
    alpha = out.split()[3].point(lambda p: int(p * a))
    out.putalpha(alpha)
    return out


def build_shots():
    """Pre-render per-shot static layers. Returns list of dicts."""
    rng = np.random.default_rng(7)
    shots = []

    # --- Shot 1: opening — traveller on a cliff under a ringed planet ---
    bg = nebula(900, 1600, 11, (16, 8, 44), (52, 16, 90),
                [(220, 300, 320, MAGENTA, 0.55), (700, 900, 380, (90, 40, 180), 0.6),
                 (450, 1250, 420, (30, 90, 160), 0.5)])
    planet = planet_layer(560, [(214, 130, 190), (150, 90, 170), (240, 190, 150),
                                (120, 70, 150), (230, 160, 120)])
    ring = Image.new("RGBA", (900, 1600), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    rd.ellipse([60, 180, 840, 420], outline=GOLD + (150,), width=10)
    rd.ellipse([90, 200, 810, 400], outline=(255, 220, 160, 90), width=4)
    shots.append(dict(bg=bg, stars=star_layer(900, 1600, 101), planet=planet,
                      ring=ring, trav=traveller_layer(560),
                      title=_title_layer()))

    # --- Shot 2: close-up — traveller + crystal orb, sigil halo ---
    bg = nebula(900, 1600, 22, (24, 8, 54), (70, 20, 100),
                [(450, 500, 420, MAGENTA, 0.7), (200, 1200, 380, CYAN, 0.35),
                 (750, 300, 300, (140, 60, 200), 0.5)])
    shots.append(dict(bg=bg, stars=star_layer(900, 1600, 202),
                      sigil=sigil_layer(760), trav=traveller_layer(1150, with_staff=True)))
    # --- Shot 3: chrome pyramid over a sea of cloud ---
    bg = nebula(900, 1600, 33, (10, 10, 50), (60, 24, 110),
                [(450, 350, 400, (90, 60, 200), 0.6), (150, 1100, 420, MAGENTA, 0.5),
                 (750, 1300, 380, CYAN, 0.4)])
    shots.append(dict(bg=bg, stars=star_layer(900, 1600, 303),
                      pyr=pyramid_layer(640, 560), trav=traveller_layer(300)))

    # --- Shot 4: sigil portal opening in the sky ---
    bg = nebula(900, 1600, 44, (12, 6, 40), (80, 26, 120),
                [(450, 600, 460, (160, 60, 220), 0.65), (200, 200, 300, CYAN, 0.4),
                 (700, 1300, 380, MAGENTA, 0.5)])
    shots.append(dict(bg=bg, stars=star_layer(900, 1600, 404),
                      sigil=sigil_layer(900, color=GOLD, accent=CYAN),
                      trav=traveller_layer(520, with_staff=True)))

    # --- Shot 5: crystal forest ---
    bg = nebula(900, 1600, 55, (14, 10, 48), (58, 22, 96),
                [(300, 400, 380, PINK, 0.5), (650, 900, 420, CYAN, 0.45),
                 (450, 1400, 400, (120, 50, 190), 0.5)])
    crys = []
    for (x, y, w, h, tc, bc, ang) in [
            (150, 1050, 150, 620, (255, 170, 220), (120, 40, 120), -8),
            (380, 1150, 190, 760, (170, 240, 255), (40, 90, 160), 4),
            (640, 1080, 160, 660, (255, 210, 150), (140, 80, 60), 10),
            (760, 1180, 120, 480, (200, 170, 255), (80, 50, 140), -14),
            (60, 1200, 110, 430, (150, 255, 230), (30, 100, 110), 12)]:
        crys.append(crystal(x, y, w, h, tc, bc, ang))
    mist = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
    md = ImageDraw.Draw(mist)
    for k in range(6):
        mx = k * 170 - 100
        md.ellipse([mx, 60 + (k % 3) * 40, mx + 260, 150 + (k % 3) * 40],
                   fill=(180, 140, 255, 26))
    mist = mist.filter(ImageFilter.GaussianBlur(24))
    shots.append(dict(bg=bg, stars=star_layer(900, 1600, 505), crys=crys, mist=mist,
                      trav=traveller_layer(430)))

    # --- Shot 6: staff of light — beam to the sky, spiralling stars ---
    bg = nebula(900, 1600, 66, (20, 8, 52), (90, 30, 130),
                [(450, 500, 460, (180, 70, 230), 0.7), (150, 1200, 400, CYAN, 0.45),
                 (750, 250, 320, GOLD, 0.4)])
    beam = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(beam)
    bd.polygon([(468, 366), (520, 366), (584, 0), (404, 0)], fill=(190, 240, 255, 110))
    bd.polygon([(484, 366), (504, 366), (528, 0), (460, 0)], fill=(255, 255, 255, 170))
    beam = beam.filter(ImageFilter.GaussianBlur(6))
    shots.append(dict(bg=bg, stars=star_layer(900, 1600, 606), beam=beam,
                      trav=traveller_layer(760, with_staff=True)))

    # --- Shot 7: floating sky islands ---
    bg = nebula(900, 1600, 77, (12, 10, 46), (64, 26, 104),
                [(450, 450, 420, (100, 60, 210), 0.6), (200, 1250, 400, MAGENTA, 0.45),
                 (700, 900, 360, CYAN, 0.4)])
    isl = []
    for (x, y, w) in [(450, 700, 520), (180, 1000, 340), (720, 1150, 300)]:
        lay = Image.new("RGBA", (w, 220), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        d.ellipse([0, 0, w, 90], fill=(96, 70, 150, 255))
        d.polygon([(0, 45), (w, 45), (w * 0.62, 220), (w * 0.38, 220)], fill=(52, 34, 96, 255))
        d.ellipse([0, 0, w, 90], outline=(200, 180, 255, 120), width=3)
        isl.append((lay, (x - w // 2, y - 110)))
    shots.append(dict(bg=bg, stars=star_layer(900, 1600, 707), isl=isl,
                      trav=traveller_layer(330)))

    # --- Shot 8: finale — traveller at dawn horizon, twin moons ---
    bg = nebula(900, 1600, 88, (40, 14, 60), (110, 44, 90),
                [(450, 900, 480, GOLD, 0.55), (250, 350, 300, MAGENTA, 0.5),
                 (700, 500, 320, CYAN, 0.4)])
    shots.append(dict(bg=bg, stars=star_layer(900, 1600, 808),
                      sigil=sigil_layer(620, color=GOLD, accent=CYAN),
                      trav=traveller_layer(640), closing=_closing_layer()))
    # pre-rotate sigils once (per-frame rotate is too slow)
    for s in shots:
        if "sigil" in s:
            s["sigil_rot"] = rotated_variants(s["sigil"])
        s["bg_img"] = Image.fromarray(s["bg"]).convert("RGB")
    return shots


def frame(shot, idx, t, ft):
    """Render one frame. t: 0..1 within the shot, ft: global time in seconds."""
    s = shot
    bg = s["bg_img"]
    # slow Ken Burns: moving crop window (zoom 1.06 -> 1.0, slight pan)
    z = 1.06 - 0.06 * t
    cw, ch = int(900 / z), int(1600 / z)
    px = int((900 - cw) * (0.5 + 0.18 * math.sin(idx * 1.7 + 0.4)))
    py = int((1600 - ch) * (0.5 + 0.12 * math.cos(idx * 2.3)))
    img = bg.crop((px, py, px + cw, py + ch)).resize((W, H), Image.BICUBIC).convert("RGBA")
    img.alpha_composite(s["stars"])
    bob = math.sin(ft * 1.4) * 6

    if idx == 0:
        # planet upper third + ring, traveller on cliff bottom
        img.alpha_composite(s["ring"], (0, -40))
        pl = s["planet"]
        img.alpha_composite(pl, (W // 2 - pl.width // 2, 60))
        tr = s["trav"]
        img.alpha_composite(tr, (W // 2 - tr.width // 2 + 60, H - tr.height - 90 + int(bob)))
        # cliff silhouette
        d = ImageDraw.Draw(img)
        d.polygon([(0, H), (0, H - 210), (300, H - 260), (620, H - 190), (W, H - 240), (W, H)],
                  fill=(8, 4, 22, 255))
        if ft > 1.6:  # title fades in
            a = min(1.0, (ft - 1.6) / 1.2)
            img.alpha_composite(_fade(s["title"], a))
    elif idx == 1:
        k = int((ft * 8 / (2 * math.pi)) * 36) % 36
        sg = s["sigil_rot"][k]
        img.alpha_composite(sg, (W // 2 - 380, 150))
        tr = s["trav"]
        img.alpha_composite(tr, (W // 2 - tr.width // 2, 210 + int(bob)))
        paste_glow(img, W // 2 + 190, 300, 60 + int(14 * math.sin(ft * 2.2)), CYAN)
    elif idx == 2:
        py = s["pyr"]
        img.alpha_composite(py, (W // 2 - py.width // 2, 330 + int(bob * 0.5)))
        paste_glow(img, W // 2, 380, 90, (200, 220, 255))
        d = ImageDraw.Draw(img)
        d.polygon([(0, H), (0, H - 180), (W, H - 130), (W, H)], fill=(10, 6, 26, 255))
        tr = s["trav"]
        img.alpha_composite(tr, (W // 2 - tr.width // 2 - 40, H - tr.height - 130 + int(bob)))
    elif idx == 3:
        k = int((-ft * 10 / (2 * math.pi)) * 36) % 36
        sg = s["sigil_rot"][k]
        img.alpha_composite(sg, (W // 2 - 450, 240))
        paste_glow(img, W // 2, 690, 150 + int(30 * math.sin(ft * 1.8)), GOLD)
        tr = s["trav"]
        img.alpha_composite(tr, (W // 2 - tr.width // 2, H - tr.height - 150 + int(bob)))
        d = ImageDraw.Draw(img)
        d.polygon([(0, H), (0, H - 160), (W, H - 120), (W, H)], fill=(8, 4, 22, 255))
    elif idx == 4:
        for lay, pos in s["crys"]:
            img.alpha_composite(lay, pos)
        tr = s["trav"]
        img.alpha_composite(tr, (W // 2 - tr.width // 2, H - tr.height - 120 + int(bob)))
        d = ImageDraw.Draw(img)
        d.polygon([(0, H), (0, H - 150), (W, H - 110), (W, H)], fill=(10, 5, 26, 255))
        # drifting mist (precomputed, static layer)
        img.alpha_composite(s["mist"], (0, H - 320))
    elif idx == 5:
        tr = s["trav"]
        img.alpha_composite(tr, (W // 2 - tr.width // 2, H - tr.height - 170 + int(bob)))
        # beam of light from the staff orb (precomputed layer)
        img.alpha_composite(s["beam"])
        sx = W // 2 + int(tr.width * 0.34)
        sy = H - tr.height - 170 + int(bob) + 16
        paste_glow(img, sx, sy, 90 + int(20 * math.sin(ft * 2.6)), CYAN)
        # spiralling stars
        d = ImageDraw.Draw(img)
        for k in range(14):
            a = ft * 1.1 + k * (2 * math.pi / 14)
            r = 120 + k * 16
            x = sx + r * math.cos(a)
            y = sy - 60 - k * 34
            if 0 < x < W and 0 < y < H:
                d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(255, 255, 255, 220))
        d = ImageDraw.Draw(img)
        d.polygon([(0, H), (0, H - 190), (W, H - 150), (W, H)], fill=(8, 4, 24, 255))
    elif idx == 6:
        for lay, pos in s["isl"]:
            img.alpha_composite(lay, pos)
        # waterfalls of light from the main island
        d = ImageDraw.Draw(img)
        for lx in (330, 420, 520):
            d.line([(lx, 700), (lx + 20, 980)], fill=(140, 220, 255, 130), width=5)
        tr = s["trav"]
        img.alpha_composite(tr, (W // 2 - tr.width // 2 + 40, 700 - tr.height + 8 + int(bob)))
        # birds of light
        for k in range(5):
            bx = ((ft * 60 + k * 190) % (W + 160)) - 80
            by = 300 + k * 55 + int(14 * math.sin(ft * 2 + k))
            d.line([(bx - 12, by), (bx, by - 8), (bx + 12, by)], fill=(255, 240, 200, 200), width=3)
    else:
        k = int((ft * 6 / (2 * math.pi)) * 36) % 36
        sg = s["sigil_rot"][k]
        img.alpha_composite(sg, (W // 2 - 310, 210))
        paste_glow(img, W // 2, 520, 120, GOLD)
        # twin moons
        d = ImageDraw.Draw(img)
        d.ellipse([150, 150, 250, 250], fill=(255, 226, 170, 255))
        d.ellipse([500, 110, 580, 190], fill=(190, 230, 255, 255))
        tr = s["trav"]
        img.alpha_composite(tr, (W // 2 - tr.width // 2, H - tr.height - 130 + int(bob)))
        d = ImageDraw.Draw(img)
        d.polygon([(0, H), (0, H - 200), (W, H - 150), (W, H)], fill=(16, 8, 28, 255))
        if ft > DUR - 4.5:
            a = min(1.0, (ft - (DUR - 4.5)) / 1.2)
            img.alpha_composite(_fade(s["closing"], a))

    # vignette + grain (cached vignette; half-res grain, cheap)
    arr = np.array(img.convert("RGB"), dtype=np.float32)
    arr *= vignette()[..., None]
    rng = np.random.default_rng(int(ft * 1000) % 99991)
    grain = rng.normal(0, 4.0, (H // 2, W // 2, 1)).astype(np.float32)
    grain = np.repeat(np.repeat(grain, 2, axis=0), 2, axis=1)
    arr += grain
    return np.clip(arr, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- audio
def synth_audio(path):
    sr = 44100
    n = int(DUR * sr)
    t = np.arange(n) / sr
    chords = [  # (root midi, chord tones in Hz) 15 s each
        [110.0, 130.81, 164.81, 196.0, 246.94],   # Am9
        [87.31, 110.0, 130.81, 164.81],           # Fmaj7
        [130.81, 164.81, 196.0, 246.94],          # Cmaj7
        [98.0, 123.47, 146.83, 164.81],           # G6
    ]
    mix = np.zeros(n)
    for ci, freqs in enumerate(chords):
        seg = slice(int(ci * 15 * sr), int(min((ci + 1) * 15, DUR) * sr))
        tt = t[seg]
        env = np.minimum(1.0, (tt - ci * 15) / 2.5) * np.minimum(1.0, ((ci + 1) * 15 - tt) / 3.0)
        env = np.clip(env, 0, 1) ** 1.5
        pad = np.zeros_like(tt)
        for f in freqs:
            for h, g in ((1, 0.5), (2, 0.22), (3, 0.10)):
                pad += g * np.sin(2 * np.pi * f * h * tt + 0.3 * h)
        pad *= 0.16 * env * (1 + 0.08 * np.sin(2 * np.pi * 0.11 * tt))
        mix[seg] += pad
    # bass drone
    mix += 0.10 * np.sin(2 * np.pi * 55.0 * t) * (0.7 + 0.3 * np.sin(2 * np.pi * t / 30))
    # pentatonic arpeggio with echo
    penta = [440.0, 523.25, 587.33, 659.25, 783.99, 880.0]
    step = 0.375
    arp = np.zeros(n)
    rng = np.random.default_rng(3)
    notes = [penta[int(x)] for x in rng.integers(0, len(penta), int(DUR / step))]
    for i, f in enumerate(notes):
        s0 = int(i * step * sr)
        L = int(0.9 * sr)
        tt = np.arange(L) / sr
        note = (np.sin(2 * np.pi * f * tt) + 0.4 * np.sin(2 * np.pi * f * 2 * tt)) \
            * np.exp(-tt * 4.0) * 0.12
        L2 = min(L, n - s0)
        arp[s0:s0 + L2] += note[:L2]
    echo = np.zeros(n)
    for dly, g in ((0.28, 0.45), (0.56, 0.2)):
        k = int(dly * sr)
        echo[k:] += arp[:-k] * g
    mix += arp + echo
    # cosmic wind: lowpassed noise
    noise = rng.standard_normal(n)
    wind = np.convolve(noise, np.ones(400) / 400, mode="same")
    wind *= 0.05 * (0.6 + 0.4 * np.sin(2 * np.pi * t / 17))
    mix += wind
    mix /= max(1.0, np.max(np.abs(mix)) / 0.89)
    stereo = np.column_stack([mix, mix * 0.97])
    pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    print("audio written:", path)


def main():
    shots = build_shots()
    print("shots built")
    synth_audio("audio.wav")
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", "audio.wav",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
           "-shortest", "video.mp4"]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(NFRAMES):
        ft = f / FPS
        idx = min(7, int(ft // SHOT))
        tt = (ft - idx * SHOT) / SHOT
        arr = frame(shots[idx], idx, tt, ft)
        try:
            proc.stdin.write(arr.tobytes())
        except BrokenPipeError:
            break
        if f % 240 == 0:
            print(f"frame {f}/{NFRAMES} ({ft:.1f}s)", flush=True)
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise SystemExit(f"ffmpeg failed rc={proc.returncode}")
    print("video.mp4 written")


if __name__ == "__main__":
    main()
