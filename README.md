# floorlab3d

Turn a CAD floor plan (DXF, or a PDF exported from CAD) into a 3D model (DWG too, with a converter), check it against the drawing, and export it as `.glb`.

No AI is used for the geometry. OCR (Tesseract, run locally) reads dimension numbers that a PDF draws as shapes.

## Install and run

You need Python 3.11 or newer, and Tesseract for PDFs with outlined numbers (`apt install tesseract-ocr` or `brew install tesseract`).

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
python -m floorlab3d.server
```

Then open http://127.0.0.1:8000.

### DWG files

DWG is converted to DXF by a separate program that you install: either [LibreDWG](https://github.com/LibreDWG/libredwg/releases) (`brew install libredwg`, or build it from source so that `dwg2dxf` is on your PATH) or the ODA File Converter. Conversion can lose objects, so compare the result with your drawing, and prefer a DXF exported from your CAD program when you can.

## Use

1. Upload a DXF, DWG or PDF.
2. Check which layers (DXF) or line styles (PDF) hold walls, doors and windows.
3. PDF only: click any highlighted dimension that was read wrongly. With no dimensions, set the scale from two points.
Room outlines already in the drawing (a layer such as `AREA-ASSIGN`) are used as drawn, with their room numbers and uses. Long window-layer runs that sit in no wall become glass walls.

The 3D view has floors and furniture chosen from each room's use or name; they are placed by simple rules and are not in your drawing. **PNG**, **JPG** and **PDF** save the view as you have turned it.

A sheet with several titled floor plans is split into floors; elevations and sections are left out. You can also upload one file for each floor, or shift-drag a plan and add it as a floor. With two or more floors you get a view per floor and a whole-house view you can cut open (**Section**) or pull apart (**Spread floors**). Floors are lined up by their walls; check that they sit correctly.

4. Build 3D. Read the report: anything not understood is listed and highlighted, not guessed.

## Limits

- One floor. Walls must be drawn as two faces, 5 to 40 cm apart.
- Heights are assumed (walls 2.7 m, doors 2.1 m, windows 0.9 to 2.1 m) and can be changed.
- Scanned or photographed PDFs are refused.
- PDF walls are picked by line style or area, not by PDF layer.
- **Accuracy has only been verified on generated test drawings, not on real ones.**

## Tests

```bash
pip install -e '.[dev]'
pytest
node tests/e2e.js   # needs Node, Playwright and a Chromium browser
```

[Design](docs/superpowers/specs/2026-12-25-cad-to-3d-design.md) · [Build plan](docs/superpowers/plans/2026-12-25-cad-to-3d.md)
