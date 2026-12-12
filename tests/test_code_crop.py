"""v0.3: crop for Python plot panels."""
import sys

import pytest
from PIL import Image
from pypdf import PdfReader

from figstudio import layout as L
from figstudio.project import code_render_size

PY = sys.executable
# Left half of the figure red, right half blue, no axes.
HALVES = ("import matplotlib.pyplot as plt\nfrom matplotlib.patches import Rectangle\nfig = plt.figure()\n"
          "fig.add_artist(Rectangle((0, 0), 0.5, 1, transform=fig.transFigure, color='red'))\n"
          "fig.add_artist(Rectangle((0.5, 0), 0.5, 1, transform=fig.transFigure, color='blue'))\n")


def test_code_render_size():
    assert code_render_size(80, 50, (0, 0, 0, 0)) == pytest.approx((80, 50))
    assert code_render_size(80, 50, (0.1, 0.2, 0.1, 0.3)) == pytest.approx((100, 100))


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


def rect(win, pid):
    p = win.project
    return L.compute_rects(p.layout, p.width_mm, p.height_mm, p.gap_mm)[pid]


def mm_size(pdf):
    b = PdfReader(str(pdf)).pages[0].mediabox
    return float(b.width) * 25.4 / 72, float(b.height) * 25.4 / 72


def test_crop_code_panel_renders_larger_and_exports_kept_part(win, tmp_path):
    win.set_panel_code("p1", HALVES)
    win.set_panel_crop("p1", (0.0, 0.1, 0.5, 0.1))      # keep the red half only
    win.render_all(wait=True)
    r = rect(win, "p1")
    w, h = mm_size(win.results["p1"].pdf_path)
    assert w == pytest.approx(r.w / 0.5, abs=0.3) and h == pytest.approx(r.h / 0.8, abs=0.3)
    png = win.export(tmp_path / "f.png", dpi=100)
    im = Image.open(png).convert("RGB")
    x = int((r.x + r.w * 0.95) / 25.4 * 100)
    y = int((r.y + r.h / 2) / 25.4 * 100)
    c = im.getpixel((x, y))
    assert c[0] > 200 and c[2] < 60                      # right edge of the slot is red: blue half cut away
    pdf = win.export(tmp_path / "f.pdf")
    assert mm_size(pdf) == pytest.approx((win.project.width_mm, win.project.height_mm), abs=0.2)


def test_crop_mode_on_code_panel(win):
    win.set_panel_code("p1", HALVES)
    win.render_all(wait=True)
    c = win.canvas
    c.start_crop("p1")
    assert c.crop_active
    r = rect(win, "p1")
    c.drag_crop_edge("r", r.x + r.w / 2, r.y + r.h / 2)
    c.finish_crop()
    assert win.project.panels["p1"].crop[2] == pytest.approx(0.5, abs=0.02)
    win.render_all(wait=True)
    w, _ = mm_size(win.results["p1"].pdf_path)
    assert w == pytest.approx(r.w / 0.5, abs=0.5)


def test_code_crop_survives_code_changes_and_save(win, tmp_path):
    win.set_panel_code("p1", HALVES)
    win.set_panel_crop("p1", (0.2, 0.0, 0.0, 0.0))
    win.set_panel_code("p1", HALVES + "\n# edited\n")
    assert win.project.panels["p1"].crop == pytest.approx((0.2, 0.0, 0.0, 0.0))
    f = tmp_path / "p.figstudio"
    win.save_project(f)
    from figstudio.gui.main_window import MainWindow
    w2 = MainWindow(python=PY)
    w2.open_project(f)
    assert w2.project.panels["p1"].crop == pytest.approx((0.2, 0.0, 0.0, 0.0))
    w2.close()


def test_inspector_offers_crop_for_code_panels(win):
    win.set_panel_code("p1", HALVES)
    win.render_all(wait=True)
    win.select_panel("p1")
    insp = win.inspector
    assert insp.code_crop.isEnabled()
    win.set_panel_crop("p1", (0.1, 0, 0, 0))
    win.select_panel("p1")
    assert insp.code_reset_crop.isEnabled()
