"""v0.2 core: stretch / crop / fill for panels, shapes and text boxes, PowerPoint export."""
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from pypdf import PdfReader

from figstudio import compose as C
from figstudio import project as P
from figstudio import render as R
from figstudio.layout import Rect
from figstudio.shapes import Shape, SHAPE_KINDS
from figstudio.styles import LabelStyle, rcparams

RED, BLUE = (255, 0, 0), (0, 0, 255)


def two_colour_image(path):
    """Left half red, right half blue, 200 x 100 px."""
    a = np.zeros((100, 200, 3), dtype=np.uint8)
    a[:, :100] = RED
    a[:, 100:] = BLUE
    Image.fromarray(a).save(path)
    return path


def raster(tmp_path, placements, w=100, h=50, shapes=None, name="o"):
    pdf = C.compose_pdf(tmp_path / f"{name}.pdf", w, h, placements, LabelStyle(), {}, shapes=shapes)
    png = C.export_raster(pdf, tmp_path / f"{name}.png", dpi=254)  # 10 px per mm
    return Image.open(png).convert("RGB")


def near(c, ref, tol=40):
    return all(abs(a - b) <= tol for a, b in zip(c, ref))


# ------------------------------------------------------------------ fit modes
def test_stretch_fills_rect(tmp_path):
    img = two_colour_image(tmp_path / "rb.png")
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 100, 50), img, None, fit="stretch")], 100, 50)
    # stretched 2:1 image into a 2:1 rect is trivial; use 100 x 25 rect -> 4:1 stretch
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 100, 25), img, None, fit="stretch")], 100, 50, name="s")
    assert near(im.getpixel((20, 120)), RED) and near(im.getpixel((980, 120)), BLUE)
    assert near(im.getpixel((500, 400)), (255, 255, 255))  # below the rect stays white


def test_contain_default_keeps_proportions(tmp_path):
    img = two_colour_image(tmp_path / "rb.png")
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 100, 25), img, None)], 100, 50)
    # 2:1 image in 100x25 -> 50x25 centred: x 25..75 mm
    assert near(im.getpixel((100, 120)), (255, 255, 255))
    assert near(im.getpixel((300, 120)), RED) and near(im.getpixel((700, 120)), BLUE)


def test_cover_fills_and_crops(tmp_path):
    img = two_colour_image(tmp_path / "rb.png")
    # 2:1 image into a 25 x 50 (1:2) rect -> scaled to height, centre cut: left half of rect red, right half blue
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 25, 50), img, None, fit="cover")], 100, 50)
    assert near(im.getpixel((50, 250)), RED) and near(im.getpixel((200, 250)), BLUE)
    assert near(im.getpixel((400, 250)), (255, 255, 255))  # nothing spills outside the rect


def test_crop_image(tmp_path):
    img = two_colour_image(tmp_path / "rb.png")
    # cut away the right half -> only red, stretched over the rect
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 100, 50), img, None, fit="stretch", crop=(0, 0, 0.5, 0))], 100, 50)
    assert near(im.getpixel((900, 250)), RED)


def test_crop_pdf_is_clipped_and_vector(tmp_path):
    img = two_colour_image(tmp_path / "rb.png")
    src = C.compose_pdf(tmp_path / "src.pdf", 100, 50, [C.Placement(Rect(0, 0, 100, 50), img, None, fit="stretch")],
                        LabelStyle(), {}, shapes=[Shape("text", 60, 20, 30, 10, stroke=None, text="KEEP")])
    # crop: left 50 % away -> the blue half and the text stay; contain into a 50 x 50 rect
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 50, 50), src, None, crop=(0.5, 0, 0, 0))], 100, 50, name="c")
    assert near(im.getpixel((250, 250)), BLUE)
    assert near(im.getpixel((750, 250)), (255, 255, 255))  # red half must not spill out to the right
    out = C.compose_pdf(tmp_path / "c2.pdf", 100, 50, [C.Placement(Rect(0, 0, 50, 50), src, None, crop=(0.5, 0, 0, 0))],
                        LabelStyle(), {})
    assert "KEEP" in PdfReader(str(out)).pages[0].extract_text()


def test_bad_fit_and_crop_rejected(tmp_path):
    img = two_colour_image(tmp_path / "rb.png")
    with pytest.raises(ValueError):
        C.compose_pdf(tmp_path / "x.pdf", 10, 10, [C.Placement(Rect(0, 0, 10, 10), img, None, fit="squash")], LabelStyle(), {})
    with pytest.raises(ValueError):
        C.compose_pdf(tmp_path / "x.pdf", 10, 10, [C.Placement(Rect(0, 0, 10, 10), img, None, crop=(0.6, 0, 0.5, 0))], LabelStyle(), {})


# ------------------------------------------------------------------ shapes
def test_shape_roundtrip_and_kinds():
    assert SHAPE_KINDS[:5] == ("rect", "ellipse", "line", "arrow", "text")   # v0.3 appends icon, beam, wave
    s = Shape("arrow", 1, 2, -3, 4, stroke="#FF0000", line_width_pt=2, dash=True)
    assert s.id  # auto id
    assert Shape.from_dict(s.to_dict()) == s
    with pytest.raises(ValueError):
        Shape("star", 0, 0, 1, 1)


def test_shapes_drawn(tmp_path):
    shapes = [Shape("rect", 10, 10, 30, 20, stroke="#000000", fill="#00FF00"),
              Shape("ellipse", 60, 10, 30, 30, stroke=None, fill="#0000FF"),
              Shape("line", 0, 45, 100, 0, stroke="#FF0000", line_width_pt=4),
              Shape("text", 5, 1, 40, 6, stroke=None, text="Hello\nworld", font_size_pt=8)]
    im = raster(tmp_path, [], 100, 50, shapes=shapes)
    assert near(im.getpixel((250, 200)), (0, 255, 0))      # inside the rect
    assert near(im.getpixel((101, 200)), (0, 0, 0), 90)     # rect border
    assert near(im.getpixel((750, 250)), BLUE)              # ellipse centre
    assert near(im.getpixel((605, 105)), (255, 255, 255))   # ellipse bounding-box corner stays white
    assert near(im.getpixel((500, 450)), RED)               # line
    pdf = tmp_path / "o.pdf"
    text = PdfReader(str(pdf)).pages[0].extract_text()
    assert "Hello" in text and "world" in text


def test_shapes_above_panels_labels_on_top(tmp_path):
    img = two_colour_image(tmp_path / "rb.png")
    im = raster(tmp_path, [C.Placement(Rect(0, 0, 100, 50), img, "a)", fit="stretch")], 100, 50,
                shapes=[Shape("rect", 40, 10, 20, 20, stroke=None, fill="#00FF00")])
    assert near(im.getpixel((500, 200)), (0, 255, 0))


# ------------------------------------------------------------------ project
def test_project_saves_fit_crop_shapes(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    two_colour_image(assets / "rb.png")
    p = P.new_project("1 × 2")
    p.panels["p2"] = P.Panel(kind="image", image_name="rb.png", fit="cover", crop=(0.1, 0.2, 0.0, 0.05))
    p.shapes = [Shape("text", 1, 1, 20, 5, text="note"), Shape("arrow", 5, 5, 10, -3)]
    f = tmp_path / "x.figstudio"
    P.save_project(p, f, assets)
    q = P.load_project(f, tmp_path / "a2")
    assert q.panels["p2"].fit == "cover" and q.panels["p2"].crop == pytest.approx((0.1, 0.2, 0.0, 0.05))
    assert [s.to_dict() for s in q.shapes] == [s.to_dict() for s in p.shapes]
    assert P.Panel().fit == "contain" and P.Panel().crop == (0.0, 0.0, 0.0, 0.0)


# ------------------------------------------------------------------ PowerPoint
@pytest.fixture
def fig_pdf(tmp_path):
    img = two_colour_image(tmp_path / "rb.png")
    return C.compose_pdf(tmp_path / "fig.pdf", 160, 80, [C.Placement(Rect(0, 0, 160, 80), img, "a)", fit="stretch")],
                         LabelStyle(), {})


def test_pptx_new_file(tmp_path, fig_pdf):
    from pptx import Presentation
    out = tmp_path / "talk.pptx"
    n = C.export_pptx(fig_pdf, out, dpi=150)
    assert n == 1
    prs = Presentation(str(out))
    assert len(prs.slides) == 1
    pics = [s for s in prs.slides[0].shapes if s.shape_type == 13]
    assert len(pics) == 1 and len(list(prs.slides[0].shapes)) == 1  # no empty placeholders left
    pic = pics[0]
    assert pic.width == pytest.approx(160 * 36000, rel=0.01)       # real size: 160 mm
    assert abs((pic.left + pic.width / 2) - prs.slide_width / 2) < 36000  # centred


def test_pptx_append_keeps_existing(tmp_path, fig_pdf):
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(10), Inches(7.5)
    prs.slides.add_slide(prs.slide_layouts[0]).shapes.title.text = "Intro"
    out = tmp_path / "existing.pptx"
    prs.save(out)
    assert C.export_pptx(fig_pdf, out, dpi=150) == 2
    prs2 = Presentation(str(out))
    assert len(prs2.slides) == 2 and prs2.slides[0].shapes.title.text == "Intro"
    pic = [s for s in prs2.slides[1].shapes if s.shape_type == 13][0]
    assert pic.width <= prs2.slide_width  # 160 mm fits in 254 mm wide slide
    # too big -> scaled to fit
    big = C.compose_pdf(tmp_path / "big.pdf", 400, 100, [], LabelStyle(), {}, shapes=[Shape("rect", 0, 0, 400, 100, fill="#00FF00")])
    C.export_pptx(big, out, dpi=50)
    pic = [s for s in Presentation(str(out)).slides[2].shapes if s.shape_type == 13][0]
    assert pic.width <= prs2.slide_width


def test_pptx_open_in_powerpoint_refused(tmp_path, fig_pdf):
    out = tmp_path / "busy.pptx"
    C.export_pptx(fig_pdf, out, dpi=72)
    (tmp_path / "~$busy.pptx").write_bytes(b"lock")
    with pytest.raises(RuntimeError, match="PowerPoint"):
        C.export_pptx(fig_pdf, out, dpi=72)


def test_pptx_rejects_non_pptx(tmp_path, fig_pdf):
    bad = tmp_path / "bad.pptx"
    bad.write_text("nope")
    with pytest.raises(ValueError):
        C.export_pptx(fig_pdf, bad, dpi=72)


def test_shape_stacking_follows_list_order(tmp_path):
    line_first = [Shape("line", 0, 20, 100, 0, stroke="#0000FF", line_width_pt=6),
                  Shape("rect", 30, 10, 40, 20, stroke=None, fill="#FF0000")]
    im = raster(tmp_path, [], 100, 50, shapes=line_first, name="z1")
    assert near(im.getpixel((500, 200)), RED)       # the later box covers the line
    im = raster(tmp_path, [], 100, 50, shapes=line_first[::-1], name="z2")
    assert near(im.getpixel((500, 200)), BLUE)      # now the line is on top
