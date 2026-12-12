"""Page settings, toolbar artwork and the shared light theme."""
from dataclasses import replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QVBoxLayout, QWidget, QLabel, QPushButton,
)

from figstudio import layout, styles


if TYPE_CHECKING:
    from .canvas import PageCanvas
    from .main_window import MainWindow

TOOLS = {"select": ("Select", "V"), "rect": ("Box", "R"), "ellipse": ("Ellipse", "E"),
         "line": ("Line", "L"), "arrow": ("Arrow", "A"), "text": ("Text", "T"),
         "beam": ("Beam", "B"), "wave": ("Photon", "W")}

THEME = """
QMainWindow, QDialog, #inspector, #tools, QScrollArea { background: white; }
QWidget { color: #23344A; font-size: 13px; selection-color: white; selection-background-color: #2B6CB0; }
QLabel, QCheckBox { background: transparent; }
#tools { border-bottom: 1px solid #E1E5EB; }
QTabWidget::pane { border: none; background: white; }
QTabBar::tab { background: white; padding: 10px 20px; border-bottom: 2px solid #E1E5EB; }
QTabBar::tab:selected { color: #1D568F; border-color: #2B6CB0; font-weight: 600; }
QListWidget#icons::item:hover { background: #EAF2FB; border-radius: 6px; }
#pageBar { background: #F7F9FC; border-bottom: 1px solid #D7DEE7; }
#rule { background: #DFE5ED; }
#heading { font-size: 18px; font-weight: 600; }
#strong { font-weight: 600; }
QToolButton#template { background: #F7F9FC; border: 1px solid #E1E6EE; border-radius: 8px; padding: 8px 0; font-size: 12px; }
QToolButton#template:hover { background: #EAF3FF; border-color: #87B3E1; }
QToolButton#template:pressed { background: #D7E9FF; }
#muted { color: #5D6C81; }
#caption { color: #56657A; font-size: 12px; font-weight: 500; }
QPushButton, QComboBox, QDoubleSpinBox, QLineEdit, QPlainTextEdit, QListWidget {
    background: white; border: 1px solid #CCD5E0; border-radius: 6px; min-height: 28px;
}
QPushButton { padding: 0 10px; font-weight: 500; }
QPushButton#flat { border: 1px solid transparent; padding: 0 7px; }
QPushButton#small { font-size: 12px; padding: 0 7px; min-height: 25px; }
QPushButton#secondary { color: #215C99; background: #EFF6FF; border-color: #BDD5EF; }
QPushButton:hover, QPushButton#flat:hover, QPushButton#secondary:hover,
QComboBox:hover, QDoubleSpinBox:hover { background: #EAF2FB; border-color: #A5C3E2; }
QPushButton:pressed, QPushButton#flat:pressed, QPushButton:checked { background: #DCEBFB; }
QPushButton#flat:checked { background: #E5F0FF; color: #1D568F; border-color: #A5C3E2; }
QPushButton#delete { color: #AE3434; }
QPushButton#primary { background: #2B6CB0; color: white; border-color: #2B6CB0; padding: 0 15px; }
QPushButton#primary:hover { background: #235D9B; }
QPushButton#primary:pressed { background: #1B497A; }
QWidget:disabled, QPushButton#flat:disabled, QPushButton#secondary:disabled { color: #98A4B3; }
QDoubleSpinBox { padding-left: 7px; padding-right: 20px; min-height: 28px; max-height: 28px; }
QComboBox { padding-left: 7px; padding-right: 0; min-height: 28px; max-height: 28px; }
QComboBox::drop-down { subcontrol-origin: border; width: 23px; border: none; }
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border; width: 19px; border: none;
}
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #A7B5C6;
    background: white; border-radius: 4px; }
QCheckBox::indicator:checked { background: #2B6CB0; border-color: #2B6CB0; }
QCheckBox::indicator:hover { border-color: #2B6CB0; }
QLineEdit, QPlainTextEdit { padding: 0 6px; }
QPlainTextEdit { padding: 4px; }
QPlainTextEdit#editor { background: #F8FAFD; padding: 0; }
QComboBox:focus, QDoubleSpinBox:focus, QLineEdit:focus, QPlainTextEdit:focus,
QPushButton:focus { border-color: #2B6CB0; }
QComboBox QAbstractItemView, QMenu { background: white; color: #23344A; }
QMenu::item { padding: 6px 22px; }
QMenu::item:selected { background: #2B6CB0; color: white; }
QStatusBar { background: #F7F9FC; border-top: 1px solid #D7DEE7; padding: 3px 12px; color: #546478; }
QStatusBar::item { border: none; }
QToolTip { color: white; background: #29394F; padding: 4px; }
"""


def label(text: str, role: str = "") -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(role)
    return widget


def button(text: str, handler, role: str = "") -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName(role)
    widget.setCursor(Qt.PointingHandCursor)
    widget.clicked.connect(lambda: handler())
    return widget


def row(*items, gap: int = 7) -> QHBoxLayout:
    line = QHBoxLayout()
    line.setSpacing(gap)
    for item in items:
        if item is None:
            line.addStretch()
        else:
            line.addWidget(item)
    return line


def rule() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setObjectName("rule")
    return line



class ComboBox(QComboBox):
    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("#53667D"), 1.5, Qt.SolidLine, Qt.RoundCap))
            p.translate(self.width() - 13, self.height() / 2)
            p.drawLine(-4, -2, 0, 2)
            p.drawLine(0, 2, 4, -2)


class SpinBox(QDoubleSpinBox):
    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("#53667D"), 1.3, Qt.SolidLine, Qt.RoundCap))
            p.translate(self.width() - 11, self.height() / 2)
            for sign in (-1, 1):
                p.drawLine(-3, sign * 4, 0, sign * 7)
                p.drawLine(0, sign * 7, 3, sign * 4)


class CheckBox(QCheckBox):
    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.isChecked():
            with QPainter(self) as p:
                p.setRenderHint(QPainter.Antialiasing)
                p.setPen(QPen(Qt.white, 1.8, Qt.SolidLine, Qt.RoundCap))
                p.translate(8, self.height() / 2)
                p.drawLine(-4, 0, -1, 3)
                p.drawLine(-1, 3, 4, -3)


def template_icon(name: str, scale: int = 1) -> QIcon:
    pic = QPixmap(40 * scale, 32 * scale)
    pic.setDevicePixelRatio(2)
    pic.fill(Qt.transparent)
    with QPainter(pic) as painter:
        painter.scale(scale, scale)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#547396"))
        for r in layout.compute_rects(layout.TEMPLATES[name](), 18, 14, 1.5).values():
            painter.drawRoundedRect(QRectF(1+r.x, 1+r.y, r.w, r.h), 0.8, 0.8)
    return QIcon(pic)


def tool_icon(name: str) -> QIcon:
    """Small line glyphs, in the same coordinate system as the toolbar text."""
    pic = QPixmap(36, 36)
    pic.setDevicePixelRatio(2)
    pic.fill(Qt.transparent)
    with QPainter(pic) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#36516F"), 1.45, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if name == "new":
            painter.drawRoundedRect(QRectF(3, 1.5, 12, 15), 2, 2)
            painter.drawLine(6, 9, 12, 9)
            painter.drawLine(9, 6, 9, 12)
        elif name == "open":
            painter.drawRoundedRect(QRectF(1, 5, 16, 10), 2, 2)
            painter.drawLine(2, 5, 2, 3)
            painter.drawLine(2, 3, 7, 3)
            painter.drawLine(7, 3, 9, 5)
        elif name == "save":
            painter.drawLine(9, 2, 9, 12)
            painter.drawLine(5, 8, 9, 12)
            painter.drawLine(13, 8, 9, 12)
            painter.drawLine(2, 12, 2, 16)
            painter.drawLine(2, 16, 16, 16)
        elif name == "select":
            painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in
                                [(3, 1), (15, 10), (10, 10), (13, 16), (10, 17), (7, 11), (3, 15)]]))
        elif name == "rect":
            painter.drawRect(QRectF(1.5, 3.5, 15, 11))
        elif name == "ellipse":
            painter.drawEllipse(QRectF(1.5, 3, 15, 12))
        elif name in ("line", "arrow"):
            painter.drawLine(2, 15, 16, 3)
            if name == "arrow":
                painter.drawLine(16, 3, 9, 3)
                painter.drawLine(16, 3, 16, 10)
        elif name == "text":
            painter.drawLine(3, 3, 15, 3)
            painter.drawLine(9, 3, 9, 15)
            painter.drawLine(6, 15, 12, 15)
            painter.drawLine(16, 16, 16, 12)
        elif name == "beam":
            painter.drawPolygon(QPolygonF([QPointF(2, 8), QPointF(16, 3), QPointF(16, 15), QPointF(2, 10)]))
        elif name == "wave":
            wave = QPainterPath(QPointF(1, 9))
            wave.cubicTo(3, -3, 5, 21, 7, 9)
            wave.cubicTo(9, -3, 11, 21, 13, 9)
            wave.lineTo(17, 9)
            painter.drawPath(wave)
            painter.drawLine(14, 6, 17, 9)
            painter.drawLine(14, 12, 17, 9)
        elif name == "icons":
            for x in (2, 10):
                for y in (2, 10):
                    painter.drawRoundedRect(QRectF(x, y, 6, 6), 1, 1)
        else:
            painter.drawLine(3, 9, 15, 9)
            if name == "add":
                painter.drawLine(9, 3, 9, 15)
    return QIcon(pic)


class DrawingBar(QFrame):
    def __init__(self, canvas: "PageCanvas"):
        super().__init__()
        self.setObjectName("tools")
        buttons = {}
        line = row(gap=4)
        line.setContentsMargins(14, 6, 14, 6)
        self.setLayout(line)
        for kind, (name, shortcut) in TOOLS.items():
            btn = button(name, lambda k=kind: canvas.set_tool(k), "flat")
            btn.setIcon(tool_icon(kind))
            btn.setCheckable(True)
            btn.setToolTip(f"{name} ({shortcut})")
            buttons[kind] = btn
            line.addWidget(btn)
        library = button("Icons", canvas.host.toggle_icons, "flat")
        library.setIcon(tool_icon("icons"))
        library.setCheckable(True)
        library.setToolTip("Show or hide icons (I)")
        line.addWidget(library)
        hint = label("Drag the handles to keep part of the image.", "strong")
        cancel = button("Cancel", canvas.cancel_crop)
        done = button("Done", canvas.finish_crop, "primary")
        line.addWidget(hint)
        line.addStretch()
        line.addWidget(cancel)
        line.addWidget(done)

        def sync():
            library.setVisible(not canvas.crop_active)
            library.setChecked(canvas.host.sidebar.currentWidget() is canvas.host.icon_library)
            for kind, btn in buttons.items():
                btn.setVisible(not canvas.crop_active)
                btn.setChecked(canvas.tool == kind)
            for widget in (hint, cancel, done):
                widget.setVisible(canvas.crop_active)

        canvas.mode_changed.connect(sync)
        canvas.host.sidebar.currentChanged.connect(sync)
        sync()


def field(title: str, *controls) -> QVBoxLayout:
    group = QVBoxLayout()
    group.setSpacing(4)
    group.addWidget(label(title, "caption"))
    group.addLayout(row(*controls, gap=4))
    return group


def spin(low: float, high: float, unit: str, width: int, step: float = 1) -> QDoubleSpinBox:
    s = SpinBox()
    s.setRange(low, high)
    s.setDecimals(1)
    s.setSuffix(" " + unit)
    s.setFixedWidth(width)
    s.setSingleStep(step)
    s.setKeyboardTracking(False)
    return s


class PageBar(QFrame):
    def __init__(self, host: "MainWindow"):
        super().__init__()
        self.setObjectName("pageBar")
        bar = QHBoxLayout(self)
        bar.setContentsMargins(17, 9, 17, 12)
        bar.setSpacing(12)
        self.preset = ComboBox()
        self.preset.addItems([*styles.PAGE_PRESETS, "Custom"])
        self.preset.activated.connect(lambda: host.set_page(preset=self.preset.currentText()))
        self.width_mm = spin(1, 999, "mm", 101)
        self.height_mm = spin(1, 999, "mm", 101)
        self.gap = spin(0, 100, "mm", 88, 0.5)
        self.width_mm.valueChanged.connect(lambda value: host.set_page(width_mm=value))
        self.height_mm.valueChanged.connect(lambda value: host.set_page(height_mm=value))
        self.gap.valueChanged.connect(lambda value: host.set_page(gap_mm=value))
        self.font_preset = ComboBox()
        self.font_preset.addItems(styles.FONT_PRESETS)
        self.font_preset.activated.connect(lambda: host.set_font(preset=self.font_preset.currentText()))
        self.font_size = spin(2, 99, "pt", 79, 0.5)
        self.font_size.valueChanged.connect(lambda value: host.set_font(size_pt=value))
        self.fmt = ComboBox()
        self.fmt.addItems(styles.LABEL_FORMATS)
        self.fmt.setFixedWidth(61)
        self.bold = CheckBox("Bold")
        self.label_size = spin(1, 99, "pt", 79, 0.5)

        def labels():
            host.set_label_style(replace(host.project.label_style, fmt=self.fmt.currentText(),
                                         bold=self.bold.isChecked(), size_pt=self.label_size.value()))

        self.fmt.activated.connect(labels)
        self.bold.clicked.connect(labels)
        self.label_size.valueChanged.connect(labels)
        for combo, width in [(self.preset, 184), (self.font_preset, 158)]:
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumWidth(width)
        bar.addLayout(field("Page preset", self.preset), 5)
        bar.addLayout(field("Width", self.width_mm))
        bar.addLayout(field("Height", self.height_mm))
        bar.addLayout(field("Gap", self.gap))
        bar.addSpacing(6)
        bar.addLayout(field("Figure font", self.font_preset), 4)
        bar.addLayout(field("Size", self.font_size))
        bar.addSpacing(6)
        bar.addLayout(field("Panel labels", self.fmt, self.label_size, self.bold))
        for widget, text in [(self.width_mm, "Page width"), (self.height_mm, "Page height"),
                             (self.gap, "Gap between panels"), (self.font_size, "Plot font size"),
                             (self.label_size, "Panel label size"), (self.fmt, "Label format")]:
            widget.setToolTip(text)
            widget.setAccessibleName(text)

    def sync(self, p) -> None:
        for widget, value in [(self.width_mm, p.width_mm), (self.height_mm, p.height_mm),
                              (self.gap, p.gap_mm), (self.font_size, p.font_size_pt),
                              (self.label_size, p.label_style.size_pt)]:
            with QSignalBlocker(widget):
                widget.setValue(value)
        self.preset.setCurrentText(p.page_preset)
        self.font_preset.setCurrentText(p.font_preset)
        self.fmt.setCurrentText(p.label_style.fmt)
        self.bold.setChecked(p.label_style.bold)
