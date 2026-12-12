"""Portable preferences and per-window scratch space."""
import json
import os
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from ..paths import cache_dir, config_dir

ICON = Path(__file__).parents[1] / "resources" / "icon.png"


def no_prompts() -> bool:
    return os.environ.get("FIGSTUDIO_NO_PROMPTS") == "1"


def session_folder() -> tempfile.TemporaryDirectory:
    cache = cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(prefix="figure-", dir=cache)


class Settings:
    def __init__(self) -> None:
        self.path = config_dir() / "settings.json"
        try:
            values = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            values = {}
        self.values = values if isinstance(values, dict) else {}

    def remember(self, folder: Path) -> None:
        self.values["last_folder"] = str(folder.absolute())
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False, mode="w") as f:
                json.dump(self.values, f, indent=2)
            Path(f.name).replace(self.path)
        except OSError:
            # A read-only preferences folder must not prevent saving a figure.
            pass

    def choose(self, parent, title: str, filters: str = "", *, filename: str = "",
               multiple: bool = False, directory: bool = False, append: bool = False) -> list[str]:
        if no_prompts():
            return []
        folder = self.values.get("last_folder") or str(Path.home())
        dialog = QFileDialog(parent, title, str(folder), filters)
        if append:
            # The native macOS save panel always asks to replace an existing file.
            dialog.setOption(QFileDialog.DontUseNativeDialog)
            dialog.setOption(QFileDialog.DontConfirmOverwrite)
            dialog.setLabelText(QFileDialog.Accept, "Add slide")
        if directory:
            dialog.setFileMode(QFileDialog.Directory)
            dialog.setOption(QFileDialog.ShowDirsOnly)
        elif filename:
            dialog.setAcceptMode(QFileDialog.AcceptSave)
            dialog.setDefaultSuffix(Path(filename).suffix.lstrip("."))
            dialog.selectFile(filename)
        else:
            dialog.setFileMode(QFileDialog.ExistingFiles if multiple else QFileDialog.ExistingFile)
        if not dialog.exec():
            return []
        files = dialog.selectedFiles()
        if files:
            first = Path(files[0])
            self.remember(first if directory else first.parent)
        return files
