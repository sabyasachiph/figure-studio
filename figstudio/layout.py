"""Split-tree layouts in millimetres, measured from the page's top left."""
from __future__ import annotations

from collections.abc import Callable, Iterator
from copy import deepcopy
from dataclasses import dataclass
from math import isclose, isfinite, nextafter


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float


@dataclass
class Leaf:
    panel_id: str


def _normalise(ratios: list[float]) -> list[float]:
    """Convert positive weights to fractions of the available space."""
    total = sum(ratios)
    if not isfinite(total) or total <= 0:
        raise ValueError("Split ratios must be finite and positive")
    # Preserve saved ratios when the difference from one is just roundoff.
    if isclose(total, 1.0, rel_tol=1e-15):
        total = 1.0
    shares = [r / total for r in ratios]
    if any(share <= 0 for share in shares):
        raise ValueError("Split ratios must be finite and positive")
    return shares


@dataclass
class Split:
    direction: str
    children: list[Node]
    ratios: list[float]

    def __post_init__(self) -> None:
        if self.direction not in ("h", "v"):
            raise ValueError(f"Unknown split direction: {self.direction!r}")
        if len(self.children) < 2:
            raise ValueError("A split needs at least two children")
        if len(self.ratios) != len(self.children):
            raise ValueError("A split needs one ratio per child")
        self.ratios = _normalise(self.ratios)


Node = Leaf | Split


@dataclass(frozen=True)
class Divider:
    """Gap after child index in the split at path."""

    path: tuple[int, ...]
    index: int
    direction: str
    rect: Rect


def make_split(direction: str, children: list, ratios: list[float] | None = None) -> Split:
    """Build an independent split, with equal shares by default."""
    if ratios is None:
        ratios = [1.0] * len(children)
    return Split(direction, deepcopy(children), ratios)


def _leaves(
    node: Node | None, path: tuple[int, ...] = ()
) -> Iterator[tuple[Leaf, tuple[int, ...]]]:
    """Yield leaves and their paths in depth-first order."""
    if isinstance(node, Leaf):
        yield node, path
    elif isinstance(node, Split):
        for i, child in enumerate(node.children):
            yield from _leaves(child, path + (i,))


def panel_ids(node: Node | None) -> list[str]:
    """List panel IDs from left to right and top to bottom within each split."""
    return [leaf.panel_id for leaf, _ in _leaves(node)]


def _path_to(node: Node | None, panel_id: str) -> tuple[int, ...]:
    for leaf, path in _leaves(node):
        if leaf.panel_id == panel_id:
            return path
    raise KeyError(panel_id)


def _split_path(node: Node, path: tuple[int, ...]) -> list[Split]:
    """Return all splits from the root through the requested split."""
    splits = []
    for i in path:
        if not isinstance(node, Split) or not 0 <= i < len(node.children):
            raise IndexError(path)
        splits.append(node)
        node = node.children[i]
    if not isinstance(node, Split):
        raise ValueError("Path must point to a split")
    splits.append(node)
    return splits


def _replace(root: Node, path: tuple[int, ...], replacement: Node) -> Node:
    """Replace a subtree in an already copied tree, including its root."""
    if not path:
        return replacement
    parent = _split_path(root, path[:-1])[-1]
    parent.children[path[-1]] = replacement
    return root


def _available(split: Split, rect: Rect, gap: float) -> float:
    length = rect.w if split.direction == "h" else rect.h
    return length - gap * (len(split.children) - 1)


def _child_rects(split: Split, rect: Rect, gap: float) -> list[Rect]:
    """Partition a split's rectangle along its axis, leaving gaps inside."""
    available = _available(split, rect, gap)
    x, y = rect.x, rect.y
    result = []
    for ratio in split.ratios:
        size = available * ratio
        if split.direction == "h":
            result.append(Rect(x, y, size, rect.h))
            x += size + gap
        else:
            result.append(Rect(x, y, rect.w, size))
            y += size + gap
    return result


def _layout(
    node: Node | None, width: float, height: float, gap: float
) -> tuple[dict[str, Rect], list[Divider]]:
    """Measure panels and their intervening gaps in the same traversal."""
    panels = {}
    boundaries = []

    def visit(current: Node, rect: Rect, path: tuple[int, ...]) -> None:
        if isinstance(current, Leaf):
            panels[current.panel_id] = rect
            return
        boxes = _child_rects(current, rect, gap)
        for i, box in enumerate(boxes):
            visit(current.children[i], box, path + (i,))
            if i == len(boxes) - 1:
                continue
            if current.direction == "h":
                strip = Rect(box.x + box.w, box.y, gap, box.h)
            else:
                strip = Rect(box.x, box.y + box.h, box.w, gap)
            boundaries.append(Divider(path, i, current.direction, strip))

    if node is not None:
        visit(node, Rect(0, 0, width, height), ())
    return panels, boundaries


def compute_rects(
    node: Node | None, width: float, height: float, gap: float
) -> dict[str, Rect]:
    """Return each panel's page rectangle in depth-first order."""
    return _layout(node, width, height, gap)[0]


def swap(node: Node, a: str, b: str) -> Node:
    """Exchange two panel IDs without changing their slots."""
    root = deepcopy(node)
    leaves = {leaf.panel_id: leaf for leaf, _ in _leaves(root)}
    first, second = leaves[a], leaves[b]
    first.panel_id, second.panel_id = b, a
    return root


def remove(node: Node, panel_id: str) -> Node | None:
    """Drop a panel and collapse its parent if only one child remains."""
    root = deepcopy(node)
    path = _path_to(root, panel_id)
    if not path:
        return None
    parent = _split_path(root, path[:-1])[-1]
    del parent.children[path[-1]]
    del parent.ratios[path[-1]]
    if len(parent.children) == 1:
        return _replace(root, path[:-1], parent.children[0])
    parent.ratios = _normalise(parent.ratios)
    return root


def move(node: Node, panel_id: str, target_id: str, side: str) -> Node:
    """Move a panel to the specified edge of another panel."""
    if side not in ("left", "right", "top", "bottom"):
        raise ValueError(f"Unknown side: {side!r}")
    if panel_id == target_id:
        _path_to(node, panel_id)
        return deepcopy(node)

    root = remove(node, panel_id)
    if root is None:
        raise KeyError(target_id)
    path = _path_to(root, target_id)
    direction = "h" if side in ("left", "right") else "v"
    before = side in ("left", "top")
    parent = _split_path(root, path[:-1])[-1] if path else None
    if parent is not None and parent.direction == direction:
        index = path[-1]
        half = parent.ratios[index] / 2
        parent.ratios[index:index + 1] = [half, half]
        parent.children.insert(index if before else index + 1, Leaf(panel_id))
        return root

    pair = [Leaf(panel_id), Leaf(target_id)]
    if not before:
        pair.reverse()
    return _replace(root, path, make_split(direction, pair))


def add_panel(node: Node | None, panel_id: str, width: float, height: float) -> Node:
    """Bisect the largest panel along its longer dimension."""
    if node is None:
        return Leaf(panel_id)
    root = deepcopy(node)
    rects = compute_rects(root, width, height, 0)
    if panel_id in rects:
        raise ValueError(f"Panel already exists: {panel_id!r}")
    target = max(rects, key=lambda key: rects[key].w * rects[key].h)
    rect = rects[target]
    direction = "h" if rect.w >= rect.h else "v"
    pair = make_split(direction, [Leaf(target), Leaf(panel_id)])
    return _replace(root, _path_to(root, target), pair)


def dividers(node: Node | None, width: float, height: float, gap: float) -> list[Divider]:
    """Return the draggable boundaries of every split."""
    return _layout(node, width, height, gap)[1]


def drag_divider(
    node: Node, path: tuple[int, ...], index: int, delta_mm: float,
    width: float, height: float, gap: float, min_mm: float = 5.0,
) -> Node:
    """Transfer space between neighbours, keeping their combined share fixed."""
    root = deepcopy(node)
    *ancestors, split = _split_path(root, path)
    if not 0 <= index < len(split.children) - 1:
        raise IndexError(index)

    rect = Rect(0, 0, width, height)
    for parent, i in zip(ancestors, path):
        rect = _child_rects(parent, rect, gap)[i]
    available = _available(split, rect, gap)
    if available <= 0:
        raise ValueError("No space left between gaps")

    first, second = split.ratios[index:index + 2]
    combined = first + second
    # If both minimum sizes cannot fit, share the remaining space equally.
    minimum = min(max(nextafter(0.0, 1.0), min_mm / available), combined / 2)
    adjusted = first + delta_mm / available
    if adjusted <= minimum:
        pair = [minimum, combined - minimum]
    elif adjusted >= combined - minimum:
        pair = [combined - minimum, minimum]
    else:
        pair = [adjusted, combined - adjusted]
    split.ratios[index:index + 2] = pair
    return root


def reading_order(rects: dict[str, Rect], tol: float = 2.0) -> list[str]:
    """Group by distance from each row's top edge, then sort by x."""
    rows: list[list[str]] = []
    for key in sorted(rects, key=lambda k: rects[k].y):
        if not rows or rects[key].y - row_top > tol:
            row_top = rects[key].y
            rows.append([])
        rows[-1].append(key)
    return [key for row in rows for key in sorted(row, key=lambda k: rects[k].x)]


def _grid(rows: int, columns: int) -> Node:
    """Build a row-major grid without single-child splits."""
    bands = []
    for row in range(rows):
        cells = [Leaf(f"p{row * columns + col + 1}") for col in range(columns)]
        bands.append(cells[0] if columns == 1 else make_split("h", cells))
    return bands[0] if rows == 1 else make_split("v", bands)


TEMPLATES: dict[str, Callable[[], Node]] = {
    "1 × 1": lambda: _grid(1, 1),
    "1 × 2": lambda: _grid(1, 2),
    "1 × 3": lambda: _grid(1, 3),
    "2 × 1": lambda: _grid(2, 1),
    "3 × 1": lambda: _grid(3, 1),
    "2 × 2": lambda: _grid(2, 2),
    "2 × 3": lambda: _grid(2, 3),
    "3 × 2": lambda: _grid(3, 2),
    "Big left + 2 right": lambda: make_split(
        "h", [Leaf("p1"), make_split("v", [Leaf("p2"), Leaf("p3")])], [0.6, 0.4]
    ),
    "Big top + 2 bottom": lambda: make_split(
        "v", [Leaf("p1"), make_split("h", [Leaf("p2"), Leaf("p3")])], [0.6, 0.4]
    ),
    "Big top + 3 bottom": lambda: make_split(
        "v", [Leaf("p1"), make_split("h", [Leaf("p2"), Leaf("p3"), Leaf("p4")])],
        [0.6, 0.4],
    ),
    "2 top + wide bottom": lambda: make_split("v", [_grid(1, 2), Leaf("p3")]),
}


def apply_template(name: str, panel_ids_in_order: list[str]) -> tuple[Node, list[str]]:
    """Fill template slots, generating missing IDs and retaining extra panels."""
    root = TEMPLATES[name]()
    slots = [leaf for leaf, _ in _leaves(root)]
    used = set(panel_ids_in_order)
    new_ids = []
    number = 1
    for i, slot in enumerate(slots):
        if i < len(panel_ids_in_order):
            slot.panel_id = panel_ids_in_order[i]
        else:
            while f"p{number}" in used:
                number += 1
            slot.panel_id = f"p{number}"
            new_ids.append(slot.panel_id)
            number += 1
    for panel_id in panel_ids_in_order[len(slots):]:
        root = add_panel(root, panel_id, 160, 120)
    return root, new_ids


def to_dict(node: Node | None) -> dict | None:
    """Encode a tree as independent JSON-compatible values."""
    if node is None:
        return None
    if isinstance(node, Leaf):
        return {"leaf": node.panel_id}
    return {
        "dir": node.direction,
        "children": [to_dict(child) for child in node.children],
        "ratios": node.ratios.copy(),
    }


def from_dict(d: dict | None) -> Node | None:
    """Rebuild a layout from its saved representation."""
    if d is None:
        return None
    if "leaf" in d:
        return Leaf(d["leaf"])
    children = []
    for child in d["children"]:
        subtree = from_dict(child)
        if subtree is None:
            raise ValueError("A split cannot contain an empty subtree")
        children.append(subtree)
    return Split(d["dir"], children, d["ratios"])
