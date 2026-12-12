import copy
import pytest
from figstudio import layout as L
from figstudio.layout import Leaf, Rect


def close(a, b, tol=1e-6):
    return abs(a - b) <= tol


def grid22():
    return L.TEMPLATES["2 × 2"]()


def test_make_split_normalises_and_validates():
    s = L.make_split("h", [Leaf("a"), Leaf("b")], [2, 6])
    assert close(s.ratios[0], 0.25) and close(s.ratios[1], 0.75)
    assert L.make_split("v", [Leaf("a"), Leaf("b"), Leaf("c")]).ratios == pytest.approx([1 / 3] * 3)
    with pytest.raises(ValueError):
        L.make_split("x", [Leaf("a"), Leaf("b")])
    with pytest.raises(ValueError):
        L.make_split("h", [Leaf("a")])


def test_panel_ids_order():
    assert L.panel_ids(None) == []
    assert L.panel_ids(grid22()) == ["p1", "p2", "p3", "p4"]


def test_compute_rects_gap_and_edges():
    tree = L.make_split("h", [Leaf("a"), Leaf("b")])
    r = L.compute_rects(tree, 100, 50, 4)
    assert close(r["a"].x, 0) and close(r["a"].y, 0) and close(r["a"].w, 48) and close(r["a"].h, 50)
    assert close(r["b"].x, 52) and close(r["b"].w, 48) and close(r["b"].h, 50) and close(r["b"].y, 0)
    assert L.compute_rects(None, 10, 10, 1) == {}
    g = L.compute_rects(grid22(), 160, 100, 3)
    assert close(g["p4"].x, 81.5) and close(g["p4"].y, 51.5)
    assert close(g["p4"].x + g["p4"].w, 160) and close(g["p4"].y + g["p4"].h, 100)


def test_compute_rects_ratios():
    tree = L.make_split("v", [Leaf("a"), Leaf("b")], [0.6, 0.4])
    r = L.compute_rects(tree, 100, 102, 2)
    assert close(r["a"].h, 60) and close(r["b"].y, 62) and close(r["b"].h, 40)


def test_swap_does_not_mutate():
    t = grid22()
    before = L.to_dict(t)
    s = L.swap(t, "p1", "p4")
    assert L.to_dict(t) == before
    assert L.panel_ids(s) == ["p4", "p2", "p3", "p1"]
    with pytest.raises(KeyError):
        L.swap(t, "p1", "zz")


def test_remove_collapses():
    t = L.make_split("h", [Leaf("a"), Leaf("b"), Leaf("c")], [0.5, 0.25, 0.25])
    r = L.remove(t, "a")
    assert L.panel_ids(r) == ["b", "c"] and r.ratios == pytest.approx([0.5, 0.5])
    r2 = L.remove(L.make_split("h", [Leaf("a"), Leaf("b")]), "a")
    assert isinstance(r2, Leaf) and r2.panel_id == "b"
    assert L.remove(Leaf("a"), "a") is None
    nested = L.TEMPLATES["Big left + 2 right"]()
    r3 = L.remove(nested, "p2")
    assert L.to_dict(r3) == {"dir": "h", "children": [{"leaf": "p1"}, {"leaf": "p3"}], "ratios": pytest.approx([0.6, 0.4])}
    with pytest.raises(KeyError):
        L.remove(t, "zz")


def test_move_into_same_direction_parent():
    t = L.make_split("h", [Leaf("a"), Leaf("b")])
    v = L.make_split("v", [t, Leaf("c")])
    m = L.move(v, "c", "b", "left")
    d = L.to_dict(m)
    # c removed from v -> root becomes the h split, then inserted before b, b's half split
    assert d["dir"] == "h"
    assert [c["leaf"] for c in d["children"]] == ["a", "c", "b"]
    assert d["ratios"] == pytest.approx([0.5, 0.25, 0.25])


def test_move_creates_split():
    t = L.make_split("h", [Leaf("a"), Leaf("b"), Leaf("c")])
    m = L.move(t, "a", "c", "bottom")
    d = L.to_dict(m)
    assert d["dir"] == "h"
    assert d["children"][0] == {"leaf": "b"}
    assert d["children"][1]["dir"] == "v"
    assert [c["leaf"] for c in d["children"][1]["children"]] == ["c", "a"]
    assert d["children"][1]["ratios"] == pytest.approx([0.5, 0.5])
    m2 = L.move(t, "a", "c", "top")
    assert [c["leaf"] for c in L.to_dict(m2)["children"][1]["children"]] == ["a", "c"]
    assert L.to_dict(t) == L.to_dict(L.make_split("h", [Leaf("a"), Leaf("b"), Leaf("c")]))
    with pytest.raises(ValueError):
        L.move(t, "a", "b", "middle")
    with pytest.raises(KeyError):
        L.move(t, "a", "zz", "left")


def test_move_onto_itself_is_copy():
    t = grid22()
    assert L.to_dict(L.move(t, "p1", "p1", "left")) == L.to_dict(t)


def test_add_panel():
    t = L.add_panel(None, "a", 160, 100)
    assert isinstance(t, Leaf)
    t = L.add_panel(t, "b", 160, 100)  # wide page -> h split
    assert L.to_dict(t)["dir"] == "h"
    t = L.add_panel(t, "c", 160, 100)  # a is 80x100 (largest, first) -> split v
    d = L.to_dict(t)
    assert d["children"][0]["dir"] == "v"
    assert L.panel_ids(t) == ["a", "c", "b"]
    with pytest.raises(ValueError):
        L.add_panel(t, "a", 160, 100)


def test_dividers_and_drag():
    t = L.make_split("h", [Leaf("a"), Leaf("b")])
    ds = L.dividers(t, 100, 50, 4)
    assert len(ds) == 1
    d = ds[0]
    assert d.path == () and d.index == 0 and d.direction == "h"
    assert close(d.rect.x, 48) and close(d.rect.w, 4) and close(d.rect.h, 50)
    t2 = L.drag_divider(t, (), 0, 10, 100, 50, 4)
    r = L.compute_rects(t2, 100, 50, 4)
    assert close(r["a"].w, 58) and close(r["b"].w, 38)
    assert L.compute_rects(t, 100, 50, 4)["a"].w == pytest.approx(48)  # not mutated
    t3 = L.drag_divider(t, (), 0, 1000, 100, 50, 4, min_mm=5)
    assert L.compute_rects(t3, 100, 50, 4)["b"].w == pytest.approx(5)
    g = grid22()
    assert len(L.dividers(g, 160, 100, 3)) == 3
    paths = sorted((d.path, d.index, d.direction) for d in L.dividers(g, 160, 100, 3))
    assert paths == [((), 0, "v"), ((0,), 0, "h"), ((1,), 0, "h")]


def test_reading_order():
    rects = {"x": Rect(50, 0.5, 10, 10), "y": Rect(0, 0, 10, 10), "z": Rect(0, 20, 10, 10)}
    assert L.reading_order(rects) == ["y", "x", "z"]
    big = L.compute_rects(L.TEMPLATES["Big left + 2 right"](), 160, 100, 3)
    assert L.reading_order(big) == ["p1", "p2", "p3"]


@pytest.mark.parametrize("name,n", [("1 × 1", 1), ("1 × 2", 2), ("1 × 3", 3), ("2 × 1", 2), ("3 × 1", 3),
                                    ("2 × 2", 4), ("2 × 3", 6), ("3 × 2", 6), ("Big left + 2 right", 3),
                                    ("Big top + 2 bottom", 3), ("Big top + 3 bottom", 4), ("2 top + wide bottom", 3)])
def test_templates(name, n):
    t = L.TEMPLATES[name]()
    ids = L.panel_ids(t)
    assert ids == [f"p{i}" for i in range(1, n + 1)]
    rects = L.compute_rects(t, 160, 100, 3)
    assert L.reading_order(rects) == ids


def test_template_names_exact():
    assert list(L.TEMPLATES) == ["1 × 1", "1 × 2", "1 × 3", "2 × 1", "3 × 1", "2 × 2", "2 × 3", "3 × 2",
                                 "Big left + 2 right", "Big top + 2 bottom", "Big top + 3 bottom", "2 top + wide bottom"]
    assert L.to_dict(L.TEMPLATES["1 × 2"]())["dir"] == "h"
    assert L.to_dict(L.TEMPLATES["2 × 1"]())["dir"] == "v"


def test_apply_template():
    tree, new = L.apply_template("2 × 2", ["a", "b"])
    assert L.panel_ids(tree)[:2] == ["a", "b"] and len(new) == 2
    assert set(new).isdisjoint({"a", "b"}) and len(set(L.panel_ids(tree))) == 4
    tree2, new2 = L.apply_template("1 × 2", ["p2", "x", "y"])
    assert new2 == [] and sorted(L.panel_ids(tree2)) == ["p2", "x", "y"]
    tree3, new3 = L.apply_template("1 × 3", ["p2"])
    assert L.panel_ids(tree3)[0] == "p2" and "p2" not in new3 and len(new3) == 2


def test_dict_roundtrip():
    for name, f in L.TEMPLATES.items():
        t = f()
        assert L.to_dict(L.from_dict(L.to_dict(t))) == L.to_dict(t)
    assert L.to_dict(None) is None and L.from_dict(None) is None
