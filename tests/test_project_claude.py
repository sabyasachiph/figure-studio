import os
import stat
import zipfile

import numpy as np
import pytest

from figstudio import project as P
from figstudio import claude_assist as A
from figstudio import layout as L
from figstudio.styles import LabelStyle


# ---------------------------------------------------------------- project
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


# ---------------------------------------------------------------- claude assist
def test_extract_code():
    assert A.extract_code("Sure!\n```python\nx = 1\n```\nbye") == "x = 1"
    assert A.extract_code("```py\ny=2\n```") == "y=2"
    assert A.extract_code("```\nz=3\n```") == "z=3"
    assert A.extract_code("  plain = 1  \n") == "plain = 1"


def test_data_preview(tmp_path):
    csv = tmp_path / "d.csv"
    csv.write_text("\n".join(f"{i},{i*i}" for i in range(20)))
    s = A.data_preview(str(csv), max_lines=3)
    assert s.splitlines() == ["File: d.csv", "0,0", "1,1", "2,4"]
    npy = tmp_path / "a.npy"
    np.save(npy, np.zeros((3, 4)))
    assert "shape (3, 4)" in A.data_preview(str(npy))
    b = tmp_path / "x.bin"
    b.write_bytes(b"1234")
    assert A.data_preview(str(b)) == "File: x.bin (binary, 4 bytes)"
    assert A.data_preview("/no/file.csv") == "File not found: /no/file.csv"


def test_build_prompt():
    p = A.build_prompt("plot y vs x", "old = 1", 70, 50, "Word: Arial", [], error="ValueError: bad",
                       preview_png="/tmp/p.png")
    for s in ["plot y vs x", "old = 1", "70", "50", "ValueError: bad", "/tmp/p.png", "```python"]:
        assert s in p
    assert "savefig" in p and "show" in p


def fake_claude(tmp_path, body):
    f = tmp_path / "claude"
    f.write_text("#!/bin/sh\n" + body)
    f.chmod(f.stat().st_mode | stat.S_IEXEC)
    return str(f)


def test_ask_claude_success(tmp_path):
    c = fake_claude(tmp_path, 'echo "$@" > "%s/args"\nprintf "Here\\n\\140\\140\\140python\\nx=1\\n\\140\\140\\140\\n"\n' % tmp_path)
    assert A.ask_claude("hello", claude=c) == "x=1"
    args = (tmp_path / "args").read_text()
    assert "-p hello" in args and "--tools Read" in args and "--no-session-persistence" in args


def test_ask_claude_errors(tmp_path):
    with pytest.raises(RuntimeError, match="not found"):
        A.ask_claude("x", claude=str(tmp_path / "none"))
    bad = fake_claude(tmp_path, 'echo "boom happened" >&2\nexit 3\n')
    with pytest.raises(RuntimeError, match="Claude Code failed: boom happened"):
        A.ask_claude("x", claude=bad)
    slow = fake_claude(tmp_path, "sleep 10\n")
    with pytest.raises(RuntimeError, match="did not answer within"):
        A.ask_claude("x", claude=slow, timeout=1)


def test_find_claude():
    c = A.find_claude()
    assert c is None or os.path.exists(c)
