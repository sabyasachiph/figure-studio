"""Background work. Only Task._deliver and its callbacks run on the GUI thread."""
from collections.abc import Callable
from functools import partial
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic

import pypdfium2 as pdfium
from PIL import Image
from PySide6.QtCore import QEventLoop, QObject, QRunnable, Qt, QThreadPool, Signal, Slot

from figstudio import claude_assist, compose, layout, project, render, styles


class Task(QObject):
    _live = set()
    ready = Signal(object, object)
    finished = Signal()

    def __init__(self, work: Callable, callback: Callable | None, session: TemporaryDirectory):
        super().__init__()
        self.callback = callback
        self.done = False
        self.result = None
        self._live.add(self)
        self.ready.connect(self._deliver, Qt.QueuedConnection)
        # Keep the scratch directory alive if the window closes during a job.
        QThreadPool.globalInstance().start(QRunnable.create(partial(self._run, work, session)))

    def _run(self, work: Callable, session: TemporaryDirectory) -> None:
        start = monotonic()
        try:
            result = work()
        except Exception as exc:
            result = exc
        self.ready.emit(result, monotonic() - start)

    @Slot(object, object)
    def _deliver(self, result, elapsed: float) -> None:
        try:
            self.result = result
            if self.callback:
                self.callback(result, elapsed)
        finally:
            self._live.discard(self)
            self.callback = None
            self.done = True
            self.finished.emit()

    def wait(self) -> None:
        """Synchronous API for export and tests, while Qt keeps painting."""
        if not self.done:
            loop = QEventLoop()
            self.finished.connect(loop.quit)
            loop.exec(QEventLoop.ExcludeUserInputEvents)


def run_sync(work: Callable, session: TemporaryDirectory):
    task = Task(work, None, session)
    task.wait()
    result = task.result
    if isinstance(result, Exception):
        raise result
    return result


def ask(executable: str | None, **kwargs) -> str:
    prompt = claude_assist.build_prompt(**kwargs)
    code = claude_assist.ask_claude(prompt, claude=executable)
    if not code.strip():
        raise ValueError("Claude returned no code. Try a more specific request.")
    return code


# PDFium and the matplotlib label renderer have process-wide state.
_pdf_lock = Lock()


def image_preview(source: Path, preview: Path, destination: Path | None = None) -> tuple[Path, tuple]:
    """Keep the original dimensions for fitting, even when the preview is downsampled."""
    if destination:
        copyfile(source, destination)
        source = destination
    if source.suffix.lower() == ".pdf":
        with _pdf_lock:
            with pdfium.PdfDocument(source) as document:
                size = document[0].get_size()
            return compose.export_raster(source, preview, dpi=144), size
    with Image.open(source) as picture:
        if picture.format not in {"PNG", "JPEG", "TIFF"}:
            raise ValueError("Choose a PNG, JPEG, TIFF or PDF file.")
        size = picture.size
        if picture.format != "TIFF" and max(size) <= 3000:
            picture.load()
            return source, size
        picture.thumbnail((3000, 3000))
        picture.convert("RGBA").save(preview)
    return preview, size


def export_figure(path: Path, dpi: int, p: project.Project, rects: dict[str, layout.Rect],
                  assets: Path, results: dict[str, render.RenderResult]) -> Path | int:
    labels = project.labels_for(p)
    placements = []
    for number, pid in enumerate(layout.reading_order(rects), 1):
        panel = p.panels[pid]
        if panel.kind == "empty":
            continue
        if panel.kind == "image":
            if not panel.image_name:
                raise ValueError(f"Choose an image for panel {number} before exporting.")
            source = assets / panel.image_name
        else:
            result = results[pid]
            if isinstance(result, Exception):
                raise result
            if not result.ok:
                raise ValueError(f"Check the code in panel {number}. {result.error}")
            source = result.pdf_path
        placements.append(compose.Placement(rects[pid], source, labels[pid], panel.fit, panel.crop, panel.scale))
    rc = styles.rcparams(p.font_preset, p.font_size_pt)
    # Stage beside the final file so a failed export leaves the old file intact.
    with TemporaryDirectory(dir=path.parent) as temp, _pdf_lock:
        pdf = compose.compose_pdf(Path(temp) / "figure.pdf", p.width_mm, p.height_mm,
                                  placements, p.label_style, rc, shapes=p.shapes)
        if path.suffix.lower() == ".pptx":
            return compose.export_pptx(pdf, path, dpi)
        result = pdf
        if path.suffix.lower() != ".pdf":
            result = compose.export_raster(pdf, pdf.with_suffix(path.suffix), dpi)
        result.replace(path)
    return path
