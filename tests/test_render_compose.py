import sys
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader

from figstudio import render as R
from figstudio import compose as C
from figstudio.layout import Rect
from figstudio.styles import LabelStyle, rcparams

PY = sys.executable  # the test env has matplotlib
MM = 72 / 25.4

CODE = """
import matplotlib.pyplot as plt
fig, ax = plt.subplots()
ax.plot([0, 1, 2], [0, 1, 4])
ax.set_xlabel("x")
plt.show()
"""


def mediabox_mm(pdf):
    box = PdfReader(str(pdf)).pages[0].mediabox
    return float(box.width) / MM, float(box.height) / MM


def test_render_exact_size(tmp_path):
    res = R.render_code_panel(CODE, 70, 50, rcparams("Word: Arial", 8), tmp_path, python=PY, name="a")
    assert res.ok, res.log
    assert res.pdf_path == tmp_path / "a.pdf" and res.png_path == tmp_path / "a.png"
    w, h = mediabox_mm(res.pdf_path)
    assert w == pytest.approx(70, abs=0.1) and h == pytest.approx(50, abs=0.1)
    im = Image.open(res.png_path)
    assert im.size[0] == pytest.approx(70 / 25.4 * 150, abs=2)


def test_render_forces_size_even_if_code_sets_figsize(tmp_path):
    code = "import matplotlib.pyplot as plt\nplt.figure(figsize=(10, 10))\nplt.plot([1, 2])\n"
    res = R.render_code_panel(code, 40, 30, {}, tmp_path, python=PY)
    assert res.ok, res.log
    w, h = mediabox_mm(res.pdf_path)
    assert w == pytest.approx(40, abs=0.1) and h == pytest.approx(30, abs=0.1)


def test_render_namespace_and_workdir(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "v.txt").write_text("3")
    code = ("import matplotlib.pyplot as plt\nv = float(open('v.txt').read())\n"
            "assert abs(FIG_WIDTH_MM - 60) < 1e-9 and abs(FIG_SIZE[0] - 60/25.4) < 1e-9\n"
            "plt.figure(figsize=FIG_SIZE); plt.plot([0, v])\n")
    res = R.render_code_panel(code, 60, 40, {}, tmp_path / "out", python=PY, workdir=str(data))
    assert res.ok, res.log


def test_render_error_message(tmp_path):
    res = R.render_code_panel("import matplotlib.pyplot as plt\nplt.plot(x)\n", 40, 30, {}, tmp_path, python=PY)
    assert not res.ok
    assert res.error == "NameError: name 'x' is not defined"
    assert "Traceback" in res.log


def test_render_no_figure(tmp_path):
    res = R.render_code_panel("y = 1\n", 40, 30, {}, tmp_path, python=PY)
    assert not res.ok and "did not create a figure" in res.error


def test_render_timeout_and_missing_python(tmp_path):
    res = R.render_code_panel("import time\ntime.sleep(30)\n", 40, 30, {}, tmp_path, python=PY, timeout=2)
    assert not res.ok and res.error.startswith("Timed out")
    res2 = R.render_code_panel(CODE, 40, 30, {}, tmp_path, python="/nope/python")
    assert not res2.ok and res2.error == "Python not found: /nope/python"


def test_render_bad_rc_key_ignored(tmp_path):
    rc = dict(rcparams("LaTeX: Computer Modern", 9))
    rc["font.sans-serif"] = ["NoSuchFont123"]
    res = R.render_code_panel(CODE, 40, 30, rc, tmp_path, python=PY)
    assert res.ok, res.log


def test_runner_is_standalone():
    src = (Path(R.__file__).parent / "runner.py").read_text()
    assert "figstudio" not in src.replace("Figure Studio", "")


def test_default_python():
    p = R.default_python()
    assert Path(p).exists()


@pytest.fixture
def panel_pdf(tmp_path):
    res = R.render_code_panel(CODE, 70, 50, rcparams("Word: Arial", 8), tmp_path / "p", python=PY)
    assert res.ok, res.log
    return res.pdf_path


def test_compose_pdf(tmp_path, panel_pdf):
    img = tmp_path / "img.png"
    Image.new("RGBA", (400, 200), (255, 0, 0, 128)).save(img)
    out = C.compose_pdf(tmp_path / "fig.pdf", 150, 60,
                        [C.Placement(Rect(0, 0, 70, 50), panel_pdf, "a)"),
                         C.Placement(Rect(75, 0, 75, 60), img, "b)"),
                         ], LabelStyle(), rcparams("Word: Arial", 8))
    assert out == tmp_path / "fig.pdf"
    r = PdfReader(str(out))
    assert len(r.pages) == 1
    w, h = mediabox_mm(out)
    assert w == pytest.approx(150, abs=0.1) and h == pytest.approx(60, abs=0.1)
    text = r.pages[0].extract_text()
    assert "a)" in text and "b)" in text and "x" in text  # vector text from the panel survives


def test_compose_contain_not_stretched(tmp_path):
    img = tmp_path / "wide.png"
    Image.new("RGB", (400, 100), (0, 0, 0)).save(img)  # 4:1 black
    out = C.compose_pdf(tmp_path / "f.pdf", 100, 100, [C.Placement(Rect(0, 0, 100, 100), img, None)],
                        LabelStyle(), {})
    png = C.export_raster(out, tmp_path / "f.png", dpi=100)
    im = Image.open(png).convert("RGB")
    W, H = im.size
    assert W == pytest.approx(394, abs=1) and H == pytest.approx(394, abs=1)
    # contain: image 100 x 25 mm centred vertically -> top & bottom white, centre black
    assert im.getpixel((W // 2, 5)) == (255, 255, 255)
    assert im.getpixel((W // 2, H // 2))[0] < 30
    assert im.getpixel((W // 2, H - 5)) == (255, 255, 255)
    # black band height ~ 25 mm
    col = [im.getpixel((W // 2, y))[0] < 128 for y in range(H)]
    assert sum(col) == pytest.approx(25 / 25.4 * 100, abs=3)


def test_compose_pdf_source_contained(tmp_path, panel_pdf):
    # 70x50 pdf into a 35x50 rect -> scaled by 0.5, still vector text
    out = C.compose_pdf(tmp_path / "g.pdf", 35, 50, [C.Placement(Rect(0, 0, 35, 50), panel_pdf, None)],
                        LabelStyle(), {})
    assert "x" in PdfReader(str(out)).pages[0].extract_text()


def test_export_tiff_dpi(tmp_path, panel_pdf):
    out = C.compose_pdf(tmp_path / "h.pdf", 70, 50, [C.Placement(Rect(0, 0, 70, 50), panel_pdf, "a)")],
                        LabelStyle(), rcparams("Word: Arial", 8))
    tif = C.export_raster(out, tmp_path / "h.tiff", dpi=300)
    im = Image.open(tif)
    assert im.format == "TIFF" and im.mode == "RGB"
    assert im.size[0] == pytest.approx(round(70 / 25.4 * 300), abs=1)
    assert round(im.info["dpi"][0]) == 300
    assert im.info.get("compression") == "tiff_lzw"


def test_latex_snippet():
    s = C.latex_snippet("My Figure.pdf", "Journal single column (85 mm)")
    assert s.splitlines() == ["\\begin{figure}[htbp]", "  \\centering",
                              "  \\includegraphics[width=\\columnwidth]{My Figure.pdf}",
                              "  \\caption{Caption.}", "  \\label{fig:my-figure}", "\\end{figure}"]
    assert "\\textwidth" in C.latex_snippet("a.pdf", "Thesis (A4 text width, 160 mm)")
    assert "\\textwidth" in C.latex_snippet("a.pdf", None)
