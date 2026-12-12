"""A millimetre scene with screen-sized controls painted over the page."""
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QGraphicsScene, QGraphicsView

from figstudio import layout, project, styles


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

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setMouseTracking(True)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.project = project.Project()
        self.selected = None
        self.previews: dict[str, Path] = {}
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

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        self._start = self._point(event)
        self._divider = self._gap_at(self._start)
        if self._divider:
            self._original = self.project.layout
        else:
            self._source = self.panel_at(self._start.x(), self._start.y())
            self.panel_selected.emit(self._source or "")

    def mouseMoveEvent(self, event) -> None:
        pt = self._point(event)
        x, y = pt.x(), pt.y()
        pid = self.panel_at(x, y)
        if self._divider:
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
                self._drop = (pid, self.zone_at(pid, x, y)) if pid and pid != self._source else None
        else:
            self._gap = self._gap_at(pt)
            self._hover = None if self._gap else pid
            if self._gap:
                cursor = Qt.SplitHCursor if self._gap.direction == "h" else Qt.SplitVCursor
            else:
                cursor = Qt.OpenHandCursor if pid else Qt.ArrowCursor
            self.viewport().setCursor(cursor)
        self.viewport().update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return super().mouseReleaseEvent(event)
        if self._source:
            self.mouseMoveEvent(event)
        source, drop = self._source, self._drop
        self._source = self._divider = self._drop = None
        if source and drop:
            self.drop_panel(source, *drop)
        self.mouseMoveEvent(event)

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
        if not self.rects:
            painter.setFont(screen_font(15))
            painter.setPen(QColor("#546477"))
            painter.drawText(page, Qt.AlignCenter, "Choose Add panel to start your figure.")
        for pid, r in self.rects.items():
            bounds = transform.mapRect(box(r))
            painter.save()
            painter.setClipRect(bounds)
            self._paint_panel(painter, bounds, pid, transform.m11())
            painter.restore()
        if self._gap:
            r = transform.mapRect(box(self._gap.rect))
            painter.setPen(QPen(QColor("#2B6CB0"), 3, Qt.SolidLine, Qt.RoundCap))
            v = QPointF(0, 16) if self._gap.direction == "h" else QPointF(16, 0)
            painter.drawLine(r.center() - v, r.center() + v)
        if self._drop:
            pid, zone = self._drop
            self._paint_drop(painter, transform.mapRect(box(self.rects[pid])), zone)
        painter.restore()

    def _paint_panel(self, p: QPainter, r: QRectF, pid: str, scale: float) -> None:
        kind = self.project.panels[pid].kind
        pic = self._images.get(self.previews.get(pid))
        if pic and not pic.isNull():
            dest = QRectF(r)
            if kind == "image":
                dest.setSize(pic.deviceIndependentSize().scaled(r.size(), Qt.KeepAspectRatio))
                dest.moveCenter(r.center())
            p.drawPixmap(dest, pic, QRectF(pic.rect()))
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

        label = self._labels.get(pid)
        if label:
            style = self.project.label_style
            rc = styles.rcparams(self.project.font_preset, self.project.font_size_pt)
            font = QFont()
            font.setFamilies(rc["font." + rc["font.family"]])
            font.setPixelSize(max(1, round(style.size_pt * 25.4 / 72 * scale)))
            font.setBold(style.bold)
            p.setFont(font)
            p.setPen(Qt.black)
            dx, dy = style.offset_mm
            p.drawText(r.translated(dx * scale, dy * scale), Qt.AlignTop | Qt.AlignLeft, label)
        if pid == self._hover:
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
