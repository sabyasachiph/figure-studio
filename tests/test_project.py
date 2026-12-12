import os
import zipfile

import pytest

from figstudio import project as P
from figstudio import layout as L
from figstudio.styles import LabelStyle


def test_new_project():
    p = P.new_project("2 × 2")
    assert L.panel_ids(p.layout) == ["p1", "p2", "p3", "p4"]
    assert set(p.panels) == {"p1", "p2", "p3", "p4"}
    assert all(x.kind == "empty" for x in p.panels.values())
    assert P.new_project().width_mm == 160.0


def test_labels_for():
    p = P.new_project("1 × 3")
    p.layout = L.swap(p.layout, "p1", "p3")  # reading order now p3, p2, p1
    assert P.labels_for(p) == {"p3": "a)", "p2": "b)", "p1": "c)"}
    p.panels["p2"].hide_label = True
    assert P.labels_for(p) == {"p3": "a)", "p2": None, "p1": "b)"}
    p.panels["p3"].label_override = "(i)"
    assert P.labels_for(p) == {"p3": "(i)", "p2": None, "p1": "b)"}
    p.label_style = LabelStyle(fmt="(A)")
    assert P.labels_for(p)["p1"] == "(B)"


def test_save_load_roundtrip(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "photo.png").write_bytes(b"\x89PNGfake")
    p = P.new_project("1 × 2")
    p.panels["p1"] = P.Panel(kind="code", code="print('hi')\n")
    p.panels["p2"] = P.Panel(kind="image", image_name="photo.png", label_override="x")
    p.font_preset = "LaTeX: Computer Modern"
    p.label_style = LabelStyle(fmt="A", bold=False, size_pt=11, offset_mm=(2, 3))
    p.data_dir = "/some/where"
    f = tmp_path / "fig.figstudio"
    P.save_project(p, f, assets)
    with zipfile.ZipFile(f) as z:
        names = set(z.namelist())
    assert {"project.json", "code/p1.py", "assets/photo.png"} <= names
    out_assets = tmp_path / "out_assets"
    q = P.load_project(f, out_assets)
    assert q.panels["p1"].code == "print('hi')\n" and q.panels["p1"].kind == "code"
    assert q.panels["p2"].image_name == "photo.png" and q.panels["p2"].label_override == "x"
    assert (out_assets / "photo.png").read_bytes() == b"\x89PNGfake"
    assert q.font_preset == "LaTeX: Computer Modern" and q.label_style == p.label_style
    assert L.to_dict(q.layout) == L.to_dict(p.layout) and q.data_dir == "/some/where"
    assert not [x for x in os.listdir(tmp_path) if x.endswith(".tmp")]


def test_load_bad_file(tmp_path):
    f = tmp_path / "bad.figstudio"
    f.write_text("nope")
    with pytest.raises(ValueError, match="Not a Figure Studio file"):
        P.load_project(f, tmp_path / "a")


