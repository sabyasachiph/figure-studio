"""Contact sheet of icons, drawn by the real export code: python tools/icon_sheet.py [category ...] [--out DIR].

Row 1 per icon: default colours, large. Then the same icon recoloured (main blue / accent green), rotated 30 deg and at 24 px.
Writes <out>/<category>.png (default out: /Volumes/PyEnv/tmp/icon-sheets).
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("MPLCONFIGDIR", "/Volumes/PyEnv/config/matplotlib")

import matplotlib  # noqa: E402
matplotlib.use("agg")
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from figstudio import compose, icons  # noqa: E402
from figstudio.shapes import Shape  # noqa: E402


def sheet(category: str, out: Path) -> Path:
    items = [i for i in icons.library() if i.category == category]
    if not items:
        raise SystemExit(f"No icons in {category}")
    cols = 4
    rows = (len(items) + cols - 1) // cols
    cell_w, cell_h = 95.0, 62.0
    W, H = cols * cell_w, rows * cell_h
    fig = Figure(figsize=(W / 25.4, H / 25.4), dpi=150)
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.set_axis_off()
    for k, info in enumerate(items):
        cx, cy = (k % cols) * cell_w, (k // cols) * cell_h
        big = 36.0
        w, h = (big, big * info.aspect) if info.aspect <= 1 else (big / info.aspect, big)
        ax.add_patch(matplotlib.patches.Rectangle((cx + 1, cy + 1), cell_w - 2, cell_h - 2, fill=False, lw=0.3, ec="#cccccc"))
        compose._draw_shape(ax, Shape("icon", cx + 3, cy + 4, w, h, icon=info.id), 1)
        small = 18.0
        sw, sh = (small, small * info.aspect) if info.aspect <= 1 else (small / info.aspect, small)
        compose._draw_shape(ax, Shape("icon", cx + 48, cy + 4, sw, sh, icon=info.id, icon_main="#1f77b4",
                                      icon_accent="#2ca02c"), 1)
        compose._draw_shape(ax, Shape("icon", cx + 70, cy + 4, sw, sh, icon=info.id, rotation=30), 1)
        tiny = 4.0  # ~24 px at 150 dpi
        tw, th = (tiny, tiny * info.aspect) if info.aspect <= 1 else (tiny / info.aspect, tiny)
        compose._draw_shape(ax, Shape("icon", cx + 50, cy + 30, tw, th, icon=info.id), 1)
        ax.text(cx + 3, cy + cell_h - 4, f"{info.id}   [{info.title}]", fontsize=6)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{category}.png"
    fig.savefig(path, dpi=150, facecolor="white")
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("categories", nargs="*", default=list(icons.CATEGORIES))
    ap.add_argument("--out", default="/Volumes/PyEnv/tmp/icon-sheets")
    a = ap.parse_args()
    for cat in a.categories:
        try:
            print(sheet(cat, Path(a.out)))
        except SystemExit as e:
            print(e)
