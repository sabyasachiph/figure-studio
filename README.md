# Figure Studio

Make multi-panel figures for your thesis (Word) and papers (Word or Overleaf).

## Start
Double-click **Figure Studio** in `Extreme SSD/Python GUIs for analysis/Mac Launchers/` (drag it to the Dock to keep it there).
The SSD must be plugged in and unlocked.

## Make a figure
1. **Page**: in the top bar pick the page size (thesis 160 mm, journal single 85 mm, 1.5 column 120 mm, double 180 mm, or type your own width/height)
   and the **Plot font** that matches your document: *Word: Arial*, *Word: Times New Roman*, or *LaTeX: Computer Modern*.
2. **Layout**: choose a template from **Layout**. Add or remove panels with **Add panel** / **Remove**.
3. **Fill a panel**: click it, then on the right choose **Content**:
   - **Python code**: type or paste matplotlib code, or open a `.py` file, then **Run** (⌘↵).
     Don't set the figure size or fonts; the app does that so all panels match. `FIG_SIZE` holds the panel size if you need it.
   - **Ask Claude**: describe the plot (e.g. "plot column 2 vs column 1 of data.csv as red dots with a linear fit"), add your data files,
     click **Ask Claude**. The code appears in the editor; change it as you like. Tick "Let Claude look at the current result" to have it fix what it sees.
   - **Image**: choose a PNG, JPG, TIFF or PDF of an already-made plot or a microscope image. It is never stretched.
4. **Rearrange**: drag a panel onto another panel's centre to swap them, or onto an edge to put it on that side. Drag the gaps between panels to resize.
   Labels a), b), c) follow automatically. Change their style in **Panel labels**; per panel you can type your own label or hide it.
5. **Export**:
   - **For Word**: PNG or TIFF at 600 dpi. Insert it in Word and set its width to the page size you chose.
   - **For Overleaf**: a PDF (sharp at any zoom). The LaTeX lines to include it are copied to the clipboard: paste them in your .tex file and upload the PDF.
6. **Save** (⌘S) keeps everything (layout, code, images) in one `.figstudio` file so you can change the figure later.

Code panels run in your main Python environment (`/Volumes/PyEnv/venv`), so your own packages work. Change this in File > Settings.
