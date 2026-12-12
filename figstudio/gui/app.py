"""Desktop entry point."""
import sys
from pathlib import Path

from matplotlib import get_data_path
from PySide6.QtGui import QColor, QFontDatabase, QIcon, QPalette
from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication

from .macos import set_app_name
from .main_window import MainWindow
from .settings import ICON


class FinderOpener(QObject):
    """macOS sends a FileOpen event (not argv) when a .figstudio file is double-clicked in Finder."""

    def __init__(self) -> None:
        super().__init__()
        self.window = None
        self.pending: list[str] = []

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.FileOpen and event.file().lower().endswith(".figstudio"):
            if self.window is None:
                self.pending.append(event.file())
            else:
                open_file(self.window, event.file())
            return True
        return False


def open_file(window: MainWindow, path: str) -> None:
    try:
        window.open_project(path)
    except Exception as exc:
        window.error(f"Couldn’t open this project. {exc}")


def main() -> int:
    set_app_name("Figure Studio")  # menu bar says Figure Studio, not Python
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Figure Studio")
    opener = FinderOpener()
    app.installEventFilter(opener)
    if ICON.is_file():
        app.setWindowIcon(QIcon(str(ICON)))
    app.setStyle("Fusion")
    # Match the Computer Modern label preview to matplotlib without installing fonts.
    QFontDatabase.addApplicationFont(str(Path(get_data_path()) / "fonts/ttf/cmr10.ttf"))
    palette = app.style().standardPalette()
    for role, color in [(QPalette.Window, "#FFFFFF"), (QPalette.Base, "#FFFFFF"),
                        (QPalette.Button, "#F7F9FC"), (QPalette.Text, "#23344A"),
                        (QPalette.WindowText, "#23344A"), (QPalette.Highlight, "#2B6CB0"),
                        (QPalette.PlaceholderText, "#718196")]:
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    window = MainWindow()
    window.show()
    opener.window = window
    files = [a for a in sys.argv[1:] if a.lower().endswith(".figstudio")] + opener.pending
    if files:
        open_file(window, files[-1])
    return app.exec()
