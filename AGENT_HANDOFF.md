# AGENT HANDOFF: Figure Studio (read this first)

For any AI agent asked to continue, check, or remove Figure Studio. Created 2026-12-12 by Claude Code (manager) with Codex CLI and agy as workers.

## What it is
PySide6 desktop app to compose multi-panel scientific figures (code panels via matplotlib in a subprocess, image panels, a)/b) labels,
templates, drag-and-drop, Word PNG/TIFF and Overleaf PDF export, "Ask Claude" via `claude -p`). Design: docs/specs/2026-12-12-figure-studio-design.md;
interfaces: docs/specs/CONTRACTS.md; user guide: README.md.

## User rules
Same as SPectrA-Py: everything on the Extreme SSD, nothing installed on the Mac without asking; never install into /Volumes/PyEnv/venv;
user is not a programmer (one-click launchers, plain language); never use osascript to close Terminal windows.

## Inventory
| Item | Path |
|---|---|
| Project (code, tests, docs, git repo) | /Volumes/Extreme SSD/Python projects with AI/FigureStudio |
| App env (Python 3.15, ~0.5 GB) | /Volumes/PyEnv/figstudio-venv |
| Settings | /Volumes/PyEnv/config/figstudio |
| Session cache + log | /Volumes/PyEnv/tmp/figstudio-cache, /Volumes/PyEnv/tmp/figstudio.log, /Volumes/PyEnv/tmp/figstudio-pip.log |
| Launcher script | .../Mac Launchers/Start Figure Studio.command |
| App icon wrapper (AppleScript applet, custom icon) | .../Mac Launchers/Figure Studio.app |
| Worker job folders (Codex/agy) | /Volumes/PyEnv/tmp/figstudio-jobs (layout, render_compose, claude_assist, project, icon, gui) |
| Test temp | /Volumes/PyEnv/tmp/figstudio-pytest and /Volumes/PyEnv/tmp/fs-* |
| User figures / .figstudio files | wherever the user saved them: never delete without asking |
(.../Mac Launchers = /Volumes/Extreme SSD/Python GUIs for analysis/Mac Launchers)

## Tests
QT_QPA_PLATFORM=offscreen MPLCONFIGDIR=/Volumes/PyEnv/config/matplotlib TMPDIR=/Volumes/PyEnv/tmp/ /Volumes/PyEnv/figstudio-venv/bin/python -m pytest -q

## Removal
Quit the app; delete the rows above except user figures (rm -rf the env, config, cache, jobs, launcher, .app, project folder). The main venv was not touched.

## Log
- 2026-12-12: v0.1 built. Workers: Codex (layout, render/compose, GUI), agy (claude_assist, project, icon); Claude: spec, tests, styles, reviews,
  lossless image embedding fix, macOS menu-bar name, launcher/.app. 84 tests pass. Live `claude -p` call verified (~10 s). Real launch via the .app verified.
  Not verified: menu-bar name change (no accessibility permission to check), native file dialogs by hand.
