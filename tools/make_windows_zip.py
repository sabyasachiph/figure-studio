"""Build the Windows package: dist/FigureStudio-0.3.0-windows.zip (the installer inside
downloads Python and the libraries on the Windows PC).

    python tools/make_windows_zip.py            -> dist/
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "packaging" / "windows"
TOP = "Figure Studio"
VERSION = "0.3.0"


def _files() -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    for f in sorted((ROOT / "figstudio").rglob("*")):
        rel = f.relative_to(ROOT)
        if f.is_file() and "__pycache__" not in rel.parts and not f.name.startswith(("._", ".DS_Store")):
            out.append((f, rel.as_posix()))
    out.append((ROOT / "README.md", "README.md"))
    for f in sorted(WIN.iterdir()):
        if not f.is_file() or f.name.startswith((".", "._")):
            continue
        out.append((f, "windows/start.pyw" if f.suffix == ".pyw" else f.name))
    return out


def build(out_dir: Path | None = None) -> Path:
    out_dir = Path(out_dir or ROOT / "dist")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"FigureStudio-{VERSION}-windows.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for src, name in _files():
            data = src.read_bytes()
            if name.endswith((".bat", ".txt")):  # Windows line endings for cmd.exe and Notepad
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            z.writestr(f"{TOP}/{name}", data)
    return target


if __name__ == "__main__":
    path = build(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
    print(f"{path}  ({path.stat().st_size / 1e6:.2f} MB)")
