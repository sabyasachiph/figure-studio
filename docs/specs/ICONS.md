# Figure Studio icon authoring guide (binding)

Every icon is drawn new, by hand, for Figure Studio and dedicated to the public domain (CC0). Never copy, trace or adapt artwork from
BioRender, Servier, Bioicons, ComponentLibrary, Thorlabs, Nikon/Zeiss/Olympus, Wikipedia or any paper. Draw from your knowledge of the real object.

## Who uses them
A PhD researcher in optics / plasmonics / single-molecule fluorescence makes figures for a thesis and for journals (Nature-family, ACS, Optica).
Icons must be **scientifically right** (a reviewer in optics must not wince), clean, and consistent with each other.

## File format: a strict SVG subset (parsed by figstudio/icons.py, which rejects anything else)
- Root: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 W H">`: the **longer side is 100**, the other follows the object's proportions
  (a lens: `0 0 30 100`; a laser: `0 0 100 43`).
  No width/height needed. Coordinates: y down.
- Elements: `g`, `path`, `rect` (x, y, width, height, optional rx/ry), `circle`, `ellipse`, `line`, `polyline`, `polygon`. Also allowed and ignored:
  `title`, `desc`, comments.
  NOT allowed: text, gradients, patterns, filters, masks, clipPath, use/defs/symbol, image, style elements or style="" attributes, CSS.
- Path data: commands M m L l H h V v C c S s Q q T t Z z only. **No arcs (A/a)**: build curves from cubic Béziers
  (a circle quarter = control points at 0.5523 × radius).
- Attributes (presentation attributes only; inherited from `g` like SVG): `fill`, `stroke`, `stroke-width`, `opacity`, `fill-opacity`,
  `stroke-opacity`, `stroke-linecap` (butt/round/square), `stroke-linejoin` (miter/round/bevel), `fill-rule` (nonzero only: make a hole by drawing the inner outline in the opposite direction),
  `transform` (matrix, translate, scale, rotate(a [cx cy]), skewX, skewY; lists allowed), `class` (recolour tokens below), `id`.
  Defaults as SVG: fill black, stroke none, stroke-width 1, opacity 1.
- Colours: `#rgb`, `#rrggbb`, `none`, `white`, `black`.

## Recolouring
The user can change an icon's **main** colour (e.g. gold → silver nanoparticle, red → green laser) and, if it has one, its **accent** colour.
Mark recolourable paint with class tokens: `fill-<tone>` and/or `stroke-<tone>`, tone in
`main, main-light, main-lighter, main-dark, accent, accent-light, accent-dark`, e.g. `class="fill-main stroke-main-dark"`.
Class tokens are inherited from `g` (a child's own `fill-*` overrides the inherited fill token; same for stroke).
Write the real default colours in fill/stroke too, so the file looks right as is. Use exactly the tone formula for defaults:
light = mix 45 % white, lighter = mix 75 % white, dark = mix 35 % black (`python tools/icon_tones.py "#d4a017"` prints them).
Fixed materials (glass, steel, black anodised aluminium, labels) keep fixed colours and no class.

## Style (keep all icons consistent)
- Look: clean "flat with soft volume" like BioRender: a base fill, one darker shade shape on the shadow side (light comes from the top-left),
  one lighter highlight shape (often `fill="white"` with `opacity="0.35"..0.6`), and an outline.
- Outline: `stroke-width` 1.2 (viewBox units; longer side = 100), colour = the dark tone of the part (or #2b2b2b for black/grey hardware), round joins.
- Hardware palette: anodised black #2f3437 (shade #1f2326, highlight #5a6166), steel/aluminium #b8bec4 (shade #8d949b, highlight #e3e7ea),
  glass/optics #cfe8f3 with opacity 0.85 and outline #7fa9bd, white plastic #f2f2f2. Gold default #d4a017. Silver #c0c6cc. Laser red #e8382f.
- No text, letters or numbers inside icons (labels are added with text boxes). No drop shadows outside the object. Leave ~2 units margin.
- Orientation conventions: optics are drawn so light travels **left → right** along the horizontal centre line (optical axis at y = H/2)
  unless stated, centred on the optical axis; microscope objectives point **up** (inverted microscope: sample above the objective); nanoparticles in a slight 3D view.

## Scientific correctness checklist (examples of what reviewers notice)
- Lenses: biconvex thick in the middle, thin at the edge; plano-convex has one flat side; biconcave thin in the middle; drawn as side profiles.
- Mirrors: reflective front surface (thin bright line) + substrate with a hatched or dark back. Dichroic: thin glass plate (drawn as a slab at 45° in its own
  icon, i.e. rotated 45° in the file). Beam-splitter cube: a square with the diagonal coating line.
- Objective: barrel with a knurled/ribbed ring, a stepped narrowing nose, front lens at the tip; oil objective: the same with a coloured ring band
  (conventionally black for oil) and a drop of oil on the front lens. Long, narrow, metallic.
- Cameras / detectors: camera body with a lens mount/C-mount opening facing left; APD/SPAD: small housing with a fibre/aperture; PMT: glass tube with
  dynode chain visible inside (simplified). Spectrometer: box with entrance slit, the user may draw the grating separately.
- Gold nanorod: hemispherical caps (not flat), aspect ~3:1; nanostar: a core with 6-8 sharp tapered spikes in 3D-ish view; nanocube: slightly
  rounded edges, three visible faces; bipyramid: two pentagonal pyramids base-to-base, sharp tips; triangular nanoprism: flat triangle with thickness.
  Core-shell: show the core through a cut-away (quarter removed) or a translucent shell. NP on a mirror (NPoM): sphere on a thin gap layer on a gold film.
- DNA: right-handed double helix with major and minor grooves and base-pair rungs; single strand as a flexible line with bases.
- Antibody: Y shape, 2 heavy + 2 light chains (Fab arms with light chain on the outer side), Fc stem. Fluorophore: small molecule with a soft
  glow (several concentric translucent circles), main colour = emission colour.

## Workflow and checks
1. Write the SVG and add its entry to `<category>/index.json` (keep index.json valid JSON; titles in sentence case, e.g. "Plano-convex lens").
2. Run `python tools/icon_sheet.py <category>` → writes `/Volumes/PyEnv/tmp/icon-sheets/<category>.png` (all icons in default colours and
   recoloured). Open it and look at every icon at full size and at 24 px. Fix anything wrong, crude or inconsistent.
3. `pytest -q tests/test_icons.py` must pass (parses every icon, checks index.json, ids, colours, tone formula, no forbidden content).

## Icon list (first release)
optics (Claude): laser, laser-diode, led, lamp, lens-biconvex, lens-planoconvex, lens-biconcave, mirror, dichroic, beamsplitter-cube, polarizer,
waveplate, filter, nd-filter, iris, pinhole, prism, grating, fiber, fiber-collimator, camera, photodiode, spad, pmt, spectrometer, galvo-mirror.
microscopy (Claude): objective, objective-oil, inverted-microscope, coverslip, glass-slide, oil-drop, flow-cell, xy-stage, piezo-stage, petri-dish,
cuvette, condenser.
nanoparticles (agy): sphere, rod, star, cube, prism-triangle, bipyramid, core-shell, nanoshell, disk, sphere-dimer, rod-dimer, cluster,
np-on-mirror, rod-ligands, sphere-dna.
molecules (agy): fluorophore, dye-molecule, dna-double, dna-single, protein, antibody, streptavidin, quantum-dot, glass-substrate, gold-film,
hotspot, lipid-bilayer.
