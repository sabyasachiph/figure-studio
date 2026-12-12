"""Project data model, panel label assignment, and .figstudio archive I/O."""
from __future__ import annotations

import json
import os
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from figstudio.layout import Node, TEMPLATES, compute_rects, from_dict, panel_ids, reading_order, to_dict
from figstudio.shapes import Shape
from figstudio.styles import LabelStyle, label_text


SCALE_MIN, SCALE_MAX = 0.2, 4.0  # picture size inside its panel: 20 % to 400 %


@dataclass
class Panel:
    """Content and label settings for a single figure panel."""

    kind: str = "empty"
    code: str = ""
    image_name: str | None = None
    label_override: str | None = None
    hide_label: bool = False
    fit: str = "contain"                                   # "contain" | "stretch" | "cover" (images)
    crop: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # fractions cut from left, top, right, bottom
    scale: float = 1.0                                     # size inside the slot: <1 smaller, >1 zoomed in


@dataclass
class Project:
    """Complete state of a Figure Studio project."""

    page_preset: str = "Thesis (A4 text width, 160 mm)"
    width_mm: float = 160.0
    height_mm: float = 100.0
    gap_mm: float = 3.0
    font_preset: str = "Word: Arial"
    font_size_pt: float = 8.0
    label_style: LabelStyle = field(default_factory=LabelStyle)
    python_path: str = ""
    data_dir: str = ""
    layout: Node | None = None
    panels: dict[str, Panel] = field(default_factory=dict)
    shapes: list[Shape] = field(default_factory=list)       # boxes, ellipses, lines, arrows, text boxes


def _is_plain_name(name: str) -> bool:
    """Return True if name is a plain file name without path separators or '..'."""
    if not isinstance(name, str) or not name or name in (".", ".."):
        return False
    if "/" in name or "\\" in name or ".." in name or "\x00" in name:
        return False
    return Path(name).name == name


def new_project(template: str = "1 × 2") -> Project:
    """Create a new project from a layout template with empty panels."""
    tree = TEMPLATES[template]()
    panels = {pid: Panel() for pid in panel_ids(tree)}
    return Project(layout=tree, panels=panels)


def labels_for(project: Project) -> dict[str, str | None]:
    """Return panel_id -> label text (or None if hidden) in reading order."""
    rects = compute_rects(project.layout, project.width_mm, project.height_mm, project.gap_mm)
    order = reading_order(rects)
    labels: dict[str, str | None] = {}
    index = 0
    for pid in order:
        panel = project.panels.get(pid)
        if panel is not None and panel.hide_label:
            labels[pid] = None
            continue
        if panel is not None and panel.label_override is not None:
            labels[pid] = panel.label_override
        else:
            labels[pid] = label_text(index, project.label_style.fmt)
        index += 1
    return labels


def save_project(project: Project, path: Path, assets_dir: Path) -> None:
    """Save project metadata, code panels, and assets atomically to a zip file."""
    target = Path(path)
    assets_root = Path(assets_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f"{target.name}.tmp")

    metadata = {
        "format": "figstudio",
        "version": 1,
        "page_preset": project.page_preset,
        "width_mm": float(project.width_mm),
        "height_mm": float(project.height_mm),
        "gap_mm": float(project.gap_mm),
        "font_preset": project.font_preset,
        "font_size_pt": float(project.font_size_pt),
        "label_style": project.label_style.to_dict(),
        "python_path": project.python_path,
        "data_dir": project.data_dir,
        "layout": to_dict(project.layout),
        "panels": {
            pid: {
                "kind": panel.kind,
                "image_name": panel.image_name,
                "label_override": panel.label_override,
                "hide_label": bool(panel.hide_label),
                "fit": panel.fit,
                "crop": [float(v) for v in panel.crop],
                "scale": float(panel.scale),
            }
            for pid, panel in project.panels.items()
        },
        "shapes": [shape.to_dict() for shape in project.shapes],
    }

    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("project.json", json.dumps(metadata, indent=2).encode("utf-8"))
            written_assets: set[str] = set()
            for pid, panel in project.panels.items():
                if panel.kind == "code":
                    if not _is_plain_name(pid):
                        raise ValueError(f"Invalid panel id: {pid!r}")
                    zf.writestr(f"code/{pid}.py", panel.code.encode("utf-8"))
                elif panel.kind == "image" and panel.image_name:
                    if not _is_plain_name(panel.image_name):
                        raise ValueError(f"Invalid image name: {panel.image_name!r}")
                    if panel.image_name not in written_assets:
                        zf.write(
                            assets_root / panel.image_name,
                            arcname=f"assets/{panel.image_name}",
                        )
                        written_assets.add(panel.image_name)
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _load_shapes(raw) -> list[Shape]:
    """Shapes from project.json; anything malformed is skipped."""
    shapes: list[Shape] = []
    for item in raw if isinstance(raw, list) else []:
        try:
            shapes.append(Shape.from_dict(item))
        except (TypeError, ValueError):
            continue
    return shapes


def _str_field(data: dict, key: str, default: str) -> str:
    val = data.get(key, default)
    return default if val is None else str(val)


def _float_field(data: dict, key: str, default: float) -> float:
    val = data.get(key, default)
    return default if val is None else float(val)


def load_project(path: Path, assets_dir: Path) -> Project:
    """Load a project from a zip archive and extract its assets into assets_dir."""
    src = Path(path)
    assets_root = Path(assets_dir)
    defaults = Project()

    try:
        with zipfile.ZipFile(src, "r") as zf:
            try:
                raw_json = zf.read("project.json")
            except KeyError as exc:
                raise ValueError("Not a Figure Studio file") from exc

            try:
                data = json.loads(raw_json.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("Not a Figure Studio file") from exc

            if not isinstance(data, dict):
                raise ValueError("Not a Figure Studio file")
            if "format" in data and data["format"] != "figstudio":
                raise ValueError("Not a Figure Studio file")

            label_raw = data.get("label_style")
            label_style = (
                LabelStyle.from_dict(label_raw)
                if isinstance(label_raw, dict)
                else LabelStyle()
            )

            layout_raw = data.get("layout")
            layout_node = from_dict(layout_raw) if layout_raw is not None else None

            raw_panels = data.get("panels")
            panels: dict[str, Panel] = {}
            if isinstance(raw_panels, dict):
                names_in_zip = set(zf.namelist())
                for pid, pdata in raw_panels.items():
                    if not isinstance(pid, str) or not isinstance(pdata, dict):
                        continue
                    p_def = Panel()
                    kind = pdata.get("kind", p_def.kind)
                    if not isinstance(kind, str):
                        kind = p_def.kind

                    image_name = pdata.get("image_name", p_def.image_name)
                    if image_name is not None and not _is_plain_name(image_name):
                        raise ValueError(f"Invalid image name: {image_name!r}")

                    label_override = pdata.get("label_override", p_def.label_override)
                    if label_override is not None:
                        label_override = str(label_override)
                    hide_label = bool(pdata.get("hide_label", p_def.hide_label))
                    fit = pdata.get("fit", p_def.fit)
                    if fit not in ("contain", "stretch", "cover"):
                        fit = p_def.fit
                    try:
                        crop = tuple(float(v) for v in pdata.get("crop", p_def.crop))
                        crop = crop if len(crop) == 4 else p_def.crop
                    except (TypeError, ValueError):
                        crop = p_def.crop
                    try:
                        scale = float(pdata.get("scale", p_def.scale))
                        scale = scale if SCALE_MIN <= scale <= SCALE_MAX else p_def.scale
                    except (TypeError, ValueError):
                        scale = p_def.scale

                    code = ""
                    if kind == "code" and _is_plain_name(pid):
                        code_member = f"code/{pid}.py"
                        if code_member in names_in_zip:
                            code = zf.read(code_member).decode("utf-8")

                    panels[pid] = Panel(
                        kind=kind,
                        code=code,
                        image_name=image_name,
                        label_override=label_override,
                        hide_label=hide_label,
                        fit=fit,
                        crop=crop,
                        scale=scale,
                    )

            assets_to_extract: list[tuple[str, str]] = []
            for entry in zf.namelist():
                if not entry.startswith("assets/"):
                    continue
                rel = entry[len("assets/"):]
                if not rel:
                    continue
                if not _is_plain_name(rel):
                    raise ValueError(f"Invalid asset path in archive: {entry!r}")
                assets_to_extract.append((entry, rel))

            assets_root.mkdir(parents=True, exist_ok=True)
            resolved_root = assets_root.resolve()
            for entry, rel in assets_to_extract:
                dest = (assets_root / rel).resolve()
                if dest.parent != resolved_root:
                    raise ValueError(f"Invalid asset path in archive: {entry!r}")
                dest.write_bytes(zf.read(entry))

            return Project(
                page_preset=_str_field(data, "page_preset", defaults.page_preset),
                width_mm=_float_field(data, "width_mm", defaults.width_mm),
                height_mm=_float_field(data, "height_mm", defaults.height_mm),
                gap_mm=_float_field(data, "gap_mm", defaults.gap_mm),
                font_preset=_str_field(data, "font_preset", defaults.font_preset),
                font_size_pt=_float_field(data, "font_size_pt", defaults.font_size_pt),
                label_style=label_style,
                python_path=_str_field(data, "python_path", defaults.python_path),
                data_dir=_str_field(data, "data_dir", defaults.data_dir),
                layout=layout_node,
                panels=panels,
                shapes=_load_shapes(data.get("shapes")),
            )
    except zipfile.BadZipFile as exc:
        raise ValueError("Not a Figure Studio file") from exc


def code_render_size(width_mm: float, height_mm: float, crop) -> tuple[float, float]:
    """Size to draw a cropped Python plot at, so that the kept part exactly fills a width x height slot.

    The plot is drawn larger (fonts and lines keep their real size); the crop then cuts it back to the slot.
    """
    left, top, right, bottom = (float(v) for v in crop)
    return width_mm / (1.0 - left - right), height_mm / (1.0 - top - bottom)
