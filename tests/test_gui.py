import os
import stat
import sys
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader

PY = sys.executable
CODE = "import matplotlib.pyplot as plt\nplt.plot([0, 1, 2], [1, 3, 2])\nplt.xlabel('time (s)')\n"


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("FIGSTUDIO_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("FIGSTUDIO_CACHE", str(tmp_path / "cache"))
    from figstudio.gui.main_window import MainWindow
    w = MainWindow(python=PY)
    w.resize(1400, 900)
    yield w
    w.close()


def mm_size(pdf):
    b = PdfReader(str(pdf)).pages[0].mediabox
    return float(b.width) * 25.4 / 72, float(b.height) * 25.4 / 72


def test_starts_with_two_empty_panels(win):
    from figstudio import layout as L
    assert L.panel_ids(win.project.layout) == ["p1", "p2"]
    assert win.windowTitle().endswith("Figure Studio")
    assert win.assets_dir.exists() and win.render_dir.exists()


def test_template_keeps_content(win):
    win.set_panel_code("p2", CODE)
    win.apply_template("2 × 2")
    from figstudio import layout as L
    ids = L.panel_ids(win.project.layout)
    assert len(ids) == 4 and "p2" in ids
    assert win.project.panels["p2"].code == CODE
    assert set(win.project.panels) == set(ids)


def test_render_panel_exact_size(win):
    win.set_panel_code("p1", CODE)
    win.render_panel("p1", wait=True)
    res = win.results["p1"]
    assert res.ok, res.log
    from figstudio import layout as L
    r = L.compute_rects(win.project.layout, win.project.width_mm, win.project.height_mm, win.project.gap_mm)["p1"]
    w, h = mm_size(res.pdf_path)
    assert w == pytest.approx(r.w, abs=0.2) and h == pytest.approx(r.h, abs=0.2)
    assert win.previews["p1"].exists()


def test_render_error_shown(win):
    win.select_panel("p1")
    win.set_panel_code("p1", "import matplotlib.pyplot as plt\nplt.plot(q)\n")
    win.render_panel("p1", wait=True)
    assert not win.results["p1"].ok
    assert "NameError" in win.inspector.status.text()


def test_drop_swap_and_move_update_labels(win):
    from figstudio import layout as L
    from figstudio import project as P
    win.apply_template("1 × 3")
    win.canvas.drop_panel("p1", "p3", "center")
    assert L.panel_ids(win.project.layout) == ["p3", "p2", "p1"]
    assert P.labels_for(win.project)["p3"] == "a)"
    win.canvas.drop_panel("p1", "p3", "bottom")
    rects = L.compute_rects(win.project.layout, win.project.width_mm, win.project.height_mm, win.project.gap_mm)
    assert rects["p1"].y > rects["p3"].y and abs(rects["p1"].x - rects["p3"].x) < 1e-6


def test_zone_and_panel_at(win):
    from figstudio import layout as L
    r = L.compute_rects(win.project.layout, win.project.width_mm, win.project.height_mm, win.project.gap_mm)["p1"]
    cx, cy = r.x + r.w / 2, r.y + r.h / 2
    assert win.canvas.panel_at(cx, cy) == "p1"
    assert win.canvas.zone_at("p1", cx, cy) == "center"
    assert win.canvas.zone_at("p1", r.x + 1, cy) == "left"
    assert win.canvas.zone_at("p1", cx, r.y + r.h - 1) == "bottom"
    assert win.canvas.panel_at(-5, -5) is None


def test_divider_drag_rerenders(win):
    from figstudio import layout as L
    win.set_panel_code("p1", CODE)
    win.render_panel("p1", wait=True)
    before = L.compute_rects(win.project.layout, win.project.width_mm, win.project.height_mm, win.project.gap_mm)["p1"].w
    win.canvas.drag_divider_by((), 0, 20)
    after = L.compute_rects(win.project.layout, win.project.width_mm, win.project.height_mm, win.project.gap_mm)["p1"].w
    assert after == pytest.approx(before + 20, abs=0.01)
    win.render_all(wait=True)
    w, _ = mm_size(win.results["p1"].pdf_path)
    assert w == pytest.approx(after, abs=0.2)


def test_image_panel_and_exports(win, tmp_path, qapp):
    img = tmp_path / "micro.png"
    Image.new("RGB", (300, 200), (10, 120, 200)).save(img)
    win.set_panel_image("p2", img)
    assert win.project.panels["p2"].kind == "image"
    assert (win.assets_dir / win.project.panels["p2"].image_name).exists()
    win.set_panel_code("p1", CODE)
    pdf = win.export(tmp_path / "fig.pdf")
    w, h = mm_size(pdf)
    assert w == pytest.approx(win.project.width_mm, abs=0.2) and h == pytest.approx(win.project.height_mm, abs=0.2)
    text = PdfReader(str(pdf)).pages[0].extract_text()
    assert "a)" in text and "b)" in text and "time" in text
    png = win.export(tmp_path / "fig.png", dpi=300)
    assert Image.open(png).size[0] == pytest.approx(round(win.project.width_mm / 25.4 * 300), abs=1)
    tif = win.export(tmp_path / "fig.tiff")
    assert Image.open(tif).format == "TIFF"
    snippet = win.export_for_overleaf(tmp_path / "over.pdf")
    assert "\\includegraphics" in snippet and (tmp_path / "over.pdf").exists()
    from PySide6.QtGui import QGuiApplication
    assert QGuiApplication.clipboard().text() == snippet


def test_save_open_roundtrip(win, tmp_path, qapp):
    img = tmp_path / "i.png"
    Image.new("RGB", (50, 50), (0, 0, 0)).save(img)
    win.set_panel_code("p1", CODE)
    win.set_panel_image("p2", img)
    win.set_font(preset="LaTeX: Computer Modern", size_pt=9)
    f = tmp_path / "proj.figstudio"
    win.save_project(f)
    assert "proj.figstudio" in win.windowTitle() and not win.windowTitle().startswith("•")
    from figstudio.gui.main_window import MainWindow
    w2 = MainWindow(python=PY)
    w2.open_project(f)
    assert w2.project.panels["p1"].code == CODE
    assert w2.project.font_preset == "LaTeX: Computer Modern"
    assert (w2.assets_dir / w2.project.panels["p2"].image_name).exists()
    w2.close()


def test_modified_marker(win):
    win.set_panel_code("p1", CODE)
    assert win.windowTitle().startswith("• ")


def test_page_size_change_rerenders(win):
    win.set_panel_code("p1", CODE)
    win.render_panel("p1", wait=True)
    win.set_page(width_mm=85.0, height_mm=60.0)
    win.render_all(wait=True)
    from figstudio import layout as L
    r = L.compute_rects(win.project.layout, 85.0, 60.0, win.project.gap_mm)["p1"]
    w, h = mm_size(win.results["p1"].pdf_path)
    assert w == pytest.approx(r.w, abs=0.2) and h == pytest.approx(r.h, abs=0.2)


def test_ask_claude_with_fake(win, tmp_path, monkeypatch):
    fake = tmp_path / "claude"
    fake.write_text("#!/bin/sh\nprintf '\\140\\140\\140python\\nimport matplotlib.pyplot as plt\\nplt.bar([1,2],[3,4])\\n\\140\\140\\140\\n'\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("FIGSTUDIO_CLAUDE", str(fake))
    win.select_panel("p1")
    win.set_panel_code("p1", CODE)
    win.ask_claude("p1", "make it a bar chart", wait=True)
    assert "plt.bar" in win.project.panels["p1"].code
    assert "plt.bar" in win.inspector.editor.toPlainText()
    win.render_all(wait=True)
    assert win.results["p1"].ok


def test_add_remove_panel(win):
    from figstudio import layout as L
    new = win.add_panel()
    assert new in L.panel_ids(win.project.layout) and new in win.project.panels
    win.remove_panel(new)
    assert new not in win.project.panels and new not in L.panel_ids(win.project.layout)


def test_settings_not_in_library_preferences(win, tmp_path):
    prefs = Path.home() / "Library" / "Preferences"
    if prefs.exists():
        assert not [p for p in prefs.iterdir() if "figstudio" in p.name.lower() or "figure studio" in p.name.lower()]


def test_main_module_exists():
    import importlib
    m = importlib.import_module("figstudio.gui.app")
    assert callable(m.main)
    assert (Path(__file__).resolve().parents[1] / "figstudio" / "__main__.py").exists()
