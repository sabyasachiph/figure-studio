# Figure Studio

Make multi-panel figures for your thesis (Word), papers (Word or Overleaf) and talks (PowerPoint).

## Install and start

**Mac:** the app is `Figure Studio.app` in the folder `Extreme SSD/Figure Studio/`. Double-click it.
- Keep it in the Dock: drag the app onto the Dock.
- Install it on the Mac later (optional): drag `Figure Studio.app` into the Applications folder. It then works without the SSD.
- The first time, macOS may say it can't check the app: right-click the app, choose **Open**, then **Open** again.

**Windows:** in `Figure Studio/For Windows/`, copy the zip to the Windows PC, right-click it, choose **Extract All…**, open the extracted folder and
double-click **Install Figure Studio** (needs internet once, about 500 MB, no administrator rights). Then start it from the Desktop or Start menu.
`Uninstall Figure Studio` removes it again. See `READ ME FIRST (Windows).txt` in the zip.

## Make a figure
1. **Page**: in the top bar pick the page size (thesis 160 mm, journal 85 / 120 / 180 mm, or your own width and height)
   and the **Figure font** that matches your document: *Word: Arial*, *Word: Times New Roman* or *LaTeX: Computer Modern*.
2. **Layout**: choose a template from **Layout**. **Add panel** / **Remove** add or remove panels.
3. **Fill a panel**: click it, then on the right choose **Content**:
   - **Python code**: type or paste matplotlib code, or open a `.py` file, then **Run** (⌘↵ / Ctrl+Enter).
     Don't set the figure size or fonts: the app does that so all panels match.
   - **Ask Claude**: describe the plot (e.g. "plot column 2 vs column 1 of data.csv as red dots with a linear fit"), add your data files,
     click **Ask Claude**. The code appears in the editor; change it as you like. Needs Claude Code installed and signed in on that computer.
   - **Image**: choose a PNG, JPG, TIFF or PDF (an already-made plot, a microscope image…).
4. **Stretch and crop images**: with an image panel selected, choose **Fit**:
   *Keep proportions* (default), *Stretch to fill* (fills the panel, changes proportions) or *Fill and crop* (fills the panel, trims the overflow).
   **Crop…** lets you drag the edges to keep only part of the image; **Done** to finish, **Reset crop** to undo. Your original file is never changed.
   Note: some journals do not allow stretched micrographs.
   **Python plots can be cropped too**: select the plot panel and click **Crop…** next to **Run**. The plot is redrawn larger behind the
   scenes so the part you keep fills the panel with text and lines at their true size (not blown up). To zoom into a data range instead,
   change the axis limits in the code or ask Claude (e.g. "show only 500–700 nm").
   **Make a picture or plot smaller or bigger inside its panel**: select the panel and drag one of the small square handles
   around the picture (towards the middle = smaller, outwards = bigger), or type a **Size** in percent (20–400 %; **100 %** resets).
   Smaller leaves white space around it; bigger zooms in from the centre. Everything in it scales, text included, and the export matches.
5. **Rearrange**: drag a panel onto another panel's centre to swap them, or onto an edge to put it on that side. Drag the gaps between panels to resize.
   Labels a), b), c) follow automatically; change their style in **Panel labels**, or per panel type your own label or hide it.
6. **Shapes and text**: the tool strip above the page has **Box, Ellipse, Line, Arrow, Text**. Pick a tool and drag on the page
   (hold Shift for squares, circles and straight lines). Click a shape to select it: drag to move, drag the small handles to resize,
   Delete to remove, double-click a text box to edit its text. Colours, fill, line width, dashes and text size are on the right.
   *Bring forward / Send backward* change which shape is on top.
7. **Export** (blue button, top right):
   - **For Word**: PNG or TIFF at 600 dpi. In Word, set the picture width to your page size.
   - **For Overleaf**: a PDF (sharp at any zoom). The LaTeX lines to include it are copied to the clipboard: paste them in your .tex file and upload the PDF.
   - **To PowerPoint**: choose an existing presentation (the figure is added as a new last slide, in that file's design) or type a new name.
     Close the file in PowerPoint first.
8. **Save** (⌘S / Ctrl+S) keeps everything (layout, code, images, shapes) in one `.figstudio` file; double-click it later to continue.

Code panels use your own Python (the main environment on the SSD) when it is there, so your packages work; otherwise the app's
built-in Python with numpy and matplotlib. Change it in **File > Settings**.

## Icons, light beams and photons

- Open **Icons** (I). Search for a word like *laser* or *objective*, or choose a category. Click an icon to add it in the middle of the visible page, or drag it where you want it.
- Select the icon to change its colours on the right. **Original** restores a colour. Drag a corner to keep the proportions, or a side to stretch it. Drag the round handle to rotate, holding Shift for 15° steps. You can also type an angle or choose **Flip**.
- Choose **Beam** (B) or **Photon** (W) and drag from start to end. Hold Shift for 45° steps. Set either beam width to zero to focus the light to a point. For a photon arrow, adjust **Amplitude** for taller waves or **Wavelength** to space them farther apart.
- Press **⌘D** (Ctrl+D on Windows) to duplicate any selected shape.

All icons are original and free to use in any publication (public domain, CC0). No credit needed.

## Download

Ready-made apps for Mac (Apple silicon) and Windows are on the
[Releases page](https://github.com/sabyasachiph/figure-studio/releases).
The Mac app is not signed by a registered Apple developer: the first time, right-click it, choose **Open**, then **Open** again.

## Licence

MIT: see [LICENSE](LICENSE).
