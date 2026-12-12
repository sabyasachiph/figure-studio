"""Page-space drawing and hit testing. All distances except handles are in mm."""
from functools import lru_cache
from math import atan2, copysign, cos, hypot, pi, sin
from pathlib import Path

from matplotlib.font_manager import FontProperties, findfont
from matplotlib.ft2font import FT2Font
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontDatabase, QFontMetricsF, QPainter, QPen, QPixmap, QPolygonF,
)

from figstudio import compose, layout, project, styles
from figstudio.compose import PT_PER_MM
from figstudio.shapes import Shape


def contained(slot: QRectF, w: float, h: float) -> QRectF:
    scale = min(slot.width() / w, slot.height() / h)
    rect = QRectF(0, 0, w * scale, h * scale)
    rect.moveCenter(slot.center())
    return rect


def cropped_rect(rect: QRectF, crop: tuple[float, float, float, float]) -> QRectF:
    left, top, right, bottom = crop
    w, h = rect.width(), rect.height()
    return rect.adjusted(left * w, top * h, -right * w, -bottom * h)


def visible_area(rect: layout.Rect, panel: project.Panel, size: tuple[float, float]) -> QRectF:
    """Crop and cover in source units, rounding only raster images to whole pixels."""
    w, h = size
    if panel.kind == "code":
        # Use the full plot's physical dimensions, independent of PNG pixel rounding.
        return cropped_rect(QRectF(0, 0, w, h), panel.crop)
    placement = compose.Placement(rect, Path(panel.image_name), None, panel.fit, panel.crop)
    edges = compose._visible_box(0, 0, w, h, placement, y_down=True)
    if placement.path.suffix.lower() != ".pdf":
        edges = tuple(round(v) for v in edges)
    l, t, r, b = edges
    return QRectF(l, t, r - l, b - t)


def paint_image(p: QPainter, slot: QRectF, pic: QPixmap, area: QRectF,
                size: tuple[float, float], fill_slot: bool) -> None:
    if area.isEmpty():
        p.setPen(QColor("#B43232"))
        p.drawText(slot, Qt.AlignCenter | Qt.TextWordWrap, "Keep more of this image or change its fit.")
        return
    w, h = size
    sx, sy = pic.width() / w, pic.height() / h
    src = QRectF(area.x() * sx, area.y() * sy, area.width() * sx, area.height() * sy)
    dest = slot if fill_slot else contained(slot, area.width(), area.height())
    p.drawPixmap(dest, pic, src)


def from_drag(kind: str, x: float, y: float, end_x: float, end_y: float, constrain: bool) -> Shape:
    dx, dy = end_x - x, end_y - y
    if kind in ("line", "arrow"):
        if constrain:
            step = pi / 4
            angle = round(atan2(dy, dx) / step) * step
            length = hypot(dx, dy)
            dx, dy = length * cos(angle), length * sin(angle)
        return Shape(kind, x, y, dx, dy)
    if kind == "text" and dx == dy == 0:
        dx, dy = 40, 8
    elif constrain and kind != "text":
        side = max(abs(dx), abs(dy))
        dx, dy = copysign(side, dx), copysign(side, dy)
    rect = QRectF(x, y, dx, dy).normalized()
    shape = Shape(kind, rect.x(), rect.y(), max(0.5, rect.width()), max(0.5, rect.height()))
    if kind == "text":
        shape.text, shape.stroke = "Text", None
    return shape


def handles(rect: QRectF, line: bool = False) -> dict[str, QPointF]:
    if line:
        return {"p1": rect.topLeft(), "p2": rect.bottomRight()}
    x, y = rect.center().toTuple()
    return {"tl": rect.topLeft(), "tr": rect.topRight(), "bl": rect.bottomLeft(),
            "br": rect.bottomRight(), "l": QPointF(rect.left(), y), "r": QPointF(rect.right(), y),
            "t": QPointF(x, rect.top()), "b": QPointF(x, rect.bottom())}


def resized(shape: Shape, handle: str, x: float, y: float) -> QRectF:
    rect = QRectF(shape.x, shape.y, shape.w, shape.h)
    if handle not in handles(rect, shape.kind in ("line", "arrow")):
        raise ValueError("Choose a handle on this shape.")
    if handle == "p1":
        rect.setTopLeft(QPointF(x, y))
    elif handle == "p2":
        rect.setBottomRight(QPointF(x, y))
    else:
        if "l" in handle:
            rect.setLeft(min(x, rect.right() - 0.5))
        if "r" in handle:
            rect.setRight(max(x, rect.left() + 0.5))
        if "t" in handle:
            rect.setTop(min(y, rect.bottom() - 0.5))
        if "b" in handle:
            rect.setBottom(max(y, rect.top() + 0.5))
    return rect


def hit(shape: Shape, x: float, y: float, tolerance: float) -> bool:
    dx, dy, w, h = x - shape.x, y - shape.y, shape.w, shape.h
    pad = tolerance + (shape.line_width_pt / (2 * PT_PER_MM) if shape.stroke else 0)
    if shape.kind in ("line", "arrow"):
        t = (dx * w + dy * h) / (w*w + h*h) if w or h else 0
        t = min(1, max(0, t))
        return hypot(dx - t * w, dy - t * h) <= pad
    if shape.kind == "ellipse":
        return hypot((dx - w/2) / (abs(w)/2 + pad), (dy - h/2) / (abs(h)/2 + pad)) <= 1
    return -pad <= dx <= w + pad and -pad <= dy <= h + pad


@lru_cache(maxsize=6)
def _page_font(preset: str, bold: bool) -> tuple[QFont, float, float]:
    # Resolve the same font file as the PDF, including matplotlib's bundled fonts.
    rc = styles.rcparams(preset, 8)
    families = rc["font." + rc["font.family"]]
    path = findfont(FontProperties(family=families, weight="bold" if bold else "normal"))
    registered = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(path))
    font = QFont()
    font.setFamilies(registered or families)
    # Do not synthesize bold when the export font has only a regular face.
    font.setBold(bold and path != findfont(FontProperties(family=families, weight="normal")))
    font.setHintingPreference(QFont.PreferNoHinting)
    font.setPixelSize(256)
    face = FT2Font(path)
    table = face.get_sfnt_table("OS/2")
    if table and table["sTypoAscender"] > table["sTypoDescender"]:
        scale = font.pixelSize() / face.units_per_EM
        return font, table["sTypoAscender"] * scale, -table["sTypoDescender"] * scale
    metrics = QFontMetricsF(font)
    return font, metrics.ascent(), metrics.descent()


def paint_text(p: QPainter, x: float, y: float, text: str, preset: str, size: float,
               bold: bool, color: str = "#000000", spacing: float = 1.15) -> None:
    # Work at a large em size, then scale, so zoom never rounds fractional points.
    font, ascent, descent = _page_font(preset, bold)
    scale = size / (PT_PER_MM * font.pixelSize())
    p.save()
    p.translate(x, y)
    p.scale(scale, scale)
    p.setFont(font)
    p.setPen(QColor(color))
    # Matplotlib places half the additional line spacing above the first baseline.
    height = ascent + descent
    baseline = ascent + (spacing - 1) * height / 2
    for line in text.split("\n"):
        p.drawText(QPointF(0, baseline), line)
        baseline += spacing * height
    p.restore()


def paint_shape(p: QPainter, s: Shape, preset: str) -> None:
    p.save()
    width = s.line_width_pt / PT_PER_MM
    pen = QPen(QColor(s.stroke or "transparent"), width, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin)
    if s.dash:
        pen.setDashPattern([3.7, 1.6])
    p.setPen(pen if s.stroke and width else Qt.NoPen)
    p.setBrush(QColor(s.fill or "transparent"))
    rect = QRectF(s.x, s.y, s.w, s.h)
    if s.kind == "ellipse":
        p.drawEllipse(rect)
    elif s.kind in ("line", "arrow"):
        start, end = rect.topLeft(), rect.bottomRight()
        length = hypot(s.w, s.h)
        if s.kind == "arrow" and s.stroke and length:
            # Matplotlib's filled -|> head is 0.4 × mutation scale long and wide.
            unit = (end - start) / length
            depth = 0.4 * (6 + 3 * s.line_width_pt) / PT_PER_MM
            end -= unit * (width * 5**0.5 / 2)
            base = end - unit * depth
            wing = QPointF(-unit.y(), unit.x()) * (depth / 2)
            p.setBrush(QColor(s.stroke))
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.drawPolygon(QPolygonF([base + wing, end, base - wing]))
        p.drawLine(start, end)
    else:
        p.drawRect(rect)
        if s.kind == "text" and s.text:
            paint_text(p, s.x + 0.8, s.y + 0.8, s.text, preset, s.font_size_pt, s.bold, s.text_color)
    p.restore()
