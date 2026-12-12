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
from pypdf.generic import ContentStream

from .layout import Rect
from .styles import LabelStyle

MM_PER_INCH = 25.4
PT_PER_MM = 72 / MM_PER_INCH


@dataclass
class Placement:
    """A panel source and its optional label in a page rectangle."""

    rect: Rect
    path: Path
    label: str | None


def _source_page(path: Path) -> PageObject:
    """Read the first PDF page or embed an image at one point per pixel."""
    if path.suffix.lower() == ".pdf":
        page = PdfReader(path).pages[0]
        if page.rotation:
            page.transfer_rotation_to_content()
        return page

    buffer = BytesIO()
    with Image.open(path) as image:
        if image.mode in ("RGBA", "LA", "P") or "transparency" in image.info:
            rgba = image.convert("RGBA")
            rgb = Image.new("RGB", image.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
        else:
            rgb = image.convert("RGB")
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


def _placement_transform(source: PageObject, rect: Rect, height_mm: float) -> Transformation:
    """Centre the source in the slot, converting top-left mm to bottom-left points."""
    box = source.mediabox
    width, height = rect.w * PT_PER_MM, rect.h * PT_PER_MM
    scale = min(width / box.width, height / box.height)
    left = rect.x * PT_PER_MM + (width - box.width * scale) / 2
    bottom = (height_mm - rect.y - rect.h) * PT_PER_MM + (height - box.height * scale) / 2
    return (
        Transformation()
        .translate(-box.left, -box.bottom)
        .scale(scale, scale)
        .translate(left, bottom)
    )


def _label_overlay(
    width_mm: float,
    height_mm: float,
    placements: list[Placement],
    style: LabelStyle,
    rc: dict,
) -> PageObject:
    """Draw all labels as text on one transparent page."""
    fonts = {k: v for k, v in rc.items() if k.startswith(("font.", "mathtext."))}
    fonts.update({"pdf.fonttype": 42, "savefig.bbox": None})
    buffer = BytesIO()
    with matplotlib.rc_context(fonts):
        fig = Figure(figsize=(width_mm / MM_PER_INCH, height_mm / MM_PER_INCH))
        FigureCanvasAgg(fig)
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
) -> Path:
    """Fit panels on a white page and merge their labels above all artwork."""
    writer = PdfWriter()
    width, height = width_mm * PT_PER_MM, height_mm * PT_PER_MM
    page = writer.add_blank_page(width=width, height=height)
    # A blank PDF page is transparent. Paint an opaque white rectangle first.
    background = ContentStream(None, writer)
    background.set_data(f"q 1 g 0 0 {width:.8f} {height:.8f} re f Q\n".encode("ascii"))
    page.replace_contents(background)

    for panel in placements:
        source = _source_page(panel.path)
        transform = _placement_transform(source, panel.rect, height_mm)
        page.merge_transformed_page(source, transform)

    if any(panel.label is not None for panel in placements):
        page.merge_page(_label_overlay(width_mm, height_mm, placements, label_style, rc))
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
