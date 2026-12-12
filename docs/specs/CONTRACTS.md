# Figure Studio module contracts (binding for all workers)

Units: millimetres (mm) for all geometry, origin TOP-LEFT of the page, y grows downward.
Python 3.15, type hints, no new third-party dependencies beyond: PySide6, matplotlib, numpy, pypdf, pypdfium2, pillow.
`MM_PER_INCH = 25.4`, `PT_PER_MM = 72 / 25.4`.

---------------------------------------------------------------------------------------------------
## figstudio/styles.py  (no Qt, no matplotlib import at module top-level needed)

```python
PAGE_PRESETS: dict[str, float]   # name -> width_mm, insertion-ordered exactly:
  "Thesis (A4 text width, 160 mm)": 160.0
  "Journal single column (85 mm)": 85.0
  "Journal 1.5 column (120 mm)": 120.0
  "Journal double column (180 mm)": 180.0

FONT_PRESETS: tuple[str, ...] = ("Word: Arial", "Word: Times New Roman", "LaTeX: Computer Modern")

def rcparams(font_preset: str, font_size_pt: float) -> dict
    # matplotlib rcParams dict. Always contains:
    #  "font.size": font_size_pt, "axes.labelsize": font_size_pt, "axes.titlesize": font_size_pt,
    #  "xtick.labelsize": font_size_pt - 1, "ytick.labelsize": font_size_pt - 1, "legend.fontsize": font_size_pt - 1,
    #  "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
    #  "figure.constrained_layout.use": True, "savefig.dpi": 600, "figure.dpi": 100,
    #  "lines.linewidth": 1.0, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6
    # "Word: Arial":  "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"], "mathtext.fontset": "dejavusans"
    # "Word: Times New Roman": "font.family": "serif", "font.serif": ["Times New Roman", "Times", "STIXGeneral"], "mathtext.fontset": "stix"
    # "LaTeX: Computer Modern": "font.family": "serif", "font.serif": ["cmr10", "Computer Modern Roman", "DejaVu Serif"],
    #                           "mathtext.fontset": "cm", "axes.formatter.use_mathtext": True, "axes.unicode_minus": False
    # Unknown preset -> ValueError.

LABEL_FORMATS: tuple[str, ...] = ("a)", "(a)", "a", "A", "(A)", "A)")

def label_text(index: int, fmt: str) -> str
    # index 0 -> 'a', 25 -> 'z', 26 -> 'aa', 27 -> 'ab' (spreadsheet-style, lower-case),
    # upper-case when fmt contains 'A'; wrapped per fmt: "a)" -> "b)", "(a)" -> "(b)", "a" -> "b", "A)" -> "B)".
    # Unknown fmt or index < 0 -> ValueError.

@dataclass
class LabelStyle:
    fmt: str = "a)"
    bold: bool = True
    size_pt: float = 10.0
    offset_mm: tuple[float, float] = (1.0, 1.0)   # from the panel's top-left corner, inward
    def to_dict(self) -> dict
    @classmethod
    def from_dict(cls, d: dict) -> "LabelStyle"    # missing keys -> defaults; offset_mm stored as list in dict
```

---------------------------------------------------------------------------------------------------
## figstudio/layout.py  (pure Python, no Qt)

```python
@dataclass(frozen=True) class Rect: x: float; y: float; w: float; h: float
@dataclass class Leaf:  panel_id: str
@dataclass class Split: direction: str; children: list; ratios: list[float]
    # direction "h": children left->right; "v": children top->bottom. ratios: len == len(children), each > 0, sum == 1 (normalise on creation via make_split)
Node = Leaf | Split

def make_split(direction: str, children: list, ratios: list[float] | None = None) -> Split
    # ratios None -> equal; given ratios are normalised to sum 1. direction not in {"h","v"} or len(children) < 2 -> ValueError.

def panel_ids(node: Node | None) -> list[str]           # depth-first, left/top first. None -> []

def compute_rects(node: Node | None, width: float, height: float, gap: float) -> dict[str, Rect]
    # Space between siblings is exactly `gap`; no gap at the page edge. For a split with n children along
    # an axis of length L: available = L - gap*(n-1); child i gets available*ratios[i]. None -> {}.

def swap(node, a: str, b: str) -> Node                  # exchange the two leaves' panel_ids. Unknown id -> KeyError. Returns a new tree (input not mutated).

def remove(node, panel_id: str) -> Node | None
    # Remove a leaf. A split left with one child is replaced by that child; ratios of remaining children renormalised
    # (removed child's ratio dropped). Removing the last panel -> None. Unknown id -> KeyError. Input not mutated.

def move(node, panel_id: str, target_id: str, side: str) -> Node
    # side in {"left","right","top","bottom"}. First remove panel_id, then place it next to target_id:
    #  - wanted direction: "h" for left/right, "v" for top/bottom.
    #  - If target's parent split has the wanted direction: insert as a sibling before (left/top) or after (right/bottom)
    #    the target; target's ratio is split in half between target and the panel.
    #  - Otherwise: replace target leaf with make_split(dir, [panel, target] or [target, panel]) ratios 0.5/0.5.
    # panel_id == target_id -> return an equal copy. Unknown ids -> KeyError. Bad side -> ValueError. Input not mutated.

def add_panel(node, panel_id: str, width: float, height: float) -> Node
    # None -> Leaf(panel_id). Otherwise split the leaf with the largest area (in a width x height page, gap 0;
    # ties -> first in panel_ids order) along its longer side ("h" if w >= h else "v"), new panel after it, 0.5/0.5.
    # Existing id -> ValueError.

@dataclass(frozen=True) class Divider:
    path: tuple[int, ...]   # child indexes from the root to the Split ( () = root )
    index: int              # boundary between children[index] and children[index+1]
    direction: str          # the split's direction ("h": vertical line you drag left/right)
    rect: Rect              # the gap area (width=gap for "h", height=gap for "v"), spanning the split's extent

def dividers(node, width: float, height: float, gap: float) -> list[Divider]   # all boundaries, any order

def drag_divider(node, path: tuple[int, ...], index: int, delta_mm: float, width: float, height: float, gap: float, min_mm: float = 5.0) -> Node
    # Move a boundary by delta_mm (positive = right/down). Only children[index] and children[index+1] change;
    # their combined ratio stays the same; each ends >= min_mm along the axis (clamped). Input not mutated.

def reading_order(rects: dict[str, Rect], tol: float = 2.0) -> list[str]
    # Sort by top edge into rows: panels whose y differs by <= tol from the row's first panel's y share a row;
    # rows top->bottom, inside a row left->right by x.

TEMPLATES: dict[str, Callable[[], Node]]  # names exactly:
    "1 × 1", "1 × 2", "1 × 3", "2 × 1", "3 × 1", "2 × 2", "2 × 3", "3 × 2",
    "Big left + 2 right", "Big top + 2 bottom", "Big top + 3 bottom", "2 top + wide bottom"
    # "R × C" = R rows, C columns. Ids "p1".."pn" in reading order. "Big left + 2 right": h[ p1, v[p2,p3] ] ratios 0.6/0.4.
    # "Big top + 2 bottom": v[ p1, h[p2,p3] ] ratios 0.6/0.4 ; "Big top + 3 bottom": v[p1, h[p2,p3,p4]] 0.6/0.4 ;
    # "2 top + wide bottom": v[ h[p1,p2], p3 ] 0.5/0.5. Grids: v[ h[...] per row ] (a single row "1 × C" is just h[...];
    # single column "R × 1" is just v[...]; "1 × 1" is Leaf("p1")).

def apply_template(name: str, panel_ids_in_order: list[str]) -> tuple[Node, list[str]]
    # Build the template and map its slots p1..pn to the given ids in order. Extra slots get new ids
    # "p<k>" not clashing with given ids (k from 1 upward). If more ids than slots, the extras are appended with add_panel
    # (page assumed 160 x 120). Returns (tree, ids_of_new_empty_slots).

def to_dict(node) -> dict | None ; def from_dict(d) -> Node | None
    # Leaf -> {"leaf": id}; Split -> {"dir": "h", "children": [...], "ratios": [...]}
```

---------------------------------------------------------------------------------------------------
## figstudio/runner.py  (run as a SCRIPT by ANY interpreter that has matplotlib; stdlib + matplotlib ONLY; must not import figstudio)

`python runner.py job.json` ; job.json keys:
`code` (str), `width_mm`, `height_mm` (float), `rc` (dict of rcParams), `out_pdf`, `out_png` (str paths),
`preview_dpi` (int, default 150), `workdir` (str or null: chdir there before exec; also inserted at sys.path[0]).

Behaviour: `matplotlib.use("Agg")`; apply rc (ignore keys matplotlib rejects, e.g. unknown font, without failing);
set `figure.figsize` to the size in inches; `plt.close("all")`; exec code in a fresh namespace
`{"__name__": "__main__", "FIG_WIDTH_MM": w, "FIG_HEIGHT_MM": h, "FIG_SIZE": (w_in, h_in)}`.
Then figure = the current figure if any figure exists (`plt.get_fignums()` non-empty -> `plt.gcf()`), else error
"The code did not create a figure." Force `fig.set_size_inches(w_in, h_in)`, save PDF (`out_pdf`) and PNG at preview_dpi,
both WITHOUT bbox_inches="tight" (exact size). `plt.show()` in user code must be a no-op (Agg does this).
Exit 0 on success. On exception: print the traceback to stderr, exit 1. Warnings go to stderr, do not fail.

## figstudio/render.py

```python
@dataclass class RenderResult: ok: bool; pdf_path: Path | None; png_path: Path | None; log: str; error: str
def default_python() -> str   # "/Volumes/PyEnv/venv/bin/python" if it exists, else sys.executable
def render_code_panel(code: str, width_mm: float, height_mm: float, rc: dict, out_dir: Path,
                      python: str | None = None, workdir: str | None = None, timeout: float = 120.0,
                      name: str = "panel") -> RenderResult
    # Writes out_dir/<name>.job.json, runs [python, <path of runner.py>, job.json] with cwd=out_dir,
    # outputs out_dir/<name>.pdf and out_dir/<name>.png. ok=True only if exit 0 and both files exist.
    # log = stdout+stderr. error = short user-facing message: the last line of the traceback
    # (e.g. "NameError: name 'x' is not defined"), "Timed out after N s", or "Python not found: <path>".
    # Never raises for user-code problems.
```

## figstudio/compose.py

```python
@dataclass class Placement:
    rect: Rect                 # from layout.compute_rects (mm)
    path: Path                 # a .pdf (first page used) or an image (.png .jpg .jpeg .tif .tiff)
    label: str | None          # text, e.g. "a)"; None = no label

def compose_pdf(out_pdf: Path, width_mm: float, height_mm: float, placements: list[Placement],
                label_style: LabelStyle, rc: dict) -> Path
    # One-page PDF, mediabox exactly width x height (in points, 72/25.4 per mm), white background.
    # Each source is scaled uniformly to fit INSIDE its rect (contain, never stretched), centred.
    # PDF sources stay vector (pypdf merge with a transformation). Images are embedded at full resolution
    # (converted to a 1-page PDF with Pillow; RGBA/LA/P flattened onto white).
    # Labels: drawn on top as real text using matplotlib with `rc` font settings + label_style (bold,size_pt),
    # anchored top-left at (rect.x + offset_x, rect.y + offset_y), pdf.fonttype 42, transparent overlay merged last.

def export_raster(pdf: Path, out: Path, dpi: int = 600) -> Path
    # Render page 1 with pypdfium2; format from out suffix: .png or .tif/.tiff (LZW compression). Save dpi metadata.
    # White background, RGB. Pixel size = round(width_mm/25.4*dpi) x round(height_mm/25.4*dpi) (±1 px).

def latex_snippet(filename: str, page_preset: str | None) -> str
    # \begin{figure}[htbp] \centering \includegraphics[width=X]{filename} \caption{Caption.} \label{fig:<stem>} \end{figure}
    # one element per line, two-space indent inside. X = "\columnwidth" for "Journal single column (85 mm)", else "\textwidth".
    # <stem> = filename without extension, lower-case, spaces -> "-".
```

---------------------------------------------------------------------------------------------------
## figstudio/project.py

```python
@dataclass class Panel:
    kind: str = "empty"            # "empty" | "code" | "image"
    code: str = ""
    image_name: str | None = None  # file name inside the project's assets
    label_override: str | None = None
    hide_label: bool = False

@dataclass class Project:
    page_preset: str = "Thesis (A4 text width, 160 mm)"
    width_mm: float = 160.0
    height_mm: float = 100.0
    gap_mm: float = 3.0
    font_preset: str = "Word: Arial"
    font_size_pt: float = 8.0
    label_style: LabelStyle = field(default_factory=LabelStyle)
    python_path: str = ""          # "" = default interpreter
    data_dir: str = ""             # working folder for code panels ("" = none)
    layout: Node | None = None
    panels: dict[str, Panel] = field(default_factory=dict)

def new_project(template: str = "1 × 2") -> Project       # layout from layout.TEMPLATES, an empty Panel per id
def labels_for(project: Project) -> dict[str, str | None]
    # Reading order of compute_rects(layout, width, height, gap). Numbering counts only panels with hide_label False;
    # label_override replaces the generated text (and still consumes a number). hide_label -> None.
def save_project(project: Project, path: Path, assets_dir: Path) -> None
    # Zip (deflated): project.json (all fields except panel code; layout via layout.to_dict; label_style via to_dict),
    # code/<panel_id>.py for code panels, assets/<image_name> for every image panel (read from assets_dir).
    # Write to a temp file in the same folder then os.replace (atomic).
def load_project(path: Path, assets_dir: Path) -> Project
    # Inverse. Extract assets into assets_dir. Unknown/missing keys -> defaults. Bad zip -> ValueError("Not a Figure Studio file").
```

## figstudio/claude_assist.py

```python
def find_claude() -> str | None            # shutil.which("claude") or ~/.local/bin/claude if it exists, else None
def data_preview(path: str, max_lines: int = 8) -> str
    # .csv/.txt/.dat/.tsv: "File: <name>\n" + first max_lines lines (each truncated to 200 chars);
    # .npy: "File: <name>\nnumpy array shape (..), dtype ..." (np.load mmap_mode="r");
    # anything else: "File: <name> (binary, <size> bytes)". Missing file -> "File not found: <path>".
def build_prompt(request: str, current_code: str, width_mm: float, height_mm: float, font_preset: str,
                 data_files: list[str], error: str | None = None, preview_png: str | None = None) -> str
    # Must state: write matplotlib Python code for ONE scientific figure panel; the figure size is already set
    # (FIG_SIZE inches / FIG_WIDTH_MM x FIG_HEIGHT_MM mm, give the numbers) and fonts are set by the app,
    # so do not set figsize, font family or font sizes, do not call savefig or show; no panel letter label;
    # use the absolute data file paths given; reply with exactly one ```python code block and nothing else.
    # Include the user's request, the current code (if non-empty) to modify, the data previews for each file,
    # the error (if given) to fix, and if preview_png is given: "The current render is at <path>; read it to check the result."
def extract_code(text: str) -> str
    # Content of the first ```python (or ```py, or bare ```) fenced block, stripped; if no fence, the stripped text.
def ask_claude(prompt: str, claude: str | None = None, timeout: float = 300.0, cwd: str | None = None) -> str
    # Run [claude, "-p", prompt, "--output-format", "text", "--tools", "Read", "--no-session-persistence"]
    # Return extract_code(stdout). Raise RuntimeError with a plain message on: claude not found
    # ("Claude Code was not found. Is it installed?"), timeout ("Claude did not answer within N s."),
    # non-zero exit ("Claude Code failed: <last stderr line>").
```

---------------------------------------------------------------------------------------------------
## GUI (figstudio/gui/*, figstudio/__main__.py)

Environment variables (set by the launcher; tests set them too):
- `FIGSTUDIO_CONFIG`: folder for the settings JSON (`settings.json`). NEVER use QSettings / ~/Library/Preferences.
  Default when unset: `/Volumes/PyEnv/config/figstudio` if `/Volumes/PyEnv` exists, else `~/.figstudio`.
- `FIGSTUDIO_CACHE`: folder for per-session temp files (assets, renders). Default `/Volumes/PyEnv/tmp/figstudio-cache` or a tempfile dir.
  Each window uses its own sub-folder, removed on close.
- `FIGSTUDIO_CLAUDE`: path to the claude executable (default `claude_assist.find_claude()`).
- `FIGSTUDIO_NO_PROMPTS=1`: never show modal dialogs (unsaved-changes prompt, message boxes): tests run offscreen and would hang.

`python -m figstudio` -> `figstudio.gui.app.main()`: QApplication (app name "Figure Studio", window icon from
`figstudio/resources/icon.png` if present), MainWindow, optional first CLI arg = a .figstudio file to open.

### MainWindow(QMainWindow) (`figstudio/gui/main_window.py`), constructor `MainWindow(python: str | None = None)`
Public attributes: `project: Project`, `canvas: PageCanvas`, `inspector: PanelInspector`, `assets_dir: Path`, `render_dir: Path`,
`selected: str | None`, `previews: dict[str, Path]` (panel id -> latest preview PNG), `results: dict[str, RenderResult]`.
Public methods (the GUI calls the same methods; tests call them directly):
- `new_project(template: str = "1 × 2")`
- `open_project(path)` / `save_project(path)`; window title "<file name> - Figure Studio" with a leading "• " when modified.
- `apply_template(name)`: existing panels keep content, placed in reading order into the template's slots; extra empty slots added.
- `add_panel() -> str` (layout.add_panel, new id "p<k>"), `remove_panel(panel_id)`.
- `select_panel(panel_id)`: canvas highlight + inspector shows that panel.
- `set_panel_code(panel_id, code)`: kind "code".
- `render_panel(panel_id, wait: bool = False)`: renders a code panel at its current rect size with styles.rcparams(project font) in a
  background thread (QThreadPool / QRunnable or QThread) using render.render_code_panel(python=self.python or project.python_path or default),
  workdir=project.data_dir or None; on finish stores results/previews and refreshes canvas + inspector status. `wait=True`: block until done (for tests).
- `render_all(wait=False)`: every code panel. Code panels re-render automatically (debounced ~500 ms) when their rect size changes
  (template, divider drag, drop, page size, gap) or font settings change.
- `set_panel_image(panel_id, path)`: copies the file into assets_dir (unique name), kind "image", preview = the image (PDF -> first page rendered to PNG).
- `set_page(width_mm=None, height_mm=None, gap_mm=None, preset=None)`, `set_font(preset=None, size_pt=None)`, `set_label_style(LabelStyle)`.
- `set_panel_label(panel_id, override: str | None, hide: bool)`.
- `ask_claude(panel_id, request: str, look_at_render: bool = True, wait: bool = False)`: background thread; builds the prompt with
  claude_assist.build_prompt (current code, rect size, font preset, project data files list `self.data_files`, last error, preview png if
  look_at_render and it exists), runs claude_assist.ask_claude, then puts the code into the editor (undoable) and renders it. Errors -> shown in inspector status.
- `export(path, dpi: int = 600) -> Path`: renders anything stale first (synchronously), composes the PDF via compose.compose_pdf
  (placements in reading order with labels from project.labels_for; empty panels skipped), then for .png/.tif/.tiff export_raster.
  For .pdf also returns the pdf. `export_for_overleaf(path) -> str`: export PDF + returns the LaTeX snippet and puts it on the clipboard.
- `data_files: list[str]` data files shown to Claude (inspector has Add/Remove).

### PageCanvas(QGraphicsView) (`figstudio/gui/canvas.py`)
Draws the page (white, shadow) scaled to fit, each panel: preview image (code: stretched to rect, it already has the exact aspect;
image: contain), empty panels as a light dashed box with centred hint text "Empty panel. Click, then choose Python code or Image →",
labels at their positions in the label font, selection outline (accent colour). Gaps between panels are draggable (cursor SplitH/SplitV).
Signals: `panel_selected(str)`, `layout_changed()`.
Mouse: click selects; dragging a panel shows a translucent drop indicator over the target: centre half -> "swap" (whole target highlighted),
edge zones -> half of the target on that side highlighted; release applies layout.swap / layout.move. Dragging a gap applies layout.drag_divider.
Public methods used by tests (and by the mouse code): `drop_panel(src_id, target_id, zone)` with zone in {"center","left","right","top","bottom"},
`drag_divider_by(path, index, delta_mm)`, `panel_at(x_mm, y_mm) -> str | None`, `zone_at(panel_id, x_mm, y_mm) -> str`
(centre half by width/height -> "center", otherwise the nearest edge), `refresh()`. The canvas edits `window.project.layout`
through a reference to the project and emits layout_changed.

### PanelInspector(QWidget) (`figstudio/gui/inspector.py`)
For the selected panel: kind selector ("Empty", "Python code", "Image"); label override + "Hide label";
Code page: `editor` (QPlainTextEdit, monospace, Python syntax highlighting, Tab inserts 4 spaces), buttons "Run (⌘↵)" (Cmd+Return shortcut),
"Paste code", "Open .py file…", "Copy code"; an "Ask Claude" box: `claude_request` QPlainTextEdit (placeholder e.g. "Describe the plot you
want, e.g. Plot column 2 vs column 1 of data.csv as red dots with a linear fit"), `claude_button`, checkbox "Let Claude look at the current
result", data-file list with Add/Remove; `status` label (green "Rendered in 1.2 s" / red error) and a collapsible log.
Image page: "Choose image…" (PNG, JPG, TIFF, PDF), file name, small preview.
No panel selected: hint text. Plain-language texts throughout (the user is not a programmer).

### Menus / toolbar (macOS conventions, Cmd shortcuts)
File: New (⌘N, asks template), Open… (⌘O), Save (⌘S), Save As… (⇧⌘S), Export for Word (PNG 600 dpi)…, Export for Word (TIFF 600 dpi)…,
Export for Overleaf (PDF + LaTeX)… (shows the snippet, says it is on the clipboard), Settings… (interpreter for code panels, data folder).
Layout: every template; Add panel; Remove selected panel. A toolbar with the most used actions (icons from QStyle standard icons ok).
Page settings bar (top or left dock): page preset combo (+ "Custom"), width, height, gap (mm spin boxes), font preset, font size,
label format, label bold, label size. Closing with unsaved changes asks Save / Don't Save / Cancel.

===================================================================================================
## v0.2 additions (2026-12-12)

Core (done by Claude, tested in tests/test_v2_core.py):
- `figstudio/shapes.py`: `SHAPE_KINDS = ("rect","ellipse","line","arrow","text")`, dataclass `Shape(kind, x, y, w, h, stroke="#000000"|None,
  fill=None|"#RRGGBB", line_width_pt=1.0, dash=False, text="", font_size_pt=8.0, bold=False, text_color="#000000", id=auto)`,
  `to_dict()/from_dict()`. mm, top-left origin. line/arrow run from (x, y) to (x+w, y+h) (w/h may be negative); others: (x,y) top-left, w,h size.
  Text boxes: text drawn top-left with 0.8 mm padding, explicit line breaks only (no wrapping), outline/fill drawn only if stroke/fill set.
  Arrow: head at the (x+w, y+h) end.
- `project.Panel.fit` ("contain" | "stretch" | "cover"), `project.Panel.crop` (left, top, right, bottom fractions, each >= 0, l+r <= 0.95, t+b <= 0.95),
  `project.Project.shapes: list[Shape]` (drawing order = list order; later = on top). All saved/loaded.
- `compose.Placement(rect, path, label, fit="contain", crop=(0,0,0,0))`; `compose.compose_pdf(..., shapes=None)`: panels, then shapes, then labels.
  "cover" = fill the slot keeping proportions, centred, cutting off the overflow. Crop applies before fitting. Images: crop in pixels. PDFs: clipped, stay vector.
- `compose.export_pptx(pdf, pptx_path, dpi=600) -> int` adds the figure as the last slide (new 16:9 file if missing), real size or shrunk to 95 % of the slide,
  centred, on the "Blank" layout. Raises RuntimeError when the file is open in PowerPoint (~$ lock file) or cannot be written; ValueError if not a .pptx.

GUI (Codex job, tests/test_gui_v2.py):
MainWindow new public methods (each marks the project modified, refreshes canvas + inspector, and re-renders nothing unless needed):
- `set_panel_fit(panel_id, fit)`, `set_panel_crop(panel_id, crop)` (validated; ValueError on bad values).
- `add_shape(shape: Shape) -> str` (appends, selects it, returns id), `update_shape(shape_id, **changes)`, `remove_shape(shape_id)`,
  `select_shape(shape_id | None)`, `selected_shape: str | None`, `move_shape_order(shape_id, +1 | -1)` (forward / backward).
- `export(...)` and `export_for_overleaf(...)` now pass fit/crop and `shapes=project.shapes` to compose.
- `export_pptx(path) -> int`: compose the PDF (temp), compose.export_pptx; returns the slide number.
  Menu File: "Export to PowerPoint slide…" (choose an existing .pptx or type a new name; do not ask "replace?" for an existing file,
  because it is appended to); afterwards a message "Added as slide N of <file>." Errors shown in plain language.
PageCanvas:
- Preview of image panels honours fit and crop exactly as the export does (contain / stretch / cover, cropped part only).
- Shapes are drawn above panels (and below labels) with the same look as the export (pt -> mm for line widths and font sizes; text font = project font preset family).
- Drawing tools: a small tool strip (toolbar or floating on the canvas): Select (V), Box (R), Ellipse (E), Line (L), Arrow (A), Text (T).
  With a drawing tool, press-drag on the page creates the shape (Shift: square / circle / 45° lines); a click without drag on Text creates a 40 x 8 mm box and starts editing.
  After creating, the tool returns to Select. Text tool default: no outline, no fill, 8 pt, the text "Text".
- Select tool: clicking a shape selects it (shapes take priority over panels); drag moves it; handles resize it (8 handles for boxes/ellipses/text,
  2 end handles for lines/arrows); Delete/Backspace removes the selected shape; double-click a text box edits its text in place (or focuses the inspector's text field).
  Arrow keys nudge 0.5 mm (Shift: 5 mm). Shapes must not start panel drag-and-drop.
- Crop mode for an image panel: `start_crop(panel_id)`: the whole source image is shown in the panel's slot (contain) with the cropped-away parts dimmed and a
  crop rectangle with edge and corner handles; dragging updates the crop; Enter or a "Done" button finishes (`finish_crop()`), Esc cancels (`cancel_crop()`).
- Public methods for tests (and used by the mouse code): `shape_at(x_mm, y_mm) -> str | None`,
  `create_shape_by_drag(kind, x0, y0, x1, y1, constrain=False) -> str`, `move_shape_by(shape_id, dx_mm, dy_mm)`,
  `drag_shape_handle(shape_id, handle, x_mm, y_mm)` with handle in {"tl","t","tr","r","br","b","bl","l"} (boxes) or {"p1","p2"} (lines/arrows),
  `start_crop(panel_id)`, `drag_crop_edge(edge, x_mm, y_mm)` with edge in {"l","t","r","b"} given as a page position inside the panel's slot,
  `finish_crop()`, `cancel_crop()`, `crop_active: bool`.
PanelInspector:
- Image page: "Fit" combo with "Keep proportions" (contain), "Stretch to fill" (stretch), "Fill and crop" (cover); a "Crop…" button (enters crop mode)
  and "Reset crop". A small hint: "Stretching changes the proportions; some journals do not allow this for micrographs."
- Shape page (shown when a shape is selected): kind title; Outline colour (colour button + "None"), Fill colour (colour button + "None"), Line width (pt),
  Dashed; for text boxes: multi-line text, font size, bold, text colour; buttons Bring forward / Send backward / Delete. Colour pickers: QColorDialog
  (skip when FIGSTUDIO_NO_PROMPTS=1).

===================================================================================================
## v0.3 additions (2026-12-12): scientific icons, light beams, photon arrows

Why: the user (optics / plasmonics / single-molecule PhD) wants BioRender-like schematics of optics setups, microscopes and nanoparticles that are
scientifically right and need NO licence for any journal. Therefore every icon is drawn new for this project and dedicated to the public domain
(CC0, see figstudio/resources/icons/LICENSE.txt). No icon may be copied or traced from any other library, website, paper or BioRender.

### Icon files (authoring rules: docs/specs/ICONS.md)
- `figstudio/resources/icons/<category>/<name>.svg`, categories (folder = category id): `optics`, `microscopy`, `nanoparticles`, `molecules`.
- `figstudio/resources/icons/<category>/index.json`: list of `{"name": "laser", "title": "Laser", "keywords": ["..."], "main": "#rrggbb" | null,
  "accent": "#rrggbb" | null, "width_mm": 20}`. Icon id = `"<category>/<name>"`. `main`/`accent` = the icon's default colour for its recolourable
  parts (null = the icon has no such parts). `width_mm` = default width when inserted.
- Category titles (display order): optics "Optics", microscopy "Microscopy", nanoparticles "Nanoparticles", molecules "Molecules & surfaces".

### figstudio/icons.py  (no Qt import; numpy + matplotlib.path only)
```python
CATEGORIES: dict[str, str]          # id -> title, in display order (above)
TONES = ("main", "main-light", "main-lighter", "main-dark", "accent", "accent-light", "accent-dark")
def tone(color: str, name: str) -> str   # "#rrggbb"; main/accent: color itself; *-light: mix 45 % white; *-lighter: 75 % white; *-dark: mix 35 % black
@dataclass(frozen=True) class IconInfo: id: str; title: str; category: str; keywords: tuple[str, ...]; main: str | None; accent: str | None;
                                        width_mm: float; aspect: float   # aspect = viewBox height / width
@dataclass class Prim: vertices: np.ndarray (N, 2) float, viewBox units, y down; codes: np.ndarray (N,) uint8 (matplotlib.path.Path codes:
                       MOVETO, LINETO, CURVE3, CURVE4, CLOSEPOLY); fill: str | None ("#rrggbb"); fill_alpha: float; stroke: str | None;
                       stroke_alpha: float; stroke_width: float (viewBox units); cap: "butt"|"round"|"square"; join: "miter"|"round"|"bevel";
                       evenodd: bool (always False: fill rule is nonzero everywhere; holes = reversed inner outline); fill_tone: str | None; stroke_tone: str | None
@dataclass class IconGraphic: width: float; height: float; prims: list[Prim]      # viewBox size; prims in painting order
def parse_svg(text: str) -> IconGraphic      # strict subset (ICONS.md); anything outside it -> ValueError naming the element/attribute
def library() -> list[IconInfo]              # all icons, category order then index.json order; cached
def get(icon_id: str) -> IconInfo            # KeyError for unknown ids
def search(query: str) -> list[IconInfo]     # case-insensitive; every word must match title, name, keywords or category title; "" -> all
def graphic(icon_id: str, main: str | None = None, accent: str | None = None) -> IconGraphic
    # parsed (cached) + recoloured: a prim whose fill_tone/stroke_tone starts with "main" gets tone(main, that tone) if main is given,
    # same for accent; otherwise the colours written in the file stay. Returns a new object (cache not mutated).
def transform(shape) -> np.ndarray           # 3x3 affine: viewBox -> page mm. Scale viewBox to the shape box (w, h; stretch), mirror
                                             # horizontally inside the box if shape.flip, then rotate by shape.rotation degrees clockwise
                                             # (y down) about the box centre.
def page_paths(shape) -> list[tuple[Prim, np.ndarray]]   # each prim with its vertices mapped to page mm (codes unchanged)
def stroke_scale(shape) -> float             # mm per viewBox unit for stroke widths = sqrt(|w * h| / (vb_w * vb_h))
```

### figstudio/shapes.py
`SHAPE_KINDS = ("rect","ellipse","line","arrow","text","icon","beam","wave")`. New `Shape` fields (all with defaults, old files load unchanged):
`icon: str = ""` (icon id, kind "icon"), `icon_main: str | None = None`, `icon_accent: str | None = None` (None = icon's own colours),
`rotation: float = 0.0` (degrees clockwise about the box centre; kind "icon" only), `flip: bool = False` (mirror left-right; "icon" only),
`opacity: float = 1.0` (0..1; used by "icon" and "beam"), `beam_start_mm: float = 2.0`, `beam_end_mm: float = 2.0` ("beam": full width of the
beam at (x, y) and at (x+w, y+h); 0 = focused to a point), `wave_amp_mm: float = 0.8`, `wave_len_mm: float = 2.0` ("wave").
- "icon": (x, y) top-left, w, h size of the un-rotated box. `Shape(kind="icon")` with an empty or unknown icon id -> ValueError in __post_init__
  only if the id is empty (unknown ids are allowed so a file from a newer version still loads; they draw as a dashed grey box).
- "beam" and "wave" are line-like: from (x, y) to (x+w, y+h) like "line".
- "beam": filled quadrilateral (the light cone/beam): corners at start ± beam_start_mm/2 and end ± beam_end_mm/2 perpendicular to the axis;
  fill = shape.fill (default when created in the GUI: "#e8382f"), alpha = opacity (GUI default 0.45), outline = stroke (GUI default None).
- "wave" (photon / light arrow): a sine wave along the axis, amplitude wave_amp_mm, wavelength wave_len_mm, starting at phase 0 at (x, y),
  colour = stroke, width = line_width_pt, ending in the same filled arrow head as "arrow" at (x+w, y+h); the last head-length of the axis is
  straight (no wiggle inside the head). Sampled at >= 24 points per wavelength. Dashed honoured.

### figstudio/compose.py
`_draw_shape` draws the three new kinds as vector graphics (matplotlib PathPatch / Polygon / Line2D; no rasterising):
icons via `icons.page_paths` with stroke width in pt = prim.stroke_width * stroke_scale * PT_PER_MM, alpha = prim alpha * shape.opacity,
caps/joins as given; Qt must fill with Qt.WindingFill to match. Unknown icon id: dashed grey (#999999) rectangle. Painting order inside an icon = prim order.

### GUI (Codex job; tests/test_gui_v3.py)
- Tool strip: after Text add **Beam** (B), **Photon** (W, kind "wave"), and an **Icons** button (I) that shows/hides the Icon library panel.
- Icon library panel (dock on the left or a tab next to the inspector, the agent's choice): search field ("Search icons: laser, objective, nanorod…"),
  category filter (All + CATEGORIES titles), grid of icon previews (drawn with the same painter as the canvas, 64 px, title as tooltip and below).
  Click an icon = add it centred in the visible page area at its width_mm (height = width_mm * aspect); drag an icon onto the page = add it at the
  drop point (centre). After adding, the new shape is selected. A small note at the bottom: "All icons are original and free to use in any
  publication (public domain, CC0). No credit needed."
- Canvas: draws icon/beam/wave exactly like the export (shared geometry from figstudio.icons and one helper for beam/wave outline in
  figstudio/gui/drawing.py that matches compose). Icons: 8 resize handles on the rotated box; corner handles keep proportions, side handles
  stretch; a rotation handle 6 mm above the top-centre (drag to rotate; Shift = 15° steps). Hit test respects rotation (point inside the rotated box).
  Beam/Photon: created by press-drag like Line (Shift = 45° steps), 2 end handles p1/p2.
- `MainWindow.add_icon(icon_id: str, center_mm: tuple[float, float] | None = None) -> str` (None = centre of the page), returns shape id.
- `PageCanvas.drag_shape_handle(..., handle="rot", x_mm, y_mm)` sets rotation so the handle points at (x_mm, y_mm); corner handles keep aspect.
- Shape inspector, extra rows by kind:
  icon: icon title (read-only), Main colour (button + "Original"), Accent colour (only if the icon has an accent; button + "Original"),
  Rotation (°, -180..180, 0.5 steps), Flip (check box), Opacity (%), "Keep proportions" note is not needed.
  beam: Colour (fill), Opacity (%), Start width (mm), End width (mm), Outline colour (+ None).
  wave: Colour (stroke), Line width (pt), Amplitude (mm), Wavelength (mm), Dashed.
- Copy/paste: ⌘C/⌘V (Ctrl on Windows) duplicates the selected shape offset by +3 mm, ⌘D duplicates; works for all shape kinds.
- Exact names used by tests/test_gui_v3.py: `MainWindow.icon_library` (the panel widget) with `.search` (QLineEdit), `result_ids() -> list[str]`
  (ids currently shown, library order), `set_category(category_id | None)`, `activate(icon_id)` (= click: add_icon at the centre of the visible
  page area, or the page centre when the view is not shown), `licence_note() -> str`; `MainWindow.duplicate_shape(shape_id) -> str`;
  `ShapeInspector` attributes `rotation` (QDoubleSpinBox, degrees), `flip` (check box, `clicked` signal), `opacity` (spin box, percent),
  `beam_start`, `beam_end` (mm), `wave_amp`, `wave_len` (mm), plus `icon_main` / `icon_accent` colour controls.
- Corner handles of an icon keep proportions using the LARGER of the two scale factors (the dragged corner's opposite corner stays fixed,
  in the icon's rotated frame). Side handles stretch one dimension only. Minimum size 1 mm.
- Shape defaults when created in the GUI: beam fill "#e8382f", opacity 0.45, stroke None, beam_start_mm 2, beam_end_mm 2;
  wave stroke "#2ca02c", line_width_pt 1.0, wave_amp_mm 0.8, wave_len_mm 2.0.
