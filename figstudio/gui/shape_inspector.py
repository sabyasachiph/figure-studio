"""Appearance, text and stacking controls for the selected annotation."""
from typing import TYPE_CHECKING

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QColorDialog, QPlainTextEdit, QVBoxLayout, QWidget

from figstudio.shapes import Shape
from .controls import button, CheckBox, label, row, rule, spin
from .settings import no_prompts

if TYPE_CHECKING:
    from .main_window import MainWindow


class ColourControl(QWidget):
    def __init__(self, host: "MainWindow", title: str, field: str):
        super().__init__()
        self.host = host
        self.field = field
        self.default = "#FFFFFF" if field == "fill" else "#000000"
        self.pick = button("", self._choose)
        self.pick.setAccessibleName(title)
        self.pick.setFixedWidth(112)
        line = row(label(title, "strong"), None, self.pick)
        line.setContentsMargins(0, 0, 0, 0)
        self.setLayout(line)
        self.none = None
        if field != "text_color":
            self.none = CheckBox("None")
            self.none.clicked.connect(self._toggle)
            line.addWidget(self.none)

    def sync(self, shape: Shape) -> None:
        value = getattr(shape, self.field)
        if self.none:
            self.none.setChecked(value is None)
        if value:
            self.default = value
        swatch = QPixmap(32, 32)
        swatch.setDevicePixelRatio(2)
        swatch.fill(Qt.transparent)
        with QPainter(swatch) as p:
            p.setPen(QColor("#AEBCCA"))
            p.setBrush(QColor(value or "#FFFFFF"))
            p.drawRect(1, 1, 14, 14)
            if value is None:
                p.setPen(QPen(QColor("#B43232"), 1.5))
                p.drawLine(1, 15, 15, 1)
        self.pick.setIcon(QIcon(swatch))
        self.pick.setText(value.upper() if value else "Choose…")

    def _toggle(self, checked: bool) -> None:
        self.host.update_shape(self.host.selected_shape, **{self.field: None if checked else self.default})

    def _choose(self) -> None:
        if no_prompts():
            return
        sid = self.host.selected_shape
        colour = QColorDialog.getColor(QColor(self.default), self, self.pick.accessibleName())
        if colour.isValid():
            self.host.update_shape(sid, **{self.field: colour.name()})


class ShapeInspector(QWidget):
    def __init__(self, host: "MainWindow"):
        super().__init__()
        self.host = host
        self._text_id = None
        form = QVBoxLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(12)
        self.text_controls = QWidget()
        form.addWidget(self.text_controls)
        text_form = QVBoxLayout(self.text_controls)
        text_form.setContentsMargins(0, 0, 0, 0)
        text_form.setSpacing(10)
        text_form.addWidget(label("Text", "strong"))
        self.text = QPlainTextEdit()
        self.text.setAccessibleName("Text in the box")
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text.setFixedHeight(100)
        self.text.setPlaceholderText("Type here. Press Return for a new line.")
        self.text.textChanged.connect(lambda: self._change(text=self.text.toPlainText()))
        text_form.addWidget(self.text)
        self.size = spin(1, 300, "pt", 102, 0.5)
        self.size.setAccessibleName("Font size")
        self.size.valueChanged.connect(lambda size: self._change(font_size_pt=size))
        self.bold = CheckBox("Bold")
        self.bold.clicked.connect(lambda bold: self._change(bold=bold))
        text_form.addLayout(row(label("Font size", "strong"), None, self.size, self.bold))
        self.colour = ColourControl(host, "Text colour", "text_color")
        text_form.addWidget(self.colour)
        text_form.addWidget(rule())
        self.outline = ColourControl(host, "Outline colour", "stroke")
        self.fill = ColourControl(host, "Fill colour", "fill")
        form.addWidget(self.outline)
        form.addWidget(self.fill)
        self.width_pt = spin(0.1, 100, "pt", 102, 0.1)
        self.width_pt.setAccessibleName("Line width")
        self.width_pt.valueChanged.connect(lambda width: self._change(line_width_pt=width))
        self.dashed = CheckBox("Dashed")
        self.dashed.clicked.connect(lambda dash: self._change(dash=dash))
        form.addLayout(row(label("Line width", "strong"), None, self.width_pt, self.dashed))
        form.addWidget(rule())
        form.addWidget(label("Order", "strong"))
        self.forward = button("Bring forward", lambda: host.move_shape_order(host.selected_shape, 1))
        self.backward = button("Send backward", lambda: host.move_shape_order(host.selected_shape, -1))
        form.addLayout(row(self.forward, self.backward))
        form.addWidget(button("Delete", lambda: host.remove_shape(host.selected_shape), "delete"))
        form.addStretch()

    def _change(self, **changes) -> None:
        if self.host.selected_shape:
            self.host.update_shape(self.host.selected_shape, **changes)

    def sync(self, shape: Shape) -> None:
        self.text_controls.setVisible(shape.kind == "text")
        if shape.kind == "text":
            # Never reset the cursor or the undo stack during live editing.
            if self._text_id != shape.id or self.text.toPlainText() != shape.text:
                with QSignalBlocker(self.text):
                    self.text.setPlainText(shape.text)
                self._text_id = shape.id
            with QSignalBlocker(self.size):
                self.size.setValue(shape.font_size_pt)
            self.bold.setChecked(shape.bold)
            self.colour.sync(shape)
        self.outline.sync(shape)
        self.fill.setVisible(shape.kind not in ("line", "arrow"))
        self.fill.sync(shape)
        with QSignalBlocker(self.width_pt):
            self.width_pt.setValue(shape.line_width_pt)
        self.dashed.setChecked(shape.dash)
        self.width_pt.setEnabled(bool(shape.stroke))
        self.dashed.setEnabled(bool(shape.stroke))
        shapes = self.host.project.shapes
        self.forward.setEnabled(shape is not shapes[-1])
        self.backward.setEnabled(shape is not shapes[0])
