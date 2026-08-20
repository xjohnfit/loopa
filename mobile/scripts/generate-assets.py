#!/usr/bin/env python3
"""Generates Loopa's app icon, adaptive icon layers, splash mark, and favicon.

Brand mark: an open abstract loop whose tail sweeps inward — evokes both
"loop" (the app's name) and the daily-progress ring already used in the app
UI (mobile/src/components/ui/ProgressRing.tsx). The mark itself lives as a
vector at marketing/loopa-mark.svg (source of truth); this script rasterizes
it via `rsvg-convert` at whatever size/color/background each output needs.
Re-run after changing the palette in mobile/src/theme/colors.ts, or after
editing the mark's SVG, to keep every exported size in sync.
"""

import io
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

SS = 4  # supersample factor for smooth anti-aliased curves
OUT = "assets"

SCRIPT_DIR = Path(__file__).resolve().parent
MARK_SVG = SCRIPT_DIR / "../../marketing/loopa-mark.svg"
PORTFOLIO_PNG = SCRIPT_DIR / "../../marketing/loopa-mark-1024-transparent.png"

VIOLET = (109, 93, 246)      # #6D5DF6
INDIGO = (67, 56, 202)       # #4338CA
NAVY = (15, 16, 36)          # #0F1024
WHITE = (255, 255, 255)
TINT_BG = (216, 216, 220)    # #D8D8DC
TINT_FG = (58, 58, 60)       # #3A3A3C


def hexcolor(rgb):
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def gradient_square(size, c1, c2):
    """Diagonal (top-left -> bottom-right) linear gradient, RGB."""
    import numpy as np

    t = np.fromfunction(lambda y, x: (x + y) / (2 * (size - 1)), (size, size), dtype=np.float64)
    arr = np.empty((size, size, 3), dtype=np.uint8)
    for i in range(3):
        arr[:, :, i] = (c1[i] + (c2[i] - c1[i]) * t).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def rounded_mask(size, radius_ratio):
    from PIL import ImageDraw

    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    r = int(size * radius_ratio)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=r, fill=255)
    return mask


if not shutil.which("rsvg-convert"):
    raise SystemExit("rsvg-convert not found — install it (e.g. `brew install librsvg`) first")

_mark_source = MARK_SVG.read_text()


def render_mark(size_px, rgb_color):
    """Rasterizes marketing/loopa-mark.svg at size_px, recolored to rgb_color, transparent bg."""
    recolored = re.sub(r'fill="#[0-9A-Fa-f]{6}"', f'fill="{hexcolor(rgb_color)}"', _mark_source, count=1)
    with tempfile.NamedTemporaryFile(suffix=".svg", mode="w", delete=False) as f:
        f.write(recolored)
        tmp_path = f.name
    try:
        result = subprocess.run(
            ["rsvg-convert", "-w", str(size_px), "-h", str(size_px), tmp_path],
            capture_output=True,
            check=True,
        )
    finally:
        Path(tmp_path).unlink()
    return Image.open(io.BytesIO(result.stdout)).convert("RGBA")


def paint_mark(canvas, color, scale):
    """Pastes the loop mark, centered, onto an RGBA canvas at `scale` of its height."""
    size = canvas.size[0]
    mark_px = max(1, round(size * scale))
    mark = render_mark(mark_px, color)
    x = (size - mark_px) // 2
    y = (size - mark_px) // 2
    canvas.alpha_composite(mark, (x, y))


def composed_icon(target_size, bg, mark_color, mark_scale, corner_radius_ratio=0.0):
    """bg: ('gradient', c1, c2) | ('flat', color) | ('transparent',)"""
    S = target_size * SS
    if bg[0] == "transparent":
        canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    elif bg[0] == "flat":
        canvas = Image.new("RGBA", (S, S), bg[1] + (255,))
    else:
        canvas = gradient_square(S, bg[1], bg[2]).convert("RGBA")

    paint_mark(canvas, mark_color, mark_scale)

    if corner_radius_ratio > 0:
        base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        base.paste(canvas, (0, 0), rounded_mask(S, corner_radius_ratio))
        canvas = base

    return canvas.resize((target_size, target_size), Image.LANCZOS)


def save(img, name, opaque=False):
    if opaque:
        img = img.convert("RGB")
    img.save(f"{OUT}/{name}", optimize=True)
    print(f"wrote {OUT}/{name}  {img.size[0]}x{img.size[1]}")


if __name__ == "__main__":
    # Primary app icon — full-bleed gradient, OS applies its own corner mask.
    save(composed_icon(1024, ("gradient", VIOLET, INDIGO), WHITE, 0.72), "icon.png", opaque=True)

    # iOS dark / tinted variants (iOS 18+)
    save(composed_icon(1024, ("flat", NAVY), WHITE, 0.72), "icon-dark.png", opaque=True)
    save(composed_icon(1024, ("flat", TINT_BG), TINT_FG, 0.72), "icon-tinted.png", opaque=True)

    # Android adaptive icon layers (foreground/monochrome must stay inside the ~66% safe zone)
    save(composed_icon(1024, ("transparent",), WHITE, 0.5), "android-icon-foreground.png")
    save(composed_icon(1024, ("gradient", VIOLET, INDIGO), WHITE, 0.5), "android-icon-background.png", opaque=True)
    save(composed_icon(1024, ("transparent",), WHITE, 0.5), "android-icon-monochrome.png")

    # Splash mark — transparent, composited over a solid brand color by expo-splash-screen
    save(composed_icon(1024, ("transparent",), WHITE, 0.74), "splash-icon.png")

    # Favicon — shown un-masked in a browser tab, so round its corners ourselves
    save(composed_icon(196, ("gradient", VIOLET, INDIGO), WHITE, 0.72, corner_radius_ratio=0.22), "favicon.png")

    # Portfolio mark — transparent background, no OS safe-zone constraint, so it
    # can fill more of the frame. Not used by the app itself; lives in ../marketing.
    portfolio = composed_icon(1024, ("transparent",), VIOLET, 0.8)
    portfolio.save(PORTFOLIO_PNG, optimize=True)
    print(f"wrote {PORTFOLIO_PNG}  {portfolio.size[0]}x{portfolio.size[1]}")

    print("done")
