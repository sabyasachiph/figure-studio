"""v0.3 GUI: icon library panel, icons on the canvas (rotate, keep proportions), beams, photon arrows, duplicate."""
import sys

import numpy as np
import pytest
from PIL import Image

from figstudio import compose as C
from figstudio import icons as I
from figstudio.shapes import Shape
from figstudio.styles import LabelStyle, rcparams

PY = sys.executable


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("FIGSTUDIO_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("FIGSTUDIO_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("FIGSTUDIO_NO_PROMPTS", "1")
    from figstudio.gui.main_window import MainWindow
    w = MainWindow(python=PY)
    w.resize(1400, 900)
    yield w
    w.close()


def shape(win, sid):
    return next(s for s in win.project.shapes if s.id == sid)


def test_add_icon_centred_with_default_size(win):
    info = I.get("optics/laser")
    sid = win.add_icon("optics/laser", (60, 40))
    s = shape(win, sid)
    assert s.kind == "icon" and s.icon == "optics/laser" and win.selected_shape == sid
    assert s.w == pytest.approx(info.width_mm) and s.h == pytest.approx(info.width_mm * info.aspect)
    assert (s.x + s.w / 2, s.y + s.h / 2) == pytest.approx((60, 40))
    page_centre = win.add_icon("microscopy/objective")
    t = shape(win, page_centre)
    assert (t.x + t.w / 2, t.y + t.h / 2) == pytest.approx((win.project.width_mm / 2, win.project.height_mm / 2))


def test_rotated_icon_hit_test_and_rotation_handle(win):
    sid = win.add_icon("optics/laser", (60, 40))          # 22 x 9.46 mm
    c = win.canvas
    assert c.shape_at(60 + 9, 40) == sid
    assert c.shape_at(60, 40 + 9) is None
    c.drag_shape_handle(sid, "rot", 60 + 20, 40)          # handle pointed to the right of the centre = 90 deg clockwise
    assert shape(win, sid).rotation == pytest.approx(90, abs=0.01)
    assert c.shape_at(60, 40 + 9) == sid
    assert c.shape_at(60 + 9, 40) is None
    c.drag_shape_handle(sid, "rot", 60 - 20, 40 - 20)     # up-left = -45 deg
    assert shape(win, sid).rotation == pytest.approx(-45, abs=0.01)


def test_icon_corner_keeps_proportions_side_stretches(win):
    sid = win.add_icon("optics/laser", (60, 40))
    s = shape(win, sid)
    ratio = s.h / s.w
    x0, y0 = s.x, s.y
    win.canvas.drag_shape_handle(sid, "br", x0 + 44, y0 + 5)   # drag far right, barely down: proportions win
    s = shape(win, sid)
    assert (s.x, s.y) == pytest.approx((x0, y0))
    assert s.h / s.w == pytest.approx(ratio, rel=1e-3) and s.w >= 30
    win.canvas.drag_shape_handle(sid, "b", s.x + s.w / 2, s.y + 30)
    assert shape(win, sid).h == pytest.approx(30)


def test_beam_and_wave_tools(win):
    c = win.canvas
    b = c.create_shape_by_drag("beam", 10, 50, 60, 50)
    s = shape(win, b)
    assert (s.kind, s.fill, s.stroke, s.opacity) == ("beam", "#e8382f", None, pytest.approx(0.45))
    assert (s.x, s.y, s.x + s.w, s.y + s.h) == pytest.approx((10, 50, 60, 50))
    assert c.shape_at(30, 50.5) == b
    c.drag_shape_handle(b, "p2", 70, 60)
    s = shape(win, b)
    assert (s.x + s.w, s.y + s.h) == pytest.approx((70, 60))
    w = c.create_shape_by_drag("wave", 10, 70, 41, 72, constrain=True)     # Shift: 45 deg steps -> horizontal
    s = shape(win, w)
    assert s.kind == "wave" and s.stroke and s.h == pytest.approx(0, abs=1e-9)
    assert c.shape_at(25, 70) == w


def test_inspector_controls_for_new_kinds(win):
    sid = win.add_icon("optics/laser", (60, 40))
    ins = win.inspector.shape
    ins.rotation.setValue(30)
    ins.flip.setChecked(True)
    ins.flip.clicked.emit(True)
    ins.opacity.setValue(60)
    s = shape(win, sid)
    assert (s.rotation, s.flip, s.opacity) == (pytest.approx(30), True, pytest.approx(0.6))
    assert ins.rotation.isVisibleTo(ins) and not ins.beam_start.isVisibleTo(ins)
    b = win.canvas.create_shape_by_drag("beam", 10, 50, 60, 50)
    win.select_shape(b)
    ins.beam_start.setValue(4)
    ins.beam_end.setValue(0)
    s = shape(win, b)
    assert (s.beam_start_mm, s.beam_end_mm) == pytest.approx((4, 0))
    assert ins.beam_start.isVisibleTo(ins) and not ins.rotation.isVisibleTo(ins)
    w = win.canvas.create_shape_by_drag("wave", 10, 70, 40, 70)
    win.select_shape(w)
    ins.wave_amp.setValue(1.5)
    ins.wave_len.setValue(3)
    assert (shape(win, w).wave_amp_mm, shape(win, w).wave_len_mm) == pytest.approx((1.5, 3))


def test_icon_library_panel_search_and_add(win):
    lib = win.icon_library
    lib.search.setText("laser")
    assert lib.result_ids()[0] == "optics/laser"
    lib.search.setText("zzzz-nothing")
    assert lib.result_ids() == []
    lib.search.setText("")
    assert len(lib.result_ids()) == len(I.library())
    lib.set_category("microscopy")
    assert lib.result_ids() and all(i.startswith("microscopy/") for i in lib.result_ids())
    n = len(win.project.shapes)
    lib.activate("microscopy/objective")                      # what a click does
    assert len(win.project.shapes) == n + 1 and win.project.shapes[-1].icon == "microscopy/objective"
    assert "public domain" in lib.licence_note().lower()


def test_duplicate_shape(win):
    sid = win.add_icon("optics/laser", (60, 40))
    win.update_shape(sid, rotation=20, icon_main="#00ff00")
    dup = win.duplicate_shape(sid)
    a, b = shape(win, sid), shape(win, dup)
    assert dup != sid and win.selected_shape == dup
    assert (b.x, b.y) == pytest.approx((a.x + 3, a.y + 3))
    assert (b.rotation, b.icon_main, b.icon) == (20, "#00ff00", "optics/laser")


def test_canvas_draws_icons_like_the_export(win, tmp_path):
    """Screen and export must agree: paint one icon with the canvas painter and compare colours with the export."""
    from PySide6.QtGui import QImage, QPainter, QColor
    from figstudio.gui import drawing
    s = Shape("icon", 5, 5, 40, 17.2, icon="optics/laser", icon_main="#00ff00", rotation=15)
    scale = 10  # px per mm
    img = QImage(50 * scale, 30 * scale, QImage.Format_RGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(scale, scale)
    drawing.paint_shape(p, s, "Word: Arial")
    p.end()
    pdf = C.compose_pdf(tmp_path / "x.pdf", 50, 30, [], LabelStyle(), rcparams("Word: Arial", 8), shapes=[s])
    ref = np.asarray(Image.open(C.export_raster(pdf, tmp_path / "x.png", dpi=254)).convert("RGB")).astype(int)
    screen = np.zeros_like(ref)
    for yy in range(ref.shape[0]):
        for xx in range(ref.shape[1]):
            c = img.pixelColor(xx, yy)
            screen[yy, xx] = (c.red(), c.green(), c.blue())
    diff = np.abs(screen - ref).max(axis=2)
    assert (diff > 60).mean() < 0.01, "canvas and export differ in more than 1 % of pixels"
