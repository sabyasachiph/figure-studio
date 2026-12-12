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
| **Packaged app for the user (v0.2)**: Mac app (exFAT copy, ~1.9 GB on disk due to 1 MB clusters), Windows zip, user guide | /Volumes/Extreme SSD/Figure Studio/ (Figure Studio.app, For Windows/, User guide.txt) |
| Packaged app's own data (settings, cache, matplotlib font cache) | /Volumes/Extreme SSD/Figure Studio/Figure Studio data (when run from the SSD; from /Applications: ~/Library/Application Support/Figure Studio) |
| Mac build area (APFS; normal symlinked bundle) | /Volumes/PyEnv/tmp/figstudio-build |
| Packaging sources | packaging/mac/FigureStudio.spec, packaging/windows/*, tools/build_mac.py, tools/make_windows_zip.py, tools/make_ico.py |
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
- 2026-12-12 v0.2: image fit (contain/stretch/cover) + crop (core: Claude; GUI: Codex), shapes/text boxes (core Claude, GUI Codex),
  PowerPoint export (append slide), packaged Mac app + Windows installer zip (agy), cross-platform paths (figstudio/paths.py), Finder file open.
  Gotchas found in real launch tests: (1) exFAT gets '._*' AppleDouble files from codesign xattrs -> matplotlib crashes reading
  '._*.mplstyle': build_mac.py deletes them, __main__ also removes them from stylelib at start; strict codesign verify of the exFAT copy
  then fails for data files (expected; app launches fine). (2) PyInstaller's matplotlib runtime hook sets MPLCONFIGDIR to a temp dir:
  __main__ overrides it (render went 7.8 s -> 0.4 s). 106 tests pass. Windows package NOT tested on a real PC; wheels verified to exist (win_amd64, cp313).
  To rebuild: python tools/build_mac.py, then mv dist/mac-exfat/Figure Studio.app to /Volumes/Extreme SSD/Figure Studio/; python tools/make_windows_zip.py.
- 2026-12-12 v0.3: scientific icon library + light beams + photon (wave) arrows. All icons are ORIGINAL drawings, CC0
  (figstudio/resources/icons/LICENSE.txt); never add icons copied/traced from anywhere (user requirement: free for any journal).
  Core (Claude): figstudio/icons.py = own strict-SVG-subset parser (QtSvg is excluded from the packaged app) feeding both matplotlib export and
  Qt canvas; rules in docs/specs/ICONS.md; contract in CONTRACTS.md v0.3; tools/icon_sheet.py renders review sheets, tools/icon_tones.py.
  Optics + microscopy icons: Claude (generator scripts were throwaway; the SVGs are the source). Nanoparticle + molecule icons: a Claude helper
  agent (agy could not be run: its --dangerously-skip-permissions mode was blocked by the session's permission classifier). GUI: Codex
  (its sandbox cannot write .git: it leaves a working tree + bundle; merge with git diff/apply). Fill rule is nonzero everywhere (holes =
  reversed inner outline). Repo is public on GitHub (sabyasachiph/figure-studio, MIT); push from the SSD repo works via the Keychain token.
- 2026-12-12 v0.4 (Claude, no workers): panel size inside its slot (Panel.scale / Placement.scale, 0.2–4.0, saved in project).
  <1 shrinks the drawn rect (compose.shrunk_rect), >1 zooms by cutting the visible box (compose.zoom_box); labels stay at the slot corner.
  GUI: corner/edge handles on the selected panel's picture (canvas.scale_target/drag_scale_handle), Size % spin box in the inspector.
  Scale does not change code render inputs (no re-render). Tests: tests/test_panel_scale.py; 166 pass. Rebuilt; SSD app updated.
  Earlier the same day the user could not find how to crop/resize: crop handles only shrink, and there was no resize at all.
