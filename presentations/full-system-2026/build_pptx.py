#!/usr/bin/env python3
"""Generate editable 14-slide PowerPoint (.pptx) with embedded speaker notes.

Run with: uvx --with python-pptx python presentations/full-system-2026/build_pptx.py
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

OUT = Path(__file__).resolve().parent / "Bangladesh_Agricultural_Digital_Twin_Full_Showcase_2026.pptx"

FOREST = RGBColor(0x1F, 0x4D, 0x3A)
DARK = RGBColor(0x0F, 0x24, 0x1D)
NAVY = RGBColor(0x14, 0x21, 0x3D)
TEAL = RGBColor(0x1E, 0x7F, 0x74)
GOLD = RGBColor(0xC9, 0xA2, 0x27)
LIGHT = RGBColor(0xF4, 0xF7, 0xF5)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MUTED = RGBColor(0x51, 0x60, 0x72)
INK = RGBColor(0x18, 0x22, 0x2F)


def _set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_header(slide, kicker: str, title: str, dark: bool = False) -> None:
    kb = slide.shapes.add_textbox(Inches(0.6), Inches(0.3), Inches(12.1), Inches(0.32))
    kp = kb.text_frame.paragraphs[0]
    kp.text = kicker.upper()
    kp.font.size = Pt(11)
    kp.font.bold = True
    kp.font.color.rgb = GOLD if dark else TEAL

    tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.62), Inches(12.1), Inches(0.85))
    tf = tb.text_frame
    tf.word_wrap = True
    tp = tf.paragraphs[0]
    tp.text = title
    tp.font.name = "Georgia"
    tp.font.size = Pt(34 if dark else 28)
    tp.font.bold = True
    tp.font.color.rgb = WHITE if dark else NAVY


def _add_footer(slide, text: str, num: int, total: int, dark: bool = False) -> None:
    fb = slide.shapes.add_textbox(Inches(0.6), Inches(7.0), Inches(10.5), Inches(0.3))
    fp = fb.text_frame.paragraphs[0]
    fp.text = text
    fp.font.size = Pt(9.5)
    fp.font.color.rgb = RGBColor(0x9D, 0xB4, 0xA8) if dark else MUTED

    nb = slide.shapes.add_textbox(Inches(11.3), Inches(7.0), Inches(1.4), Inches(0.3))
    np_ = nb.text_frame.paragraphs[0]
    np_.text = f"Slide {num} / {total}"
    np_.font.size = Pt(9.5)
    np_.font.color.rgb = RGBColor(0x9D, 0xB4, 0xA8) if dark else MUTED


def _add_card(slide, x: float, y: float, w: float, h: float, title: str, body: str, dark: bool = False) -> None:
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = FOREST if dark else WHITE
    shape.line.color.rgb = GOLD if dark else RGBColor(0xD9, 0xE2, 0xDC)
    tf = shape.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.18)
    tf.margin_right = Inches(0.18)
    tf.margin_top = Inches(0.14)
    p0 = tf.paragraphs[0]
    p0.text = title
    p0.font.size = Pt(14)
    p0.font.bold = True
    p0.font.color.rgb = GOLD if dark else FOREST
    for line in body.split("\n"):
        p = tf.add_paragraph()
        p.text = line
        p.font.size = Pt(12)
        p.font.color.rgb = WHITE if dark else INK
        p.space_before = Pt(4)


def _add_table(slide, x: float, y: float, w: float, h: float, headers: list[str], rows: list[list[str]]) -> None:
    tbl = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(x), Inches(y), Inches(w), Inches(h)).table
    for j, hdr in enumerate(headers):
        cell = tbl.cell(0, j)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        p = cell.text_frame.paragraphs[0]
        p.text = hdr
        p.font.size = Pt(10.5)
        p.font.bold = True
        p.font.color.rgb = WHITE
    for i, row in enumerate(rows, start=1):
        for j, val in enumerate(row):
            cell = tbl.cell(i, j)
            cell.fill.solid()
            cell.fill.fore_color.rgb = WHITE if i % 2 == 1 else LIGHT
            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.size = Pt(10.5)
            p.font.color.rgb = INK


def build() -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    slides_spec = [
        (
            True,
            "Executive & Technical Showcase · 30 December 2026",
            "Bangladesh National Agricultural Digital Twin",
            "A modular, spatially explicit decision-support platform unifying 2D/3D geography, crop forecasting, economics, water & climate intelligence, food security, policy simulation, and operational readiness across all 64 districts.",
            [
                ("112 / 144", "Requirements Implemented\n(Milestones A–G complete)"),
                ("117 / 144", "Automated-Tested\n(Pytest + Vitest + Playwright)"),
                ("18 / 18 PASS", "Cross-Field Accuracy Checks\n(40,000 Monte Carlo draws)"),
                ("0 Validated", "Honest SCI-08 Peer-Review Gate\n(GOV-01 remains BLOCKED)"),
            ],
            "Welcome. Today we present the full Bangladesh National Agricultural Digital Twin prototype (Milestones A through G). Every metric comes from checksummed datasets and verified automated tests, while maintaining strict honesty about institutional and scientific gates.",
        ),
        (
            False,
            "Programme Overview · Milestones A–G",
            "Complete End-to-End Platform Across All 12 Modules",
            None,
            [
                ("Phases 0–2 · Geospatial (M01)", "• COD-AB v03: 8 divisions, 64 districts, 507 upazilas\n• MapLibre 2D + MVT overlays (WorldCover, HydroRIVERS)\n• Self-hosted OSM PMTiles basemap (54 MB, Range 206)\n• CesiumJS 3D Bandarban GLO-30 pilot (755 tiles)"),
                ("Phases 3–5 · Intelligence (M02–M07, M09–M10)", "• 6,912 official BRRI/BBS rice obs (2012-13 to 2023-24)\n• 75,264 NASA POWER monthly climate observations\n• 20,827 WFP prices + FAOSTAT producer prices\n• 13,248 FAO-56 water/drought + 3,008 FAO EVE floods + 64 SoilGrids"),
                ("Phases 6–7 + P2 · Lab & Readiness (M08, M11–M12)", "• 150 FAOSTAT Food Balance rows (2010–2024)\n• 10-stage FAO-33 simulator + Redis worker + PDF/MD briefs\n• Model drift (FCST-08), Prometheus metrics, MinIO, backup/restore\n• Alerts, explainable drivers, 12-yr timeline, LP optimizer, LHS"),
            ],
            "All seven roadmap phases plus five P2 advanced analytics capabilities are live on localhost, with strict separation between Implemented, Automated-Tested, Scientifically Validated, Legally Approved, Government-Certified, and Publicly Deployed.",
        ),
        (
            False,
            "Architecture & Security Controls",
            "Production-Grade Monorepo With Least-Privilege Isolation",
            None,
            [
                ("Least-Privilege Database (SEC-06)", "• Runtime GET routes use strictly SELECT-only bdtwin_api_user\n• Scenario mutations use DML-only bdtwin_ingest_user (no DELETE/DDL)\n• Migrations run in separate ephemeral owner job"),
                ("RBAC & Immutable Audit (SEC-08, AUD-01)", "• Persona roles: public_viewer, policy_analyst, data_steward, system_admin\n• PostgreSQL BEFORE UPDATE/DELETE trigger protects audit_events\n• Bearer token auth ready for BCC/a2i OIDC federation (SEC-07)"),
                ("CI & Edge Hardening (SEC-01, SEC-10)", "• 7-job GitHub Actions CI incl. Gitleaks secret scan (0 leaks)\n• Sliding-window rate limiter (standard 429 JSON + Retry-After)\n• CSP, Permissions-Policy, production HSTS & W3C traceparent"),
                ("Scientific Integrity Rules", "• Unknown values stay NULL (never zero-filled)\n• Every value cites dataset, unit & data_nature\n• supports_causal_claims = false on every model & brief"),
            ],
            "Security and scientific integrity are enforced at the database, API, CI, and UI layers simultaneously.",
        ),
        (
            False,
            "M01 · Geographical Twin & Stage 2D-D Terrain",
            "National 2D/3D Mapping & Stage 2D-D 27-Cell Readiness",
            None,
            [
                ("Bandarban 3D Pilot (Immutable)", "• Release bandarban-2024-1-v2: 755 heightmap-1.0 tiles (z0–z12)\n• EGM2008 → WGS84 ellipsoid (PROJ vs GeographicLib ≤ 4.8 mm)\n• Decode QA ≤ 0.1 m; 22°N seam exact; verified in CesiumJS"),
                ("Stage 2D-D Nationwide Coverage", "• Authoritative COD-AB ∩ GLO-30 set: 27 Bangladesh land cells\n• Acquired: 2 / 27 cells (11,052 / 145,962 km² = 7.57%)\n• Missing: 25 cells (2.56 GiB) catalogued with MD5 & BLAKE3"),
                ("Hardware Gates & Orchestrator", "• Volume UUID verified; 1.85 TB external & 20.5 GB internal free\n• Swap 72.1% ≤ 75% gate PASS; EGM2008 geoid present\n• CLI & API live: bdtwin terrain national-status|national-plan|national-acquire"),
                ("Explicit Blockers", "• CDSE_USERNAME & CDSE_PASSWORD needed in .env (no unofficial mirrors)\n• GOV-01 legal review & Survey of Bangladesh vertical accuracy check open"),
            ],
            "Bandarban 3D terrain is live and immutable, hardware gates pass, and the 27-cell national batch orchestrator is ready to acquire the remaining 25 cells as soon as official CDSE credentials are placed in .env.",
        ),
    ]

    total = 14
    # Build slides 1-4 from structured spec
    for idx, (dark, kicker, title, lead, cards, note) in enumerate(slides_spec, start=1):
        sl = prs.slides.add_slide(blank)
        _set_bg(sl, DARK if dark else LIGHT)
        _add_header(sl, kicker, title, dark=dark)
        if lead:
            lb = sl.shapes.add_textbox(Inches(0.6), Inches(1.65), Inches(12.0), Inches(1.0))
            lb.text_frame.word_wrap = True
            lp = lb.text_frame.paragraphs[0]
            lp.text = lead
            lp.font.size = Pt(16)
            lp.font.color.rgb = RGBColor(0xCF, 0xDC, 0xD6) if dark else MUTED
        n = len(cards)
        if n == 4 and dark:
            cw = 2.85
            for k, (ct, cb) in enumerate(cards):
                _add_card(sl, 0.6 + k * 3.08, 4.3, cw, 1.9, ct, cb, dark=True)
        elif n == 3:
            cw = 3.88
            for k, (ct, cb) in enumerate(cards):
                _add_card(sl, 0.6 + k * 4.12, 1.75, cw, 4.75, ct, cb, dark=False)
        else:
            cw = 5.9
            for k, (ct, cb) in enumerate(cards):
                col, row = k % 2, k // 2
                _add_card(sl, 0.6 + col * 6.2, 1.75 + row * 2.55, cw, 2.32, ct, cb, dark=False)
        _add_footer(sl, "Bangladesh National Agricultural Digital Twin · Full Showcase (30 Dec 2026)", idx, total, dark=dark)
        sl.notes_slide.notes_text_frame.text = note

    # Slide 5: Crop Forecasting Table
    sl5 = prs.slides.add_slide(blank)
    _set_bg(sl5, LIGHT)
    _add_header(sl5, "M02 & M10 · Crop Forecasting Accuracy", "Chronological Boro Rice Forecasting & FCST-08 Drift Audit")
    _add_table(
        sl5, 0.6, 1.65, 12.1, 3.0,
        ["Model Slug", "Target", "Unit", "5-Fold RMSE", "5-Fold MAE", "80% / 95% Cov.", "Beats Naive", "Drift"],
        [
            ["boro-yield-ridge-v1", "yield_t_ha", "t/ha", "0.2134", "0.1510", "89.1% / 98.4%", "Yes (-6.1%)", "warning"],
            ["boro-yield-random-forest-v1", "yield_t_ha", "t/ha", "0.2217", "0.1592", "89.1% / 100%", "Trails Ridge", "warning"],
            ["boro-yield-seasonal-naive-v1", "yield_t_ha", "t/ha", "0.2273", "0.1557", "96.9% / 98.4%", "Baseline", "warning"],
            ["boro-area-seasonal-naive-v1", "area_ha", "ha", "4,649.0", "1,787.2", "78.1% / 93.8%", "Wins", "warning"],
            ["boro-area-ridge-v1", "area_ha", "ha", "5,307.2", "3,098.9", "85.9% / 96.9%", "No", "ok"],
        ],
    )
    _add_card(sl5, 0.6, 4.95, 12.1, 1.7, "12-Year FAOSTAT Reconciliation & Leakage Tests",
              "• Mean BRRI vs FAOSTAT harvested-area difference: 0.802% across 2012-13 to 2023-24; milled/paddy ratio = 0.6701.\n"
              "• Zero future leakage verified by automated perturbation test across all 5 expanding-origin folds (320 OOS evaluations).")
    _add_footer(sl5, "Source: docs/SIMULATION_ACCURACY_REPORT.md & docs/MODEL_CARDS.md", 5, total)
    sl5.notes_slide.notes_text_frame.text = "Ridge beats Random Forest and Seasonal Naive on Boro yield, while persistence wins on harvested area. Both results are reported transparently."

    # Slide 6: Economics & Prices
    sl6 = prs.slides.add_slide(blank)
    _set_bg(sl6, LIGHT)
    _add_header(sl6, "M06, M07 & M09 · Economics & Market Prices", "Stage-Tagged Prices, 78% Lower Price RMSE & Finance Tools")
    _add_table(
        sl6, 0.6, 1.65, 12.1, 1.75,
        ["WFP Coarse Rice Retail Model", "RMSE (BDT/kg)", "MAE (BDT/kg)", "80% / 95% Cov.", "FCST-08 Drift / PSI"],
        [
            ["rice-price-seasonal-ar-ridge-v1", "0.8535", "0.6881", "83.3% / 100.0%", "drift_detected (PSI 5.23)"],
            ["rice-price-seasonal-naive-v1", "3.9115", "3.6075", "83.3% / 100.0%", "drift_detected (PSI 5.23)"],
        ],
    )
    _add_card(sl6, 0.6, 3.7, 5.9, 2.9, "Transparent Calculators (ECON-03/06, FIN-02)",
              "• 20,827 WFP monthly rows (63/64 districts; Patuakhali NULL) + 124 FAOSTAT producer rows.\n"
              "• Reference Boro Gross Margin: 36,700 BDT/ha with ±15% tornado sensitivity.\n"
              "• Reference Irrigation NPV (8%, 10 yr): 23.81 M BDT, BCR 1.28.")
    _add_card(sl6, 6.8, 3.7, 5.9, 2.9, "Explicit Institutional Gaps",
              "• ECON-02 (DAM district input costs): BLOCKED — calculators require explicit user assumptions.\n"
              "• FIN-01 (MoF iBAS++ subsidy budgets): BLOCKED — clearly disclosed in /economics.\n"
              "• High price PSI (5.23) honestly flags recent inflation shift.")
    _add_footer(sl6, "Live workspace: /economics", 6, total)
    sl6.notes_slide.notes_text_frame.text = "AR-Ridge reduces retail coarse rice forecast RMSE by 78% vs seasonal naive while keeping retail prices strictly separated from farm-gate prices."

    # Slide 7: Water, Climate & Soil
    sl7 = prs.slides.add_slide(blank)
    _set_bg(sl7, LIGHT)
    _add_header(sl7, "M03, M04 & M05 · Water, Climate, Hazards & Soil", "30-Year FAO-56 Hydrology, Flood Exposure & Soil Profiles")
    _add_card(sl7, 0.6, 1.7, 5.9, 4.9, "Verified Real-Data Coverage",
              "• 2,496 seasonal irrigation records + 10,752 monthly 30-year (1996–2025) SPI-3/SPEI-3 & T_max > 35°C heat rows across 64 districts.\n"
              "• 2023-24 National Boro gross irrigation demand (η = 0.60): 33.76 km³.\n"
              "• 3,008 FAO EVE dekadal satellite flood exposure rows matched on exact COD-AB admin2_pcode.\n"
              "• 64 ISRIC SoilGrids 2.0 topsoil profiles (0–30 cm pH, SOC, texture, rice suitability).")
    _add_card(sl7, 6.8, 1.7, 5.9, 4.9, "Strict Scientific & Agency Boundaries",
              "• SRDI Coastal Salinity (ENV-05 / LAND-02): Enforced salinity_ec_ds_m = NULL across DB, API & UI.\n"
              "• BWDB River Gauges & Groundwater (WATER-04/05): Explicitly BLOCKED pending agency MoU.\n"
              "• FAO EVE labelled satellite extent exposure only (not hydraulic flood depth).\n"
              "• Physical invariants verified across all 13,248 records.")
    _add_footer(sl7, "Live workspace: /water", 7, total)
    sl7.notes_slide.notes_text_frame.text = "Every water, drought, flood, and topsoil dataset is verified against physical bounds, and blocked agency feeds remain NULL."

    # Slide 8: Policy Simulation Stress Matrix
    sl8 = prs.slides.add_slide(blank)
    _set_bg(sl8, LIGHT)
    _add_header(sl8, "M08 & M11 · 10-Stage Policy Simulation Laboratory", "40 Verified Runs (40,000 Draws) · Exact Zero-Shock Identity")
    _add_table(
        sl8, 0.6, 1.6, 12.1, 4.3,
        ["National Boro Scenario (2026-27)", "Yield Δ%", "Prod. Δ%", "Irrigation Δ%", "Margin Δ%", "Rice SSR", "Risk"],
        [
            ["Baseline (zero shock — exact identity)", "+0.00%", "+0.00%", "+0.00%", "+0.00%", "98.94%", "low"],
            ["AWD Irrigation Upgrade (η 0.60→0.75)", "+0.00%", "+0.00%", "-20.00%", "+0.00%", "98.94%", "low"],
            ["Fertilizer Subsidy (+30%)", "+3.60%", "+3.60%", "+0.00%", "+29.47%", "100.02%", "low"],
            ["Severe Drought (-30% rain, +1.5°C)", "-10.82%", "-10.82%", "+34.57%", "-41.87%", "93.24%", "elevated"],
            ["Drought + AWD Adaptation (η 0.75)", "-10.27%", "-10.27%", "+4.51%", "-39.75%", "93.53%", "elevated"],
            ["Extreme Heat (+2.5°C, -15% rain)", "-14.06%", "-14.06%", "+31.67%", "-54.39%", "91.54%", "elevated"],
            ["Farm-Gate Price Shock (-20%)", "+0.00%", "+0.00%", "+0.00%", "-77.39%", "98.94%", "low"],
            ["Compound Crisis (-30% rain, +2.5°C, -15% price)", "-15.52%", "-15.52%", "+43.09%", "-109.09%", "90.77%", "elevated"],
        ],
    )
    _add_footer(sl8, "Byte-identical REPRO-01 reproducibility & 80%/95% interval ordering passed across all 40 runs", 8, total)
    sl8.notes_slide.notes_text_frame.text = "Testing all 40 runs caught and resolved a baseline zero-shock effective-precipitation discrepancy. AWD modernization cuts drought irrigation surge from +34.6% down to +4.5%."

    # Slide 9: Advanced Analytics
    sl9 = prs.slides.add_slide(blank)
    _set_bg(sl9, LIGHT)
    _add_header(sl9, "Milestone G · Advanced Analytics (`/analytics`)", "LP Optimization, Ensemble Sensitivity, Attribution & Alerts")
    _add_card(sl9, 0.6, 1.7, 5.9, 2.35, "Bounded LP Resource Optimizer (SIM-08)",
              "• Exact KKT optimal water & subsidy allocation across 64 districts.\n"
              "• At 90% water budget (80% equity floor): saves 3,376 Mm³ water and preserves +273,620 t more rice than a uniform cut (shadow price 544.38 t/Mm³).")
    _add_card(sl9, 6.8, 1.7, 5.9, 2.35, "200-Member LHS Ensemble Sensitivity (SIM-09)",
              "• Variance shares: Farm-gate price 46.4% (margin), Boro area 35.6%, Warming 17.4% (12.7% OAT swing), Rainfall 0.6% (3.45% OAT swing).\n"
              "• Seeded p05–p95 quantiles across yield, production, water, margin & SSR.")
    _add_card(sl9, 0.6, 4.3, 3.85, 2.3, "Early-Warning Alerts (DSS-06)",
              "Live SPEI-3 drought, heat, FAO EVE flood, WFP price surge & model-drift alerts; lists unmonitored SRDI/BWDB gaps.")
    _add_card(sl9, 4.72, 4.3, 3.85, 2.3, "Explainable Drivers (DSS-04)",
              "Exact additive yield attribution across all 4 pilot districts with unexplained residual & non-causal caveats.")
    _add_card(sl9, 8.84, 4.3, 3.85, 2.3, "12-Year Timeline (GEO-14)",
              "Play/Pause crop-year scrubber (2012-13 to 2023-24) with national trends & top-district rankings.")
    _add_footer(sl9, "Live workspace: /analytics (5 interactive tabs)", 9, total)
    sl9.notes_slide.notes_text_frame.text = "Milestone G adds five P2 advanced analytics tools, all strictly read-only under bdtwin_api_user and clearly badged with units and caveats."

    # Slide 10: Phase 7 Operational Readiness
    sl10 = prs.slides.add_slide(blank)
    _set_bg(sl10, LIGHT)
    _add_header(sl10, "Phase 7 · Operational Readiness (`/system`)", "Observability, Model Drift, Backup/Restore & Hardening")
    _add_card(sl10, 0.6, 1.75, 3.85, 4.8, "Observability & Drift",
              "• /api/v1/system/metrics (p50/p95/p99, 4xx/5xx)\n• Prometheus 0.0.4 scrape + alerts.yml\n• W3C traceparent + x-request-id\n• FCST-08 RMSE ratio, coverage & PSI drift monitor")
    _add_card(sl10, 4.72, 1.75, 3.85, 4.8, "Storage, Backups & SLAs",
              "• MinIO private SHA-256 artifact client (PLAT-12)\n• External-volume pg_dump + manifest (PLAT-16)\n• Non-destructive scratch-DB restore verifier\n• Dataset refresh SLA monitor & runbook (PLAT-17)")
    _add_card(sl10, 8.84, 1.75, 3.85, 4.8, "Security Hardening",
              "• Gitleaks CI secret-scan job (0 leaks, SEC-01)\n• Sliding-window rate limiter (429 JSON, SEC-10)\n• CSP, Permissions-Policy & production HSTS\n• infra/DEPLOYMENT_HARDENING.md blueprint")
    _add_footer(sl10, "See docs/OPERATIONS_RUNBOOK.md", 10, total)
    sl10.notes_slide.notes_text_frame.text = "Phase 7 closes operational gaps in observability, drift detection, backup verification, object storage, and CI secret scanning."

    # Slide 11: Governance & Institutional Gates
    sl11 = prs.slides.add_slide(blank)
    _set_bg(sl11, LIGHT)
    _add_header(sl11, "Governance & Institutional Gates", "Five Gates Required Before Public Government Deployment")
    _add_table(
        sl11, 0.6, 1.7, 12.1, 4.4,
        ["Institutional Gate", "Req IDs", "Authority", "Prepared Packet", "Status"],
        [
            ["Legal & Licensing Review", "GOV-01, GEO-09", "Government Legal Counsel", "docs/AGENCY_DATA_AGREEMENTS.md", "BLOCKED"],
            ["Independent Scientific Review", "SCI-07, SCI-08", "BARC / BRRI / BUET / BIDS / SoB", "docs/SCIENTIFIC_VALIDATION_PROTOCOL.md", "PENDING (0)"],
            ["Agency Data-Sharing MoUs", "LAND-02, WATER-04/05, ECON-02, FIN-01", "SRDI / BWDB / BADC / DAM / MoF", "docs/AGENCY_DATA_AGREEMENTS.md", "BLOCKED"],
            ["Federated OIDC & Pen-Test", "SEC-07, SEC-12", "BCC / a2i SSO & Security Auditor", "docs/SECURITY.md & DEPLOYMENT_HARDENING.md", "PENDING"],
            ["Sovereign Hosting & Residency", "GOV-02", "MoA / BCC National Data Center", "docs/CERTIFICATION_READINESS.md", "LOCALHOST"],
        ],
    )
    _add_footer(sl11, "Software testing never substitutes for legal approval, scientific validation, or certification", 11, total)
    sl11.notes_slide.notes_text_frame.text = "We prepared actionable institutional packets for every single gate so government counterparts can review concrete schemas and protocols immediately."

    # Slide 12: Automated Verification
    sl12 = prs.slides.add_slide(blank)
    _set_bg(sl12, LIGHT)
    _add_header(sl12, "Quality Evidence", "End-to-End Automated Verification Across Every Layer")
    _add_card(sl12, 0.6, 1.75, 2.85, 1.7, "24 / 24", "bdtwin_models Pytest\n(Ruff + strict mypy)")
    _add_card(sl12, 3.68, 1.75, 2.85, 1.7, "250+", "API Unit & PostGIS Tests\n(135 files strict mypy)")
    _add_card(sl12, 6.76, 1.75, 2.85, 1.7, "67 / 67", "Web Vitest + axe-core\n(ESLint + strict tsc)")
    _add_card(sl12, 9.84, 1.75, 2.85, 1.7, "18 / 18", "Real-Data Accuracy Checks\n(0 failures)")
    _add_card(sl12, 0.6, 3.8, 12.1, 2.75, "Continuous Integration & Reproducibility",
              "• GitHub Actions runs 7 automated jobs on every push: Web, API (PostGIS), Scientific Models, OpenAPI Contract Drift Check, Dependency Audit, Gitleaks Secret Scan, and Playwright E2E (desktop + mobile).\n"
              "• Bilingual EN / বাংলা UI verified with MIT nuhil/bangladesh-geocode (8/8 divisions, 64/64 districts).\n"
              "• Full accuracy suite reproducible via scripts/run_simulation_accuracy_suite.py.")
    _add_footer(sl12, "GitHub: Aaron071982/bangladesh-agriculturesim", 12, total)
    sl12.notes_slide.notes_text_frame.text = "Every layer—scientific Python, FastAPI, PostGIS, OpenAPI contract, Next.js UI, and security scanning—is continuously verified."

    # Slide 13: Live Demo Walkthrough
    sl13 = prs.slides.add_slide(blank)
    _set_bg(sl13, LIGHT)
    _add_header(sl13, "Live Demo Blueprint (12 Minutes)", "Interactive Localhost Walkthrough (`http://127.0.0.1:3000`)")
    _add_card(sl13, 0.6, 1.75, 5.9, 4.85, "Part 1: Core Geospatial & Intelligence (6.5 min)",
              "1. National Overview (/ · 1 min): Toggle EN/বাংলা; 6/6 modules live.\n"
              "2. Map Workspace (/map · 2.5 min): 64 districts, WorldCover/HydroRIVERS overlays, CesiumJS 3D Bandarban terrain.\n"
              "3. Crops & Forecasts (/crops · 1.5 min): Boro trends, 80/95% bands, Model Cards.\n"
              "4. Economics & Water (/economics, /water · 1.5 min): WFP prices (Patuakhali NULL), NPV, FAO-56 irrigation, SRDI/BWDB gaps.")
    _add_card(sl13, 6.8, 1.75, 5.9, 4.85, "Part 2: Policy Lab, Advanced Analytics & Ops (5.5 min)",
              "5. Food Security & Scenarios (/food-security, /scenarios · 2.5 min): Run Drought + AWD async via Redis worker; export PDF Policy Brief.\n"
              "6. Advanced Analytics (/analytics · 2 min): Alerts, Naogaon drivers, 12-yr Play/Pause timeline, 64-district LP water optimizer & LHS sensitivity.\n"
              "7. System Readiness (/system · 1 min): Live SLO metrics, FCST-08 drift monitor, freshness SLAs & governance gates.")
    _add_footer(sl13, "Detailed script: presentations/full-system-2026/LIVE_DEMO_SCRIPT.md", 13, total)
    sl13.notes_slide.notes_text_frame.text = "Follow LIVE_DEMO_SCRIPT.md for the exact click-by-click flow and pre-demo health checks."

    # Slide 14: Closing
    sl14 = prs.slides.add_slide(blank)
    _set_bg(sl14, DARK)
    _add_header(sl14, "Next Phase · Institutional Pilot Activation", "Ready for Stakeholder Pilot & Independent Review", dark=True)
    _add_card(sl14, 0.6, 2.2, 3.85, 3.6, "1. Activate Agency MoUs",
              "Onboard SRDI salinity, BWDB gauges, BADC irrigation, DAM costs & MoF iBAS++ budgets using prepared schemas.", dark=True)
    _add_card(sl14, 4.72, 2.2, 3.85, 3.6, "2. Complete 27-Cell 3D DEM",
              "Add CDSE credentials to .env and run bdtwin terrain national-acquire for the remaining 25 land cells (2.56 GiB).", dark=True)
    _add_card(sl14, 8.84, 2.2, 3.85, 3.6, "3. Independent Sign-Off",
              "Convene BARC/BRRI/BUET/BIDS review (SCI-08), legal review (GOV-01) & BCC security audit (SEC-12).", dark=True)
    _add_footer(sl14, "Bangladesh National Agricultural Digital Twin · Thank you", 14, total, dark=True)
    sl14.notes_slide.notes_text_frame.text = "Thank you for your time. We are ready for questions and a live localhost walkthrough."

    prs.save(str(OUT))
    print(f"Saved {OUT} ({OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
