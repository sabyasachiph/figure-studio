"""Desktop entry point."""
import sys
from pathlib import Path

from matplotlib import get_data_path
from PySide6.QtGui import QColor, QFontDatabase, QIcon, QPalette
from PySide6.QtWidgets import QApplication

from .macos import set_app_name
from .main_window import MainWindow
from .settings import ICON


def main() -> int:
    set_app_name("Figure Studio")  # menu bar says Figure Studio, not Python
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Figure Studio")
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
    if len(sys.argv) > 1 and sys.argv[1].lower().endswith(".figstudio"):
        try:
            window.open_project(sys.argv[1])
        except Exception as exc:
            window.error(f"Couldn’t open this project. {exc}")
    return app.exec()
