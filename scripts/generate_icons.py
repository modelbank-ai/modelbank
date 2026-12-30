#!/usr/bin/env python3
"""Generate razor-sharp brand-unified ModelBank app icons (PNG, ICNS, ICO).

Matches the exact #0A0A0A rounded-square double-line white M + #22C55E live
emerald corner dot from assets/modelbank_engine_hero.png using 4x supersampled
vector geometry (4096x4096 -> Lanczos downsampled to 1024x1024).
"""

from __future__ import annotations

import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
ICONS_DIR = REPO_ROOT / "assets" / "icons"

BG_HEX = (10, 10, 10, 255)       # #0A0A0A
WHITE = (255, 255, 255, 255)     # #FFFFFF
EMERALD = (34, 197, 94, 255)     # #22C55E


def render_master_icon(canvas_px: int = 1024, inset_ratio: float = 0.0, add_shadow: bool = False) -> Image.Image:
    """Render ModelBank rounded-square monogram at 4x supersampling."""
    ss = 4
    size = canvas_px * ss

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    inset = round(size * inset_ratio)
    sq = size - 2 * inset
    x0, y0 = inset, inset
    x1, y1 = inset + sq, inset + sq
    corner_r = round(sq * 0.225)

    # Optional subtle macOS HIG drop shadow around the rounded square
    if add_shadow and inset > 0:
        shadow_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(shadow_layer)
        sy_off = round(sq * 0.018)
        sdraw.rounded_rectangle(
            [x0, y0 + sy_off, x1, y1 + sy_off],
            radius=corner_r,
            fill=(0, 0, 0, 90),
        )
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=round(sq * 0.024)))
        img.alpha_composite(shadow_layer)

    draw = ImageDraw.Draw(img)

    # #0A0A0A rounded-square base plate
    draw.rounded_rectangle([x0, y0, x1, y1], radius=corner_r, fill=BG_HEX)

    # Ultra-subtle alpha-composited inner rim (keeps edges crisp on dark Docks/taskbars without replacing alpha)
    rim_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rdraw = ImageDraw.Draw(rim_layer)
    hair_w = max(2, round(sq * 0.005))
    rdraw.rounded_rectangle(
        [x0 + hair_w, y0 + hair_w, x1 - hair_w, y1 - hair_w],
        radius=max(1, corner_r - hair_w),
        outline=(255, 255, 255, 32),
        width=hair_w,
    )
    img.alpha_composite(rim_layer)
    draw = ImageDraw.Draw(img)

    # Exact symmetric Swiss double-line M geometry (45° ribbons, uniform stroke & gap)
    cx = x0 + sq * 0.500
    cy = y0 + sq * 0.500

    # Proportions measured directly from assets/modelbank_engine_hero.png,
    # slightly fortified so strokes remain razor-sharp from 16px to 1024px.
    half_w = sq * 0.290          # total M width = 58.0% of square
    m_top = y0 + sq * 0.242      # top tip of upper chevron
    m_bot = y0 + sq * 0.766      # flat bottom baseline of all 4 vertical feet

    # Perpendicular ribbon thickness t; 45° vertical projection tv = t * sqrt(2)
    t = sq * 0.056               # crisp double-line stroke thickness
    tv = t * math.sqrt(2.0)      # vertical thickness of 45° diagonal legs
    gap_perp = t * 0.90          # clean uniform gap matching hero ratio
    gap_v = gap_perp * math.sqrt(2.0)

    x_left = cx - half_w
    x_right = cx + half_w

    # 1) Upper V Chevron (flat horizontal top cuts at y = m_top)
    # Outer edge passes through (cx, y_top_v_out) -> intersects y=m_top at x_left_u_out
    # Inner edge passes through (cx, y_top_v_in)  -> intersects y=m_top at x_left_u_in
    y_top_v_out = m_top + half_w * 0.92
    y_top_v_in = y_top_v_out - tv
    x_u_out = cx - (y_top_v_out - m_top)
    x_u_in = cx - (y_top_v_in - m_top)

    upper_v = [
        (x_u_out, m_top),
        (x_u_in, m_top),
        (cx, y_top_v_in),
        (2 * cx - x_u_in, m_top),
        (2 * cx - x_u_out, m_top),
        (cx, y_top_v_out),
    ]
    draw.polygon(upper_v, fill=WHITE)

    # 2) Main Lower M (outer vertical pillars + center lower V chevron)
    # Upper diagonal edge shifted below upper_v by exact vertical gap_v
    y_low_v_in = y_top_v_out + gap_v
    y_low_v_out = y_low_v_in + tv
    y_shoulder = y_low_v_in - half_w             # intersects outer left vertical edge x = x_left
    x_inner_col = x_left + t                     # inner edge of outer vertical pillar
    y_armpit = y_low_v_out - (cx - x_inner_col)  # intersects x_inner_col

    main_m = [
        (x_left, y_shoulder),
        (cx, y_low_v_in),
        (x_right, y_shoulder),
        (x_right, m_bot),
        (x_right - t, m_bot),
        (x_right - t, y_armpit),
        (cx, y_low_v_out),
        (x_inner_col, y_armpit),
        (x_inner_col, m_bot),
        (x_left, m_bot),
    ]
    draw.polygon(main_m, fill=WHITE)

    # 3) Inner Left Vertical Leg (flat bottom at m_bot, 45° diagonal top cut below main_m)
    x_in_l0 = x_inner_col + gap_perp
    x_in_l1 = x_in_l0 + t
    y_in_base = y_low_v_out + gap_v
    y_in_l0 = y_in_base - (cx - x_in_l0)
    y_in_l1 = y_in_base - (cx - x_in_l1)

    inner_left = [
        (x_in_l0, y_in_l0),
        (x_in_l1, y_in_l1),
        (x_in_l1, m_bot),
        (x_in_l0, m_bot),
    ]
    draw.polygon(inner_left, fill=WHITE)

    # 4) Inner Right Vertical Leg (exact horizontal mirror)
    inner_right = [(2 * cx - px, py) for (px, py) in reversed(inner_left)]
    draw.polygon(inner_right, fill=WHITE)

    # 5) Live Emerald corner dot (#22C55E) matching hero icon lower-right badge
    dot_cx = x0 + sq * 0.858
    dot_cy = y0 + sq * 0.858
    dot_r = sq * 0.056
    draw.ellipse(
        [dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r],
        fill=EMERALD,
    )

    return img.resize((canvas_px, canvas_px), Image.Resampling.LANCZOS)


def build_icns(out_icns: Path) -> None:
    """Build macOS ModelBank.icns via iconutil with native HIG squircle margins."""
    if shutil.which("iconutil") is None:
        print("WARN: iconutil not available; skipping .icns generation", file=sys.stderr)
        return
    mac_master = render_master_icon(canvas_px=1024, inset_ratio=0.097, add_shadow=True)
    with tempfile.TemporaryDirectory(prefix="modelbank_iconset_") as td:
        iconset = Path(td) / "ModelBank.iconset"
        iconset.mkdir()
        sizes = [16, 32, 128, 256, 512]
        for s in sizes:
            mac_master.resize((s, s), Image.Resampling.LANCZOS).save(
                iconset / f"icon_{s}x{s}.png", "PNG"
            )
            mac_master.resize((s * 2, s * 2), Image.Resampling.LANCZOS).save(
                iconset / f"icon_{s}x{s}@2x.png", "PNG"
            )
        subprocess.run(
            ["iconutil", "-c", "icns", str(iconset), "-o", str(out_icns)],
            check=True,
        )


def build_ico(master_img: Image.Image, out_ico: Path) -> None:
    """Build multi-size Windows ModelBank.ico (16, 32, 48, 64, 128, 256)."""
    sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master_img.save(out_ico, format="ICO", sizes=sizes)


def main() -> int:
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    master = render_master_icon(canvas_px=1024, inset_ratio=0.0, add_shadow=False)

    png_path = ICONS_DIR / "modelbank_app_icon.png"
    master.save(png_path, "PNG", optimize=True)

    ico_path = ICONS_DIR / "ModelBank.ico"
    build_ico(master, ico_path)

    icns_path = ICONS_DIR / "ModelBank.icns"
    build_icns(icns_path)

    # Save a quick preview strip of small sizes under /tmp for visual QC
    preview = Image.new("RGBA", (680, 300), (244, 244, 245, 255))
    px = 20
    for s in (16, 32, 48, 64, 128, 256):
        tile = master.resize((s, s), Image.Resampling.LANCZOS)
        preview.alpha_composite(tile, (px, (300 - s) // 2))
        px += s + 18
    preview.save("/tmp/modelbank_icon_sizes_preview.png", "PNG")

    for p in (png_path, icns_path, ico_path):
        if p.exists():
            print(f"generated {p} ({p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
