"""v0.3 core: icon library (strict SVG subset), recolouring, placement, beams and photon arrows in the export."""
import json
import math
import re

import numpy as np
import pytest
from PIL import Image

from figstudio import compose as C
from figstudio import icons as I
from figstudio import project as P
from figstudio.shapes import SHAPE_KINDS, Shape
from figstudio.styles import LabelStyle, rcparams

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">{}</svg>'


def render(tmp_path, shapes, w=60, h=40, dpi=300, name="o"):
    pdf = C.compose_pdf(tmp_path / f"{name}.pdf", w, h, [], LabelStyle(), rcparams("Word: Arial", 8), shapes=shapes)
    png = C.export_raster(pdf, tmp_path / f"{name}.png", dpi=dpi)
    return pdf, np.asarray(Image.open(png).convert("RGB")).astype(int)


def px(img, x_mm, y_mm, w=60, h=40):
    hh, ww = img.shape[:2]
    return tuple(img[int(y_mm / h * hh), int(x_mm / w * ww)])


# ------------------------------------------------------------------ tones
def test_tone_formula():
    assert I.tone("#d4a017", "main") == "#d4a017"
    assert I.tone("#000000", "main-light") == "#737373"      # 0 + 255 * 0.45 = 114.75 -> 115
    assert I.tone("#000000", "main-lighter") == "#bfbfbf"    # 191.25 -> 191
    assert I.tone("#ffffff", "main-dark") == "#a6a6a6"       # 255 * 0.65 = 165.75 -> 166
    assert I.tone("#e8382f", "accent-dark") == I.tone("#e8382f", "main-dark")
    with pytest.raises(ValueError):
        I.tone("#e8382f", "main-bright")


# ------------------------------------------------------------------ parser
def test_rect_circle_and_inherited_paint():
    g = I.parse_svg(SVG.format('<g fill="#ff0000" stroke="#00ff00" stroke-width="2" opacity="0.5" class="fill-main">'
                               '<rect x="10" y="10" width="20" height="10"/><circle cx="70" cy="25" r="10" opacity="0.5"/></g>'))
    assert (g.width, g.height) == (100, 50)
    r, c = g.prims
    assert r.fill == "#ff0000" and r.stroke == "#00ff00" and r.stroke_width == 2
    assert r.fill_alpha == pytest.approx(0.5) and c.fill_alpha == pytest.approx(0.25)
    assert r.fill_tone == "main" and r.stroke_tone is None
    assert r.vertices.min(axis=0).tolist() == [10, 10] and r.vertices.max(axis=0).tolist() == [30, 20]
    assert np.allclose(c.vertices.min(axis=0), [60, 15]) and np.allclose(c.vertices.max(axis=0), [80, 35])


def test_relative_path_commands_and_close():
    g = I.parse_svg(SVG.format('<path d="m10 10 h20 v10 h-20 z M50 10 c0 10 10 10 10 0 s10 -10 10 0 q5 5 10 0 t10 0 Z"/>'))
    v = g.prims[0].vertices
    assert v[:4].tolist() == [[10, 10], [30, 10], [30, 20], [10, 20]]
    assert g.prims[0].codes[4] == I.CLOSEPOLY
    assert v[-2].tolist() == [90, 10]            # t end point
    assert g.prims[0].codes[0] == I.MOVETO


def test_transforms_compose_and_scale_strokes():
    g = I.parse_svg(SVG.format('<g transform="translate(50 25) scale(2)"><line x1="0" y1="0" x2="10" y2="0" '
                               'stroke="#000" stroke-width="1" transform="rotate(90)"/></g>'))
    p = g.prims[0]
    assert np.allclose(p.vertices, [[50, 25], [50, 45]])
    assert p.stroke_width == pytest.approx(2)
    assert p.fill is None                         # lines never fill


@pytest.mark.parametrize("bad", [
    '<path d="M0 0 A 5 5 0 0 1 10 10"/>',          # arcs
    '<text x="0" y="0">a</text>',
    '<rect x="0" y="0" width="5" height="5" style="fill:red"/>',
    '<linearGradient id="g"/>',
    '<rect x="0" y="0" width="5" height="5" fill="url(#g)"/>',
    '<rect x="0" y="0" width="5" height="5" fill="red"/>',   # named colours other than white/black
    '<rect x="0" y="0" width="5" height="5" class="shiny"/>',
    '<rect x="0" y="0" width="5" height="5" fill-rule="evenodd"/>',
    '<image href="x.png"/>',
])
def test_forbidden_content_is_rejected(bad):
    with pytest.raises(ValueError):
        I.parse_svg(SVG.format(bad))


def test_missing_viewbox_rejected():
    with pytest.raises(ValueError):
        I.parse_svg('<svg xmlns="http://www.w3.org/2000/svg"><rect width="1" height="1"/></svg>')


# ------------------------------------------------------------------ the bundled library (runs over every icon)
def test_every_icon_parses_and_index_is_consistent():
    lib = I.library()
    assert lib, "the library must not be empty"
    ids = [i.id for i in lib]
    assert len(ids) == len(set(ids))
    for cat in I.CATEGORIES:
        folder = I.ICON_ROOT / cat
        entries = json.loads((folder / "index.json").read_text())
        names = [e["name"] for e in entries]
        svgs = sorted(p.stem for p in folder.glob("*.svg"))
        assert sorted(names) == svgs, f"{cat}: index.json and svg files differ"
        for e in entries:
            assert set(e) <= {"name", "title", "keywords", "main", "accent", "width_mm"}
            assert re.fullmatch(r"[a-z0-9-]+", e["name"])
            assert e["title"][0].isupper() and isinstance(e["keywords"], list)
            for key in ("main", "accent"):
                assert e[key] is None or re.fullmatch(r"#[0-9a-f]{6}", e[key])
            assert 1 <= e["width_mm"] <= 80
    for info in lib:
        g = I.graphic(info.id)
        assert max(g.width, g.height) == 100, f"{info.id}: longer viewBox side must be 100"
        assert g.prims
        tones = {p.fill_tone for p in g.prims} | {p.stroke_tone for p in g.prims}
        has_main = any(t and t.startswith("main") for t in tones)
        has_accent = any(t and t.startswith("accent") for t in tones)
        assert has_main == (info.main is not None), f"{info.id}: 'main' in index.json must match fill-main*/stroke-main* use"
        assert has_accent == (info.accent is not None), f"{info.id}: 'accent' must match accent tone use"
        # Default colours written in the file must follow the tone formula of the declared default colour.
        for p in g.prims:
            for channel in ("fill", "stroke"):
                t = getattr(p, channel + "_tone")
                if t:
                    base = info.main if t.startswith("main") else info.accent
                    assert getattr(p, channel) == I.tone(base, t), f"{info.id}: {channel} {t} should be {I.tone(base, t)}"


def test_licence_file_present():
    text = (I.ICON_ROOT / "LICENSE.txt").read_text()
    assert "CC0" in text and "public domain" in text


def test_recolour_and_search():
    g = I.graphic("optics/laser", main="#00ff00")
    fills = {p.fill for p in g.prims if p.fill_tone == "main"}
    assert fills == {"#00ff00"}
    assert I.graphic("optics/laser").prims[0].fill != "#00ff00"   # the cache is not changed
    assert [i.id for i in I.search("LASER")][0] == "optics/laser"
    assert I.search("optics laser")
    assert not I.search("laser zebra")
    assert len(I.search("")) == len(I.library())
    with pytest.raises(KeyError):
        I.get("optics/nope")
    with pytest.raises(KeyError):
        I.graphic("../../etc/passwd")


# ------------------------------------------------------------------ shapes and placement
def test_shape_kinds_and_defaults():
    assert SHAPE_KINDS == ("rect", "ellipse", "line", "arrow", "text", "icon", "beam", "wave")
    with pytest.raises(ValueError):
        Shape("icon", 0, 0, 10, 10)
    with pytest.raises(ValueError):
        Shape("beam", 0, 0, 10, 0, opacity=1.5)
    old = {"kind": "rect", "x": 1, "y": 2, "w": 3, "h": 4}
    s = Shape.from_dict(old)
    assert s.rotation == 0 and s.icon == "" and s.opacity == 1


def test_transform_rotation_and_flip():
    s = Shape("icon", 10, 20, 30, 15, icon="optics/laser")          # viewBox 100 x 43
    m = I.transform(s)
    assert np.allclose(m @ [0, 0, 1], [10, 20, 1])
    assert np.allclose(m @ [100, 43, 1], [40, 35, 1])
    s.rotation = 90                                                    # clockwise, y down
    m = I.transform(s)
    assert np.allclose(m @ [50, 21.5, 1], [25, 27.5, 1])              # centre stays
    assert np.allclose(m @ [100, 21.5, 1], [25, 42.5, 1])             # right end now points down
    s.rotation, s.flip = 0, True
    assert np.allclose(I.transform(s) @ [0, 0, 1], [40, 20, 1])
    assert I.stroke_scale(Shape("icon", 0, 0, 50, 21.5, icon="optics/laser")) == pytest.approx(0.5)


def test_project_saves_new_shape_fields(tmp_path):
    p = P.new_project()
    p.shapes = [Shape("icon", 5, 5, 20, 8.6, icon="optics/laser", icon_main="#00ff00", rotation=12.5, flip=True, opacity=0.8),
                Shape("beam", 0, 10, 50, 0, fill="#e8382f", opacity=0.45, beam_start_mm=3, beam_end_mm=0),
                Shape("wave", 0, 20, 30, 0, stroke="#2ca02c", wave_amp_mm=1, wave_len_mm=3)]
    (tmp_path / "assets").mkdir()
    P.save_project(p, tmp_path / "a.figstudio", tmp_path / "assets")
    back = P.load_project(tmp_path / "a.figstudio", tmp_path / "assets2").shapes
    assert [s.to_dict() for s in back] == [s.to_dict() for s in p.shapes]


# ------------------------------------------------------------------ export
def test_icon_exports_as_vector_and_recolours(tmp_path):
    s = Shape("icon", 10, 10, 40, 17.2, icon="optics/laser", icon_main="#00ff00")
    pdf, img = render(tmp_path, [s])
    from pypdf import PdfReader
    page = PdfReader(pdf).pages[0]
    assert "/XObject" not in (page.get("/Resources") or {}) or not any(
        x.get_object().get("/Subtype") == "/Image" for x in page["/Resources"]["/XObject"].values())
    # The colour band (viewBox x 52..59) is now green; the body stays near-black.
    band = px(img, 10 + 57.5 * 0.4, 10 + 20 * 0.4)
    assert band[1] > 200 and band[0] < 80 and band[2] < 80
    body = px(img, 10 + 25 * 0.4, 10 + 22 * 0.4)
    assert max(body) < 90


def test_icon_rotation_in_export(tmp_path):
    s = Shape("icon", 20, 5, 20, 8.6, icon="optics/laser", rotation=90)
    _, img = render(tmp_path, [s])
    # Rotated 90 deg clockwise about its centre (30, 9.3): the 20 mm long body is now vertical.
    assert max(px(img, 30, 4)) < 90              # body (viewBox x 23.5) now above the centre
    assert px(img, 30, 16) == (184, 190, 196)   # steel nose (viewBox x 83.5) now below the centre
    assert min(px(img, 38, 9.3)) > 240          # where the unrotated body was: now white


def test_unknown_icon_draws_placeholder(tmp_path):
    s = Shape("icon", 10, 10, 20, 20, icon="optics/from-a-newer-version")
    _, img = render(tmp_path, [s])
    assert img.min() < 200                       # something (the dashed box) is drawn, no crash


def test_beam_is_a_translucent_cone(tmp_path):
    s = Shape("beam", 5, 20, 50, 0, fill="#ff0000", stroke=None, opacity=0.5, beam_start_mm=10, beam_end_mm=0)
    _, img = render(tmp_path, [s])
    near = px(img, 8, 20)
    assert near[0] > 240 and 100 < near[1] < 160          # red at 50 % over white
    assert min(px(img, 8, 26)) > 240                       # outside the 10 mm start width
    assert min(px(img, 50, 22)) > 240                      # the cone has narrowed: 2 mm off axis near the focus is white
    corners = I.beam_polygon(s)
    assert np.allclose(corners, [(5, 25), (55, 20), (55, 20), (5, 15)])


def test_wave_wiggles_and_has_a_head(tmp_path):
    s = Shape("wave", 5, 20, 40, 0, stroke="#0000ff", line_width_pt=1, wave_amp_mm=2, wave_len_mm=8)
    pts = I.wave_points(s)
    ys = [p[1] for p in pts]
    assert max(ys) == pytest.approx(22, abs=0.05) and min(ys) == pytest.approx(18, abs=0.05)
    assert pts[-1] == (45, 20) and pts[0] == (5, 20)
    head = I.wave_head_mm(s)
    assert all(abs(y - 20) < 1e-9 for x, y in pts if x >= 45 - head - 1e-9)   # straight under the head
    _, img = render(tmp_path, [s])
    assert px(img, 7, 22)[2] > 150 and px(img, 7, 22)[0] < 120             # crest (y down) at x = 5 + 8/4
    assert px(img, 44.5, 20)[2] > 150                                       # head near the tip
