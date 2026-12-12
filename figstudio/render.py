"""Launch the standalone panel renderer and collect its output."""

import errno
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class RenderResult:
    """Panel files on success, with diagnostics from the interpreter."""

    ok: bool
    pdf_path: Path | None
    png_path: Path | None
    log: str
    error: str


def default_python() -> str:
    """Prefer the user's scientific environment when available, else this app's own Python."""
    from .paths import MAIN_VENV_PYTHON
    return str(MAIN_VENV_PYTHON) if MAIN_VENV_PYTHON.exists() else sys.executable


def _windows_console_python(python: str) -> str:
    """pythonw.exe has no stdout/stderr; use python.exe next to it so errors can be shown."""
    candidate = Path(python).with_name("python.exe")
    if sys.platform == "win32" and Path(python).name.lower() == "pythonw.exe" and candidate.exists():
        return str(candidate)
    return python


NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}


def _command(python: str, runner: Path, job: Path) -> list:
    """The packaged app has no separate python: it runs panel jobs itself (see __main__)."""
    if getattr(sys, "frozen", False) and python == sys.executable:
        return [python, "--run-panel", job]
    return [python, runner, job]


def _error_message(stderr: str) -> str:
    """Find the final exception even if warnings follow the traceback."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    for line in reversed(lines):
        if re.match(r"^(?:\w+\.)*\w*Error:", line):
            return line
    return lines[-1] if lines else "The panel renderer did not produce both files."


def render_code_panel(
    code: str,
    width_mm: float,
    height_mm: float,
    rc: dict,
    out_dir: Path,
    python: str | None = None,
    workdir: str | None = None,
    timeout: float = 120.0,
    name: str = "panel",
) -> RenderResult:
    """Write a panel job and run it in a separate Python process."""
    python = _windows_console_python(python or default_python())
    runner = Path(__file__).with_name("runner.py").absolute()
    out_dir.mkdir(parents=True, exist_ok=True)
    job_path = out_dir / f"{name}.job.json"
    pdf = out_dir / f"{name}.pdf"
    png = out_dir / f"{name}.png"
    job = {
        "code": code,
        "width_mm": width_mm,
        "height_mm": height_mm,
        "rc": rc,
        "out_pdf": str(pdf.absolute()),
        "out_png": str(png.absolute()),
        "preview_dpi": 150,
        "workdir": str(Path(workdir).absolute()) if workdir else None,
    }
    job_path.write_text(json.dumps(job), encoding="utf-8")

    try:
        result = subprocess.run(
            _command(python, runner, job_path.absolute()),
            cwd=out_dir,
            capture_output=True,
            timeout=timeout,
            **NO_WINDOW,
        )
    except subprocess.TimeoutExpired as exc:
        # subprocess.run kills and waits for its child before raising.
        log = (exc.stdout or b"") + (exc.stderr or b"")
        error = f"Timed out after {int(timeout)} s"
        return RenderResult(False, None, None, log.decode(errors="replace"), error)
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR, errno.EACCES, errno.ENOEXEC, errno.EISDIR):
            return RenderResult(False, None, None, "", f"Python not found: {python}")
        return RenderResult(False, None, None, "", f"Could not start Python: {exc}")

    stdout = result.stdout.decode(errors="replace")
    stderr = result.stderr.decode(errors="replace")
    log = stdout + stderr
    if result.returncode == 0 and pdf.is_file() and png.is_file():
        return RenderResult(True, pdf, png, log, "")
    return RenderResult(False, None, None, log, _error_message(stderr))
