"""v0.2 GUI: fit/crop, shapes and text boxes, PowerPoint export."""
import sys

import numpy as np
import pytest
from PIL import Image
from pypdf import PdfReader

from figstudio import layout as L
from figstudio.shapes import Shape

PY = sys.executable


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


def rb_image(path):
    a = np.zeros((100, 200, 3), dtype=np.uint8)
    a[:, :100] = (255, 0, 0)
    a[:, 100:] = (0, 0, 255)
    Image.fromarray(a).save(path)
    return path


def rect(win, pid):
    p = win.project
    return L.compute_rects(p.layout, p.width_mm, p.height_mm, p.gap_mm)[pid]


def px(img, win, x_mm, y_mm, dpi):
    return img.getpixel((int(x_mm / 25.4 * dpi), int(y_mm / 25.4 * dpi)))


def test_fit_and_crop_in_export(win, tmp_path):
    win.set_panel_image("p1", rb_image(tmp_path / "rb.png"))
    win.set_panel_fit("p1", "stretch")
    win.set_panel_crop("p1", (0.0, 0.0, 0.5, 0.0))  # only the red half
    assert win.project.panels["p1"].fit == "stretch"
    assert win.windowTitle().startswith("• ")
    png = win.export(tmp_path / "f.png", dpi=100)
    im = Image.open(png).convert("RGB")
    r = rect(win, "p1")
    c = px(im, win, r.x + r.w * 0.9, r.y + r.h / 2, 100)
    assert c[0] > 200 and c[2] < 60
    with pytest.raises(ValueError):
        win.set_panel_crop("p1", (0.7, 0, 0.7, 0))
    with pytest.raises(ValueError):
        win.set_panel_fit("p1", "squash")


def test_shapes_add_update_remove_and_export(win, tmp_path):
    sid = win.add_shape(Shape("text", 5, 5, 40, 8, stroke=None, text="Hello note"))
    assert win.selected_shape == sid and win.project.shapes[-1].id == sid
    win.update_shape(sid, text="Changed note", font_size_pt=9)
    assert win.project.shapes[-1].text == "Changed note"
    box = win.add_shape(Shape("rect", 10, 10, 20, 20))
    win.move_shape_order(box, -1)
    assert [s.id for s in win.project.shapes] == [box, sid]
    pdf = win.export(tmp_path / "s.pdf")
    assert "Changed note" in PdfReader(str(pdf)).pages[0].extract_text()
    win.remove_shape(box)
    assert [s.id for s in win.project.shapes] == [sid]


def test_canvas_create_move_resize(win):
    c = win.canvas
    sid = c.create_shape_by_drag("rect", 10, 10, 40, 30)
    s = next(x for x in win.project.shapes if x.id == sid)
    assert (s.x, s.y, s.w, s.h) == pytest.approx((10, 10, 30, 20))
    assert c.shape_at(25, 20) == sid
    c.move_shape_by(sid, 5, 2)
    s = next(x for x in win.project.shapes if x.id == sid)
    assert (s.x, s.y) == pytest.approx((15, 12))
    c.drag_shape_handle(sid, "br", 60, 50)
    s = next(x for x in win.project.shapes if x.id == sid)
    assert (s.w, s.h) == pytest.approx((45, 38))
    sq = c.create_shape_by_drag("ellipse", 50, 50, 80, 60, constrain=True)
    e = next(x for x in win.project.shapes if x.id == sq)
    assert abs(e.w) == pytest.approx(abs(e.h))
    ar = c.create_shape_by_drag("arrow", 10, 80, 50, 90)
    c.drag_shape_handle(ar, "p2", 70, 80)
    a = next(x for x in win.project.shapes if x.id == ar)
    assert (a.x + a.w, a.y + a.h) == pytest.approx((70, 80)) and (a.x, a.y) == pytest.approx((10, 80))


def test_shape_click_priority_over_panel(win):
    r = rect(win, "p1")
    sid = win.canvas.create_shape_by_drag("rect", r.x + 5, r.y + 5, r.x + 25, r.y + 25)
    assert win.canvas.shape_at(r.x + 10, r.y + 10) == sid
    assert win.canvas.shape_at(r.x + r.w - 2, r.y + r.h - 2) is None


def test_crop_mode(win, tmp_path):
    win.set_panel_image("p2", rb_image(tmp_path / "rb.png"))
    c = win.canvas
    c.start_crop("p2")
    assert c.crop_active
    r = rect(win, "p2")
    # contain: 2:1 image in the slot; dragging the right edge to the slot's horizontal centre removes the right half
    c.drag_crop_edge("r", r.x + r.w / 2, r.y + r.h / 2)
    c.finish_crop()
    assert not c.crop_active
    crop = win.project.panels["p2"].crop
    assert crop[2] == pytest.approx(0.5, abs=0.02) and crop[0] == pytest.approx(0, abs=1e-6)
    c.start_crop("p2")
    c.drag_crop_edge("l", r.x + r.w * 0.4, r.y + r.h / 2)
    c.cancel_crop()
    assert win.project.panels["p2"].crop[0] == pytest.approx(0, abs=1e-6)


def test_shapes_saved_with_project(win, tmp_path):
    win.add_shape(Shape("arrow", 1, 2, 30, 4, stroke="#FF0000"))
    f = tmp_path / "p.figstudio"
    win.save_project(f)
    from figstudio.gui.main_window import MainWindow
    w2 = MainWindow(python=PY)
    w2.open_project(f)
    assert len(w2.project.shapes) == 1 and w2.project.shapes[0].stroke == "#FF0000"
    w2.close()


def test_export_pptx(win, tmp_path):
    from pptx import Presentation
    win.add_shape(Shape("text", 5, 5, 40, 8, stroke=None, text="slide text"))
    out = tmp_path / "talk.pptx"
    assert win.export_pptx(out) == 1
    assert win.export_pptx(out) == 2
    assert len(Presentation(str(out)).slides) == 2
