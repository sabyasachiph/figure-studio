"""Panel controls, including the code editor and Claude requests."""
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QSignalBlocker, QSize, Qt
from PySide6.QtWidgets import (
    QApplication, QGridLayout, QSizePolicy, QLineEdit,
    QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from figstudio import compose, layout, project
from .code_editor import CodeEditor
from .controls import button, CheckBox, ComboBox, label, row, rule, template_icon, TOOLS
from .shape_inspector import ShapeInspector

if TYPE_CHECKING:
    from .main_window import MainWindow


class PanelInspector(QWidget):
    kinds = ("empty", "code", "image")

    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.host = window
        self.setObjectName("inspector")
        self.setAttribute(Qt.WA_StyledBackground)
        self._selected = None
        self._requests = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 19, 18, 16)
        outer.setSpacing(14)
        self.title = label("Panel", "heading")
        self.size_text = label("", "muted")
        outer.addLayout(row(self.title, None, self.size_text))
        outer.addWidget(rule())
        self.hint = self._welcome()
        outer.addWidget(self.hint, 1)
        self.shape = ShapeInspector(window)
        outer.addWidget(self.shape, 1)
        self.controls = QWidget()
        outer.addWidget(self.controls, 1)
        form = QVBoxLayout(self.controls)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(11)
        self.kind = ComboBox()
        self.kind.addItems(["Empty", "Python code", "Image"])
        self.kind.activated.connect(lambda i: window.change_kind(window.selected, self.kinds[i]))
        line = row(label("Content", "strong"), self.kind)
        line.setStretch(1, 1)
        form.addLayout(line)
        self.override = QLineEdit()
        self.override.setPlaceholderText("Automatic")
        self.hide_label = CheckBox("Hide label")
        self.override.textEdited.connect(self._label_changed)
        self.hide_label.clicked.connect(self._label_changed)
        form.addLayout(row(label("Label", "strong"), self.override, self.hide_label))
        form.addWidget(rule())

        self.empty = QWidget()
        choices = QVBoxLayout(self.empty)
        choices.setContentsMargins(0, 8, 0, 0)
        choices.setSpacing(10)
        choices.addWidget(label("Add content", "strong"))
        choices.addWidget(button("Python code", lambda: window.change_kind(window.selected, "code"), "primary"))
        choices.addWidget(button("Image…", self._choose_image))
        choices.addWidget(label("PNG, JPEG, TIFF or the first page of a PDF", "muted"))
        choices.addStretch()
        form.addWidget(self.empty, 1)

        self.image = QWidget()
        image = QVBoxLayout(self.image)
        image.setContentsMargins(0, 0, 0, 0)
        self.choose_image = button("Choose image…", self._choose_image)
        image.addWidget(self.choose_image)
        self.filename = label("", "strong")
        self.filename.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.filename.setWordWrap(True)
        image.addWidget(self.filename)
        self.thumbnail = label("")
        self.thumbnail.setAlignment(Qt.AlignCenter)
        image.addWidget(self.thumbnail)
        self.fit = ComboBox()
        self.fit.setAccessibleName("Image fit")
        self.fit.addItems(["Keep proportions", "Stretch to fill", "Fill and crop"])
        self.fit.activated.connect(lambda i: window.set_panel_fit(window.selected, compose.FITS[i]))
        fit_row = row(label("Fit", "strong"), self.fit)
        fit_row.setStretch(1, 1)
        image.addLayout(fit_row)
        self.crop, self.reset_crop = self._crop_buttons()
        image.addLayout(row(self.crop, self.reset_crop))
        self.image_size, size_row = self._size_row()
        image.addLayout(size_row)
        warning = label("Stretching changes the proportions; some journals do not allow this for micrographs.",
                        "muted")
        warning.setWordWrap(True)
        image.addWidget(warning)
        image.addStretch()
        form.addWidget(self.image, 1)
        self.code = QWidget()
        form.addWidget(self.code, 1)
        self._build_code()

    def _welcome(self) -> QWidget:
        page = QWidget()
        form = QVBoxLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(14)
        intro = label("Select a panel on the page to add Python code, choose an image or change its label.", "muted")
        intro.setWordWrap(True)
        form.addWidget(intro)
        form.addSpacing(8)
        form.addWidget(label("Layout templates", "strong"))
        grid = QGridLayout()
        grid.setSpacing(8)
        for index, name in enumerate(layout.TEMPLATES):
            tile = QToolButton()
            tile.setObjectName("template")
            tile.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            tile.setText(name if index < 8 else ("Big left", "Big top", "Three below", "Wide bottom")[index-8])
            tile.setIcon(template_icon(name, 3))
            tile.setIconSize(QSize(46, 37))
            tile.setToolTip(name)
            tile.setAccessibleName(name)
            tile.setCursor(Qt.PointingHandCursor)
            tile.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            tile.clicked.connect(lambda checked=False, template=name: self.host.apply_template(template))
            grid.addWidget(tile, index // 3, index % 3)
        form.addLayout(grid)
        note = label("Changing the layout keeps all your panels in reading order.", "muted")
        note.setWordWrap(True)
        form.addWidget(note)
        form.addStretch()
        return page

    def _crop_buttons(self) -> tuple[QPushButton, QPushButton]:
        window = self.host
        crop = button("Crop…", lambda: window.canvas.start_crop(window.selected), "secondary")
        reset = button("Reset crop", lambda: window.set_panel_crop(window.selected, (0, 0, 0, 0)))
        return crop, reset

    def _size_row(self):
        """Size of the picture inside its panel, in percent (also set by dragging its corner handles)."""
        window = self.host
        size = QSpinBox()
        size.setAccessibleName("Size inside the panel")
        size.setToolTip("Make the picture smaller (white space around it) or bigger (zoom in).\n"
                        "You can also drag its corner handles on the page. Text in it scales too.")
        size.setRange(round(project.SCALE_MIN * 100), round(project.SCALE_MAX * 100))
        size.setSingleStep(5)
        size.setSuffix(" %")
        size.setKeyboardTracking(False)
        size.setValue(100)
        size.valueChanged.connect(lambda v: window.selected and window.set_panel_scale(window.selected, v / 100))
        reset = button("100 %", lambda: size.setValue(100), "small")
        line = row(label("Size", "strong"), size, reset, None)
        return size, line

    @staticmethod
    def _show_size(box, panel, ready: bool) -> None:
        with QSignalBlocker(box):
            box.setValue(round(panel.scale * 100))
        box.setEnabled(ready)

    def _build_code(self) -> None:
        form = QVBoxLayout(self.code)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(9)
        self.editor = CodeEditor()
        self.editor.textChanged.connect(self._edited)
        self.code_crop, self.code_reset_crop = self._crop_buttons()
        form.addLayout(row(self.code_crop, self.code_reset_crop, None,
                           button("Run (⌘↵)", self.run, "primary")))
        self.code_size, size_row = self._size_row()
        form.addLayout(size_row)
        form.addWidget(self.editor, 1)
        form.addLayout(row(button("Paste code", self._paste, "small"),
                           button("Open .py file…", self._load_code, "small"),
                           button("Copy code", self._copy, "small")))
        self.status = label("")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFixedHeight(90)
        self.log.hide()
        self.log_toggle = QPushButton("Log")
        self.log_toggle.setObjectName("small")
        self.log_toggle.setCheckable(True)
        self.log_toggle.toggled.connect(self.log.setVisible)
        line = row(self.status, self.log_toggle)
        line.setStretch(0, 1)
        form.addLayout(line)
        form.addWidget(self.log)
        form.addWidget(rule())
        form.addWidget(label("Ask Claude", "strong"))
        self.claude_request = QPlainTextEdit()
        self.claude_request.setPlaceholderText(
            "Describe your plot, e.g. Plot column 2 vs column 1 of data.csv as red dots with a linear fit.")
        self.claude_request.setFixedHeight(78)
        form.addWidget(self.claude_request)
        self.look = CheckBox("Let Claude look at the current result")
        self.look.setChecked(True)
        form.addWidget(self.look)
        self.remove_file = button("Remove", self._remove_files, "small")
        form.addLayout(row(label("Data files", "muted"), None, button("Add…", self._add_files, "small"),
                           self.remove_file))
        self.files = QListWidget()
        self.files.setFixedHeight(64)
        self.files.setSelectionMode(QListWidget.ExtendedSelection)
        self.files.itemSelectionChanged.connect(
            lambda: self.remove_file.setEnabled(bool(self.files.selectedItems())))
        form.addWidget(self.files)
        self.claude_button = button("Ask Claude", self._ask, "secondary")
        self.claude_button.setToolTip("Send your request, code and data previews to Claude, then run the returned code.")
        form.addWidget(self.claude_button)
        self._refresh_files()

    def _refresh_files(self) -> None:
        self.files.clear()
        for path in self.host.data_files:
            item = QListWidgetItem(Path(path).name, self.files)
            item.setToolTip(path)
        self.files.setVisible(bool(self.host.data_files))
        self.remove_file.setEnabled(False)

    def _add_files(self) -> None:
        for path in self.host.settings.choose(self, "Add data for Claude", multiple=True):
            if path not in self.host.data_files:
                self.host.data_files.append(path)
        self._refresh_files()

    def _remove_files(self) -> None:
        for item in self.files.selectedItems():
            self.host.data_files.remove(item.toolTip())
        self._refresh_files()

    def _ask(self) -> None:
        request = self.claude_request.toPlainText().strip()
        if request:
            self.host.ask_claude(self.host.selected, request, self.look.isChecked())
        else:
            self.claude_request.setFocus()
            self.host.message("Describe the plot or change you want Claude to make.")

    def _label_changed(self) -> None:
        self.host.set_panel_label(self.host.selected, self.override.text() or None, self.hide_label.isChecked())

    def _choose_image(self) -> None:
        files = self.host.settings.choose(self, "Choose an image", "Images (*.png *.jpg *.jpeg *.tif *.tiff *.pdf)")
        if files:
            try:
                self.host.set_panel_image(self.host.selected, files[0])
            except Exception as exc:
                self.host.error(f"Couldn’t load that image. {exc}")

    def _edited(self) -> None:
        # QSyntaxHighlighter also emits textChanged for formatting-only updates.
        pid = self.host.selected
        code = self.editor.toPlainText()
        if pid and code != self.host.project.panels[pid].code:
            self.host.set_panel_code(pid, code)

    def run(self) -> None:
        if self.host.selected and self.kind.currentIndex() == 1:
            self.host.render_panel(self.host.selected)

    def _paste(self) -> None:
        text = QApplication.clipboard().text()
        if text:
            self.host.set_panel_code(self.host.selected, text)
            self.editor.setFocus()

    def _copy(self) -> None:
        QApplication.clipboard().setText(self.editor.toPlainText())
        self.host.message("Code copied to the clipboard.")

    def _load_code(self) -> None:
        files = self.host.settings.choose(self, "Open Python code", "Python files (*.py)")
        if files:
            try:
                self.host.set_panel_code(self.host.selected, Path(files[0]).read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError) as exc:
                self.host.error(f"Couldn’t read this Python file. {exc}")

    def forget(self, pid: str) -> None:
        if pid == self._selected:
            self._selected = None
        self._requests.pop(pid, None)
        with QSignalBlocker(self.editor):
            self.editor.forget(pid)

    def edit_text(self) -> None:
        self.shape.text.setFocus()
        self.shape.text.selectAll()

    def refresh(self) -> None:
        w = self.host
        pid = w.selected
        if pid != self._selected:
            if self._selected:
                self._requests[self._selected] = self.claude_request.toPlainText()
            self._selected = pid
            self.claude_request.setPlainText(self._requests.get(pid, ""))
            self.log_toggle.setChecked(False)
            self._refresh_files()
        self.controls.setVisible(bool(pid))
        self.kind.setEnabled(not w.canvas.crop_active)
        self.hint.setVisible(not pid and not w.selected_shape)
        self.shape.setVisible(bool(w.selected_shape))
        if w.selected_shape:
            s = w.shape(w.selected_shape)
            if s.kind in ("text", "icon"):
                self.title.setText("Text box" if s.kind == "text" else "Icon")
            else:
                self.title.setText(TOOLS[s.kind][0])
            self.size_text.setText(f"{abs(s.w):.1f} × {abs(s.h):.1f} mm")
            self.shape.sync(s)
            return
        if not pid:
            self.title.setText("Panel inspector")
            self.size_text.clear()
            return
        panel = w.project.panels[pid]
        r = w.canvas.rects[pid]
        self.title.setText(f"Panel {w.order().index(pid) + 1}")
        self.size_text.setText(f"{r.w:.1f} × {r.h:.1f} mm")
        self.kind.setCurrentIndex(self.kinds.index(panel.kind))
        if self.override.text() != (panel.label_override or ""):
            self.override.setText(panel.label_override or "")
        self.hide_label.setChecked(panel.hide_label)
        self.override.setEnabled(not panel.hide_label)
        self.empty.setVisible(panel.kind == "empty")
        self.image.setVisible(panel.kind == "image")
        self.code.setVisible(panel.kind == "code")
        ready = w.canvas.can_crop(pid) and not w.canvas.crop_active
        if panel.kind == "code":
            self.code_crop.setEnabled(ready)
            self.code_reset_crop.setEnabled(ready and any(panel.crop))
            self._show_size(self.code_size, panel, ready)
            with QSignalBlocker(self.editor):
                self.editor.show_code(pid, panel.code)
            self.update_status()
        elif panel.kind == "image":
            self.choose_image.setEnabled(not w.canvas.crop_active)
            self.fit.setCurrentIndex(compose.FITS.index(panel.fit))
            self.fit.setEnabled(ready)
            self.crop.setEnabled(ready)
            self.reset_crop.setEnabled(ready and any(panel.crop))
            self._show_size(self.image_size, panel, ready)
            self.filename.setText(panel.image_name or "No image selected")
            pic = w.canvas.picture(pid)
            if pic:
                self.thumbnail.setPixmap(pic.scaled(296, 214, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                self.thumbnail.clear()

    def update_status(self) -> None:
        pid = self.host.selected
        asking = pid in self.host.asking
        self.claude_button.setEnabled(not asking)
        self.claude_button.setText("Waiting for Claude…" if asking else "Ask Claude")
        text, color = self.host.statuses.get(pid, ("Click Run to preview this panel.", "#58687C"))
        result = self.host.results.get(pid)
        if result and not result.ok and result.error == text:
            tips = {
                "NameError": "Check the spelling of this name and where you defined it.",
                "FileNotFoundError": "Check the file name and the data folder in Settings.",
                "ModuleNotFoundError": "Check that the Python interpreter in Settings has the package you need.",
                "SyntaxError": "Check the punctuation near the line shown in the log.",
                "IndentationError": "Check the spaces at the start of the line shown in the log.",
            }
            tip = tips.get(text.partition(":")[0])
            if tip:
                text = f"{tip}\n{text}"
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color}")
        log = result.log[-30000:] if result and result.log else "No messages from Python."
        if self.log.toPlainText() != log:
            self.log.setPlainText(log)
