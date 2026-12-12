#!/usr/bin/env python3
"""Procedural macOS app icon generator for Figure Studio."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Logical base resolution (1024x1024) rendered at 4x (4096x4096) for crisp AA.
BASE_SIZE = 1024
SCALE = 4
CANVAS_SIZE = BASE_SIZE * SCALE

# Harmonious color palette
INDIGO_TOP = (43, 45, 110)       # #2B2D6E
TEAL_BOTTOM = (31, 122, 140)     # #1F7A8C
PAL_CORAL = (228, 87, 46)        # #E4572E
PAL_NAVY = (41, 51, 92)          # #29335C
PAL_AMBER = (243, 167, 18)       # #F3A712
PAL_BLUE = (102, 155, 188)       # #669BBC

SHEET_WHITE = (255, 255, 255, 255)
PANEL_BG = (244, 246, 250, 255)
PANEL_BORDER = (224, 230, 240, 255)
GRID_LINE = (226, 232, 240, 255)
LABEL_COLOR = (30, 36, 64, 255)

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/SFNS.ttf",
]

ICONSET_SPECS = [
    ("icon_16x16.png", 16),
    ("icon_16x16@2x.png", 32),
    ("icon_32x32.png", 32),
    ("icon_32x32@2x.png", 64),
    ("icon_128x128.png", 128),
    ("icon_128x128@2x.png", 256),
    ("icon_256x256.png", 256),
    ("icon_256x256@2x.png", 512),
    ("icon_512x512.png", 512),
    ("icon_512x512@2x.png", 1024),
]


def px(val: float) -> int:
    """Scale a logical 1024-grid coordinate to the 4x supersampled canvas."""
    return int(round(val * SCALE))


def pxf(val: float) -> float:
    """Scale a logical 1024-grid coordinate to float 4x pixels."""
    return val * SCALE


def load_bold_font(logical_size: float) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a bold system font, falling back gracefully if unavailable."""
    size_px = px(logical_size)
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                if path.endswith(".ttc"):
                    # Helvetica.ttc index 1 is Bold on macOS
                    try:
                        return ImageFont.truetype(path, size_px, index=1)
                    except OSError:
                        return ImageFont.truetype(path, size_px, index=0)
                return ImageFont.truetype(path, size_px)
            except OSError:
                continue
    return ImageFont.load_default()


def make_squircle_mask(
    canvas_size: int,
    box_size: float,
    exponent: float = 4.9,
) -> Image.Image:
    """Create a smooth anti-aliased macOS squircle alpha mask.

    Using superellipse exponent ~4.9 on an 824x824 box matches the diagonal corner
    inset of a ~185px rounded rectangle while maintaining continuous G2 curvature.
    """
    half = pxf(box_size) / 2.0
    center = (canvas_size - 1) / 2.0
    coords = np.arange(canvas_size, dtype=np.float32) - center
    xx, yy = np.meshgrid(coords, coords)
    nx = np.abs(xx) / half
    ny = np.abs(yy) / half

    # Normalized superellipse radius: <= 1 inside squircle
    norm_r = np.power(np.power(nx, exponent) + np.power(ny, exponent), 1.0 / exponent)
    # Approximate radial pixel distance from boundary for clean 1.5px anti-aliasing
    radial_dist_px = (1.0 - norm_r) * half
    alpha = np.clip(radial_dist_px / 1.5 + 0.5, 0.0, 1.0)
    mask_arr = (alpha * 255.0).astype(np.uint8)
    return Image.fromarray(mask_arr, mode="L")


def create_gradient_squircle(mask: Image.Image, box_size: float) -> Image.Image:
    """Render the vertical indigo-to-teal gradient squircle with subtle sheen and rim."""
    y_coords = np.arange(CANVAS_SIZE, dtype=np.float32)[:, None]
    y_top = pxf((BASE_SIZE - box_size) / 2.0)
    y_bot = pxf((BASE_SIZE + box_size) / 2.0)
    t = np.clip((y_coords - y_top) / (y_bot - y_top), 0.0, 1.0)

    # Smooth vertical gradient from #2B2D6E to #1F7A8C
    grad = np.zeros((CANVAS_SIZE, CANVAS_SIZE, 3), dtype=np.float32)
    for ch in range(3):
        col = INDIGO_TOP[ch] * (1.0 - t) + TEAL_BOTTOM[ch] * t
        grad[:, :, ch] = col

    # Subtle radial top-center glow for modern macOS depth
    cx = pxf(BASE_SIZE / 2.0)
    cy = pxf(270.0)
    xx = np.arange(CANVAS_SIZE, dtype=np.float32)[None, :] - cx
    yy = y_coords - cy
    dist2 = (xx * xx + yy * yy) / (pxf(460.0) ** 2)
    glow = np.exp(-dist2) * 18.0
    grad = np.clip(grad + glow[:, :, None], 0.0, 255.0)

    rgb_img = Image.fromarray(grad.astype(np.uint8), mode="RGB").convert("RGBA")

    # Subtle inner edge highlight (brighter near top, softer at bottom)
    rim_mask_eroded = mask.filter(ImageFilter.MinFilter(size=px(3) | 1))
    mask_arr = np.asarray(mask, dtype=np.float32)
    eroded_arr = np.asarray(rim_mask_eroded, dtype=np.float32)
    rim_alpha = np.clip((mask_arr - eroded_arr) / 255.0, 0.0, 1.0)
    rim_strength = (1.0 - t * 0.72) * 0.24
    rim_layer = np.zeros((CANVAS_SIZE, CANVAS_SIZE, 4), dtype=np.uint8)
    rim_layer[:, :, :3] = 255
    rim_layer[:, :, 3] = np.clip(rim_alpha * rim_strength * 255.0, 0.0, 255.0).astype(np.uint8)

    rgb_img.putalpha(mask)
    rgb_img = Image.alpha_composite(rgb_img, Image.fromarray(rim_layer, mode="RGBA"))
    rgb_img.putalpha(mask)
    return rgb_img


def add_drop_shadow(
    base_canvas: Image.Image,
    shape_mask: Image.Image,
    offset_y: float,
    blur_radius: float,
    shadow_rgba: tuple[int, int, int, int],
) -> Image.Image:
    """Composite a soft blurred drop shadow derived from shape_mask onto base_canvas."""
    shifted = Image.new("L", (CANVAS_SIZE, CANVAS_SIZE), 0)
    shifted.paste(shape_mask, (0, px(offset_y)))
    blurred = shifted.filter(ImageFilter.GaussianBlur(radius=pxf(blur_radius)))

    # Scale blurred mask alpha by target shadow opacity
    alpha_arr = (np.asarray(blurred, dtype=np.float32) * (shadow_rgba[3] / 255.0)).astype(np.uint8)
    shadow_img = Image.new("RGBA", (CANVAS_SIZE, CANVAS_SIZE), shadow_rgba[:3] + (0,))
    shadow_img.putalpha(Image.fromarray(alpha_arr, mode="L"))
    return Image.alpha_composite(base_canvas, shadow_img)


def draw_panel_frame(
    draw: ImageDraw.ImageDraw,
    box: tuple[float, float, float, float],
    label: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    draw_axes: bool = True,
) -> tuple[float, float, float, float]:
    """Draw a rounded panel card, bold top-left label, optional grid + L-axes.

    Returns the inner plot bounding box (px0, py0, px1, py1) in logical coordinates.
    """
    x0, y0, x1, y1 = box
    draw.rounded_rectangle(
        [px(x0), px(y0), px(x1), px(y1)],
        radius=px(16),
        fill=PANEL_BG,
        outline=PANEL_BORDER,
        width=px(1.5),
    )

    # Align panel label consistently using glyph bounding box
    bbox = font.getbbox(label)
    tx = px(x0 + 18) - bbox[0]
    ty = px(y0 + 12) - bbox[1]
    draw.text((tx, ty), label, font=font, fill=LABEL_COLOR)

    plot_x0 = x0 + 26
    plot_y0 = y0 + 54
    plot_x1 = x1 - 20
    plot_y1 = y1 - 22

    if draw_axes:
        # Subtle interior gridlines
        for frac in (0.33, 0.67):
            gy = plot_y0 + (plot_y1 - plot_y0) * frac
            draw.line([px(plot_x0), px(gy), px(plot_x1), px(gy)], fill=GRID_LINE, width=px(2))
            gx = plot_x0 + (plot_x1 - plot_x0) * frac
            draw.line([px(gx), px(plot_y0), px(gx), px(plot_y1)], fill=GRID_LINE, width=px(2))

        # Crisp L-shaped axes
        axis_w = px(6)
        draw.line(
            [px(plot_x0), px(plot_y0), px(plot_x0), px(plot_y1), px(plot_x1), px(plot_y1)],
            fill=PAL_NAVY,
            width=axis_w,
            joint="curve",
        )
        # Round endcaps for axis ends
        r = axis_w / 2.0
        for ex, ey in ((plot_x0, plot_y0), (plot_x1, plot_y1)):
            cx, cy = pxf(ex), pxf(ey)
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=PAL_NAVY)

    return (plot_x0, plot_y0, plot_x1, plot_y1)


def draw_smooth_polyline(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    color: tuple[int, int, int] | tuple[int, int, int, int],
    width_logical: float,
) -> None:
    """Draw a silky-smooth anti-aliased curve using overlapping round stamps."""
    r = pxf(width_logical) / 2.0
    if len(pts) == 2:
        # Straight segment: draw line + round endcaps
        p0 = (pxf(pts[0][0]), pxf(pts[0][1]))
        p1 = (pxf(pts[1][0]), pxf(pts[1][1]))
        draw.line([p0, p1], fill=color, width=px(width_logical))
        for ex, ey in (p0, p1):
            draw.ellipse([ex - r, ey - r, ex + r, ey + r], fill=color)
        return

    for x, y in pts:
        cx, cy = pxf(x), pxf(y)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)


def draw_panel_a_line(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    plot_box: tuple[float, float, float, float],
) -> Image.Image:
    """Panel a: Smooth curve line plot with soft translucent area fill."""
    x0, y0, x1, y1 = plot_box
    pw = x1 - x0
    ph = y1 - y0
    pad_x = 8.0
    xs = np.linspace(0.0, 1.0, 400)

    # Primary curve: smooth rising wave with natural unclipped peak
    y_norm_1 = 0.18 + 0.54 * np.exp(-((xs - 0.62) / 0.27) ** 2) + 0.14 * np.sin(xs * np.pi * 0.85)

    # Secondary companion curve: gentle steady wave below
    y_norm_2 = 0.16 + 0.20 * np.sin(xs * np.pi * 1.15 - 0.3) + 0.14 * xs

    pts_1 = [(x0 + pad_x + t * (pw - 2 * pad_x), y1 - v * (ph - 8)) for t, v in zip(xs, y_norm_1)]
    pts_2 = [(x0 + pad_x + t * (pw - 2 * pad_x), y1 - v * (ph - 8)) for t, v in zip(xs, y_norm_2)]

    # Soft fill under primary curve on separate overlay for clean alpha blending
    overlay = Image.new("RGBA", (CANVAS_SIZE, CANVAS_SIZE), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    poly_pts = [(pxf(pts_1[0][0]), pxf(y1 - 3))] + [(pxf(x), pxf(y)) for x, y in pts_1] + [(pxf(pts_1[-1][0]), pxf(y1 - 3))]
    odraw.polygon(poly_pts, fill=PAL_CORAL + (44,))
    canvas = Image.alpha_composite(canvas, overlay)

    draw_after = ImageDraw.Draw(canvas)
    draw_smooth_polyline(draw_after, pts_2, PAL_BLUE, 8.0)
    draw_smooth_polyline(draw_after, pts_1, PAL_CORAL, 12.0)
    return canvas


def draw_panel_b_bars(
    draw: ImageDraw.ImageDraw,
    plot_box: tuple[float, float, float, float],
) -> None:
    """Panel b: Four-bar vertical bar chart using the harmonious palette."""
    x0, y0, x1, y1 = plot_box
    pw = x1 - x0
    ph = y1 - y0

    heights = [0.44, 0.88, 0.60, 0.77]
    colors = [PAL_NAVY, PAL_CORAL, PAL_BLUE, PAL_AMBER]

    n_bars = len(heights)
    left_pad = 16.0
    right_pad = 12.0
    usable_w = pw - left_pad - right_pad
    gap = 14.0
    bar_w = (usable_w - gap * (n_bars - 1)) / n_bars
    base_y = y1 - 3.0

    for idx, (h_frac, col) in enumerate(zip(heights, colors)):
        bx0 = x0 + left_pad + idx * (bar_w + gap)
        bx1 = bx0 + bar_w
        by0 = base_y - h_frac * (ph - 12.0)
        # Draw rounded bar and square off the bottom flush on the baseline
        draw.rounded_rectangle(
            [px(bx0), px(by0), px(bx1), px(base_y)],
            radius=px(6),
            fill=col,
        )
        draw.rectangle(
            [px(bx0), px(base_y - 6), px(bx1), px(base_y)],
            fill=col,
        )


def draw_panel_c_scatter(
    draw: ImageDraw.ImageDraw,
    plot_box: tuple[float, float, float, float],
) -> None:
    """Panel c: Positive-trend scatter plot with crisp haloed data points."""
    x0, y0, x1, y1 = plot_box
    pw = x1 - x0
    ph = y1 - y0

    # Subtle trend line behind points
    tx0 = x0 + 0.10 * pw
    ty0 = y1 - 0.16 * ph
    tx1 = x0 + 0.90 * pw
    ty1 = y1 - 0.82 * ph
    draw_smooth_polyline(draw, [(tx0, ty0), (tx1, ty1)], (178, 188, 206), 4.5)

    # Well-spaced deterministic points (x_norm, y_norm, color)
    points = [
        (0.14, 0.22, PAL_NAVY),
        (0.22, 0.36, PAL_CORAL),
        (0.28, 0.16, PAL_BLUE),
        (0.36, 0.50, PAL_AMBER),
        (0.44, 0.35, PAL_NAVY),
        (0.51, 0.64, PAL_CORAL),
        (0.58, 0.45, PAL_BLUE),
        (0.66, 0.72, PAL_NAVY),
        (0.73, 0.56, PAL_AMBER),
        (0.81, 0.85, PAL_CORAL),
        (0.88, 0.70, PAL_BLUE),
    ]

    r_dot = 12.0
    r_halo = r_dot + 2.5
    for xn, yn, col in points:
        cx = pxf(x0 + 10 + xn * (pw - 20))
        cy = pxf(y1 - 10 - yn * (ph - 20))
        rh = pxf(r_halo)
        rd = pxf(r_dot)
        draw.ellipse([cx - rh, cy - rh, cx + rh, cy + rh], fill=PANEL_BG)
        draw.ellipse([cx - rd, cy - rd, cx + rd, cy + rd], fill=col)


def lerp_palette(val: float) -> tuple[int, int, int]:
    """Interpolate a normalized value in [0, 1] across a clean 5-stop figure palette."""
    stops = [
        (0.00, PAL_NAVY),
        (0.32, PAL_BLUE),
        (0.56, (238, 214, 146)),  # warm sand bridge avoids muddy olive
        (0.78, PAL_AMBER),
        (1.00, PAL_CORAL),
    ]
    v = max(0.0, min(1.0, val))
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if v <= t1:
            local_t = (v - t0) / (t1 - t0)
            return tuple(int(round(c0[k] * (1.0 - local_t) + c1[k] * local_t)) for k in range(3))
    return PAL_CORAL


def draw_panel_d_heatmap(
    draw: ImageDraw.ImageDraw,
    plot_box: tuple[float, float, float, float],
) -> None:
    """Panel d: 4x4 scientific heatmap with compact vertical colorbar."""
    x0, y0, x1, y1 = plot_box
    pw = x1 - x0
    ph = y1 - y0

    # Matrix with clear diagonal + warm hotspot so it reads cleanly at 32px
    matrix = [
        [0.92, 0.52, 0.18, 0.08],
        [0.58, 0.86, 0.44, 0.16],
        [0.20, 0.46, 0.78, 0.64],
        [0.06, 0.16, 0.60, 0.98],
    ]

    grid_size = min(pw - 32.0, ph - 12.0)
    gx0 = x0 + 6.0
    gy0 = y0 + (ph - grid_size) / 2.0
    gap = 6.0
    cell = (grid_size - gap * 3.0) / 4.0

    for row in range(4):
        for col in range(4):
            cx0 = gx0 + col * (cell + gap)
            cy0 = gy0 + row * (cell + gap)
            color = lerp_palette(matrix[row][col])
            draw.rounded_rectangle(
                [px(cx0), px(cy0), px(cx0 + cell), px(cy0 + cell)],
                radius=px(6),
                fill=color,
            )

    # Compact colorbar on the right of the heatmap
    cb_x0 = gx0 + grid_size + 12.0
    cb_w = 13.0
    cb_y0 = gy0
    cb_y1 = gy0 + grid_size
    steps = 48
    step_h = (cb_y1 - cb_y0) / steps
    for s in range(steps):
        frac = 1.0 - s / (steps - 1)
        col = lerp_palette(frac)
        sy0 = cb_y0 + s * step_h
        sy1 = sy0 + step_h + 0.5
        draw.rectangle([px(cb_x0), px(sy0), px(cb_x0 + cb_w), px(sy1)], fill=col)

    # Crisp thin border around colorbar
    draw.rectangle(
        [px(cb_x0), px(cb_y0), px(cb_x0 + cb_w), px(cb_y1)],
        outline=PAL_NAVY,
        width=px(1.5),
    )


def render_master_4x() -> Image.Image:
    """Render the full Figure Studio icon at 4x (4096x4096) RGBA."""
    canvas = Image.new("RGBA", (CANVAS_SIZE, CANVAS_SIZE), (0, 0, 0, 0))

    # 1. Squircle background (824x824 centered on 1024 canvas) + soft drop shadow
    squircle_mask = make_squircle_mask(CANVAS_SIZE, box_size=824.0, exponent=4.9)
    canvas = add_drop_shadow(
        canvas,
        squircle_mask,
        offset_y=18.0,
        blur_radius=22.0,
        shadow_rgba=(12, 16, 44, 102),
    )
    squircle_bg = create_gradient_squircle(squircle_mask, box_size=824.0)
    canvas = Image.alpha_composite(canvas, squircle_bg)

    # 2. White sheet of paper with soft shadow on the gradient squircle
    sheet_w, sheet_h = 620.0, 640.0
    sx0 = (BASE_SIZE - sheet_w) / 2.0
    sy0 = (BASE_SIZE - sheet_h) / 2.0
    sx1 = sx0 + sheet_w
    sy1 = sy0 + sheet_h

    sheet_mask = Image.new("L", (CANVAS_SIZE, CANVAS_SIZE), 0)
    sm_draw = ImageDraw.Draw(sheet_mask)
    sm_draw.rounded_rectangle([px(sx0), px(sy0), px(sx1), px(sy1)], radius=px(34), fill=255)

    canvas = add_drop_shadow(
        canvas,
        sheet_mask,
        offset_y=12.0,
        blur_radius=18.0,
        shadow_rgba=(10, 18, 46, 95),
    )

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        [px(sx0), px(sy0), px(sx1), px(sy1)],
        radius=px(34),
        fill=SHEET_WHITE,
        outline=(232, 237, 245, 255),
        width=px(1.5),
    )

    # 3. 2x2 grid of scientific panels inside the sheet
    outer_pad = 28.0
    gutter = 22.0
    panel_w = (sheet_w - 2.0 * outer_pad - gutter) / 2.0
    panel_h = (sheet_h - 2.0 * outer_pad - gutter) / 2.0

    col0_x = sx0 + outer_pad
    col1_x = col0_x + panel_w + gutter
    row0_y = sy0 + outer_pad
    row1_y = row0_y + panel_h + gutter

    box_a = (col0_x, row0_y, col0_x + panel_w, row0_y + panel_h)
    box_b = (col1_x, row0_y, col1_x + panel_w, row0_y + panel_h)
    box_c = (col0_x, row1_y, col0_x + panel_w, row1_y + panel_h)
    box_d = (col1_x, row1_y, col1_x + panel_w, row1_y + panel_h)

    label_font = load_bold_font(42.0)

    plot_a = draw_panel_frame(draw, box_a, "a", label_font, draw_axes=True)
    plot_b = draw_panel_frame(draw, box_b, "b", label_font, draw_axes=True)
    plot_c = draw_panel_frame(draw, box_c, "c", label_font, draw_axes=True)
    plot_d = draw_panel_frame(draw, box_d, "d", label_font, draw_axes=False)

    # Panel a composites an alpha overlay so draw_panel_a_line returns updated canvas
    canvas = draw_panel_a_line(canvas, draw, plot_a)
    draw = ImageDraw.Draw(canvas)
    draw_panel_b_bars(draw, plot_b)
    draw_panel_c_scatter(draw, plot_c)
    draw_panel_d_heatmap(draw, plot_d)

    return canvas


def build_icns(
    master_4x: Image.Image,
    icns_path: Path,
    run_iconutil: bool = True,
    keep_iconset: bool = False,
) -> None:
    """Create a standard .iconset directory, run macOS iconutil, and clean up."""
    iconset_dir = icns_path.parent / "icon.iconset"
    if iconset_dir.exists():
        shutil.rmtree(iconset_dir)
    iconset_dir.mkdir(parents=True, exist_ok=True)

    try:
        for filename, size in ICONSET_SPECS:
            resized = master_4x.resize((size, size), Image.Resampling.LANCZOS)
            resized.save(iconset_dir / filename, format="PNG")

        if run_iconutil:
            subprocess.run(
                ["iconutil", "-c", "icns", str(iconset_dir), "-o", str(icns_path)],
                check=True,
            )
    finally:
        if not keep_iconset:
            shutil.rmtree(iconset_dir, ignore_errors=True)


def build_preview(master_4x: Image.Image, preview_path: Path) -> None:
    """Render preview.png showing 512, 128, 64, and 32 px side by side on light grey."""
    sizes = [512, 128, 64, 32]
    margin = 48
    gap = 44
    label_area = 44

    width = margin * 2 + sum(sizes) + gap * (len(sizes) - 1)
    height = margin * 2 + max(sizes) + label_area

    preview = Image.new("RGBA", (width, height), (235, 237, 241, 255))
    draw = ImageDraw.Draw(preview)

    # Load a small crisp label font (unscaled logical coordinates)
    label_font = load_bold_font(18.0 / SCALE)
    baseline_y = margin + max(sizes)

    x = margin
    for sz in sizes:
        icon_resized = master_4x.resize((sz, sz), Image.Resampling.LANCZOS)
        y = baseline_y - sz
        preview.alpha_composite(icon_resized, (x, y))

        caption = f"{sz}px"
        bbox = label_font.getbbox(caption)
        tw = bbox[2] - bbox[0]
        tx = x + (sz - tw) // 2 - bbox[0]
        ty = baseline_y + 14 - bbox[1]
        draw.text((tx, ty), caption, font=label_font, fill=(65, 72, 88, 255))

        x += sz + gap

    preview.convert("RGB").save(preview_path, format="PNG")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Figure Studio app icon assets.")
    parser.add_argument(
        "--skip-icns",
        action="store_true",
        help="Generate iconset PNGs without invoking iconutil (useful in sandboxed builds).",
    )
    parser.add_argument(
        "--keep-iconset",
        action="store_true",
        help="Keep the temporary .iconset directory after generation.",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    resources_dir = root / "figstudio" / "resources"
    resources_dir.mkdir(parents=True, exist_ok=True)

    icon_png = resources_dir / "icon.png"
    icon_icns = resources_dir / "icon.icns"
    preview_png = root / "preview.png"

    master_4x = render_master_4x()

    icon_1024 = master_4x.resize((BASE_SIZE, BASE_SIZE), Image.Resampling.LANCZOS)
    icon_1024.save(icon_png, format="PNG")

    build_icns(
        master_4x,
        icon_icns,
        run_iconutil=not args.skip_icns,
        keep_iconset=args.keep_iconset or args.skip_icns,
    )
    build_preview(master_4x, preview_png)

    print(f"Wrote {icon_png} ({icon_1024.size}, {icon_1024.mode})")
    if not args.skip_icns:
        print(f"Wrote {icon_icns} ({icon_icns.stat().st_size} bytes)")
    print(f"Wrote {preview_png}")


if __name__ == "__main__":
    main()
