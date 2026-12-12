"""Search and place scientific icons from the bundled library."""
from functools import lru_cache
from typing import TYPE_CHECKING

from PySide6.QtCore import QMimeData, QPoint, QSize, Qt
from PySide6.QtGui import QDrag, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from figstudio import icons, styles
from figstudio.shapes import Shape
from . import drawing
from .controls import ComboBox, label

if TYPE_CHECKING:
    from .main_window import MainWindow

ICON_MIME = "application/x-figure-studio-icon"


@lru_cache(maxsize=256)
def _preview(info: icons.IconInfo) -> QIcon:
    pic = QPixmap(64, 64)
    pic.fill(Qt.transparent)
    w, h = info.width_mm, info.width_mm * info.aspect
    shape = Shape("icon", -w / 2, -h / 2, w, h, icon=info.id)
    with QPainter(pic) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(32, 32)
        scale = 60 / max(w, h)
        painter.scale(scale, scale)
        drawing.paint_shape(painter, shape, styles.FONT_PRESETS[0])
    return QIcon(pic)


class IconGrid(QListWidget):
    def startDrag(self, actions: Qt.DropActions) -> None:
        item = self.currentItem()
        if item is None:
            return
        data = QMimeData()
        data.setData(ICON_MIME, item.data(Qt.UserRole).encode())
        drag = QDrag(self)
        drag.setMimeData(data)
        drag.setPixmap(item.icon().pixmap(self.iconSize()))
        drag.setHotSpot(QPoint(32, 32))
        drag.exec(Qt.CopyAction)


class IconLibrary(QWidget):
    def __init__(self, host: "MainWindow"):
        super().__init__()
        self.host = host
        form = QVBoxLayout(self)
        form.setContentsMargins(14, 16, 14, 16)
        form.setSpacing(10)
        self.search = QLineEdit()
        self.search.setAccessibleName("Search icons")
        self.search.setPlaceholderText("Search icons: laser, objective, nanorod…")
        self.search.setClearButtonEnabled(True)
        form.addWidget(self.search)
        self.category = ComboBox()
        self.category.setAccessibleName("Icon category")
        self.category.addItem("All", None)
        for key, title in icons.CATEGORIES.items():
            self.category.addItem(title, key)
        form.addWidget(self.category)
        form.addWidget(label("Click to add, or drag an icon onto the page.", "muted"))
        self.grid = IconGrid()
        self.grid.setObjectName("icons")
        self.grid.setAccessibleName("Icons")
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setIconSize(QSize(64, 64))
        self.grid.setGridSize(QSize(100, 110))
        self.grid.setWordWrap(True)
        self.grid.setDragDropMode(QListWidget.DragOnly)
        self.grid.setDragEnabled(True)
        self.grid.setCursor(Qt.PointingHandCursor)
        self.grid.itemClicked.connect(lambda item: self.activate(item.data(Qt.UserRole)))
        form.addWidget(self.grid, 1)
        self.empty = label("No icons found. Try another word or category.", "muted")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignCenter)
        form.addWidget(self.empty, 1)
        self.note = label("All icons are original and free to use in any publication "
                          "(public domain, CC0). No credit needed.", "caption")
        self.note.setWordWrap(True)
        form.addWidget(self.note)
        self.search.textChanged.connect(self._refresh)
        self.category.currentIndexChanged.connect(self._refresh)
        self._refresh()

    def _refresh(self) -> None:
        category = self.category.currentData()
        self.grid.clear()
        for info in icons.search(self.search.text()):
            if category is None or info.category == category:
                item = QListWidgetItem(_preview(info), info.title)
                item.setToolTip(info.title)
                item.setData(Qt.UserRole, info.id)
                self.grid.addItem(item)
        self.grid.setVisible(self.grid.count() > 0)
        self.empty.setVisible(self.grid.count() == 0)

    def result_ids(self) -> list[str]:
        return [self.grid.item(i).data(Qt.UserRole) for i in range(self.grid.count())]

    def set_category(self, category_id: str | None) -> None:
        index = 0 if category_id is None else self.category.findData(category_id)
        if index < 0:
            raise ValueError("Choose an icon category.")
        self.category.setCurrentIndex(index)

    def activate(self, icon_id: str) -> None:
        self.host.add_icon(icon_id, self.host.canvas.visible_centre())

    def licence_note(self) -> str:
        return self.note.text()
