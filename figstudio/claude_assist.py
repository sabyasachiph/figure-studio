"""Claude Code CLI integration for generating and fixing matplotlib panel code."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np

_MM_PER_INCH = 25.4
_TEXT_EXTENSIONS = {".csv", ".txt", ".dat", ".tsv"}
_MAX_PREVIEW_LINE_CHARS = 200
_FENCE_RE = re.compile(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", re.DOTALL)


def find_claude() -> str | None:
    """Return the path to the Claude Code CLI if installed, else None."""
    found = shutil.which("claude")
    if found:
        return found
    home = Path.home()
    candidates = [home / ".local" / "bin" / "claude", home / ".local" / "bin" / "claude.exe",
                  home / ".claude" / "local" / "claude",
                  Path(os.environ.get("APPDATA", home)) / "npm" / "claude.cmd",
                  Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude")]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def data_preview(path: str, max_lines: int = 8) -> str:
    """Return a short text summary of a data file for inclusion in a prompt."""
    p = Path(path)
    if not p.exists():
        return f"File not found: {path}"

    suffix = p.suffix.lower()
    if suffix in _TEXT_EXTENSIONS:
        lines: list[str] = []
        if max_lines > 0:
            with p.open("r", encoding="utf-8", errors="replace") as f:
                for idx, line in enumerate(f):
                    if idx >= max_lines:
                        break
                    lines.append(line.rstrip("\r\n")[:_MAX_PREVIEW_LINE_CHARS])
        return "\n".join([f"File: {p.name}", *lines])

    if suffix == ".npy":
        try:
            arr = np.load(p, mmap_mode="r")
            return f"File: {p.name}\nnumpy array shape {arr.shape}, dtype {arr.dtype}"
        except Exception as exc:
            return f"File: {p.name} (unreadable numpy array: {exc})"

    size = p.stat().st_size
    return f"File: {p.name} (binary, {size} bytes)"


def build_prompt(
    request: str,
    current_code: str,
    width_mm: float,
    height_mm: float,
    font_preset: str,
    data_files: list[str],
    error: str | None = None,
    preview_png: str | None = None,
) -> str:
    """Build a structured prompt asking Claude Code for single-panel matplotlib code."""
    w_in = width_mm / _MM_PER_INCH
    h_in = height_mm / _MM_PER_INCH

    sections: list[str] = [
        (
            "Write matplotlib Python code for ONE scientific figure panel.\n\n"
            "Requirements:\n"
            f"- The figure size is already set: FIG_SIZE = ({w_in:.3f}, {h_in:.3f}) inches / "
            f"{width_mm:g} x {height_mm:g} mm (available as FIG_SIZE, FIG_WIDTH_MM, FIG_HEIGHT_MM). "
            "Do not set figsize.\n"
            f"- Fonts and styling are already set by the app (preset: {font_preset}). "
            "Do not set font family or font sizes.\n"
            "- Do not call savefig or show.\n"
            "- Do not add a panel letter label (e.g. 'a)' or '(a)').\n"
            "- Use the absolute data file paths given below.\n"
            "- Reply with exactly one ```python code block and nothing else."
        ),
        f"## Request\n{request.strip()}",
    ]

    if current_code and current_code.strip():
        sections.append(
            f"## Current code\nModify the following code:\n```python\n{current_code.strip()}\n```"
        )

    if data_files:
        previews = []
        for file_path in data_files:
            abs_path = os.path.abspath(os.path.expanduser(file_path))
            previews.append(f"Path: {abs_path}\n{data_preview(file_path)}")
        sections.append("## Data files\n" + "\n\n".join(previews))

    if error and error.strip():
        sections.append(f"## Error to fix\n{error.strip()}")

    if preview_png:
        sections.append(
            f"## Current render\nThe current render is at {preview_png}; read it to check the result."
        )

    return "\n\n".join(sections)


def extract_code(text: str) -> str:
    """Extract the first fenced Python/bare code block, or return stripped text."""
    match = _FENCE_RE.search(text)
    if match:
        return match.group(1).strip()
    return text.strip()


def ask_claude(
    prompt: str,
    claude: str | None = None,
    timeout: float = 300.0,
    cwd: str | None = None,
) -> str:
    """Run Claude Code non-interactively and return the extracted Python code."""
    exe = claude if claude is not None else find_claude()
    if not exe:
        raise RuntimeError("Claude Code was not found. Is it installed?")

    # The prompt goes through stdin: safe for long text and for Windows .cmd launchers.
    cmd = [
        exe,
        "-p",
        "--output-format",
        "text",
        "--tools",
        "Read",
        "--no-session-persistence",
    ]
    try:
        proc = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=cwd,
            **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}),
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Claude Code was not found. Is it installed?") from exc
    except OSError as exc:
        raise RuntimeError(f"Claude Code failed: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Claude did not answer within {timeout:g} s.") from exc

    if proc.returncode != 0:
        stderr_lines = [line.strip() for line in proc.stderr.splitlines() if line.strip()]
        if stderr_lines:
            detail = stderr_lines[-1]
        else:
            stdout_lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
            detail = stdout_lines[-1] if stdout_lines else f"exit code {proc.returncode}"
        raise RuntimeError(f"Claude Code failed: {detail}")

    return extract_code(proc.stdout)
