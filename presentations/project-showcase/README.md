# Project showcase: Bangladesh National Agricultural Digital Twin

Prepared 31 October 2026 from repository evidence. Nothing in the application or datasets was modified to produce it.

| Folder | Contents |
|---|---|
| presentation/ | `Bangladesh_Agricultural_Digital_Twin_Project_Showcase.pptx`: 28 editable slides with speaker notes embedded |
| pdf/ | Slide PDF export, plus `Executive_Summary.pdf` (one page) |
| speaker-notes/ | `Speaker_Notes.md`: the same notes as the PPTX, for printing |
| evidence/ | `Evidence_Register.md` / `.csv`: claims mapped to files, tests, screenshots and dates, with verification status and documentation discrepancies |
| assets/screenshots/ | Authentic application captures (copied from `.tmp-*.png` and `docs/screenshots/`), plus crops used on slides |
| assets/rendered/ | Maps drawn from the COD-AB v03 source GeoJSON (labelled on slides as renders, not screenshots) |
| source/ | Generators: `build_deck.js` (pptxgenjs), `notes.js`, `render_maps.py`, `build_docs.py`, `executive_summary.html` |

## Rebuild

```bash
# maps (needs geopandas, matplotlib)
python3 source/render_maps.py /path/to/unzipped/cod-ab-geojson/
# deck (needs pptxgenjs, react-icons, react, react-dom, sharp; PPTX_SKILL points at a folder containing scripts/apply_theme.js)
node source/build_deck.js presentation
# notes + evidence register
python3 source/build_docs.py .
```

Fonts: Cambria (headings) and Calibri (body). The PDF was rendered with LibreOffice using metric-compatible substitutes (Caladea and Carlito).
