# CAD floor plan (DXF or PDF) to 3D model and viewer: design

Status: approved. Items marked **(my call)** were chosen by Claude and can be changed.

## Intent

Turn a CAD floor plan (DXF, or a PDF exported from CAD) into a 3D model that matches the drawing, and view it in a browser. Accuracy that can be checked is how we aim to stand out. A walkthrough video comes later, rendered from this same model.

## Goals

- Walls, doors and windows sit where the drawing puts them, at true scale.
- The user can see, on top of the original drawing, what was read and what was not.
- Every model comes with an accuracy report.

## Not in this version

- Walkthrough video
- Images and scanned PDFs (these are pictures, and would need AI detection)
- More than one floor, roofs, stairs
- Furniture models and photorealistic materials
- Editing the plan (fix it in CAD and upload again)

## Failure, even if it runs

- The model looks plausible but a wall is missing or moved and nothing says so.
- A wall, door or window is invented.

## Approaches

| Approach | Trade-off | Verdict |
|---|---|---|
| Read the drawing's line data (DXF or CAD-exported PDF) | Positions come from the file; must work out which lines are walls | **Chosen**, since the files come from CAD |
| Detect from an image of the plan | Works on scans; not exact | Dropped for now |
| Trace by hand | Slow; Pascal Editor already offers it | Dropped |

## How it works

**No AI is used to work out the geometry (my call).** Reading and building are rule-based, so the same file gives the same model.

1. **Upload** a DXF or PDF file. **Decided:** DWG is accepted too, converted to DXF by LibreDWG or the ODA File Converter, installed separately. The result is marked as converted.
2. **Confirm units and layers.** The app reads the drawing's units and guesses which layers hold walls, doors and windows. You confirm or correct the guess. If units are missing, you must choose them.
   - **PDF differs:** it has no real-world units, usually no blocks, and layers only sometimes. The scale comes from its dimension labels (see below). Without layers, you select walls, doors and windows by line style (weight and colour) or by area. A scanned PDF is detected and refused with an explanation.
   - **PDF dimensions:** text stored in the PDF is read directly. Where the numbers are drawn as line shapes, OCR (Tesseract, run locally) reads them. OCR is a small trained model, the one exception to "no AI". Each value is shown on the drawing beside its dimension line and can be clicked and corrected. The scale is worked out from all readings together, and any that disagree are highlighted. If none can be read, you pick two points and type the length.
   - **Decided:** editing a value only corrects what OCR or text reading got wrong and updates the scale. It does not move or resize individual walls.
3. **Read the geometry.**
   - Walls: pairs of parallel lines or concentric arcs, giving position and thickness.
   - Doors and windows: CAD blocks and door swing arcs, attached to the wall they sit in. Where the drawing breaks a wall at an opening, the two sides are treated as one wall with a hole.
   - Rooms: closed areas between walls, named from text inside them.
4. **Check screen.** The read result is drawn over the original linework. Unpaired wall lines, unattached doors or windows, gaps and unclosed rooms are highlighted.
5. **3D view.** Orbit and top-down views, with the drawing shown on the floor. Click a wall or room to see its size. Export the model as a .glb file.

**Heights (my call):** walls 2.7 m, doors 2.1 m, window sill 0.9 m and head 2.1 m. All adjustable, and shown as assumed in the report.

## Accuracy report and targets (my call)

| Measure | Target |
|---|---|
| Model wall faces compared with the source lines (PDF: after scale is set) | within 1 cm |
| Model lengths compared with the drawing's own dimension labels | within 1%, mismatches listed |
| Doors and windows read, out of those on the confirmed layers | all, or each miss listed |
| Wall-layer linework that was not used | listed and highlighted |
| Upload to 3D view, after layers are confirmed | under 30 seconds |

## Parts

- **Readers (Python):** ezdxf for DXF, pypdfium2 or pdfplumber for PDF. Both produce the same linework, so everything after reading is shared. File in, a plain building description (walls, openings, rooms, warnings) out. Usable and testable without the web page.
- **Web app:** a small Python server, with the check screen and a Three.js 3D view in the browser.

## Testing

- Generated DXF and PDF drawings where the true walls, doors, windows and dimensions are known, including PDFs with numbers drawn as line shapes.
- At least one real drawing from you. Layer and block habits differ a lot between offices, so generated files alone prove little.

## Left to the builder

Code layout, web framework, how lines are paired into walls, and the visual style.

## Known risks

- Messy drawings (everything on one layer, walls drawn as single lines) will read poorly. The app reports this rather than guessing.
- Sizes of doors and windows depend on how their blocks were drawn.
- PDFs will read less reliably than DXF, and need more of your input. Use DXF when you have both.
