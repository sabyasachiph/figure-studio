"""Portable preferences and per-window scratch space."""
import json
import os
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

SSD = Path("/Volumes/PyEnv")
ICON = Path(__file__).parents[1] / "resources" / "icon.png"


def no_prompts() -> bool:
    return os.environ.get("FIGSTUDIO_NO_PROMPTS") == "1"


def session_folder() -> tempfile.TemporaryDirectory:
    cache = os.environ.get("FIGSTUDIO_CACHE")
    if not cache and SSD.exists():
        cache = SSD / "tmp/figstudio-cache"
    if cache:
        Path(cache).mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(prefix="figure-", dir=cache)


class Settings:
    def __init__(self) -> None:
        default = SSD / "config/figstudio" if SSD.exists() else Path.home() / ".figstudio"
        self.path = Path(os.environ.get("FIGSTUDIO_CONFIG") or default) / "settings.json"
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
               multiple: bool = False, directory: bool = False) -> list[str]:
        if no_prompts():
            return []
        folder = self.values.get("last_folder") or str(Path.home())
        dialog = QFileDialog(parent, title, str(folder), filters)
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
