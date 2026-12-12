"""Generate figstudio/resources/icon.ico (16..256 px) from figstudio/resources/icon.png."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RESOURCES = ROOT / "figstudio" / "resources"
ICON_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def make_ico(src: Path | None = None, dst: Path | None = None) -> Path:
    src = Path(src or RESOURCES / "icon.png")
    dst = Path(dst or RESOURCES / "icon.ico")
    with Image.open(src) as img:
        rgba = img.convert("RGBA")
        rgba.save(dst, format="ICO", sizes=ICON_SIZES)
    return dst


if __name__ == "__main__":
    out = make_ico()
    print(f"Wrote {out} ({out.stat().st_size} bytes)")
