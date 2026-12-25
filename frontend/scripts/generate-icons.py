#!/usr/bin/env python3
"""Generate the MGJ Hospital PWA icons.

Renders a teal, hospital-themed app icon -- a white medical cross above a
heartbeat pulse on a teal gradient -- as crisp PNGs for the web app manifest.
The geometry mirrors ``public/icon.svg`` so the vector and raster assets match.

Usage:
    python scripts/generate-icons.py
"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw

# --- Brand palette (mirrors the @theme tokens in src/index.css) --------------
BRAND_500 = (47, 136, 128)  # #2f8880
BRAND_800 = (26, 70, 66)  # #1a4642
WHITE = (255, 255, 255)

# --- Geometry, authored on a 512x512 canvas ----------------------------------
CANVAS = 512
CROSS_V = (212, 104, 300, 376)  # x0, y0, x1, y1 -- vertical bar
CROSS_H = (120, 196, 392, 284)  # x0, y0, x1, y1 -- horizontal bar
CROSS_RADIUS = 30
PULSE = [
    (158, 416),
    (208, 416),
    (230, 394),
    (256, 440),
    (284, 400),
    (306, 416),
    (354, 416),
]
PULSE_WIDTH = 16

SS = 4  # supersampling factor, for smooth antialiased edges

OUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "public"))


def _gradient(size: int) -> Image.Image:
    """A vertical teal gradient, top (brand-500) to bottom (brand-800)."""
    strip = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / max(size - 1, 1)
        strip.putpixel(
            (0, y),
            tuple(round(BRAND_500[i] + (BRAND_800[i] - BRAND_500[i]) * t) for i in range(3)),
        )
    return strip.resize((size, size))


def render(size: int) -> Image.Image:
    """Render the icon at ``size`` x ``size`` pixels."""
    work = size * SS
    scale = work / CANVAS
    img = _gradient(work).convert("RGBA")
    draw = ImageDraw.Draw(img)

    def box(rect: tuple[int, int, int, int]) -> list[float]:
        return [rect[0] * scale, rect[1] * scale, rect[2] * scale, rect[3] * scale]

    for rect in (CROSS_V, CROSS_H):
        draw.rounded_rectangle(box(rect), radius=CROSS_RADIUS * scale, fill=WHITE)

    draw.line(
        [(x * scale, y * scale) for x, y in PULSE],
        fill=WHITE,
        width=round(PULSE_WIDTH * scale),
        joint="curve",
    )

    # Round off the pulse line's end caps.
    r = PULSE_WIDTH * scale / 2
    for x, y in (PULSE[0], PULSE[-1]):
        draw.ellipse([x * scale - r, y * scale - r, x * scale + r, y * scale + r], fill=WHITE)

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    for size in (192, 512):
        path = os.path.join(OUT_DIR, f"pwa-{size}x{size}.png")
        render(size).save(path, "PNG", optimize=True)
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
