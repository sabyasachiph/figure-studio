"""Appearance, text and stacking controls for the selected annotation."""
from typing import TYPE_CHECKING

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QColorDialog, QDoubleSpinBox, QPlainTextEdit, QVBoxLayout, QWidget

from figstudio import icons
from figstudio.shapes import Shape
from .controls import button, CheckBox, label, row, rule, spin
from .settings import no_prompts

if TYPE_CHECKING:
    from .main_window import MainWindow


class ColourControl(QWidget):
    def __init__(self, host: "MainWindow", title: str, field: str, optional: bool = True):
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
        self.original = None
        if field in ("icon_main", "icon_accent"):
            self.original = button("Original", lambda: self._toggle(True), "small")
            line.addWidget(self.original)
        elif optional:
            self.none = CheckBox("None")
            self.none.clicked.connect(self._toggle)
            line.addWidget(self.none)

    def sync(self, shape: Shape, original: str | None = None) -> None:
        value = getattr(shape, self.field)
        if self.original:
            self.original.setEnabled(value is not None)
            self.setEnabled(original is not None)
            value = value or original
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
        self.colour = ColourControl(host, "Text colour", "text_color", optional=False)
        text_form.addWidget(self.colour)
        text_form.addWidget(rule())
        self.icon_title = label("", "strong")
        self.icon_title.setWordWrap(True)
        self.icon_main = ColourControl(host, "Main colour", "icon_main")
        self.icon_accent = ColourControl(host, "Accent colour", "icon_accent")
        self.beam_colour = ColourControl(host, "Colour", "fill", optional=False)
        self.wave_colour = ColourControl(host, "Colour", "stroke", optional=False)
        self.fill = ColourControl(host, "Fill colour", "fill")
        self.outline = ColourControl(host, "Outline colour", "stroke")
        for control in (self.icon_title, self.icon_main, self.icon_accent, self.beam_colour, self.wave_colour):
            form.addWidget(control)

        self._measures = []
        self.flip = CheckBox("Flip")
        # PySide defaults to the no-argument overload. Expose the checked state to callers.
        self.flip.clicked = self.flip.clicked[bool]
        self.flip.clicked.connect(lambda flip: self._change(flip=flip))
        self.rotation = self._measure("Rotation", "rotation", ("icon",), -180, 180, "°", 0.5, self.flip)
        self.opacity = self._measure("Opacity", "opacity", ("icon", "beam"), 0, 100, "%", 1)
        self.opacity.setDecimals(0)
        self.beam_start = self._measure("Start width", "beam_start_mm", ("beam",))
        self.beam_end = self._measure("End width", "beam_end_mm", ("beam",))
        form.addWidget(self.outline)
        form.addWidget(self.fill)
        self.dashed = CheckBox("Dashed")
        self.dashed.clicked.connect(lambda dash: self._change(dash=dash))
        self.width_pt = self._measure("Line width", "line_width_pt",
                                      ("rect", "ellipse", "text", "line", "arrow", "wave"),
                                      0.1, 100, "pt", 0.1, self.dashed)
        self.wave_amp = self._measure("Amplitude", "wave_amp_mm", ("wave",))
        self.wave_len = self._measure("Wavelength", "wave_len_mm", ("wave",), 0.2)
        form.addWidget(rule())
        form.addWidget(label("Order", "strong"))
        self.forward = button("Bring forward", lambda: host.move_shape_order(host.selected_shape, 1))
        self.backward = button("Send backward", lambda: host.move_shape_order(host.selected_shape, -1))
        form.addLayout(row(self.forward, self.backward))
        form.addWidget(button("Delete", lambda: host.remove_shape(host.selected_shape), "delete"))
        form.addStretch()

    def _measure(self, title: str, field: str, kinds: tuple[str, ...], low: float = 0,
                 high: float = 999, unit: str = "mm", step: float = 0.1,
                 extra: QWidget | None = None) -> QDoubleSpinBox:
        control = spin(low, high, unit, 108, step)
        control.setAccessibleName(title)
        scale = 100 if field == "opacity" else 1
        control.valueChanged.connect(lambda value: self._change(**{field: value / scale}))
        group = QWidget()
        line = row(label(title, "strong"), None, control)
        line.setContentsMargins(0, 0, 0, 0)
        if extra:
            line.addWidget(extra)
        group.setLayout(line)
        self.layout().addWidget(group)
        self._measures.append((kinds, group, control, field, scale))
        return control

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
        is_icon = shape.kind == "icon"
        self.icon_title.setVisible(is_icon)
        self.icon_main.setVisible(is_icon)
        info = None
        if is_icon:
            try:
                info = icons.get(shape.icon)
            except KeyError:
                pass  # The project can contain icons from a newer library.
            self.icon_title.setText(info.title if info else "Icon unavailable in this version")
            self.icon_main.sync(shape, info.main if info else None)
            if info and info.accent:
                self.icon_accent.sync(shape, info.accent)
            self.flip.setChecked(shape.flip)
        self.icon_accent.setVisible(bool(info and info.accent))
        for control, show in ((self.outline, shape.kind not in ("icon", "wave")),
                              (self.fill, shape.kind in ("rect", "ellipse", "text")),
                              (self.beam_colour, shape.kind == "beam"),
                              (self.wave_colour, shape.kind == "wave")):
            control.setVisible(show)
            if show:
                control.sync(shape)
        for kinds, group, control, field, scale in self._measures:
            group.setVisible(shape.kind in kinds)
            if shape.kind in kinds:
                with QSignalBlocker(control):
                    control.setValue(getattr(shape, field) * scale)
        self.dashed.setChecked(shape.dash)
        self.width_pt.setEnabled(bool(shape.stroke))
        self.dashed.setEnabled(bool(shape.stroke))
        shapes = self.host.project.shapes
        self.forward.setEnabled(shape is not shapes[-1])
        self.backward.setEnabled(shape is not shapes[0])
