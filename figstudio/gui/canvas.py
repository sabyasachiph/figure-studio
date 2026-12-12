"""A millimetre scene with screen-sized controls painted over the page."""
from math import atan2, degrees
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QGraphicsScene, QGraphicsView

from figstudio import icons, layout, project
from figstudio.shapes import LINE_KINDS
from . import drawing
from .controls import TOOLS
from .icon_library import ICON_MIME

if TYPE_CHECKING:
    from .main_window import MainWindow


def box(r: layout.Rect) -> QRectF:
    return QRectF(r.x, r.y, r.w, r.h)


def valid_size(tree, width: float, height: float, gap: float) -> bool:
    rects = layout.compute_rects(tree, width, height, gap)
    return all(min(r.w, r.h) > 0 for r in rects.values())


def screen_font(size: int, bold: bool = False) -> QFont:
    font = QFont()
    font.setPixelSize(size)
    if bold:
        font.setWeight(QFont.DemiBold)
    return font


class PageCanvas(QGraphicsView):
    panel_selected = Signal(str)
    layout_changed = Signal()
    hint = Signal(str)
    zoom_changed = Signal(float)
    mode_changed = Signal()

    def __init__(self, host: "MainWindow"):
        super().__init__(host)
        self.host = host
        self.setScene(QGraphicsScene(self))
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.project = project.Project()
        self.selected = None
        self.previews: dict[str, Path] = {}
        self.source_sizes: dict[str, tuple[float, float]] = {}
        self.tool = "select"
        self.crop_panel: str | None = None
        self._draft = self._drag_shape = self._handle = None
        self._scaling = None
        self._drawing = False
        self.busy: set[str] = set()
        self._images = {}
        self._zoom = 1.0
        self._page = QRectF()
        self._hover = self._gap = None
        self._source = self._divider = self._drop = None
        self._angle = 0
        self._timer = QTimer(self, interval=80)
        self._timer.timeout.connect(self._tick)
        self.refresh()

    def _tick(self) -> None:
        self._angle = (self._angle - 30) % 360
        self.viewport().update()

    def refresh(self) -> None:
        p = self.project
        self.rects = layout.compute_rects(p.layout, p.width_mm, p.height_mm, p.gap_mm)
        self._gaps = layout.dividers(p.layout, p.width_mm, p.height_mm, p.gap_mm)
        self._labels = project.labels_for(p)
        self.image_areas = {pid: drawing.visible_area(self.rects[pid], p.panels[pid], size)
                            for pid, size in self.source_sizes.items()}
        self._images = {path: self._images[path] if path in self._images else QPixmap(str(path))
                        for path in self.previews.values()}
        page = QRectF(0, 0, p.width_mm, p.height_mm)
        if page != self._page:
            self._page = page
            self._fit()
        if self.busy and not self._timer.isActive():
            self._timer.start()
        elif not self.busy:
            self._timer.stop()
        self.viewport().update()

    def picture(self, pid: str) -> QPixmap | None:
        return self._images.get(self.previews.get(pid))

    def _fit(self) -> None:
        if self._page.isEmpty():
            return
        scale = max(0.01, min((self.viewport().width() - 76) / self._page.width(),
                              (self.viewport().height() - 76) / self._page.height())) * self._zoom
        self.resetTransform()
        self.scale(scale, scale)
        pad = 26 / scale
        self.setSceneRect(self._page.adjusted(-pad, -pad, pad, pad))
        self.centerOn(self._page.center())

    def zoom(self, factor: float = 1) -> None:
        self._zoom = 1.0 if factor == 1 else min(5.0, max(0.25, self._zoom * factor))
        self._fit()
        self.zoom_changed.emit(self._zoom)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def panel_at(self, x_mm: float, y_mm: float) -> str | None:
        return next((pid for pid, r in self.rects.items() if box(r).contains(x_mm, y_mm)), None)

    def zone_at(self, panel_id: str, x_mm: float, y_mm: float) -> str:
        r = self.rects[panel_id]
        x, y = x_mm - r.x, y_mm - r.y
        if r.w / 4 <= x <= 3 * r.w / 4 and r.h / 4 <= y <= 3 * r.h / 4:
            return "center"
        edges = {"left": x, "right": r.w - x, "top": y, "bottom": r.h - y}
        return min(edges, key=edges.get)

    def _update_layout(self, tree: layout.Node) -> None:
        p = self.project
        if valid_size(tree, p.width_mm, p.height_mm, p.gap_mm):
            p.layout = tree
            self.layout_changed.emit()
        else:
            self.hint.emit("Reduce the gap or enlarge the page to make room.")

    def drop_panel(self, src_id: str, target_id: str, zone: str) -> None:
        tree = self.project.layout
        if zone == "center":
            self._update_layout(layout.swap(tree, src_id, target_id))
        else:
            self._update_layout(layout.move(tree, src_id, target_id, zone))

    def drag_divider_by(self, path: tuple[int, ...], index: int, delta_mm: float) -> None:
        p = self.project
        # Mouse movement is absolute from the press, including after a clamped drag.
        tree = self._original if self._divider else p.layout
        self._update_layout(layout.drag_divider(tree, path, index, delta_mm,
                                                p.width_mm, p.height_mm, p.gap_mm))

    def _gap_at(self, pt: QPointF) -> layout.Divider | None:
        pad = max(0, 4 / self.transform().m11() - self.project.gap_mm / 2)
        for d in self._gaps:
            dx, dy = (pad, 0) if d.direction == "h" else (0, pad)
            if box(d.rect).adjusted(-dx, -dy, dx, dy).contains(pt):
                return d
        return None

    def _point(self, event) -> QPointF:
        return self.viewportTransform().inverted()[0].map(event.position())

    def visible_centre(self) -> tuple[float, float]:
        if self.isVisible():
            visible = self.mapToScene(self.viewport().rect()).boundingRect().intersected(self._page)
            if not visible.isEmpty():
                return visible.center().toTuple()
        return self._page.center().toTuple()

    def dragEnterEvent(self, event) -> None:
        if not self.crop_active and event.mimeData().hasFormat(ICON_MIME):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if self._page.contains(self._point(event)):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        pt = self._point(event)
        icon_id = bytes(event.mimeData().data(ICON_MIME)).decode(errors="replace")
        if self.crop_active or not self._page.contains(pt) or not any(i.id == icon_id for i in icons.library()):
            event.ignore()
            return
        self.host.add_icon(icon_id, pt.toTuple())
        event.acceptProposedAction()

    def _clear_drag(self) -> None:
        self._source = self._divider = self._drop = None
        self._draft = self._drag_shape = self._handle = None
        self._scaling = None
        self._drawing = False
        self._hover = self._gap = None

    def reset_interaction(self) -> None:
        self._clear_drag()
        self.crop_panel = None
        self.tool = "select"
        self.viewport().unsetCursor()
        self.mode_changed.emit()
        self.viewport().update()

    def set_tool(self, kind: str) -> None:
        if kind not in TOOLS:
            raise ValueError("Choose a drawing tool.")
        self._clear_drag()
        self.tool = kind
        self.setFocus()
        self.viewport().setCursor(Qt.ArrowCursor if kind == "select" else Qt.CrossCursor)
        self.mode_changed.emit()
        self.viewport().update()

    def shape_at(self, x_mm: float, y_mm: float) -> str | None:
        # Keep distant shapes distinct even before the first viewport resize.
        tolerance = min(1.5, 3 / self.transform().m11())
        for shape in reversed(self.project.shapes):
            if drawing.hit(shape, x_mm, y_mm, tolerance):
                return shape.id
        return None

    def create_shape_by_drag(self, kind: str, x0: float, y0: float, x1: float, y1: float,
                             constrain: bool = False) -> str:
        shape = drawing.from_drag(kind, x0, y0, x1, y1, constrain)
        self.set_tool("select")
        sid = self.host.add_shape(shape)
        if kind == "text":
            self.host.inspector.edit_text()
        return sid

    def move_shape_by(self, shape_id: str, dx_mm: float, dy_mm: float) -> None:
        s = self.host.shape(shape_id)
        self.host.update_shape(shape_id, x=s.x + dx_mm, y=s.y + dy_mm)

    def drag_shape_handle(self, shape_id: str, handle: str, x_mm: float, y_mm: float,
                          constrain: bool = False) -> None:
        shape = self.host.shape(shape_id)
        if handle == "rot" and shape.kind == "icon":
            dx, dy = x_mm - (shape.x + shape.w / 2), y_mm - (shape.y + shape.h / 2)
            if dx or dy:
                angle = degrees(atan2(dx, -dy))
                self.host.update_shape(shape_id, rotation=round(angle / 15) * 15 if constrain else angle)
            return
        r = drawing.resized(shape, handle, x_mm, y_mm)
        self.host.update_shape(shape_id, x=r.x(), y=r.y(), w=r.width(), h=r.height())

    def drag_scale_handle(self, handle: str, x_mm: float, y_mm: float) -> None:
        """Resize the picture about its centre so the dragged handle follows the pointer."""
        pid, start, rect = self._scaling
        c = rect.center()
        hw, hh = max(rect.width() / 2, 1e-6), max(rect.height() / 2, 1e-6)
        ratios = []
        if "l" in handle or "r" in handle:
            ratios.append(abs(x_mm - c.x()) / hw)
        if "t" in handle or "b" in handle:
            ratios.append(abs(y_mm - c.y()) / hh)
        if ratios:
            self.host.set_panel_scale(pid, start * max(ratios))

    @property
    def crop_active(self) -> bool:
        return self.crop_panel is not None

    def can_crop(self, panel_id: str) -> bool:
        panel = self.project.panels[panel_id]
        if panel_id not in self.source_sizes:
            return False
        if panel.kind == "code":
            result = self.host.results.get(panel_id)
            return bool(result and result.ok)
        return panel.kind == "image"

    def start_crop(self, panel_id: str) -> None:
        panel = self.project.panels[panel_id]
        if not self.can_crop(panel_id):
            raise ValueError("Choose an image or run the plot successfully before cropping.")
        self.set_tool("select")
        self.host.select_panel(panel_id)
        self.crop_panel = panel_id
        self._crop = panel.crop
        self.mode_changed.emit()
        self.host.inspector.refresh()
        self.viewport().update()

    def _full_image(self) -> QRectF:
        return drawing.contained(box(self.rects[self.crop_panel]), *self.source_sizes[self.crop_panel])

    def _crop_rect(self) -> QRectF:
        return drawing.cropped_rect(self._full_image(), self._crop)

    def drag_crop_edge(self, edge: str, x_mm: float, y_mm: float) -> None:
        if not self.crop_active or edge not in ("l", "t", "r", "b"):
            raise ValueError("Choose an edge of the crop rectangle.")
        r = self._full_image()
        x, y = (x_mm - r.left()) / r.width(), (y_mm - r.top()) / r.height()
        i = "ltrb".index(edge)
        margins = list(self._crop)
        limit = 0.95 - margins[(i + 2) % 4]
        margins[i] = max(0, min((x, y, 1 - x, 1 - y)[i], limit))
        self._crop = tuple(margins)
        self.viewport().update()

    def finish_crop(self) -> None:
        if self.crop_active:
            pid, crop = self.crop_panel, self._crop
            self.reset_interaction()
            if self.project.panels[pid].crop != crop:
                self.host.set_panel_crop(pid, crop)
            else:
                self.host.inspector.refresh()

    def cancel_crop(self) -> None:
        if self.crop_active:
            self.reset_interaction()
            self.host.inspector.refresh()

    def scale_target(self) -> str | None:
        """The selected panel whose picture can be resized by its corner handles, if any."""
        pid = self.selected
        if (self.crop_active or self.host.selected_shape or self.tool != "select" or not pid
                or pid not in self.rects or pid not in self.image_areas or not self.can_crop(pid)):
            return None
        return pid

    def content_rect(self, pid: str) -> QRectF:
        """The panel's picture on the page in mm, clipped to its slot."""
        panel = self.project.panels[pid]
        slot = box(self.rects[pid])
        fill_slot = panel.kind == "code" or panel.fit == "stretch"
        return drawing.content_rect(slot, self.image_areas[pid], fill_slot, panel.scale).intersected(slot)

    def _selection(self) -> tuple[QRectF, bool, float | None]:
        if self.crop_active:
            return self._crop_rect(), False, None
        if not self.host.selected_shape:
            return self.content_rect(self.scale_target()), False, None
        s = self.host.shape(self.host.selected_shape)
        rotation = s.rotation if s.kind == "icon" else None
        return QRectF(s.x, s.y, s.w, s.h), s.kind in LINE_KINDS, rotation

    def _handle_at(self, pt: QPointF) -> str | None:
        if not self.crop_active and not self.host.selected_shape and not self.scale_target():
            return None
        points = drawing.handles(*self._selection())
        distance = {name: (p - pt).manhattanLength() for name, p in points.items()}
        nearest = min(distance, key=distance.get)
        if distance[nearest] * self.transform().m11() <= 9:
            return nearest
        if self.crop_active:
            r = self._crop_rect()
            d = 5 / self.transform().m11()
            if r.adjusted(-d, -d, d, d).contains(pt):
                for name, p in points.items():
                    if name in ("l", "r") and abs(pt.x() - p.x()) <= d:
                        return name
                    if name in ("t", "b") and abs(pt.y() - p.y()) <= d:
                        return name
        return None

    def _cursor_at(self, pt: QPointF) -> None:
        self._hover = self._gap = None
        handle = self._handle_at(pt)
        if self.tool != "select":
            cursor = Qt.CrossCursor
        elif handle in ("rot", "p1", "p2"):
            cursor = Qt.CrossCursor
        elif handle:
            directions = (Qt.SizeHorCursor, Qt.SizeFDiagCursor, Qt.SizeVerCursor, Qt.SizeBDiagCursor)
            index = ("r", "br", "b", "bl", "l", "tl", "t", "tr").index(handle)
            rotation = self._selection()[2] or 0
            cursor = directions[(index + round(rotation / 45)) % 4]
        elif self.crop_active:
            cursor = Qt.ArrowCursor
        elif self.shape_at(pt.x(), pt.y()):
            cursor = Qt.SizeAllCursor
        else:
            self._gap = self._gap_at(pt)
            if self._gap:
                cursor = Qt.SplitHCursor if self._gap.direction == "h" else Qt.SplitVCursor
            else:
                self._hover = self.panel_at(pt.x(), pt.y())
                cursor = Qt.OpenHandCursor if self._hover else Qt.ArrowCursor
        self.viewport().setCursor(cursor)

    def keyPressEvent(self, event) -> None:
        if not self.handle_key(event):
            super().keyPressEvent(event)

    def handle_key(self, event) -> bool:
        key = event.key()
        if key == Qt.Key_Escape:
            if self.crop_active:
                self.cancel_crop()
            else:
                self.set_tool("select")
            return True
        if self.crop_active:
            if key in (Qt.Key_Return, Qt.Key_Enter):
                self.finish_crop()
                return True
            return False
        if event.modifiers() in (Qt.NoModifier, Qt.ShiftModifier):
            if key == Qt.Key_I:
                self.host.toggle_icons()
                return True
            for kind, (_, letter) in TOOLS.items():
                if key == ord(letter):
                    self.set_tool(kind)
                    return True
            sid = self.host.selected_shape
            if sid and key in (Qt.Key_Delete, Qt.Key_Backspace):
                self._clear_drag()
                self.host.remove_shape(sid)
                return True
            arrows = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0),
                      Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
            if sid and key in arrows:
                step = 5 if event.modifiers() & Qt.ShiftModifier else 0.5
                dx, dy = arrows[key]
                self.move_shape_by(sid, dx * step, dy * step)
                return True
        return False

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self.crop_active and self.tool == "select":
            sid = self.shape_at(*self._point(event).toTuple())
            if sid and self.host.shape(sid).kind == "text":
                self._clear_drag()
                self.host.select_shape(sid)
                self.host.inspector.edit_text()
                return
        self.mousePressEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        self.setFocus()
        self._clear_drag()
        self._start = self._point(event)
        x, y = self._start.toTuple()
        if self.crop_active:
            self._handle = self._handle_at(self._start)
            return
        if self.tool != "select":
            self._drawing = self._page.contains(self._start)
            return
        self._handle = self._handle_at(self._start)
        if self._handle and not self.host.selected_shape:
            pid = self.scale_target()
            self._scaling = (pid, self.project.panels[pid].scale, self.content_rect(pid))
            return
        sid = self.host.selected_shape if self._handle else self.shape_at(x, y)
        if sid:
            self._drag_shape = self.host.shape(sid)
            self.host.select_shape(sid)
            return
        self._divider = self._gap_at(self._start)
        if self._divider:
            self._original = self.project.layout
        else:
            self._source = self.panel_at(x, y)
            self.panel_selected.emit(self._source or "")

    def mouseMoveEvent(self, event) -> None:
        pt = self._point(event)
        x, y = pt.toTuple()
        if self.crop_active and self._handle:
            for edge in self._handle:
                self.drag_crop_edge(edge, x, y)
        elif self._scaling:
            self.drag_scale_handle(self._handle, x, y)
        elif self._drawing:
            self._draft = drawing.from_drag(self.tool, *self._start.toTuple(), x, y,
                                            bool(event.modifiers() & Qt.ShiftModifier))
        elif self._drag_shape:
            original = self._drag_shape
            if self._handle:
                self.drag_shape_handle(original.id, self._handle, x, y,
                                       constrain=bool(event.modifiers() & Qt.ShiftModifier))
            else:
                delta = pt - self._start
                current = self.host.shape(original.id)
                self.move_shape_by(original.id, original.x + delta.x() - current.x,
                                   original.y + delta.y() - current.y)
        elif self._divider:
            d = self._divider
            offset = pt - self._start
            delta = offset.x() if d.direction == "h" else offset.y()
            self.drag_divider_by(d.path, d.index, delta)
            self._gap = next(g for g in self._gaps if (g.path, g.index) == (d.path, d.index))
        elif self._source:
            self._drop = None
            if (pt - self._start).manhattanLength() * self.transform().m11() >= QApplication.startDragDistance():
                self.viewport().setCursor(Qt.ClosedHandCursor)
                self._hover = None
                pid = self.panel_at(x, y)
                self._drop = (pid, self.zone_at(pid, x, y)) if pid and pid != self._source else None
        else:
            self._cursor_at(pt)
        self.viewport().update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return super().mouseReleaseEvent(event)
        pt = self._point(event)
        if self._drawing:
            click = (pt - self._start).manhattanLength() * self.transform().m11() < 3
            if not click or self.tool == "text":
                end = self._start if click else pt
                self.create_shape_by_drag(self.tool, *self._start.toTuple(), *end.toTuple(),
                                          constrain=bool(event.modifiers() & Qt.ShiftModifier))
        elif self._source or ((self._divider or self._drag_shape or self._handle) and pt != self._start):
            self.mouseMoveEvent(event)
        source, drop = self._source, self._drop
        self._clear_drag()
        if source and drop:
            self.drop_panel(source, *drop)
        self._cursor_at(pt)
        self.viewport().update()

    def leaveEvent(self, event) -> None:
        self._hover = self._gap = None
        self.viewport().update()
        super().leaveEvent(event)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        # Keep outlines, hints, handles and the busy indicator legible at any zoom.
        painter.save()
        transform = self.viewportTransform()
        painter.resetTransform()
        painter.fillRect(self.viewport().rect(), QColor("#E9EBEF"))
        page = transform.mapRect(self._page)
        for n in range(12, 0, -1):
            painter.fillRect(page.adjusted(-n, 3-n, n, 3+n), QColor(27, 44, 66, 2 if n > 3 else 6))
        painter.fillRect(page, Qt.white)
        if not self.rects and not self.project.shapes:
            painter.setFont(screen_font(15))
            painter.setPen(QColor("#546477"))
            painter.drawText(page, Qt.AlignCenter, "Choose Add panel to start your figure.")
        for pid, r in self.rects.items():
            if pid == self.crop_panel:
                continue
            bounds = transform.mapRect(box(r))
            painter.save()
            painter.setClipRect(bounds)
            self._paint_panel(painter, bounds, pid)
            painter.restore()
        painter.save()
        painter.setClipRect(page)
        painter.setTransform(transform)
        for shape in self.project.shapes:
            drawing.paint_shape(painter, shape, self.project.font_preset)
        if self._draft:
            drawing.paint_shape(painter, self._draft, self.project.font_preset)
        style = self.project.label_style
        dx, dy = style.offset_mm
        for pid, label in self._labels.items():
            if label:
                r = self.rects[pid]
                drawing.paint_text(painter, r.x + dx, r.y + dy, label, self.project.font_preset,
                                   style.size_pt, style.bold, spacing=1.2)
        painter.restore()
        if self.crop_active:
            # Show unannotated source pixels while cropping, even under a filled shape.
            pid = self.crop_panel
            bounds = transform.mapRect(box(self.rects[pid]))
            painter.fillRect(bounds, Qt.white)
            pic = self.picture(pid)
            painter.drawPixmap(transform.mapRect(self._full_image()), pic, QRectF(pic.rect()))
            mask = QPainterPath()
            mask.addRect(transform.mapRect(self._full_image()))
            mask.addRect(transform.mapRect(self._crop_rect()))
            painter.fillPath(mask, QColor(15, 30, 50, 150))
        if (self.host.selected_shape or self.crop_active or self.scale_target()) and self.tool == "select":
            self._paint_handles(painter)
        if self._gap:
            r = transform.mapRect(box(self._gap.rect))
            painter.setPen(QPen(QColor("#2B6CB0"), 3, Qt.SolidLine, Qt.RoundCap))
            v = QPointF(0, 16) if self._gap.direction == "h" else QPointF(16, 0)
            painter.drawLine(r.center() - v, r.center() + v)
        if self._drop:
            pid, zone = self._drop
            self._paint_drop(painter, transform.mapRect(box(self.rects[pid])), zone)
        painter.restore()

    def _paint_handles(self, p: QPainter) -> None:
        p.save()
        transform = self.viewportTransform()
        rect, line, rotation = self._selection()
        accent = QColor("#236DBA")
        p.setBrush(Qt.NoBrush)
        points = drawing.handles(rect, line, 0 if rotation is not None else None)
        if not line:
            bounds = transform.mapRect(rect)
            if rotation is not None:
                # Rotate the frame in screen space to keep the grips the same size at any zoom.
                p.setTransform(drawing.rotation_about(bounds.center(), rotation))
                p.setPen(QPen(accent, 1.5))
                p.drawLine(transform.map(points["t"]), transform.map(points["rot"]))
            elif self.host.selected_shape and not self.crop_active:
                # Leave the actual outline visible while its colour or dash changes.
                s = self.host.shape(self.host.selected_shape)
                pad = 3 + (s.line_width_pt * transform.m11() / (2 * drawing.PT_PER_MM) if s.stroke else 0)
                bounds.adjust(-pad, -pad, pad, pad)
            p.setPen(QPen(Qt.white, 2.5))
            p.drawRect(bounds)
            p.setPen(QPen(accent, 1.5, Qt.SolidLine if self.crop_active else Qt.DashLine))
            p.drawRect(bounds)
        p.setBrush(Qt.white)
        p.setPen(QPen(accent, 1.6))
        for name, point in points.items():
            target = QRectF(0, 0, 9, 9)
            target.moveCenter(transform.map(point))
            if name == "rot":
                p.drawEllipse(target)
            else:
                p.drawRoundedRect(target, 2, 2)
        p.restore()

    def _paint_panel(self, p: QPainter, r: QRectF, pid: str) -> None:
        kind = self.project.panels[pid].kind
        pic = self.picture(pid)
        if pic and not pic.isNull():
            # Keep the old plot preview filling the slot until the resized render arrives.
            fill_slot = kind == "code" or self.project.panels[pid].fit == "stretch"
            drawing.paint_image(p, r, pic, self.image_areas[pid], self.source_sizes[pid], fill_slot,
                                self.project.panels[pid].scale)
        else:
            inset = r.adjusted(5, 5, -5, -5)
            p.setBrush(QColor("#F8FAFC"))
            p.setPen(QPen(QColor("#BCC9D7"), 1.2, Qt.DashLine))
            p.drawRoundedRect(inset, 6, 6)
            p.setBrush(Qt.NoBrush)
            if r.width() > 84 and r.height() > 72 and pid not in self.busy:
                title, hint = {
                    "empty": ("Empty panel.", "Click, then choose Python code or Image →"),
                    "code": ("Python code", "Select this panel and click Run"),
                    "image": ("Image", "Click to choose an image →"),
                }[kind]
                p.setPen(QColor("#465872"))
                p.setFont(screen_font(15, True))
                p.drawText(r.translated(0, -12), Qt.AlignCenter, title)
                p.setPen(QColor("#62748B"))
                p.setFont(screen_font(13))
                text = r.adjusted(12, r.height()/2 + 5, -12, -6)
                p.drawText(text, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, hint)

        if pid == self._hover and not pic:
            p.fillRect(r, QColor(43, 108, 176, 14))
        if pid == self.selected or pid == self._hover:
            p.setPen(QPen(QColor("#2B6CB0" if pid == self.selected else "#78A9DC"), 2))
            p.drawRect(r.adjusted(1, 1, -1, -1))
        if pid in self.busy:
            badge = QRectF(0, 0, 124 if r.width() > 130 else 32, 32)
            badge.moveCenter(r.center())
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(27, 53, 85, 224))
            p.drawRoundedRect(badge, 16, 16)
            p.setPen(QPen(Qt.white, 2))
            p.drawArc(QRectF(badge.x()+10, badge.y()+10, 12, 12), self._angle*16, 260*16)
            if badge.width() > 32:
                p.setFont(screen_font(13, True))
                p.drawText(badge.adjusted(30, 0, 0, 0), Qt.AlignVCenter, "Rendering…")

    @staticmethod
    def _paint_drop(p: QPainter, r: QRectF, zone: str) -> None:
        if zone == "right":
            r.setLeft(r.center().x())
        elif zone == "left":
            r.setRight(r.center().x())
        elif zone == "bottom":
            r.setTop(r.center().y())
        elif zone == "top":
            r.setBottom(r.center().y())
        p.fillRect(r, QColor(43, 108, 176, 70))
        p.setPen(QPen(QColor("#2B6CB0"), 2))
        p.drawRect(r.adjusted(1, 1, -1, -1))
        title = {"center": "Swap panels", "top": "Place above", "bottom": "Place below",
                 "left": "Place left", "right": "Place right"}[zone]
        if r.width() > 112 and r.height() > 35:
            badge = QRectF(0, 0, 106, 30)
            badge.moveCenter(r.center())
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#2B6CB0"))
            p.drawRoundedRect(badge, 15, 15)
            p.setPen(Qt.white)
            p.setFont(screen_font(13, True))
            p.drawText(badge, Qt.AlignCenter, title)
