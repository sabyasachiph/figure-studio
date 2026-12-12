"""Shapes and text boxes drawn on top of the figure (boxes, ellipses, lines, arrows, text).

Geometry is in mm, origin top-left of the page. For "line", "arrow", "beam" and "wave" the shape runs from (x, y) to (x + w, y + h);
w and h may be negative. For the other kinds (x, y) is the top-left corner and w, h are the size.
"""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field, fields

SHAPE_KINDS: tuple[str, ...] = ("rect", "ellipse", "line", "arrow", "text", "icon", "beam", "wave")
LINE_KINDS: tuple[str, ...] = ("line", "arrow", "beam", "wave")   # run from (x, y) to (x + w, y + h)


def _new_id() -> str:
    return "s" + uuid.uuid4().hex[:8]


@dataclass
class Shape:
    kind: str
    x: float
    y: float
    w: float
    h: float
    stroke: str | None = "#000000"      # outline / line colour, None = no outline
    fill: str | None = None             # fill colour (rect, ellipse, text box), None = transparent
    line_width_pt: float = 1.0
    dash: bool = False
    text: str = ""                      # text boxes: line breaks are kept, no automatic wrapping
    font_size_pt: float = 8.0
    bold: bool = False
    text_color: str = "#000000"
    icon: str = ""                      # "icon": icon id such as "optics/laser" (figstudio.icons)
    icon_main: str | None = None        # "icon": main colour, None = the icon's own colours
    icon_accent: str | None = None      # "icon": accent colour, None = the icon's own colours
    rotation: float = 0.0               # "icon": degrees clockwise about the box centre
    flip: bool = False                  # "icon": mirror left-right
    opacity: float = 1.0                # "icon", "beam": 0..1
    beam_start_mm: float = 2.0          # "beam": full width at (x, y)
    beam_end_mm: float = 2.0            # "beam": full width at (x + w, y + h); 0 = focused to a point
    wave_amp_mm: float = 0.8            # "wave" (photon arrow): amplitude
    wave_len_mm: float = 2.0            # "wave": wavelength of the wiggle
    id: str = field(default_factory=_new_id)

    def __post_init__(self) -> None:
        if self.kind not in SHAPE_KINDS:
            raise ValueError(f"Unknown shape kind: {self.kind!r}")
        if self.kind == "icon" and not self.icon:
            raise ValueError("An icon shape needs an icon id.")
        if not 0 <= self.opacity <= 1:
            raise ValueError("Opacity must be between 0 and 1.")
        if self.beam_start_mm < 0 or self.beam_end_mm < 0 or self.wave_amp_mm < 0 or self.wave_len_mm <= 0:
            raise ValueError("Beam widths and wave sizes must be positive.")
        if not self.id:
            self.id = _new_id()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Shape":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})
