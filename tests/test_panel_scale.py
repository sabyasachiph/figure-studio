"""v0.4: resize the picture or plot inside its panel (smaller with white space around, or zoomed in)."""
import sys

import numpy as np
import pytest
from PIL import Image

from figstudio import compose as C
from figstudio import project as P
from figstudio.layout import Rect
from figstudio.styles import LabelStyle

RED, BLUE, WHITE = (255, 0, 0), (0, 0, 255), (255, 255, 255)


def centre_square(path):
    """Blue 200 x 100 px image with a red square in the middle half."""
    a = np.zeros((100, 200, 3), dtype=np.uint8)
    a[:] = BLUE
    a[25:75, 50:150] = RED
    Image.fromarray(a).save(path)
    return path


def raster(tmp_path, placements, name="o"):
    pdf = C.compose_pdf(tmp_path / f"{name}.pdf", 100, 50, placements, LabelStyle(), {})
    return Image.open(C.export_raster(pdf, tmp_path / f"{name}.png", dpi=254)).convert("RGB")  # 10 px/mm


def near(c, ref, tol=40):
    return all(abs(a - b) <= tol for a, b in zip(c, ref))


# ------------------------------------------------------------------ core
def test_smaller_leaves_white_space_around(tmp_path):
    img = centre_square(tmp_path / "s.png")
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 100, 50), img, None, scale=0.5)])
    assert near(im.getpixel((500, 250)), RED)        # centre still the picture
    assert near(im.getpixel((100, 50)), WHITE)       # corner now empty
    assert near(im.getpixel((300, 140)), BLUE)       # picture spans 25..75 mm x 12.5..37.5 mm


def test_bigger_zooms_in_from_the_centre(tmp_path):
    img = centre_square(tmp_path / "s.png")
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 100, 50), img, None, scale=2.0)])
    for x, y in ((30, 30), (970, 30), (30, 470), (970, 470), (500, 250)):
        assert near(im.getpixel((x, y)), RED)        # the red middle half now fills the slot


def test_scale_works_for_vector_pdf_sources(tmp_path):
    img = centre_square(tmp_path / "s.png")
    src = C.compose_pdf(tmp_path / "src.pdf", 100, 50, [C.Placement(Rect(0, 0, 100, 50), img, None)],
                        LabelStyle(), {})
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 100, 50), src, None, scale=2.0)], name="v")
    assert near(im.getpixel((30, 30)), RED)
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 100, 50), src, None, scale=0.5)], name="w")
    assert near(im.getpixel((100, 50)), WHITE)


def test_label_stays_at_the_slot_corner(tmp_path):
    img = centre_square(tmp_path / "s.png")
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 100, 50), img, "a)", scale=0.5)])
    corner = np.asarray(im)[0:60, 0:60]
    assert (corner.sum(axis=2) < 200).any()          # black label text is still in the top-left corner


@pytest.mark.parametrize("bad", [0, 0.1, 5, float("nan")])
def test_scale_out_of_range_is_refused(tmp_path, bad):
    img = centre_square(tmp_path / "s.png")
    with pytest.raises(ValueError):
        C.compose_pdf(tmp_path / "x.pdf", 10, 10, [C.Placement(Rect(0, 0, 10, 10), img, None, scale=bad)],
                      LabelStyle(), {})


def test_scale_is_saved_and_loaded(tmp_path):
    p = P.new_project()
    pid = next(iter(p.panels))
    p.panels[pid].kind, p.panels[pid].code, p.panels[pid].scale = "code", "x = 1\n", 0.75
    (tmp_path / "assets").mkdir()
    P.save_project(p, tmp_path / "f.figstudio", tmp_path / "assets")
    loaded = P.load_project(tmp_path / "f.figstudio", tmp_path / "a2")
    assert loaded.panels[pid].scale == pytest.approx(0.75)


# ------------------------------------------------------------------ GUI
@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("FIGSTUDIO_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("FIGSTUDIO_CACHE", str(tmp_path / "cache"))
    from figstudio.gui.main_window import MainWindow
    w = MainWindow(python=sys.executable)
    w.resize(1400, 900)
    w.show()
    yield w
    w.close()


def with_image(win, tmp_path):
    pid = win.order()[0]
    win.set_panel_image(pid, centre_square(tmp_path / "s.png"))
    win.select_panel(pid)
    return pid


def test_size_box_sets_the_scale(win, tmp_path):
    pid = with_image(win, tmp_path)
    box = win.inspector.image_size
    assert box.isEnabled() and box.value() == 100
    box.setValue(60)
    assert win.project.panels[pid].scale == pytest.approx(0.6)


def test_set_panel_scale_clamps_and_marks_unsaved(win, tmp_path):
    pid = with_image(win, tmp_path)
    win.set_panel_scale(pid, 9)
    assert win.project.panels[pid].scale == pytest.approx(4.0)
    win.set_panel_scale(pid, 0.01)
    assert win.project.panels[pid].scale == pytest.approx(0.2)
    assert win.windowTitle().startswith("•")


def test_drag_corner_handle_resizes(win, tmp_path, qapp):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    pid = with_image(win, tmp_path)
    c = win.canvas
    rect = c._selection()[0]
    corner = c.mapFromScene(rect.bottomRight())
    centre = c.mapFromScene(rect.center())
    assert c._handle_at(c.mapToScene(corner)) == "br"
    vp = c.viewport()
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, corner)
    halfway = centre + (corner - centre) / 2
    for i in range(1, 6):
        QTest.mouseMove(vp, corner + (halfway - corner) * i / 5)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, halfway)
    qapp.processEvents()
    assert win.project.panels[pid].scale == pytest.approx(0.5, abs=0.05)
    assert win.selected == pid                       # still selected, not swapped or deselected


def test_export_uses_the_scale(win, tmp_path):
    pid = with_image(win, tmp_path)
    win.set_panel_scale(pid, 0.5)
    r = win.canvas.rects[pid]
    png = win.export(tmp_path / "f.png", dpi=100)
    im = Image.open(png).convert("RGB")
    px = lambda x_mm, y_mm: im.getpixel((int(x_mm / 25.4 * 100), int(y_mm / 25.4 * 100)))
    assert near(px(r.x + r.w / 2, r.y + r.h / 2), RED)
    assert near(px(r.x + r.w - 2, r.y + r.h - 2), WHITE)
