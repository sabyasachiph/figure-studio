"""Page sizes, font presets (matplotlib rcParams) and panel label styles."""
from __future__ import annotations

from dataclasses import dataclass

PAGE_PRESETS: dict[str, float] = {
    "Thesis (A4 text width, 160 mm)": 160.0,
    "Journal single column (85 mm)": 85.0,
    "Journal 1.5 column (120 mm)": 120.0,
    "Journal double column (180 mm)": 180.0,
}

FONT_PRESETS: tuple[str, ...] = ("Word: Arial", "Word: Times New Roman", "LaTeX: Computer Modern")

_FONTS = {
    "Word: Arial": {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "mathtext.fontset": "dejavusans",
    },
    "Word: Times New Roman": {
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Times", "STIXGeneral"],
        "mathtext.fontset": "stix",
    },
    "LaTeX: Computer Modern": {
        "font.family": "serif",
        "font.serif": ["cmr10", "Computer Modern Roman", "DejaVu Serif"],
        "mathtext.fontset": "cm",
        "axes.formatter.use_mathtext": True,
        "axes.unicode_minus": False,
    },
}


def rcparams(font_preset: str, font_size_pt: float) -> dict:
    """matplotlib rcParams for a font preset and base font size (pt)."""
    if font_preset not in _FONTS:
        raise ValueError(f"Unknown font preset: {font_preset!r}")
    small = font_size_pt - 1
    rc = {
        "font.size": font_size_pt,
        "axes.labelsize": font_size_pt,
        "axes.titlesize": font_size_pt,
        "xtick.labelsize": small,
        "ytick.labelsize": small,
        "legend.fontsize": small,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "figure.constrained_layout.use": True,
        "savefig.dpi": 600,
        "figure.dpi": 100,
        "lines.linewidth": 1.0,
        "axes.linewidth": 0.6,
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
    }
    rc.update(_FONTS[font_preset])
    return rc


LABEL_FORMATS: tuple[str, ...] = ("a)", "(a)", "a", "A", "(A)", "A)")


def label_text(index: int, fmt: str) -> str:
    """0 -> 'a', 25 -> 'z', 26 -> 'aa', wrapped and cased according to fmt."""
    if fmt not in LABEL_FORMATS:
        raise ValueError(f"Unknown label format: {fmt!r}")
    if index < 0:
        raise ValueError("Label index must be >= 0")
    letters = ""
    n = index + 1
    while n > 0:
        n, r = divmod(n - 1, 26)
        letters = chr(ord("a") + r) + letters
    if "A" in fmt:
        letters = letters.upper()
    return fmt.replace("a", letters).replace("A", letters)


@dataclass
class LabelStyle:
    fmt: str = "a)"
    bold: bool = True
    size_pt: float = 10.0
    offset_mm: tuple[float, float] = (1.0, 1.0)

    def to_dict(self) -> dict:
        return {"fmt": self.fmt, "bold": self.bold, "size_pt": self.size_pt,
                "offset_mm": [float(self.offset_mm[0]), float(self.offset_mm[1])]}

    @classmethod
    def from_dict(cls, d: dict) -> "LabelStyle":
        base = cls()
        off = d.get("offset_mm", base.offset_mm)
        return cls(fmt=d.get("fmt", base.fmt), bold=bool(d.get("bold", base.bold)),
                   size_pt=float(d.get("size_pt", base.size_pt)),
                   offset_mm=(float(off[0]), float(off[1])))
