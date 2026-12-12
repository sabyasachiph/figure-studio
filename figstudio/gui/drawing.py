"""Page-space drawing and hit testing. All distances except handles are in mm."""
from functools import lru_cache
from math import atan2, copysign, cos, hypot, pi, sin
from pathlib import Path

import numpy as np
from matplotlib.font_manager import FontProperties, findfont
from matplotlib.ft2font import FT2Font
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontDatabase, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QTransform,
)

from figstudio import compose, icons, layout, project, styles
from figstudio.compose import PT_PER_MM
from figstudio.shapes import LINE_KINDS, Shape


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
        r = cropped_rect(QRectF(0, 0, w, h), panel.crop)
        l, t, rr, b = compose.zoom_box(r.left(), r.top(), r.right(), r.bottom(), panel.scale)
        return QRectF(l, t, rr - l, b - t)
    placement = compose.Placement(rect, Path(panel.image_name), None, panel.fit, panel.crop, panel.scale)
    edges = compose._visible_box(0, 0, w, h, placement, y_down=True)
    if placement.path.suffix.lower() != ".pdf":
        edges = tuple(round(v) for v in edges)
    l, t, r, b = edges
    return QRectF(l, t, r - l, b - t)


def paint_image(p: QPainter, slot: QRectF, pic: QPixmap, area: QRectF,
                size: tuple[float, float], fill_slot: bool, scale: float = 1.0) -> None:
    if area.isEmpty():
        p.setPen(QColor("#B43232"))
        p.drawText(slot, Qt.AlignCenter | Qt.TextWordWrap, "Keep more of this image or change its fit.")
        return
    w, h = size
    sx, sy = pic.width() / w, pic.height() / h
    src = QRectF(area.x() * sx, area.y() * sy, area.width() * sx, area.height() * sy)
    p.drawPixmap(content_rect(slot, area, fill_slot, scale), pic, src)


def content_rect(slot: QRectF, area: QRectF, fill_slot: bool, scale: float = 1.0) -> QRectF:
    """Where a panel's picture is drawn in its slot: fitted, then made smaller for sizes under 100 %."""
    dest = QRectF(slot) if fill_slot else contained(slot, area.width(), area.height())
    s = min(float(scale), 1.0)
    if s < 1:
        centre = dest.center()
        dest.setSize(dest.size() * s)
        dest.moveCenter(centre)
    return dest


def from_drag(kind: str, x: float, y: float, end_x: float, end_y: float, constrain: bool) -> Shape:
    dx, dy = end_x - x, end_y - y
    if kind in LINE_KINDS:
        if constrain:
            step = pi / 4
            angle = round(atan2(dy, dx) / step) * step
            length = hypot(dx, dy)
            dx, dy = length * cos(angle), length * sin(angle)
        if kind == "beam":
            return Shape(kind, x, y, dx, dy, fill="#e8382f", stroke=None, opacity=0.45)
        if kind == "wave":
            return Shape(kind, x, y, dx, dy, stroke="#2ca02c")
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


def rotation_about(centre: QPointF, angle: float) -> QTransform:
    transform = QTransform()
    transform.translate(centre.x(), centre.y())
    transform.rotate(angle)
    transform.translate(-centre.x(), -centre.y())
    return transform


def handles(rect: QRectF, line: bool = False, rotation: float | None = None) -> dict[str, QPointF]:
    if line:
        return {"p1": rect.topLeft(), "p2": rect.bottomRight()}
    x, y = rect.center().toTuple()
    points = {"tl": rect.topLeft(), "tr": rect.topRight(), "bl": rect.bottomLeft(),
              "br": rect.bottomRight(), "l": QPointF(rect.left(), y), "r": QPointF(rect.right(), y),
              "t": QPointF(x, rect.top()), "b": QPointF(x, rect.bottom())}
    if rotation is not None:
        points["rot"] = points["t"] - QPointF(0, 6)
        transform = rotation_about(rect.center(), rotation)
        return {key: transform.map(pt) for key, pt in points.items()}
    return points


def resized(shape: Shape, handle: str, x: float, y: float) -> QRectF:
    rect = QRectF(shape.x, shape.y, shape.w, shape.h)
    if handle not in handles(rect, shape.kind in LINE_KINDS):
        raise ValueError("Choose a handle on this shape.")
    if handle == "p1":
        rect.setTopLeft(QPointF(x, y))
    elif handle == "p2":
        rect.setBottomRight(QPointF(x, y))
    else:
        icon = shape.kind == "icon"
        minimum = 1.0 if icon else 0.5
        centre = rect.center()
        if icon:
            # Resize in the original axes, then rotate the new centre back to the page.
            x, y = rotation_about(centre, -shape.rotation).map(QPointF(x, y)).toTuple()
            if len(handle) == 2 and shape.w > 0 and shape.h > 0:
                w = rect.right() - x if "l" in handle else x - rect.left()
                h = rect.bottom() - y if "t" in handle else y - rect.top()
                scale = max(w / shape.w, h / shape.h, minimum / min(shape.w, shape.h))
                x = rect.right() - shape.w * scale if "l" in handle else rect.left() + shape.w * scale
                y = rect.bottom() - shape.h * scale if "t" in handle else rect.top() + shape.h * scale
        if "l" in handle:
            rect.setLeft(min(x, rect.right() - minimum))
        if "r" in handle:
            rect.setRight(max(x, rect.left() + minimum))
        if "t" in handle:
            rect.setTop(min(y, rect.bottom() - minimum))
        if "b" in handle:
            rect.setBottom(max(y, rect.top() + minimum))
        if icon:
            rect.moveCenter(rotation_about(centre, shape.rotation).map(rect.center()))
    return rect


def hit(shape: Shape, x: float, y: float, tolerance: float) -> bool:
    dx, dy, w, h = x - shape.x, y - shape.y, shape.w, shape.h
    pad = tolerance + (shape.line_width_pt / (2 * PT_PER_MM) if shape.stroke else 0)
    if shape.kind == "icon":
        rect = QRectF(shape.x, shape.y, w, h)
        return rect.contains(rotation_about(rect.center(), -shape.rotation).map(QPointF(x, y)))
    if shape.kind in LINE_KINDS:
        length = hypot(w, h)
        if not length:
            return hypot(dx, dy) <= pad
        along = (dx * w + dy * h) / length
        t = min(1, max(0, along / length))
        if shape.kind == "beam":
            # A wide beam has flat ends, even when it narrows to a point.
            if not -pad <= along <= length + pad:
                return False
            pad += ((1 - t) * shape.beam_start_mm + t * shape.beam_end_mm) / 2
        elif shape.kind == "wave":
            pad += shape.wave_amp_mm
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


_CAPS = {"butt": Qt.FlatCap, "round": Qt.RoundCap, "square": Qt.SquareCap}
_JOINS = {"miter": Qt.MiterJoin, "round": Qt.RoundJoin, "bevel": Qt.BevelJoin}


def _colour(value: str, alpha: float) -> QColor:
    colour = QColor(value)
    colour.setAlphaF(alpha)
    return colour


def _icon_path(codes: np.ndarray, points: np.ndarray) -> QPainterPath:
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    # Each control point and endpoint of a Bézier has its own copy of the code.
    vertices = iter(zip(codes, points))
    for code, point in vertices:
        if code == icons.MOVETO:
            path.moveTo(*point)
        elif code == icons.LINETO:
            path.lineTo(*point)
        elif code == icons.CURVE3:
            path.quadTo(*point, *next(vertices)[1])
        elif code == icons.CURVE4:
            path.cubicTo(*point, *next(vertices)[1], *next(vertices)[1])
        elif code == icons.CLOSEPOLY:
            path.closeSubpath()
    return path


def _paint_icon(p: QPainter, s: Shape) -> None:
    try:
        parts = icons.page_paths(s)
    except KeyError:
        corners = icons.transform(s) @ [[0, 100, 100, 0], [0, 0, 100, 100], [1, 1, 1, 1]]
        pen = QPen(QColor("#999999"), 0.8 / PT_PER_MM, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin)
        pen.setDashPattern([3.7, 1.6])
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(QPolygonF([QPointF(*pt) for pt in corners[:2].T]))
        return
    scale = icons.stroke_scale(s)
    for prim, points in parts:
        path = _icon_path(prim.codes, points)
        if prim.fill:
            p.fillPath(path, _colour(prim.fill, prim.fill_alpha * s.opacity))
        if prim.stroke and prim.stroke_width > 0:
            colour = _colour(prim.stroke, prim.stroke_alpha * s.opacity)
            p.strokePath(path, QPen(colour, prim.stroke_width * scale, Qt.SolidLine,
                                    _CAPS[prim.cap], _JOINS[prim.join]))


def _paint_line(p: QPainter, s: Shape, pen: QPen) -> None:
    if s.kind == "beam":
        if s.fill:
            p.setBrush(_colour(s.fill, s.opacity))
        p.drawPolygon(QPolygonF([QPointF(*pt) for pt in icons.beam_polygon(s)]))
        return
    length = hypot(s.w, s.h)
    if not s.stroke or not length:
        return
    start = QPointF(s.x, s.y)
    end = start + QPointF(s.w, s.h)
    if s.kind == "wave":
        points = icons.wave_points(s)
        p.drawPolyline(QPolygonF([QPointF(*pt) for pt in points[:-1]]))
        start = QPointF(*points[-2])
        pen.setStyle(Qt.SolidLine)
    if s.kind in ("arrow", "wave"):
        # Matplotlib's filled -|> head is inset to allow for the tip's stroke.
        unit = QPointF(s.w, s.h) / length
        depth = icons.wave_head_mm(s)
        end -= unit * (pen.widthF() * 5**0.5 / 2)
        base = end - unit * depth
        wing = QPointF(-unit.y(), unit.x()) * (depth / 2)
        p.setBrush(QColor(s.stroke))
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawPolygon(QPolygonF([base + wing, end, base - wing]))
    p.drawLine(start, end)


def paint_shape(p: QPainter, s: Shape, preset: str) -> None:
    p.save()
    width = s.line_width_pt / PT_PER_MM
    join = Qt.RoundJoin if s.kind in LINE_KINDS else Qt.MiterJoin
    pen = QPen(QColor(s.stroke or "transparent"), width, Qt.SolidLine, Qt.FlatCap, join)
    if s.dash:
        pen.setDashPattern([3.7, 1.6])
    p.setPen(pen if s.stroke and width else Qt.NoPen)
    p.setBrush(QColor(s.fill or "transparent"))
    rect = QRectF(s.x, s.y, s.w, s.h)
    if s.kind == "ellipse":
        p.drawEllipse(rect)
    elif s.kind == "icon":
        _paint_icon(p, s)
    elif s.kind in LINE_KINDS:
        _paint_line(p, s, pen)
    else:
        p.drawRect(rect)
        if s.kind == "text" and s.text:
            paint_text(p, s.x + 0.8, s.y + 0.8, s.text, preset, s.font_size_pt, s.bold, s.text_color)
    p.restore()
