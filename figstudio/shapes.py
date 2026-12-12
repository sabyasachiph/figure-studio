"""Shapes and text boxes drawn on top of the figure (boxes, ellipses, lines, arrows, text).

Geometry is in mm, origin top-left of the page. For "line" and "arrow" the shape runs from (x, y) to (x + w, y + h);
w and h may be negative. For the other kinds (x, y) is the top-left corner and w, h are the size.
"""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field, fields

SHAPE_KINDS: tuple[str, ...] = ("rect", "ellipse", "line", "arrow", "text")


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
    id: str = field(default_factory=_new_id)

    def __post_init__(self) -> None:
        if self.kind not in SHAPE_KINDS:
            raise ValueError(f"Unknown shape kind: {self.kind!r}")
        if not self.id:
            self.id = _new_id()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Shape":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})
