"""Figure Studio document window and coordination of background jobs."""
import os
from copy import deepcopy
from dataclasses import replace
from functools import partial
from math import isfinite
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QDialog, QDialogButtonBox, QFrame, QInputDialog, QLineEdit,
    QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from figstudio import compose, icons, layout, project, render, styles
from figstudio.shapes import Shape
from . import workers
from .canvas import PageCanvas, valid_size
from .controls import button, DrawingBar, label, PageBar, row, THEME, template_icon, tool_icon
from .icon_library import IconLibrary
from .inspector import PanelInspector
from .settings import ICON, Settings, no_prompts, session_folder

PROJECT_FILTER = "Figure Studio (*.figstudio)"
READY = "#13734C"
ERROR = "#B43232"
INFO = "#58687C"


class MainWindow(QMainWindow):
    def __init__(self, python: str | None = None):
        super().__init__()
        self.python = python
        self.settings = Settings()
        self._session = session_folder()
        self._path: Path | None = None
        self._dirty = False
        self.project = project.Project()
        self.selected: str | None = None
        self.selected_shape: str | None = None
        self._copied_shape: Shape | None = None
        QApplication.clipboard().dataChanged.connect(self._clear_copy)
        self.data_files: list[str] = []
        self.previews: dict[str, Path] = {}
        self.results: dict[str, render.RenderResult] = {}
        self.statuses: dict[str, tuple[str, str]] = {}
        self.asking: dict[str, workers.Task] = {}
        self._running: dict[str, workers.Task] = {}
        self._rendered: dict[str, tuple] = {}
        self._pending: set[str] = set()
        self._sizes = {}
        self._debounce = QTimer(self, singleShot=True, interval=500)
        self._debounce.timeout.connect(self._render_pending)
        if ICON.is_file():
            self.setWindowIcon(QIcon(str(ICON)))
        self.resize(1340, 860)
        self.setStyleSheet(THEME)
        self._build_ui()
        self.new_project()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        stack = QVBoxLayout(root)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(0)
        self.canvas = PageCanvas(self)
        self.canvas.previews = self.previews
        self.canvas.panel_selected.connect(self.select_panel)
        self.canvas.layout_changed.connect(self._layout_changed)
        self.canvas.hint.connect(self.message)
        self.inspector = PanelInspector(self)
        self._menus()
        stack.addWidget(self._toolbar())
        self.page_bar = PageBar(self)
        stack.addWidget(self.page_bar)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.inspector)
        self.icon_library = IconLibrary(self)
        self.sidebar = QTabWidget()
        self.sidebar.setFixedWidth(360)
        self.sidebar.addTab(scroll, "Inspector")
        self.sidebar.addTab(self.icon_library, "Icons")
        workspace = QVBoxLayout()
        workspace.setSpacing(0)
        workspace.addWidget(DrawingBar(self.canvas))
        workspace.addWidget(self.canvas, 1)
        body = row(gap=0)
        body.addLayout(workspace, 1)
        body.addWidget(self.sidebar)
        stack.addLayout(body, 1)
        self.summary = label("", "muted")
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().addPermanentWidget(self.summary)
        self.guidance = label("", "muted")
        self.statusBar().addWidget(self.guidance)
        self.canvas.mode_changed.connect(self._guidance)

    def toggle_icons(self) -> None:
        self.sidebar.setCurrentIndex(0 if self.sidebar.currentWidget() is self.icon_library else 1)
        self.canvas.setFocus()

    def _guidance(self) -> None:
        self.sidebar.setTabEnabled(1, not self.canvas.crop_active)
        if self.canvas.crop_active:
            text = "Drag the handles to crop. Press Enter to finish or Esc to cancel."
        elif self.canvas.tool == "text":
            text = "Click to add text, or drag to draw a text box."
        elif self.canvas.tool != "select":
            text = "Drag on the page to draw. Hold Shift for a square, circle or 45° angles."
        elif self.selected_shape and self.shape(self.selected_shape).kind == "icon":
            text = "Drag a corner to resize or the round handle to rotate. Hold Shift to rotate in 15° steps."
        elif self.selected_shape:
            text = "Drag to move or resize. Use arrow keys to nudge. Hold Shift for larger steps."
        else:
            text = "Drag to swap panels or place one along an edge. Drag a gap to resize."
        self.guidance.setText(text)

    def keyPressEvent(self, event) -> None:
        # Also accept drawing keys after a toolbar click. Let editors own typing.
        if event.key() == Qt.Key_Escape and self.inspector.shape.text.hasFocus():
            self.canvas.setFocus()
            return
        if not isinstance(self.focusWidget(), (QLineEdit, QPlainTextEdit, QAbstractSpinBox)):
            if self.canvas.handle_key(event):
                return
        super().keyPressEvent(event)

    def _menus(self) -> None:
        def action(menu, title, handler, shortcut=None, icon=None):
            item = QAction(title, self)
            item.triggered.connect(lambda: handler())
            if shortcut:
                item.setShortcuts([QKeySequence(key) for key in shortcut.split("|")])
            if icon:
                item.setIcon(icon)
            menu.addAction(item)
            return item

        files = self.menuBar().addMenu("File")
        action(files, "New…", self._new, "Ctrl+N")
        action(files, "Open…", self._open, "Ctrl+O")
        action(files, "Save", self._save, "Ctrl+S")
        action(files, "Save As…", self._save_as, "Ctrl+Shift+S")
        files.addSeparator()
        self.export_menu = QMenu(self)
        for dpi in (600, 300):
            for ext in ("png", "tiff"):
                item = action(files, f"Export for Word ({ext.upper()} {dpi} dpi)…",
                              partial(self._export_dialog, ext, dpi))
                self.export_menu.addAction(item)
            if dpi == 600:
                item = action(files, "Export for Overleaf (PDF + LaTeX)…", partial(self._export_dialog, "pdf"))
                self.export_menu.addAction(item)
                item = action(files, "Export to PowerPoint slide…", partial(self._export_dialog, "pptx"))
                self.export_menu.addAction(item)
                files.addSeparator()
                self.export_menu.addSeparator()
        files.addSeparator()
        action(files, "Settings…", self._settings, "Ctrl+,").setMenuRole(QAction.PreferencesRole)
        action(files, "Close", self.close, "Ctrl+W")
        edit = self.menuBar().addMenu("Edit")
        for text, method, key in [("Undo", "undo", "Z"), ("Redo", "redo", "Shift+Z"),
                                  ("Cut", "cut", "X"), ("Copy", "copy", "C"),
                                  ("Paste", "paste", "V"), ("Select All", "selectAll", "A")]:
            action(edit, text, partial(self._edit, method), "Ctrl+" + key)
        self.duplicate_action = action(edit, "Duplicate shape", self._duplicate_selected, "Ctrl+D")
        self.layouts = self.menuBar().addMenu("Layout")
        self.templates_menu = QMenu(self)
        for name in layout.TEMPLATES:
            item = action(self.layouts, name, partial(self.apply_template, name), icon=template_icon(name))
            self.templates_menu.addAction(item)
        self.layouts.addSeparator()
        action(self.layouts, "Add panel", self.add_panel)
        self.remove_action = action(self.layouts, "Remove selected panel", self._remove)
        plots = self.menuBar().addMenu("Plot")
        action(plots, "Run selected panel", self.inspector.run, "Ctrl+Return|Ctrl+Enter")
        action(plots, "Run all panels", self.render_all, "Ctrl+Shift+Return")
        view = self.menuBar().addMenu("View")
        action(view, "Zoom in", lambda: self.canvas.zoom(1.25), "Ctrl++|Ctrl+=")
        action(view, "Zoom out", lambda: self.canvas.zoom(0.8), "Ctrl+-")
        action(view, "Fit to window", self.canvas.zoom, "Ctrl+0")

    def _toolbar(self) -> QFrame:
        tools = QFrame()
        tools.setObjectName("tools")
        line = row(gap=3)
        tools.setLayout(line)
        line.setContentsMargins(12, 9, 17, 9)

        def tool(text, handler, icon=None):
            btn = button(text, handler, "flat")
            if icon:
                btn.setIcon(tool_icon(icon))
            line.addWidget(btn)
            return btn

        tool("New", self._new, "new")
        tool("Open", self._open, "open")
        tool("Save", self._save, "save")
        line.addSpacing(15)
        template = QPushButton("Layout")
        template.setIcon(template_icon("2 × 2"))
        template.setMenu(self.templates_menu)
        line.addWidget(template)
        tool("Add panel", self.add_panel, "add")
        self.remove_button = tool("Remove", self._remove, "remove")
        line.addStretch()
        tool("−", lambda: self.canvas.zoom(0.8)).setToolTip("Zoom out")
        fit = tool("Fit", self.canvas.zoom)
        fit.setFixedWidth(62)
        fit.setToolTip("Fit page to window")
        self.canvas.zoom_changed.connect(lambda z: fit.setText("Fit" if abs(z-1) < 0.001 else f"{z:.0%}"))
        tool("+", lambda: self.canvas.zoom(1.25)).setToolTip("Zoom in")
        line.addSpacing(15)
        export = QPushButton("Export")
        export.setObjectName("primary")
        export.setMenu(self.export_menu)
        line.addWidget(export)
        return tools

    def message(self, text: str) -> None:
        self.statusBar().showMessage(text, 6000)

    def error(self, text: str) -> None:
        self.message(text)
        if not no_prompts():
            QMessageBox.warning(self, "Figure Studio", text)

    def _mark(self, dirty: bool = True) -> None:
        self._dirty = dirty
        name = self._path.name if self._path else "Untitled"
        self.setWindowTitle(("• " if dirty else "") + name + " - Figure Studio")

    def _install(self, p: project.Project, folder: Path, path: Path | None,
                 previews: dict[str, tuple[Path, tuple]]) -> None:
        self._debounce.stop()
        self.canvas.reset_interaction()
        for pid in self.project.panels:
            self.inspector.forget(pid)
        self.data_files.clear()
        self._running.clear()
        self._pending.clear()
        self._rendered.clear()
        self.asking.clear()
        self.results.clear()
        self.statuses.clear()
        self.previews.clear()
        self.previews.update({pid: path for pid, (path, _) in previews.items()})
        self.canvas.source_sizes = {pid: size for pid, (_, size) in previews.items()}
        self.project = self.canvas.project = p
        self.assets_dir = folder / "assets"
        self.render_dir = folder / "renders"
        self.assets_dir.mkdir(parents=True, exist_ok=True)
        self.render_dir.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._sizes = {}
        self.page_bar.sync(p)
        self.select_panel(None)
        self._sizes = self._panel_sizes()
        self.canvas.zoom()
        self._mark(False)

    def _folder(self) -> Path:
        return Path(self._session.name) / uuid4().hex

    def new_project(self, template: str = "1 × 2") -> None:
        self._install(project.new_project(template), self._folder(), None, {})

    def open_project(self, path) -> None:
        path = Path(path)
        folder = self._folder()
        assets = folder / "assets"
        self.message("Opening figure…")
        p = workers.run_sync(partial(project.load_project, path, assets), self._session)
        ids = layout.panel_ids(p.layout)
        if (len(ids) != len(p.panels) or set(ids) != set(p.panels)
                or any(panel.kind not in PanelInspector.kinds for panel in p.panels.values())
                or p.font_preset not in styles.FONT_PRESETS or p.label_style.fmt not in styles.LABEL_FORMATS
                or min(p.width_mm, p.height_mm) <= 0 or p.gap_mm < 0
                or not valid_size(p.layout, p.width_mm, p.height_mm, p.gap_mm)):
            raise ValueError("This project has invalid page or panel settings.")
        if any(panel.kind == "code" and panel.code for panel in p.panels.values()) and not no_prompts():
            answer = QMessageBox.question(
                self, "Open a project with Python code?",
                "Opening this figure runs its Python code on your Mac to draw the plots. "
                "Only open it if you trust its source. Continue?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                self.statusBar().clearMessage()
                return
        previews = {}
        for pid, panel in p.panels.items():
            self._validated_crop(panel.crop)
            if panel.kind == "code":
                panel.fit = "contain"
            if panel.kind == "image" and panel.image_name:
                previews[pid] = workers.run_sync(partial(workers.image_preview, assets / panel.image_name,
                                                        folder / f"{uuid4().hex}.png"), self._session)
        self._install(p, folder, path, previews)
        self.settings.remember(path.parent)
        self.message(f"Opened {path.name}")
        if not no_prompts():
            self.render_all()

    def save_project(self, path) -> None:
        self.canvas.finish_crop()
        path = Path(path)
        if path.suffix.lower() != ".figstudio":
            path = Path(str(path) + ".figstudio")
        self.message("Saving figure…")
        snapshot = deepcopy(self.project)
        workers.run_sync(partial(project.save_project, snapshot, path, self.assets_dir), self._session)
        self._path = path
        self.settings.remember(path.parent)
        # A Claude response can arrive while a large archive is being written.
        self._mark(snapshot != self.project)
        self.message(f"Saved {path.name}")

    def order(self) -> list[str]:
        return layout.reading_order(self.canvas.rects)

    def _refresh(self) -> None:
        self.canvas.busy = set(self._running)
        self.canvas.refresh()
        self.inspector.refresh()
        count = len(self.project.panels)
        self.summary.setText(f"{count} panel{'s' if count != 1 else ''}    ·    "
                             f"{self.project.width_mm:g} × {self.project.height_mm:g} mm")

    def _panel_sizes(self) -> dict:
        p = self.project
        rects = layout.compute_rects(p.layout, p.width_mm, p.height_mm, p.gap_mm)
        return {key: (r.w, r.h) for key, r in rects.items()}

    def _queue_render(self, pid: str) -> None:
        panel = self.project.panels[pid]
        if panel.kind == "code" and panel.code.strip():
            self._running.pop(pid, None)
            self._pending.add(pid)
            self.statuses[pid] = ("Updating preview…", INFO)
            self._debounce.start()

    def _layout_changed(self, force: bool = False) -> None:
        self._mark()
        sizes = self._panel_sizes()
        for pid, size in sizes.items():
            if force or self._sizes.get(pid) != size:
                self._queue_render(pid)
        self._sizes = sizes
        self._refresh()

    def _fits(self, tree) -> bool:
        p = self.project
        if valid_size(tree, p.width_mm, p.height_mm, p.gap_mm):
            return True
        self.message("Reduce the gap or enlarge the page to fit these panels.")
        return False

    def apply_template(self, name: str) -> None:
        tree, added = layout.apply_template(name, self.order())
        if self._fits(tree):
            self.project.layout = tree
            self.project.panels.update({pid: project.Panel() for pid in added})
            self._layout_changed()

    def add_panel(self) -> str:
        p = self.project
        n = 1
        while f"p{n}" in p.panels:
            n += 1
        pid = f"p{n}"
        tree = layout.add_panel(p.layout, pid, p.width_mm, p.height_mm)
        if not self._fits(tree):
            return ""
        p.layout = tree
        p.panels[pid] = project.Panel()
        self._layout_changed()
        self.select_panel(pid)
        return pid

    def _invalidate(self, pid: str) -> None:
        if self.canvas.crop_panel == pid:
            self.canvas.cancel_crop()
        self.canvas.source_sizes.pop(pid, None)
        self._pending.discard(pid)
        for mapping in (self._running, self._rendered, self.asking, self.previews, self.results, self.statuses):
            mapping.pop(pid, None)

    def remove_panel(self, panel_id: str) -> None:
        p = self.project
        self._invalidate(panel_id)
        p.layout = layout.remove(p.layout, panel_id)
        del p.panels[panel_id]
        self.inspector.forget(panel_id)
        if self.selected == panel_id:
            self.select_panel(None)
        self._layout_changed()

    def select_panel(self, panel_id: str | None) -> None:
        self._select(panel_id or None, None)

    def _select(self, panel_id: str | None, shape_id: str | None) -> None:
        if self.canvas.crop_active and panel_id != self.canvas.crop_panel:
            self.canvas.cancel_crop()
        self.selected_shape = shape_id
        self.duplicate_action.setEnabled(bool(shape_id))
        if panel_id or shape_id:
            self.sidebar.setCurrentIndex(0)
        self.selected = self.canvas.selected = panel_id
        self.remove_button.setEnabled(bool(panel_id))
        self.remove_action.setEnabled(bool(panel_id))
        self._guidance()
        self._refresh()

    def shape(self, shape_id: str) -> Shape:
        for shape in self.project.shapes:
            if shape.id == shape_id:
                return shape
        raise KeyError(shape_id)

    def select_shape(self, shape_id: str | None) -> None:
        if shape_id is not None:
            self.shape(shape_id)
        self._select(None, shape_id)

    def add_shape(self, shape: Shape) -> str:
        if any(s.id == shape.id for s in self.project.shapes):
            raise ValueError("This shape is already on the page.")
        self.project.shapes.append(shape)
        self._mark()
        self.select_shape(shape.id)
        return shape.id

    def add_icon(self, icon_id: str, center_mm: tuple[float, float] | None = None) -> str:
        info = icons.get(icon_id)
        cx, cy = center_mm or (self.project.width_mm / 2, self.project.height_mm / 2)
        w, h = info.width_mm, info.width_mm * info.aspect
        self.canvas.set_tool("select")
        return self.add_shape(Shape("icon", cx - w / 2, cy - h / 2, w, h, icon=icon_id))

    def _add_copy(self, shape: Shape) -> str:
        self.canvas.set_tool("select")
        return self.add_shape(replace(shape, id="", x=shape.x + 3, y=shape.y + 3))

    def duplicate_shape(self, shape_id: str) -> str:
        return self._add_copy(self.shape(shape_id))

    def _duplicate_selected(self) -> None:
        if self.selected_shape:
            self.duplicate_shape(self.selected_shape)

    def _clear_copy(self) -> None:
        self._copied_shape = None

    def _edit(self, method: str) -> None:
        widget = self.focusWidget()
        if isinstance(widget, QAbstractSpinBox):
            widget = widget.lineEdit()
        if hasattr(widget, method):
            getattr(widget, method)()
        elif method == "copy" and self.selected_shape:
            self._copied_shape = replace(self.shape(self.selected_shape))
        elif method == "paste" and self._copied_shape and not self.canvas.crop_active:
            self._add_copy(self._copied_shape)

    def _shape_changed(self) -> None:
        # A drag can deliver many updates per second. Panel geometry stays fixed.
        self._mark()
        self.canvas.viewport().update()
        self.inspector.refresh()

    def update_shape(self, shape_id: str, **changes) -> None:
        if "id" in changes:
            raise ValueError("A shape’s identity cannot change.")
        shape = self.shape(shape_id)
        updated = replace(shape, **changes)
        if updated != shape:
            self.project.shapes[self.project.shapes.index(shape)] = updated
            self._shape_changed()

    def remove_shape(self, shape_id: str) -> None:
        self.project.shapes.remove(self.shape(shape_id))
        self._mark()
        if self.selected_shape == shape_id:
            self.select_shape(None)
        else:
            self._refresh()

    def move_shape_order(self, shape_id: str, direction: int) -> None:
        if direction not in (-1, 1):
            raise ValueError("Move one step forward or backward.")
        shapes = self.project.shapes
        i = shapes.index(self.shape(shape_id))
        j = i + direction
        if 0 <= j < len(shapes):
            shapes[i], shapes[j] = shapes[j], shapes[i]
            self._shape_changed()

    def set_panel_fit(self, panel_id: str, fit: str) -> None:
        if fit not in compose.FITS:
            raise ValueError("Choose how the image should fit the panel.")
        panel = self.project.panels[panel_id]
        panel.fit = "contain" if panel.kind == "code" else fit
        self._mark()
        self._refresh()

    @staticmethod
    def _validated_crop(crop) -> tuple[float, float, float, float]:
        if isinstance(crop, (str, bytes)):
            raise ValueError("Provide four crop margins.")
        try:
            left, top, right, bottom = values = tuple(float(v) for v in crop)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError("Provide four crop margins.") from exc
        if (not all(isfinite(v) and v >= 0 for v in values)
                or left + right > 0.95 or top + bottom > 0.95):
            raise ValueError("Keep at least 5% of the image in each direction.")
        return values

    def set_panel_crop(self, panel_id: str, crop) -> None:
        values = self._validated_crop(crop)
        if panel_id == self.canvas.crop_panel:
            self.canvas.cancel_crop()
        panel = self.project.panels[panel_id]
        if panel.crop == values:
            return
        panel.crop = values
        self._queue_render(panel_id)
        self._mark()
        self._refresh()

    def set_panel_scale(self, panel_id: str, scale) -> None:
        """Size of the picture inside its panel (1 = fits; smaller adds white space; bigger zooms in)."""
        try:
            value = float(scale)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Choose a size in percent.") from exc
        if not isfinite(value):
            raise ValueError("Choose a size in percent.")
        value = round(min(max(value, project.SCALE_MIN), project.SCALE_MAX), 2)
        panel = self.project.panels[panel_id]
        if panel.scale == value:
            return
        panel.scale = value
        self._mark()
        self._refresh()

    def set_page(self, width_mm=None, height_mm=None, gap_mm=None, preset=None) -> None:
        p = self.project
        width = styles.PAGE_PRESETS.get(preset, p.width_mm) if width_mm is None else width_mm
        height = p.height_mm if height_mm is None else height_mm
        gap = p.gap_mm if gap_mm is None else gap_mm
        if min(width, height) <= 0 or gap < 0 or not valid_size(p.layout, width, height, gap):
            self.page_bar.sync(p)
            self.message("There isn’t enough room. Try a smaller gap or a larger page.")
            return
        p.page_preset = preset or p.page_preset
        if width_mm is not None and width != styles.PAGE_PRESETS.get(p.page_preset):
            p.page_preset = "Custom"
        p.width_mm, p.height_mm, p.gap_mm = width, height, gap
        self.page_bar.sync(p)
        self._layout_changed()

    def set_font(self, preset=None, size_pt=None) -> None:
        p = self.project
        p.font_preset = preset or p.font_preset
        p.font_size_pt = size_pt if size_pt is not None else p.font_size_pt
        self.page_bar.sync(p)
        self._layout_changed(force=True)

    def set_label_style(self, style: styles.LabelStyle) -> None:
        self.project.label_style = style
        self.page_bar.sync(self.project)
        self._mark()
        self._refresh()

    def set_panel_label(self, panel_id: str, override: str | None, hide: bool) -> None:
        panel = self.project.panels[panel_id]
        panel.label_override, panel.hide_label = override, hide
        self._mark()
        self._refresh()

    def change_kind(self, pid: str, kind: str) -> None:
        panel = self.project.panels[pid]
        if panel.kind == kind:
            return
        if (panel.code or panel.image_name) and not no_prompts():
            if QMessageBox.question(self, "Change panel content?",
                                    "Changing the content type will clear the current panel. Continue?",
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                self.inspector.refresh()
                return
        self._invalidate(pid)
        self.inspector.forget(pid)
        panel.kind, panel.code, panel.image_name = kind, "", None
        panel.fit, panel.crop, panel.scale = "contain", (0, 0, 0, 0), 1.0
        self._mark()
        self._refresh()

    def set_panel_code(self, panel_id: str, code: str) -> None:
        panel = self.project.panels[panel_id]
        if panel.kind != "code":
            self._invalidate(panel_id)
            panel.fit, panel.crop, panel.scale = "contain", (0, 0, 0, 0), 1.0
        panel.kind, panel.code, panel.image_name = "code", code, None
        self._running.pop(panel_id, None)
        self._pending.discard(panel_id)
        self.statuses[panel_id] = ("Click Run to update the preview.", INFO)
        with QSignalBlocker(self.inspector.editor):
            self.inspector.editor.replace_code(panel_id, code)
        self._mark()
        self._refresh()

    def set_panel_image(self, panel_id: str, path) -> None:
        source = Path(path)
        if source.suffix.lower() not in {".pdf", ".tif", ".tiff", ".jpg", ".jpeg", ".png"}:
            raise ValueError("Choose a PNG, JPEG, TIFF or PDF file.")
        name = source.name
        while ".." in name:
            name = name.replace("..", ".")
        target = self.assets_dir / name
        n = 1
        while target.exists():
            n += 1
            target = self.assets_dir / f"{Path(name).stem} {n}{source.suffix}"
        self.message("Preparing image…")
        preview = self.render_dir / f"{uuid4().hex}.png"
        path, size = workers.run_sync(partial(workers.image_preview, source, preview, target), self._session)
        panel = self.project.panels[panel_id]
        self._invalidate(panel_id)
        self.inspector.forget(panel_id)
        panel.kind, panel.code, panel.image_name = "image", "", target.name
        panel.crop, panel.scale = (0, 0, 0, 0), 1.0
        self.canvas.source_sizes[panel_id] = size
        self.previews[panel_id] = path
        self._mark()
        self._refresh()
        self.message(f"Added {target.name}")

    def _render_pending(self) -> None:
        for pid in list(self._pending):
            self.render_panel(pid)

    def _code_size(self, pid: str) -> tuple[float, float]:
        r = self.canvas.rects[pid]
        return project.code_render_size(r.w, r.h, self.project.panels[pid].crop)

    def _inputs(self, pid: str) -> tuple:
        p = self.project
        return (p.panels[pid].code, *self._code_size(pid), p.font_preset, p.font_size_pt,
                self.python or p.python_path or render.default_python(), p.data_dir or None)

    def render_panel(self, panel_id: str, wait: bool = False) -> None:
        if self.project.panels[panel_id].kind != "code":
            return
        self._pending.discard(panel_id)
        inputs = self._inputs(panel_id)
        code, width, height, preset, size, python, workdir = inputs
        work = partial(render.render_code_panel, code, width, height, styles.rcparams(preset, size),
                       self.render_dir, python=python, workdir=workdir, name=uuid4().hex)

        def finish(result, elapsed):
            if self._running.get(panel_id) is not job:
                return
            del self._running[panel_id]
            if isinstance(result, Exception):
                result = render.RenderResult(False, None, None, "", str(result))
            self.results[panel_id] = result
            self._rendered[panel_id] = inputs
            if result.ok:
                self.previews[panel_id] = result.png_path
                self.canvas.source_sizes[panel_id] = (width, height)
                self.statuses[panel_id] = (f"Rendered in {elapsed:.1f} s", READY)
            else:
                self.statuses[panel_id] = (result.error, ERROR)
                self.message(f"Panel {self.order().index(panel_id)+1} couldn’t run. {result.error}")
            self._refresh()

        self.statuses[panel_id] = ("Rendering…", INFO)
        job = workers.Task(work, finish, self._session)
        self._running[panel_id] = job
        self._refresh()
        if wait:
            job.wait()

    def render_all(self, wait: bool = False) -> None:
        for pid in self.order():
            if self.project.panels[pid].kind == "code":
                self.render_panel(pid)
        if wait:
            for task in list(self._running.values()):
                task.wait()

    def ask_claude(self, panel_id: str, request: str, look_at_render: bool = True,
                   wait: bool = False) -> None:
        panel = self.project.panels[panel_id]
        if panel.kind != "code":
            self.set_panel_code(panel_id, "")
        code = panel.code
        # Preserve the original for Undo even if the request targets a hidden panel.
        self.inspector.editor.document_for(panel_id, code)
        width, height = self._code_size(panel_id)
        last = self.results.get(panel_id)
        preview = self.previews.get(panel_id) if look_at_render else None
        work = partial(workers.ask, os.environ.get("FIGSTUDIO_CLAUDE") or None,
                       request=request, current_code=code, width_mm=width, height_mm=height,
                       font_preset=self.project.font_preset, data_files=list(self.data_files),
                       error=last.error if last and not last.ok else None,
                       preview_png=str(preview) if preview and preview.is_file() else None)

        def finish(reply, elapsed):
            if self.asking.get(panel_id) is not job:
                return
            del self.asking[panel_id]
            if isinstance(reply, Exception):
                self.statuses[panel_id] = (str(reply), ERROR)
            elif panel.code != code:
                self.statuses[panel_id] = ("You edited the code. Ask again to use your latest changes.", INFO)
            else:
                self.set_panel_code(panel_id, reply)
                self.render_panel(panel_id)
            self._refresh()

        self.statuses[panel_id] = ("Asking Claude…", INFO)
        job = workers.Task(work, finish, self._session)
        self.asking[panel_id] = job
        self._refresh()
        if wait:
            job.wait()
            if panel_id in self._running:
                self._running[panel_id].wait()

    def _prepare_export(self, path: Path, dpi: int):
        if path.suffix.lower() not in {".pdf", ".tif", ".tiff", ".png", ".pptx"}:
            raise ValueError("Choose PDF, PNG, TIFF or PowerPoint for your figure.")
        self.canvas.finish_crop()
        self.message("Preparing the figure for export…")
        p = self.project
        for number, pid in enumerate(self.order(), 1):
            if pid in self.canvas.image_areas and self.canvas.image_areas[pid].isEmpty():
                raise ValueError(f"Panel {number} has no pixels left. Keep more of the image or change its fit.")
            if p.panels[pid].kind != "code" or pid in self._running:
                continue
            result = self.results.get(pid)
            if (pid in self._pending or self._rendered.get(pid) != self._inputs(pid) or not result or not result.ok
                    or not result.pdf_path.is_file()):
                self.render_panel(pid)
        # Snapshot the inputs. The user can keep editing while these jobs finish.
        tasks = dict(self._running)
        results = dict(self.results)
        assets = self.assets_dir
        rects = self.canvas.rects.copy()
        p = deepcopy(p)

        def compose_job():
            for pid, task in tasks.items():
                results[pid] = task.result
            return partial(workers.export_figure, path, dpi, p, rects, assets, results)

        return list(tasks.values()), compose_job

    def _exported(self, path: Path, result: Path | int) -> None:
        self.settings.remember(path.parent)
        if isinstance(result, int):
            message = f"Added as slide {result} of {path.name}."
            self.message(message)
            if not no_prompts():
                QMessageBox.information(self, "Exported to PowerPoint", message)
        else:
            self.message(f"Exported {path.name}")

    def _export_sync(self, path: Path, dpi: int) -> Path | int:
        tasks, compose_job = self._prepare_export(path, dpi)
        for task in tasks:
            task.wait()
        result = workers.run_sync(compose_job(), self._session)
        self._exported(path, result)
        return result

    def export(self, path, dpi: int = 600) -> Path:
        path = Path(path)
        if path.suffix.lower() == ".pptx":
            raise ValueError("Use Export to PowerPoint slide for a presentation.")
        return self._export_sync(path, dpi)

    def export_pptx(self, path) -> int:
        path = Path(path)
        if path.suffix.lower() != ".pptx":
            raise ValueError("Choose a PowerPoint (.pptx) file.")
        return self._export_sync(path, 600)

    @staticmethod
    def _copy_snippet(pdf: Path, preset: str) -> str:
        snippet = compose.latex_snippet(pdf.name, preset)
        QApplication.clipboard().setText(snippet)
        return snippet

    def export_for_overleaf(self, path) -> str:
        pdf = self.export(Path(path).with_suffix(".pdf"))
        return self._copy_snippet(pdf, self.project.page_preset)

    def _confirm(self) -> bool:
        self.canvas.finish_crop()
        if not self._dirty or no_prompts():
            return True
        prompt = QMessageBox(QMessageBox.Question, "Save changes?",
                             "Save your changes before closing this figure?",
                             QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, self)
        prompt.button(QMessageBox.Discard).setText("Don’t Save")
        prompt.setDefaultButton(QMessageBox.Save)
        answer = prompt.exec()
        return answer == QMessageBox.Discard or (answer == QMessageBox.Save and self._save())

    def _new(self) -> None:
        if no_prompts():
            self.new_project()
            return
        template, ok = QInputDialog.getItem(self, "New figure", "Choose a layout", list(layout.TEMPLATES), 1, False)
        if ok and self._confirm():
            self.new_project(template)

    def _open(self) -> None:
        files = self.settings.choose(self, "Open figure", PROJECT_FILTER)
        if files and self._confirm():
            try:
                self.open_project(files[0])
            except Exception as exc:
                self.error(f"Couldn’t open this project. {exc}")

    def _save(self, path=None) -> bool:
        if path is None and self._path is None:
            return self._save_as()
        try:
            self.save_project(path or self._path)
            return not self._dirty
        except Exception as exc:
            self.error(f"Couldn’t save the project. {exc}")
            return False

    def _save_as(self) -> bool:
        name = self._path.name if self._path else "Untitled.figstudio"
        paths = self.settings.choose(self, "Save figure", PROJECT_FILTER, filename=name)
        return bool(paths) and self._save(paths[0])

    def _export_dialog(self, ext: str, dpi: int = 600) -> None:
        stem = self._path.stem if self._path else "Figure"
        pptx = ext == "pptx"
        title = "Add a slide to an existing or new presentation" if pptx else "Export figure"
        files = self.settings.choose(self, title, f"{ext.upper()} (*.{ext})",
                                     filename=f"{stem}.{ext}", append=pptx)
        if not files:
            return
        path = Path(files[0])
        if path.suffix.lower() != "." + ext:
            path = Path(str(path) + "." + ext)
        preset = self.project.page_preset
        try:
            tasks, compose_job = self._prepare_export(path, dpi)
        except Exception as exc:
            self.error(f"Couldn’t export the figure. {exc}")
            return

        def finish(result, elapsed):
            if self._session is None:
                return
            if pptx and isinstance(result, OSError):
                self.error(f"Couldn’t save {path.name}. Check that the folder is writable and has space available.")
                return
            if isinstance(result, Exception):
                self.error(f"Couldn’t export the figure. {result}")
                return
            self._exported(path, result)
            if ext == "pdf":
                snippet = self._copy_snippet(result, preset)
                if no_prompts():
                    return
                box = QMessageBox(self)
                box.setWindowTitle("Exported for Overleaf")
                box.setText("The PDF is ready. The LaTeX snippet is on your clipboard.")
                box.setInformativeText(snippet)
                box.setTextFormat(Qt.PlainText)
                box.setTextInteractionFlags(Qt.TextSelectableByMouse)
                box.exec()

        def when_ready():
            if not all(task.done for task in tasks):
                return
            for task in tasks:
                task.finished.disconnect(when_ready)
            if self._session:
                workers.Task(compose_job(), finish, self._session)

        for task in tasks:
            task.finished.connect(when_ready)
        when_ready()

    def _remove(self) -> None:
        if not self.selected:
            return
        if self.project.panels[self.selected].kind != "empty" and not no_prompts():
            if QMessageBox.question(self, "Remove panel?", "Remove this panel and its contents?",
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        self.remove_panel(self.selected)

    def _settings(self) -> None:
        if no_prompts():
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Figure settings")
        dialog.setMinimumWidth(495)
        form = QVBoxLayout(dialog)
        form.setContentsMargins(20, 20, 20, 20)
        form.setSpacing(12)

        def picker(title, value, placeholder, folder=False):
            entry = QLineEdit(value)
            entry.setPlaceholderText(placeholder)

            def browse():
                paths = self.settings.choose(dialog, title, directory=folder)
                if paths:
                    entry.setText(paths[0])

            form.addWidget(label(title, "strong"))
            form.addLayout(row(entry, button("Choose…", browse)))
            return entry

        python = picker("Python interpreter", self.project.python_path, self.python or render.default_python())
        data = picker("Data folder", self.project.data_dir, "Working folder for Python code (optional)", True)
        form.addWidget(label("These settings are saved with this figure.", "muted"))
        actions = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        actions.accepted.connect(dialog.accept)
        actions.rejected.connect(dialog.reject)
        form.addWidget(actions)
        if dialog.exec():
            self.project.python_path = python.text().strip()
            self.project.data_dir = data.text().strip()
            self._layout_changed(force=True)

    def closeEvent(self, event) -> None:
        if not self._confirm():
            event.ignore()
            return
        self._debounce.stop()
        self._running.clear()
        self.asking.clear()
        self._session = None
        event.accept()
