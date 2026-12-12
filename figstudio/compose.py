"""Assemble vector figures and export them for Word and LaTeX."""

from contextlib import closing
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import matplotlib
import pypdfium2 as pdfium
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PIL import Image
from pypdf import PageObject, PdfReader, PdfWriter, Transformation
from pypdf.generic import ContentStream, RectangleObject

from . import icons
from .layout import Rect
from .shapes import Shape
from .styles import LabelStyle

MM_PER_INCH = 25.4
PT_PER_MM = 72 / MM_PER_INCH
FITS = ("contain", "stretch", "cover")  # keep proportions / stretch to fill / fill and crop


@dataclass
class Placement:
    """A panel source and its optional label in a page rectangle."""

    rect: Rect
    path: Path
    label: str | None
    fit: str = "contain"
    crop: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # fractions cut from left, top, right, bottom
    scale: float = 1.0  # <1: smaller, centred in the slot; >1: zoomed in from the centre

    def validate(self) -> None:
        if self.fit not in FITS:
            raise ValueError(f"Unknown fit mode: {self.fit!r}")
        left, top, right, bottom = (float(v) for v in self.crop)
        if min(left, top, right, bottom) < 0 or left + right > 0.95 or top + bottom > 0.95:
            raise ValueError("Crop must keep at least 5 % of the image in each direction.")
        if not 0.2 <= float(self.scale) <= 4.0:  # also refuses NaN
            raise ValueError("Panel size must be between 20 % and 400 %.")


def zoom_box(left, bottom, right, top, scale: float) -> tuple:
    """Keep the centred 1/scale part of a box (zoom in); a scale of 1 or less keeps all of it."""
    if scale <= 1:
        return left, bottom, right, top
    cx, cy = (left + right) / 2, (bottom + top) / 2
    hw, hh = (right - left) / (2 * scale), (top - bottom) / (2 * scale)
    return cx - hw, cy - hh, cx + hw, cy + hh


def shrunk_rect(rect: Rect, scale: float) -> Rect:
    """The part of a slot a smaller-than-100 % panel is drawn in, centred."""
    s = min(float(scale), 1.0)
    return Rect(rect.x + rect.w * (1 - s) / 2, rect.y + rect.h * (1 - s) / 2, rect.w * s, rect.h * s)


def _visible_box(left, bottom, right, top, panel: Placement, y_down: bool) -> tuple:
    """Apply the user's crop, then for "cover" a centred cut to the slot's aspect ratio."""
    cl, ct, cr, cb = (float(v) for v in panel.crop)
    w, h = right - left, top - bottom
    if y_down:  # pixel rows grow downward: "top" is the smaller number
        bottom, top = bottom + ct * h, top - cb * h
    else:
        bottom, top = bottom + cb * h, top - ct * h
    left, right = left + cl * w, right - cr * w
    if panel.fit == "cover" and panel.rect.w > 0 and panel.rect.h > 0:
        aspect = panel.rect.w / panel.rect.h
        w, h = right - left, top - bottom
        if w / h > aspect:
            cx, half = (left + right) / 2, h * aspect / 2
            left, right = cx - half, cx + half
        else:
            cy, half = (bottom + top) / 2, w / aspect / 2
            bottom, top = cy - half, cy + half
    return zoom_box(left, bottom, right, top, float(panel.scale))


def _embed_image(rgb: Image.Image) -> PageObject:
    """Lossless one-page PDF of an RGB image, one point per pixel."""
    buffer = BytesIO()
    # Lossless: pdfium stores the pixels Flate-compressed (Pillow's PDF writer would use JPEG).
    document = pdfium.PdfDocument.new()
    page = document.new_page(*rgb.size)
    picture = pdfium.PdfImage.new(document)
    picture.set_bitmap(pdfium.PdfBitmap.from_pil(rgb))
    picture.set_matrix(pdfium.PdfMatrix().scale(*rgb.size))
    page.insert_obj(picture)
    page.gen_content()
    document.save(buffer)
    return PdfReader(buffer).pages[0]


def _source_page(panel: Placement) -> PageObject:
    """The visible part of a panel source as a PDF page (cropped images; clipped, still-vector PDFs)."""
    path = Path(panel.path)
    if path.suffix.lower() == ".pdf":
        page = PdfReader(path).pages[0]
        if page.rotation:
            page.transfer_rotation_to_content()
        box = page.mediabox
        full = (float(box.left), float(box.bottom), float(box.right), float(box.top))
        visible = _visible_box(*full, panel, y_down=False)
        if any(abs(a - b) > 1e-6 for a, b in zip(full, visible)):
            l, b, r, t = visible
            scratch = PdfWriter()
            page = scratch.add_page(page)  # content can only be replaced on a writer's page
            contents = page.get_contents()
            data = contents.get_data() if contents is not None else b""
            clipped = ContentStream(None, scratch)
            clipped.set_data(f"q {l:.4f} {b:.4f} {r - l:.4f} {t - b:.4f} re W n\n".encode() + data + b"\nQ\n")
            page.replace_contents(clipped)
            page.mediabox = RectangleObject(visible)
            page.cropbox = RectangleObject(visible)
        return page

    with Image.open(path) as image:
        if image.mode in ("RGBA", "LA", "P") or "transparency" in image.info:
            rgba = image.convert("RGBA")
            rgb = Image.new("RGB", image.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
        else:
            rgb = image.convert("RGB")
    l, top, r, bottom = _visible_box(0, 0, rgb.width, rgb.height, panel, y_down=True)
    box = (round(l), round(top), round(r), round(bottom))
    if box != (0, 0, rgb.width, rgb.height):
        rgb = rgb.crop(box)
    return _embed_image(rgb)


def _placement_transform(source: PageObject, rect: Rect, height_mm: float, stretch: bool = False) -> Transformation:
    """Centre the source in the slot (or stretch it over the slot), top-left mm -> bottom-left points."""
    box = source.mediabox
    width, height = rect.w * PT_PER_MM, rect.h * PT_PER_MM
    if stretch:
        sx, sy = width / float(box.width), height / float(box.height)
    else:
        sx = sy = min(width / float(box.width), height / float(box.height))
    left = rect.x * PT_PER_MM + (width - float(box.width) * sx) / 2
    bottom = (height_mm - rect.y - rect.h) * PT_PER_MM + (height - float(box.height) * sy) / 2
    return (
        Transformation()
        .translate(-float(box.left), -float(box.bottom))
        .scale(sx, sy)
        .translate(left, bottom)
    )


def _draw_shape(ax, shape: Shape, z: float) -> None:
    """Draw one shape in page millimetres (the axes span the page, y downward) at stacking level z."""
    from matplotlib.lines import Line2D
    from matplotlib.patches import Ellipse, FancyArrowPatch, Rectangle

    stroke = shape.stroke or "none"
    lw = shape.line_width_pt if shape.stroke else 0.0
    style = "--" if shape.dash else "-"
    if shape.kind in ("rect", "text"):
        if shape.kind == "rect" or shape.stroke or shape.fill:
            ax.add_patch(Rectangle((shape.x, shape.y), shape.w, shape.h, facecolor=shape.fill or "none",
                                   edgecolor=stroke, linewidth=lw, linestyle=style, zorder=z))
        if shape.kind == "text" and shape.text:
            pad = 0.8
            ax.text(shape.x + pad, shape.y + pad, shape.text, ha="left", va="top", fontsize=shape.font_size_pt,
                    fontweight="bold" if shape.bold else "normal", color=shape.text_color, linespacing=1.15, zorder=z + 0.5)
    elif shape.kind == "ellipse":
        ax.add_patch(Ellipse((shape.x + shape.w / 2, shape.y + shape.h / 2), abs(shape.w), abs(shape.h),
                             facecolor=shape.fill or "none", edgecolor=stroke, linewidth=lw, linestyle=style,
                             zorder=z))
    elif shape.kind == "line":
        ax.add_line(Line2D([shape.x, shape.x + shape.w], [shape.y, shape.y + shape.h], color=stroke,
                           linewidth=shape.line_width_pt, linestyle=style, solid_capstyle="butt", zorder=z))
    elif shape.kind == "arrow":
        ax.add_patch(FancyArrowPatch((shape.x, shape.y), (shape.x + shape.w, shape.y + shape.h),
                                     arrowstyle="-|>", mutation_scale=6 + 3 * shape.line_width_pt,
                                     color=stroke, linewidth=shape.line_width_pt, linestyle=style,
                                     shrinkA=0, shrinkB=0, zorder=z))
    elif shape.kind == "beam":
        from matplotlib.patches import Polygon
        ax.add_patch(Polygon(icons.beam_polygon(shape), closed=True, facecolor=_beam_fill(shape),
                             edgecolor=stroke, linewidth=lw, linestyle=style, joinstyle="round", zorder=z))
    elif shape.kind == "wave":
        _draw_wave(ax, shape, z)
    elif shape.kind == "icon":
        _draw_icon(ax, shape, z)


def _beam_fill(shape: Shape):
    """Beam opacity applies to the fill only; the outline stays solid."""
    from matplotlib.colors import to_rgba
    return to_rgba(shape.fill, shape.opacity) if shape.fill else "none"


def _draw_wave(ax, shape: Shape, z: float) -> None:
    from matplotlib.lines import Line2D
    from matplotlib.patches import FancyArrowPatch
    if not shape.stroke:
        return
    pts = icons.wave_points(shape)
    xs, ys = zip(*pts[:-1])
    ax.add_line(Line2D(xs, ys, color=shape.stroke, linewidth=shape.line_width_pt,
                       linestyle="--" if shape.dash else "-", solid_capstyle="butt", solid_joinstyle="round", zorder=z))
    # Head: the same filled -|> head as an arrow, on the straight last segment.
    length = (shape.w ** 2 + shape.h ** 2) ** 0.5
    if length:
        head = min(icons.wave_head_mm(shape), length)
        ux, uy = shape.w / length, shape.h / length
        tip = (shape.x + shape.w, shape.y + shape.h)
        ax.add_patch(FancyArrowPatch((tip[0] - ux * head * 1.01, tip[1] - uy * head * 1.01), tip,
                                     arrowstyle="-|>", mutation_scale=6 + 3 * shape.line_width_pt,
                                     color=shape.stroke, linewidth=shape.line_width_pt,
                                     shrinkA=0, shrinkB=0, zorder=z))


def _draw_icon(ax, shape: Shape, z: float) -> None:
    from matplotlib.patches import PathPatch, Polygon
    from matplotlib.path import Path as MplPath
    try:
        parts = icons.page_paths(shape)
    except KeyError:
        corners = icons.transform(shape) @ [[0, 100, 100, 0], [0, 0, 100, 100], [1, 1, 1, 1]]
        ax.add_patch(Polygon(corners[:2].T, closed=True, facecolor="none", edgecolor="#999999",
                             linewidth=0.8, linestyle="--", zorder=z))
        return
    scale = icons.stroke_scale(shape) * PT_PER_MM
    for prim, pts in parts:
        path = MplPath(pts, prim.codes)
        fill = prim.fill is not None and prim.fill_alpha * shape.opacity > 0
        stroke = prim.stroke is not None and prim.stroke_width > 0 and prim.stroke_alpha * shape.opacity > 0
        if fill:
            from matplotlib.colors import to_rgba
            ax.add_patch(PathPatch(path, facecolor=to_rgba(prim.fill, prim.fill_alpha * shape.opacity),
                                   edgecolor="none", linewidth=0, zorder=z))
        if stroke:
            from matplotlib.colors import to_rgba
            ax.add_patch(PathPatch(path, facecolor="none",
                                   edgecolor=to_rgba(prim.stroke, prim.stroke_alpha * shape.opacity),
                                   linewidth=prim.stroke_width * scale, capstyle=prim.cap, joinstyle=prim.join,
                                   zorder=z))


def _overlay(
    width_mm: float,
    height_mm: float,
    placements: list[Placement],
    style: LabelStyle,
    rc: dict,
    shapes: list[Shape],
) -> PageObject:
    """Shapes, then panel labels, as vector graphics with real text on one transparent page."""
    fonts = {k: v for k, v in rc.items() if k.startswith(("font.", "mathtext."))}
    fonts.update({"pdf.fonttype": 42, "savefig.bbox": None})
    buffer = BytesIO()
    with matplotlib.rc_context(fonts):
        fig = Figure(figsize=(width_mm / MM_PER_INCH, height_mm / MM_PER_INCH), layout="none")
        FigureCanvasAgg(fig)
        if shapes:
            ax = fig.add_axes((0, 0, 1, 1))
            ax.set_xlim(0, width_mm)
            ax.set_ylim(height_mm, 0)
            ax.set_axis_off()
            ax.patch.set_visible(False)
            for level, shape in enumerate(shapes):  # list order = stacking order
                _draw_shape(ax, shape, z=1 + level)
        dx, dy = style.offset_mm
        for panel in placements:
            if panel.label is None:
                continue
            fig.text(
                (panel.rect.x + dx) / width_mm,
                1 - (panel.rect.y + dy) / height_mm,
                panel.label,
                ha="left",
                va="top",
                fontsize=style.size_pt,
                fontweight="bold" if style.bold else "normal",
            )
        fig.savefig(buffer, format="pdf", transparent=True)
    return PdfReader(buffer).pages[0]


def compose_pdf(
    out_pdf: Path,
    width_mm: float,
    height_mm: float,
    placements: list[Placement],
    label_style: LabelStyle,
    rc: dict,
    shapes: list[Shape] | None = None,
) -> Path:
    """Fit panels on a white page, then draw shapes and labels above all artwork."""
    for panel in placements:
        panel.validate()
    writer = PdfWriter()
    width, height = width_mm * PT_PER_MM, height_mm * PT_PER_MM
    page = writer.add_blank_page(width=width, height=height)
    # A blank PDF page is transparent. Paint an opaque white rectangle first.
    background = ContentStream(None, writer)
    background.set_data(f"q 1 g 0 0 {width:.8f} {height:.8f} re f Q\n".encode("ascii"))
    page.replace_contents(background)

    for panel in placements:
        source = _source_page(panel)
        transform = _placement_transform(source, shrunk_rect(panel.rect, panel.scale), height_mm,
                                         stretch=panel.fit == "stretch")
        page.merge_transformed_page(source, transform)

    shapes = list(shapes or [])
    if shapes or any(panel.label is not None for panel in placements):
        page.merge_page(_overlay(width_mm, height_mm, placements, label_style, rc, shapes))
    writer.write(out_pdf)
    return out_pdf


def export_raster(pdf: Path, out: Path, dpi: int = 600) -> Path:
    """Render the first page to RGB PNG or LZW-compressed TIFF."""
    suffix = out.suffix.lower()
    if suffix not in (".png", ".tif", ".tiff"):
        raise ValueError(f"Unsupported raster format: {out.suffix}")
    with pdfium.PdfDocument(pdf) as document:
        page = document[0]
        with closing(page.render(scale=dpi / 72, fill_color=(255, 255, 255, 255))) as bitmap:
            image = bitmap.to_pil().convert("RGB")
    options = {} if suffix == ".png" else {"compression": "tiff_lzw"}
    image.save(out, dpi=(dpi, dpi), **options)
    return out


def latex_snippet(filename: str, page_preset: str | None) -> str:
    """Return a LaTeX figure environment for the exported file."""
    width = r"\columnwidth" if page_preset == "Journal single column (85 mm)" else r"\textwidth"
    stem = Path(filename).stem.lower().replace(" ", "-")
    return "\n".join([
        r"\begin{figure}[htbp]",
        r"  \centering",
        rf"  \includegraphics[width={width}]{{{filename}}}",
        r"  \caption{Caption.}",
        rf"  \label{{fig:{stem}}}",
        r"\end{figure}",
    ])


def export_pptx(pdf: Path, pptx_path: Path, dpi: int = 600) -> int:
    """Add the figure as a new slide at the end of a PowerPoint file (created if missing).

    The picture keeps the figure's real size (shrunk to 95 % of the slide if larger) and is centred.
    The slide uses the presentation's own "Blank" layout (or its emptiest layout), so its theme is kept.
    Returns the new slide's number (1-based).
    """
    import os
    import tempfile

    from pptx import Presentation
    from pptx.exc import PackageNotFoundError
    from pptx.util import Emu, Inches

    pptx_path = Path(pptx_path)
    lock = pptx_path.with_name("~$" + pptx_path.name)
    if lock.exists():
        raise RuntimeError(f"{pptx_path.name} is open in PowerPoint. Close it there first, then export again.")
    if pptx_path.exists():
        try:
            prs = Presentation(str(pptx_path))
        except (PackageNotFoundError, KeyError, ValueError, OSError) as exc:
            raise ValueError(f"{pptx_path.name} is not a PowerPoint (.pptx) file.") from exc
        except Exception as exc:  # zipfile.BadZipFile and friends
            raise ValueError(f"{pptx_path.name} is not a PowerPoint (.pptx) file.") from exc
    else:
        prs = Presentation()
        prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    layouts = list(prs.slide_layouts)
    layout = next((l for l in layouts if l.name.strip().lower() == "blank"), None)
    layout = layout or min(layouts, key=lambda l: len(l.placeholders))
    slide = prs.slides.add_slide(layout)
    for placeholder in list(slide.placeholders):
        placeholder._element.getparent().remove(placeholder._element)

    with pdfium.PdfDocument(pdf) as document:
        w_pt, h_pt = document[0].get_size()
    w_emu, h_emu = w_pt / 72 * 914400, h_pt / 72 * 914400
    scale = min(1.0, 0.95 * prs.slide_width / w_emu, 0.95 * prs.slide_height / h_emu)
    w_emu, h_emu = int(w_emu * scale), int(h_emu * scale)

    with tempfile.TemporaryDirectory() as tmp:
        png = export_raster(pdf, Path(tmp) / "figure.png", dpi=dpi)
        slide.shapes.add_picture(str(png), Emu((prs.slide_width - w_emu) // 2), Emu((prs.slide_height - h_emu) // 2),
                                 Emu(w_emu), Emu(h_emu))
        staged = pptx_path.with_name(pptx_path.name + ".tmp")
        try:
            prs.save(str(staged))
            os.replace(staged, pptx_path)
        except PermissionError as exc:
            staged.unlink(missing_ok=True)
            raise RuntimeError(f"Could not write {pptx_path.name}. If it is open in PowerPoint, close it first.") from exc
    return len(prs.slides)
