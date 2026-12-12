"""Figure Studio launcher for Windows (the Desktop / Start-menu shortcut runs this with pythonw: no console).

Settings and cache are stored in %LOCALAPPDATA%\\Figure Studio (see figstudio/paths.py).
    python windows\\start.pyw --selftest   checks that the app and all libraries load, then exits.
"""
import os
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
# the app folder: next to "windows\" in the package (packaging/windows/ in the source tree)
APP = next((d for d in (HERE.parent, HERE.parent.parent) if (d / "figstudio" / "__init__.py").is_file()), HERE.parent)
RUNTIME = APP / "runtime"


def _report(text: str) -> None:
    log = RUNTIME / "figstudio-error.log"
    try:
        RUNTIME.mkdir(exist_ok=True)
        log.write_text(text, encoding="utf-8")
    except OSError:
        pass
    if sys.stderr is not None:
        print(text, file=sys.stderr)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            None,
            f"Figure Studio could not start.\n\n{text[-1500:]}\n\nDetails: {log}",
            "Figure Studio",
            0x10,
        )


def main() -> int:
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Figure Studio"
    os.environ.setdefault("MPLCONFIGDIR", str(local_app_data / "matplotlib"))
    sys.path.insert(0, str(APP))
    if "--selftest" in sys.argv:
        import matplotlib
        import numpy  # noqa: F401
        import PIL  # noqa: F401
        import pptx  # noqa: F401
        import pypdf  # noqa: F401
        import pypdfium2  # noqa: F401
        from PySide6.QtWidgets import QApplication
        import figstudio.compose  # noqa: F401
        import figstudio.gui.app  # noqa: F401
        import figstudio.gui.main_window  # noqa: F401
        import figstudio.render  # noqa: F401
        from figstudio.gui.settings import ICON

        app = QApplication.instance() or QApplication([])  # noqa: F841
        if not ICON.is_file():
            raise RuntimeError(f"app icon missing: {ICON}")
        cmr10 = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "cmr10.ttf"
        if not cmr10.is_file():
            raise RuntimeError(f"matplotlib font missing: {cmr10}")
        print("Figure Studio OK, Python", sys.version.split()[0])
        return 0
    from figstudio.gui.app import main as figstudio_main
    return figstudio_main()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException:
        _report(traceback.format_exc())
        sys.exit(1)
