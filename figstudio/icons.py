"""Scientific icon library: a strict SVG subset parsed into paths that both the canvas (Qt) and the export (matplotlib) draw.

All icons are original drawings for Figure Studio, public domain (CC0). Authoring rules: docs/specs/ICONS.md.
"""
from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

import numpy as np
from matplotlib.path import Path as MplPath

ICON_ROOT = Path(__file__).resolve().parent / "resources" / "icons"

CATEGORIES: dict[str, str] = {
    "optics": "Optics",
    "microscopy": "Microscopy",
    "nanoparticles": "Nanoparticles",
    "molecules": "Molecules & surfaces",
}
TONES = ("main", "main-light", "main-lighter", "main-dark", "accent", "accent-light", "accent-dark")

MOVETO, LINETO, CURVE3, CURVE4, CLOSEPOLY = (MplPath.MOVETO, MplPath.LINETO, MplPath.CURVE3, MplPath.CURVE4,
                                             MplPath.CLOSEPOLY)
KAPPA = 0.5522847498


# ---------------------------------------------------------------------------------------------- colours
def _rgb(color: str) -> tuple[int, int, int]:
    c = color.strip().lower()
    if c == "white":
        return 255, 255, 255
    if c == "black":
        return 0, 0, 0
    if re.fullmatch(r"#[0-9a-f]{3}", c):
        return tuple(int(ch * 2, 16) for ch in c[1:])  # type: ignore[return-value]
    if re.fullmatch(r"#[0-9a-f]{6}", c):
        return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
    raise ValueError(f"Unsupported colour {color!r}: use #rgb, #rrggbb, white, black or none.")


def _hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in rgb)


def tone(color: str, name: str) -> str:
    """The colour for one tone of a recolourable part."""
    if name not in TONES:
        raise ValueError(f"Unknown tone {name!r}.")
    r, g, b = _rgb(color)
    if name.endswith("-lighter"):
        return _hex((v + (255 - v) * 0.75 for v in (r, g, b)))
    if name.endswith("-light"):
        return _hex((v + (255 - v) * 0.45 for v in (r, g, b)))
    if name.endswith("-dark"):
        return _hex((v * 0.65 for v in (r, g, b)))
    return _hex((r, g, b))


# ---------------------------------------------------------------------------------------------- data
@dataclass(frozen=True)
class IconInfo:
    id: str
    title: str
    category: str
    keywords: tuple[str, ...]
    main: str | None
    accent: str | None
    width_mm: float
    aspect: float


@dataclass
class Prim:
    vertices: np.ndarray
    codes: np.ndarray
    fill: str | None
    fill_alpha: float
    stroke: str | None
    stroke_alpha: float
    stroke_width: float
    cap: str = "butt"
    join: str = "miter"
    evenodd: bool = False
    fill_tone: str | None = None
    stroke_tone: str | None = None


@dataclass
class IconGraphic:
    width: float
    height: float
    prims: list[Prim] = field(default_factory=list)


# ---------------------------------------------------------------------------------------------- parsing
_ALLOWED = {"svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "title", "desc"}
_SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
_PAINT_ATTRS = {"fill", "stroke", "stroke-width", "opacity", "fill-opacity", "stroke-opacity", "stroke-linecap",
                "stroke-linejoin", "fill-rule", "transform", "class", "id"}
_GEOMETRY = {
    "svg": {"viewBox", "width", "height", "version", "xmlns"},
    "g": set(),
    "path": {"d"},
    "rect": {"x", "y", "width", "height", "rx", "ry"},
    "circle": {"cx", "cy", "r"},
    "ellipse": {"cx", "cy", "rx", "ry"},
    "line": {"x1", "y1", "x2", "y2"},
    "polyline": {"points"},
    "polygon": {"points"},
}
_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _nums(text: str) -> list[float]:
    return [float(v) for v in _NUM.findall(text or "")]


def _matrix(a, b, c, d, e, f) -> np.ndarray:
    return np.array([[a, c, e], [b, d, f], [0.0, 0.0, 1.0]])


def _parse_transform(text: str) -> np.ndarray:
    m = np.eye(3)
    pos = 0
    for match in re.finditer(r"\s*,?\s*([a-zA-Z]+)\s*\(([^)]*)\)", text):
        if match.start() != pos:
            raise ValueError(f"Cannot read transform {text!r}.")
        pos = match.end()
        name, args = match.group(1), _nums(match.group(2))
        if name == "matrix" and len(args) == 6:
            t = _matrix(*args)
        elif name == "translate" and len(args) in (1, 2):
            t = _matrix(1, 0, 0, 1, args[0], args[1] if len(args) == 2 else 0)
        elif name == "scale" and len(args) in (1, 2):
            t = _matrix(args[0], 0, 0, args[1] if len(args) == 2 else args[0], 0, 0)
        elif name == "rotate" and len(args) in (1, 3):
            a = math.radians(args[0])
            t = _matrix(math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0, 0)
            if len(args) == 3:
                cx, cy = args[1], args[2]
                t = _matrix(1, 0, 0, 1, cx, cy) @ t @ _matrix(1, 0, 0, 1, -cx, -cy)
        elif name == "skewX" and len(args) == 1:
            t = _matrix(1, 0, math.tan(math.radians(args[0])), 1, 0, 0)
        elif name == "skewY" and len(args) == 1:
            t = _matrix(1, math.tan(math.radians(args[0])), 0, 1, 0, 0)
        else:
            raise ValueError(f"Unsupported transform {name}({match.group(2)}).")
        m = m @ t
    if text[pos:].strip():
        raise ValueError(f"Cannot read transform {text!r}.")
    return m


def _path_data(d: str) -> tuple[list[tuple[float, float]], list[int]]:
    tokens = re.findall(r"[A-Za-z]|" + _NUM.pattern, d)
    verts: list[tuple[float, float]] = []
    codes: list[int] = []
    i, cmd = 0, None
    cur = start = (0.0, 0.0)
    last_c = last_q = None  # reflected control points for S/T

    def take(n):
        nonlocal i
        vals = tokens[i:i + n]
        if len(vals) < n or any(re.fullmatch(r"[A-Za-z]", v) for v in vals):
            raise ValueError(f"Path data ends early near {' '.join(tokens[max(0, i - 3):i + 3])!r}.")
        i += n
        return [float(v) for v in vals]

    while i < len(tokens):
        if re.fullmatch(r"[A-Za-z]", tokens[i]):
            cmd = tokens[i]
            i += 1
            if cmd not in "MmLlHhVvCcSsQqTtZz":
                raise ValueError(f"Path command {cmd!r} is not allowed (arcs: use cubic Béziers).")
        elif cmd is None:
            raise ValueError("Path data must start with M.")
        rel = cmd.islower()
        ox, oy = cur if rel else (0.0, 0.0)
        c = cmd.upper()
        if c == "Z":
            if codes:
                verts.append(start)
                codes.append(CLOSEPOLY)
            cur = start
            last_c = last_q = None
            continue
        if c == "M":
            x, y = take(2)
            cur = start = (ox + x, oy + y)
            verts.append(cur)
            codes.append(MOVETO)
            cmd = "l" if rel else "L"   # following pairs are line-tos
            last_c = last_q = None
            continue
        if c == "L":
            x, y = take(2)
            cur = (ox + x, oy + y)
            verts.append(cur)
            codes.append(LINETO)
            last_c = last_q = None
        elif c == "H":
            (x,) = take(1)
            cur = ((cur[0] if rel else 0.0) + x, cur[1])
            verts.append(cur)
            codes.append(LINETO)
            last_c = last_q = None
        elif c == "V":
            (y,) = take(1)
            cur = (cur[0], (cur[1] if rel else 0.0) + y)
            verts.append(cur)
            codes.append(LINETO)
            last_c = last_q = None
        elif c in "CS":
            if c == "C":
                x1, y1, x2, y2, x, y = take(6)
                p1 = (ox + x1, oy + y1)
            else:
                x2, y2, x, y = take(4)
                p1 = (2 * cur[0] - last_c[0], 2 * cur[1] - last_c[1]) if last_c else cur
            p2, end = (ox + x2, oy + y2), (ox + x, oy + y)
            verts += [p1, p2, end]
            codes += [CURVE4] * 3
            cur, last_c, last_q = end, p2, None
        elif c in "QT":
            if c == "Q":
                x1, y1, x, y = take(4)
                p1 = (ox + x1, oy + y1)
            else:
                x, y = take(2)
                p1 = (2 * cur[0] - last_q[0], 2 * cur[1] - last_q[1]) if last_q else cur
            end = (ox + x, oy + y)
            verts += [p1, end]
            codes += [CURVE3] * 2
            cur, last_q, last_c = end, p1, None
        if not codes or codes[0] != MOVETO:
            raise ValueError("Path data must start with M.")
    return verts, codes


def _ellipse(cx, cy, rx, ry):
    k = KAPPA
    v = [(cx + rx, cy),
         (cx + rx, cy + ry * k), (cx + rx * k, cy + ry), (cx, cy + ry),
         (cx - rx * k, cy + ry), (cx - rx, cy + ry * k), (cx - rx, cy),
         (cx - rx, cy - ry * k), (cx - rx * k, cy - ry), (cx, cy - ry),
         (cx + rx * k, cy - ry), (cx + rx, cy - ry * k), (cx + rx, cy),
         (cx + rx, cy)]
    return v, [MOVETO] + [CURVE4] * 12 + [CLOSEPOLY]


def _rect(x, y, w, h, rx, ry):
    if w <= 0 or h <= 0:
        return [], []
    rx, ry = min(rx, w / 2), min(ry, h / 2)
    if rx <= 0 or ry <= 0:
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], [MOVETO, LINETO, LINETO, LINETO, CLOSEPOLY]
    k = KAPPA
    v = [(x + rx, y), (x + w - rx, y),
         (x + w - rx + rx * k, y), (x + w, y + ry - ry * k), (x + w, y + ry),
         (x + w, y + h - ry),
         (x + w, y + h - ry + ry * k), (x + w - rx + rx * k, y + h), (x + w - rx, y + h),
         (x + rx, y + h),
         (x + rx - rx * k, y + h), (x, y + h - ry + ry * k), (x, y + h - ry),
         (x, y + ry),
         (x, y + ry - ry * k), (x + rx - rx * k, y), (x + rx, y),
         (x + rx, y)]
    c = [MOVETO, LINETO, CURVE4, CURVE4, CURVE4, LINETO, CURVE4, CURVE4, CURVE4, LINETO,
         CURVE4, CURVE4, CURVE4, LINETO, CURVE4, CURVE4, CURVE4, CLOSEPOLY]
    return v, c


def _geometry(tag: str, el) -> tuple[list, list]:
    def num(name, default=None):
        raw = el.get(name)
        if raw is None:
            if default is None:
                raise ValueError(f"<{tag}> needs {name}.")
            return default
        vals = _nums(raw)
        if len(vals) != 1:
            raise ValueError(f"<{tag}> {name}={raw!r} is not a number.")
        return vals[0]

    if tag == "path":
        return _path_data(el.get("d", ""))
    if tag == "rect":
        rx, ry = el.get("rx"), el.get("ry")
        rxv = num("rx") if rx is not None else (num("ry") if ry is not None else 0.0)
        ryv = num("ry") if ry is not None else rxv
        return _rect(num("x", 0.0), num("y", 0.0), num("width"), num("height"), rxv, ryv)
    if tag == "circle":
        r = num("r")
        return _ellipse(num("cx", 0.0), num("cy", 0.0), r, r)
    if tag == "ellipse":
        return _ellipse(num("cx", 0.0), num("cy", 0.0), num("rx"), num("ry"))
    if tag == "line":
        return [(num("x1", 0.0), num("y1", 0.0)), (num("x2", 0.0), num("y2", 0.0))], [MOVETO, LINETO]
    pts = _nums(el.get("points", ""))
    if len(pts) < 4 or len(pts) % 2:
        raise ValueError(f"<{tag}> points must be pairs of numbers.")
    v = list(zip(pts[0::2], pts[1::2]))
    codes = [MOVETO] + [LINETO] * (len(v) - 1)
    if tag == "polygon":
        v.append(v[0])
        codes.append(CLOSEPOLY)
    return v, codes


def _tokens(cls: str | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for token in (cls or "").split():
        for channel in ("fill", "stroke"):
            if token.startswith(channel + "-"):
                name = token[len(channel) + 1:]
                if name not in TONES:
                    raise ValueError(f"Unknown colour class {token!r}; tones are {', '.join(TONES)}.")
                out[channel] = name
                break
        else:
            raise ValueError(f"Unknown class {token!r}: only fill-<tone> / stroke-<tone> are allowed.")
    return out


def _paint(value: str | None) -> str | None:
    if value is None or value.strip() == "none":
        return None
    return _hex(_rgb(value))


def _choice(value: str, allowed: tuple[str, ...], what: str) -> str:
    if value not in allowed:
        raise ValueError(f"{what}={value!r} is not allowed ({', '.join(allowed)}).")
    return value


def parse_svg(text: str) -> IconGraphic:
    """Parse one icon file. Raises ValueError for anything outside the subset in docs/specs/ICONS.md."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"Not valid SVG/XML: {exc}") from exc
    if _local(root.tag) != "svg":
        raise ValueError("The file must start with <svg>.")
    vb = _nums(root.get("viewBox", ""))
    if len(vb) != 4 or vb[2] <= 0 or vb[3] <= 0:
        raise ValueError("<svg> needs viewBox=\"0 0 W H\".")
    graphic = IconGraphic(vb[2], vb[3])
    base = _matrix(1, 0, 0, 1, -vb[0], -vb[1])
    state = {"fill": "#000000", "stroke": None, "stroke-width": 1.0, "opacity": 1.0, "fill-opacity": 1.0,
             "stroke-opacity": 1.0, "stroke-linecap": "butt", "stroke-linejoin": "miter", "fill-rule": "nonzero",
             "tones": {}}

    def walk(el, matrix, st):
        tag = _local(el.tag)
        if tag not in _ALLOWED:
            raise ValueError(f"<{tag}> is not allowed in icons.")
        if tag in ("title", "desc"):
            return
        for attr in el.attrib:
            name = _local(attr)
            if attr.startswith("{") and name not in ("space",):
                if attr.startswith("{http://www.w3.org/2000/xmlns"):
                    continue
                raise ValueError(f"Attribute {attr!r} is not allowed on <{tag}>.")
            if name not in _PAINT_ATTRS and name not in _GEOMETRY.get(tag, set()):
                raise ValueError(f"Attribute {name!r} is not allowed on <{tag}>.")
        st = dict(st)
        st["tones"] = dict(st["tones"])
        a = el.attrib
        if "fill" in a:
            st["fill"] = _paint(a["fill"])
        if "stroke" in a:
            st["stroke"] = _paint(a["stroke"])
        if "stroke-width" in a:
            st["stroke-width"] = float(_nums(a["stroke-width"])[0])
        for key in ("fill-opacity", "stroke-opacity"):
            if key in a:
                st[key] = float(_nums(a[key])[0])
        if "opacity" in a:
            st["opacity"] = st["opacity"] * float(_nums(a["opacity"])[0])
        if "stroke-linecap" in a:
            st["stroke-linecap"] = _choice(a["stroke-linecap"], ("butt", "round", "square"), "stroke-linecap")
        if "stroke-linejoin" in a:
            st["stroke-linejoin"] = _choice(a["stroke-linejoin"], ("miter", "round", "bevel"), "stroke-linejoin")
        if "fill-rule" in a:
            st["fill-rule"] = _choice(a["fill-rule"], ("nonzero",), "fill-rule (holes: draw the inner outline in the opposite direction)")
        st["tones"].update(_tokens(a.get("class")))
        if "transform" in a:
            matrix = matrix @ _parse_transform(a["transform"])
        if tag in _SHAPES:
            verts, codes = _geometry(tag, el)
            if verts:
                pts = np.asarray(verts, dtype=float)
                pts = (matrix @ np.column_stack([pts, np.ones(len(pts))]).T).T[:, :2]
                scale = math.sqrt(abs(np.linalg.det(matrix[:2, :2])))
                fill = st["fill"] if tag not in ("line", "polyline") else None
                graphic.prims.append(Prim(
                    vertices=pts, codes=np.asarray(codes, dtype=np.uint8),
                    fill=fill, fill_alpha=st["opacity"] * st["fill-opacity"],
                    stroke=st["stroke"], stroke_alpha=st["opacity"] * st["stroke-opacity"],
                    stroke_width=st["stroke-width"] * scale,
                    cap=st["stroke-linecap"], join=st["stroke-linejoin"], evenodd=st["fill-rule"] == "evenodd",
                    fill_tone=st["tones"].get("fill") if fill else None,
                    stroke_tone=st["tones"].get("stroke") if st["stroke"] else None))
            return
        for child in el:
            walk(child, matrix, st)

    for child in root:
        walk(child, base, state)
    root_extra = set(root.attrib) - _GEOMETRY["svg"]
    if any(not k.startswith("{") for k in root_extra):
        raise ValueError(f"Attributes {sorted(root_extra)} are not allowed on <svg>.")
    return graphic


# ---------------------------------------------------------------------------------------------- library
@lru_cache(maxsize=1)
def _library() -> tuple[IconInfo, ...]:
    out: list[IconInfo] = []
    for cat in CATEGORIES:
        index = ICON_ROOT / cat / "index.json"
        if not index.exists():
            continue
        for entry in json.loads(index.read_text(encoding="utf-8")):
            icon_id = f"{cat}/{entry['name']}"
            g = _parsed(icon_id)
            out.append(IconInfo(
                id=icon_id, title=entry["title"], category=cat,
                keywords=tuple(entry.get("keywords", ())),
                main=_paint(entry["main"]) if entry.get("main") else None,
                accent=_paint(entry["accent"]) if entry.get("accent") else None,
                width_mm=float(entry.get("width_mm", 15)), aspect=g.height / g.width))
    return tuple(out)


def library() -> list[IconInfo]:
    return list(_library())


def get(icon_id: str) -> IconInfo:
    for info in _library():
        if info.id == icon_id:
            return info
    raise KeyError(icon_id)


def search(query: str) -> list[IconInfo]:
    words = query.lower().split()
    out = []
    for info in _library():
        hay = " ".join((info.title, info.id, CATEGORIES[info.category], *info.keywords)).lower()
        if all(w in hay for w in words):
            out.append(info)
    return out


@lru_cache(maxsize=256)
def _parsed(icon_id: str) -> IconGraphic:
    if not re.fullmatch(r"[a-z]+/[a-z0-9-]+", icon_id or ""):
        raise KeyError(icon_id)
    path = ICON_ROOT / f"{icon_id}.svg"
    if not path.exists():
        raise KeyError(icon_id)
    return parse_svg(path.read_text(encoding="utf-8"))


def graphic(icon_id: str, main: str | None = None, accent: str | None = None) -> IconGraphic:
    base = _parsed(icon_id)
    prims = []
    for p in base.prims:
        q = replace(p)
        for channel in ("fill", "stroke"):
            name = getattr(p, channel + "_tone")
            if name:
                colour = main if name.startswith("main") else accent
                if colour:
                    setattr(q, channel, tone(colour, name))
        prims.append(q)
    return IconGraphic(base.width, base.height, prims)


# ---------------------------------------------------------------------------------------------- placement
def _viewbox(shape) -> tuple[float, float]:
    try:
        g = _parsed(shape.icon)
        return g.width, g.height
    except KeyError:
        return 100.0, 100.0


def transform(shape) -> np.ndarray:
    vw, vh = _viewbox(shape)
    m = _matrix(shape.w / vw, 0, 0, shape.h / vh, 0, 0)
    if shape.flip:
        m = _matrix(-1, 0, 0, 1, shape.w, 0) @ m
    cx, cy = shape.w / 2, shape.h / 2
    a = math.radians(shape.rotation)
    rot = _matrix(math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0, 0)
    m = _matrix(1, 0, 0, 1, cx, cy) @ rot @ _matrix(1, 0, 0, 1, -cx, -cy) @ m
    return _matrix(1, 0, 0, 1, shape.x, shape.y) @ m


def stroke_scale(shape) -> float:
    vw, vh = _viewbox(shape)
    return math.sqrt(abs(shape.w * shape.h) / (vw * vh))


def page_paths(shape) -> list[tuple[Prim, np.ndarray]]:
    g = graphic(shape.icon, shape.icon_main, shape.icon_accent)
    m = transform(shape)
    out = []
    for p in g.prims:
        pts = (m @ np.column_stack([p.vertices, np.ones(len(p.vertices))]).T).T[:, :2]
        out.append((p, pts))
    return out


# ---------------------------------------------------------------------------------------------- beams and photons
def beam_polygon(shape) -> list[tuple[float, float]]:
    """Corners of a light beam / cone in page mm: start-left, end-left, end-right, start-right."""
    x0, y0, x1, y1 = shape.x, shape.y, shape.x + shape.w, shape.y + shape.h
    length = math.hypot(shape.w, shape.h) or 1.0
    nx, ny = -shape.h / length, shape.w / length
    a, b = shape.beam_start_mm / 2, shape.beam_end_mm / 2
    return [(x0 + nx * a, y0 + ny * a), (x1 + nx * b, y1 + ny * b), (x1 - nx * b, y1 - ny * b), (x0 - nx * a, y0 - ny * a)]


def wave_head_mm(shape) -> float:
    """Arrow-head length in mm (same as an 'arrow' shape: 0.4 x mutation scale)."""
    return 0.4 * (6 + 3 * shape.line_width_pt) / (72 / 25.4)


def wave_points(shape) -> list[tuple[float, float]]:
    """The wiggly line of a photon arrow in page mm, ending where the arrow head starts... plus the tip as last point."""
    length = math.hypot(shape.w, shape.h)
    if length == 0:
        return [(shape.x, shape.y), (shape.x, shape.y)]
    ux, uy = shape.w / length, shape.h / length
    nx, ny = -uy, ux
    head = min(wave_head_mm(shape), length)
    body = max(0.0, length - head)
    lam = max(0.2, shape.wave_len_mm)
    n = max(2, int(math.ceil(body / lam * 24)) + 1)
    pts = []
    for i in range(n):
        s = body * i / (n - 1)
        # The wiggle fades out over the last half wavelength, so it joins the straight part under the head smoothly.
        fade = min(1.0, (body - s) / (lam / 2))
        off = shape.wave_amp_mm * fade * math.sin(2 * math.pi * s / lam)
        pts.append((shape.x + ux * s + nx * off, shape.y + uy * s + ny * off))
    pts.append((shape.x + shape.w, shape.y + shape.h))
    return pts
