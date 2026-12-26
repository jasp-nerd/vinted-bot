"""Draw the site's one picture: a rail of second-hand clothes in halftone dots, all plain
except the one your search was for. Also the dotted wordmark in the footer.

    uv run --with pillow --with fonttools --with brotli python site/make_art.py

Reads the invented listing photos in site/assets/demo and writes site/assets/art/. Run it
again only when the picture itself should change; the results are committed.
"""

from __future__ import annotations

import io
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

SITE = Path(__file__).resolve().parent
PHOTOS = SITE / "assets/demo"
OUT = SITE / "assets/art"

TEAL = (0, 119, 130)
TEAL_BRIGHT = (38, 178, 190)
INK = (13, 19, 20)
PAPER = (238, 242, 242)

# Garments that read well as a few hundred dots, in the order they hang.
RAIL = [
    "denim-jacket", "cargo-trousers", "breton-top", "leather-jacket", "straight-leg-jeans",
    "cable-knit-sweater", "trench-coat", "retro-football-shirt", "running-shoes", "flannel-shirt",
    "kids-raincoat", "leather-handbag", "puffer-jacket", "corduroy-trousers", "knitted-beanie",
    "grey-hoodie", "suede-boots", "wool-coat", "vintage-windbreaker", "chunky-sneakers",
    "floral-summer-dress", "silk-scarf", "canvas-tote", "baby-romper-set",
]  # fmt: skip


def halftone(name: str, w: int, h: int, step: int, dot: tuple, dark: bool) -> Image.Image:
    """One tile: the photo as dots on a transparent ground. On light paper the dots are the
    shadows; on the dark band they are the light."""
    grey = Image.open(PHOTOS / f"{name}.webp").convert("L")
    grey = ImageOps.fit(grey, (w // step, h // step), Image.LANCZOS)
    grey = ImageEnhance.Contrast(ImageOps.autocontrast(grey, cutoff=3)).enhance(1.35)
    ss = 3
    tile = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(tile)
    px = grey.load()
    for gy in range(h // step):
        for gx in range(w // step):
            v = px[gx, gy] / 255
            amount = v if dark else 1 - v
            r = step * ss * 0.62 * (amount**0.62)
            if r < step * ss * 0.12:
                continue
            cx = (gx + 0.5 + (0.5 if gy % 2 else 0)) * step * ss
            cy = (gy + 0.5) * step * ss
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    tile = tile.resize((w, h), Image.LANCZOS)
    out = Image.new("RGBA", (w, h), (*dot, 0))
    out.putalpha(tile)
    return out


def rounded(w: int, h: int, r: int) -> Image.Image:
    m = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), r * 2, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def wall(path: Path, size: tuple, tile: tuple, gap: int, lit: tuple, dark: bool, shift: int = 0):
    width, height = size
    tw, th = tile
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    mask = rounded(tw, th, 18)
    dot = PAPER if dark else INK
    cols, rows = width // (tw + gap) + 2, height // (th + gap) + 2
    n = shift
    for row in range(rows):
        for col in range(cols):
            x = col * (tw + gap) - (tw // 2 if row % 2 else 0)
            y = row * (th + gap)
            name = RAIL[n % len(RAIL)]
            n += 1
            if (col, row) == lit:
                ground = Image.new("RGBA", (tw, th), (*(TEAL_BRIGHT if dark else TEAL), 255))
                ground.alpha_composite(halftone("wool-coat", tw, th, 6, (255, 255, 255), True))
                im.paste(ground, (x, y), mask)
                continue
            t = halftone(name, tw, th, 6, dot, dark)
            t.putalpha(
                Image.composite(t.getchannel("A"), Image.new("L", (tw, th), 0), mask).point(
                    lambda a: int(a * (0.5 if dark else 0.62))
                )
            )
            im.alpha_composite(t, (x, y)) if x >= 0 else im.alpha_composite(
                t.crop((-x, 0, tw, th)), (0, y)
            )
    im.save(path, quality=62, alpha_quality=70, method=6)
    print(path.name, path.stat().st_size // 1024, "KB")


def wordmark(path: Path, text: str = "vinted-bot"):
    """The footer wordmark as a grid of dots; the hyphen is the lit one."""
    tt = TTFont(SITE / "assets/fonts/Gabarito-latin.woff2")
    tt.flavor = None
    buf = io.BytesIO()
    tt.save(buf)
    font = ImageFont.truetype(io.BytesIO(buf.getvalue()), 40)
    font.set_variation_by_axes([760])
    x, parts, lit = 0.0, [], (0, 0)
    for ch in text:
        if ch == "-":
            lit = (x, x + font.getlength(ch))
        x += font.getlength(ch) - 0.6
    im = Image.new("L", (int(x) + 6, 52), 0)
    d = ImageDraw.Draw(im)
    x = 1.0
    for ch in text:
        d.text((x, 0), ch, font=font, fill=255)
        x += font.getlength(ch) - 0.6
    box = im.getbbox()
    im = im.crop(box)
    plain, bright = [], []
    for gy in range(im.height):
        for gx in range(im.width):
            if im.getpixel((gx, gy)) > 120:
                on = lit[0] - 0.5 <= gx + box[0] - 1 < lit[1]
                (bright if on else plain).append(f"M{gx * 10 + 5} {gy * 10 + 5}h0")
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {im.width * 10} {im.height * 10}" fill="none" stroke-width="6" stroke-linecap="round">',
        f'<path stroke="#8fa0a1" stroke-opacity=".55" d="{"".join(plain)}"/><path stroke="#12909c" d="{"".join(bright)}"/></svg>',
    ]
    path.write_text("".join(parts), "utf-8")
    print(path.name, path.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    band = {"size": (2880, 440), "tile": (200, 268), "gap": 20, "lit": (9, 0)}
    wall(OUT / "rail-light.webp", dark=False, **band)
    wall(OUT / "rail-dark.webp", dark=True, **band)
    wall(OUT / "wall.webp", (1500, 980), (228, 304), 22, (2, 1), dark=True, shift=6)
    wordmark(OUT / "wordmark.svg")
