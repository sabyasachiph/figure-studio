import pytest
from figstudio import styles as S


def test_page_presets():
    assert list(S.PAGE_PRESETS.items()) == [
        ("Thesis (A4 text width, 160 mm)", 160.0), ("Journal single column (85 mm)", 85.0),
        ("Journal 1.5 column (120 mm)", 120.0), ("Journal double column (180 mm)", 180.0)]


@pytest.mark.parametrize("preset", S.FONT_PRESETS)
def test_rcparams_common(preset):
    rc = S.rcparams(preset, 8)
    assert rc["font.size"] == 8 and rc["axes.labelsize"] == 8 and rc["xtick.labelsize"] == 7
    assert rc["legend.fontsize"] == 7 and rc["pdf.fonttype"] == 42
    assert rc["figure.constrained_layout.use"] is True
    import matplotlib
    # every key must be a valid rcParam
    for k in rc:
        assert k in matplotlib.rcParams, k


def test_rcparams_fonts():
    assert S.rcparams("Word: Arial", 8)["font.sans-serif"][0] == "Arial"
    assert S.rcparams("Word: Times New Roman", 8)["font.family"] == "serif"
    cm = S.rcparams("LaTeX: Computer Modern", 9)
    assert cm["mathtext.fontset"] == "cm" and cm["font.serif"][0] == "cmr10"
    with pytest.raises(ValueError):
        S.rcparams("Comic", 8)


@pytest.mark.parametrize("i,fmt,out", [(0, "a)", "a)"), (1, "(a)", "(b)"), (2, "a", "c"), (3, "A", "D"),
                                       (4, "(A)", "(E)"), (5, "A)", "F)"), (25, "a", "z"), (26, "a", "aa"),
                                       (27, "A)", "AB)"), (51, "a", "az"), (52, "a", "ba")])
def test_label_text(i, fmt, out):
    assert S.label_text(i, fmt) == out


def test_label_text_errors():
    with pytest.raises(ValueError):
        S.label_text(0, "1.")
    with pytest.raises(ValueError):
        S.label_text(-1, "a)")


def test_label_style_roundtrip():
    s = S.LabelStyle(fmt="(A)", bold=False, size_pt=12, offset_mm=(2.0, 0.5))
    d = s.to_dict()
    assert d["offset_mm"] == [2.0, 0.5]
    assert S.LabelStyle.from_dict(d) == s
    assert S.LabelStyle.from_dict({}) == S.LabelStyle()
    assert S.LABEL_FORMATS == ("a)", "(a)", "a", "A", "(A)", "A)")
