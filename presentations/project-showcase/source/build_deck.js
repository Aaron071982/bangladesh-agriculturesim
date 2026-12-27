// Bangladesh National Agricultural Digital Twin — project showcase deck generator.
// Run: node build_deck.js <outDir>
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");
const NOTES = require("./notes.js");

const OUT = process.argv[2] || ".";
const A = path.resolve(__dirname, "../assets");
const SS = (f) => path.join(A, "screenshots", f);
const RD = (f) => path.join(A, "rendered", f);

const THEME = {
  name: "BD Digital Twin",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B2433", lt1: "FFFFFF", dk2: "14213D", lt2: "F1F5F3",
    accent1: "1F4D3A", accent2: "1E7F74", accent3: "C9A227", accent4: "B5543A",
    accent5: "4F6D8F", accent6: "6B7686", hlink: "1E7F74", folHlink: "4F6D8F",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.title = "Bangladesh National Agricultural Digital Twin — Project Showcase";
pres.author = "Bangladesh Agricultural Digital Twin project";
pres.subject = "Project showcase, evidence as of 31 October 2026";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

const W = 13.333, M = 0.6, CW = W - 2 * M; // content width 12.133
const FOOT = "Bangladesh National Agricultural Digital Twin  ·  Project showcase  ·  Evidence as of 31 Oct 2026";

// ---------- layouts ----------
function layout(name, dark) {
  pres.defineSlideMaster({
    title: name,
    background: { color: dark ? C.text2 : C.background1 },
    objects: [
      { placeholder: { options: { name: "kicker", type: "body", x: M, y: 0.3, w: 10, h: 0.3, fontSize: 11, bold: true,
          color: dark ? C.accent3 : C.accent2, charSpacing: 2, margin: 0, valign: "middle" }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: M, y: 0.6, w: CW, h: 0.72, fontSize: 30, bold: true,
          fontFace: THEME.headFontFace, color: dark ? C.background1 : C.text2, margin: 0, valign: "middle", align: "left" }, text: "" } },
      { text: { text: FOOT, options: { x: M, y: 7.05, w: 10, h: 0.28, fontSize: 9, color: dark ? "B8C2D0" : C.accent6, margin: 0 } } },
    ],
    slideNumber: { x: 12.15, y: 7.05, w: 0.6, h: 0.28, fontSize: 9, color: dark ? "B8C2D0" : C.accent6, align: "right" },
  });
}
layout("CONTENT", false);
layout("CONTENT_DARK", true);
pres.defineSlideMaster({ title: "TITLE", background: { color: C.text2 }, objects: [] });

// ---------- helpers ----------
let sectionTitle = "";
function newSlide(kicker, title, opts = {}) {
  const s = pres.addSlide({ masterName: opts.dark ? "CONTENT_DARK" : "CONTENT", sectionTitle });
  s.addText(kicker.toUpperCase(), { placeholder: "kicker" });
  s.addText(title, { placeholder: "title" });
  return s;
}
function section(t) { sectionTitle = t; pres.addSection({ title: t }); }

const STAT = {
  VER: { c: C.accent1, t: "IMPLEMENTED AND VERIFIED", fg: C.background1 },
  LIM: { c: C.accent2, t: "IMPLEMENTED BUT LIMITED", fg: C.background1 },
  PAR: { c: C.accent3, t: "PARTIALLY IMPLEMENTED", fg: C.text1 },
  PLA: { c: C.accent6, t: "PLANNED", fg: C.background1 },
  BLK: { c: C.accent4, t: "BLOCKED / REQUIRES VALIDATION", fg: C.background1 },
  FUT: { c: C.accent5, t: "FUTURE CAPABILITY — NOT OPERATIONAL", fg: C.background1 },
};
function chip(s, x, y, key, w, label) {
  const st = STAT[key];
  s.addText(label || st.t, { x, y, w: w || 2.4, h: 0.3, shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06,
    fill: { color: st.c }, color: st.fg, fontSize: 9, bold: true, align: "center", valign: "middle", margin: 0, isTextBox: true, charSpacing: 0.5 });
}
function caption(s, x, y, w, t, dark) {
  s.addText(t, { x, y, w, h: 0.3, fontSize: 10, italic: true, color: dark ? "B8C2D0" : C.accent6, margin: 0, valign: "top", isTextBox: true });
}
function card(s, x, y, w, h, fill) {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: fill || C.background2 }, line: { type: "none" } });
}
function heading(s, x, y, w, t, color) {
  s.addText(t, { x, y, w, h: 0.34, fontSize: 14, bold: true, color: color || C.text2, margin: 0, valign: "middle", isTextBox: true });
}
function bullets(s, items, o) {
  const arr = items.map((it, i) => {
    const runs = Array.isArray(it) ? it : [{ text: it }];
    return runs.map((r, j) => ({ text: r.text, options: Object.assign({}, r.options || {},
      j === 0 ? { bullet: o.nobullet ? false : { indent: 14 }, paraSpaceAfter: o.gap ?? 5 } : {},
      j === runs.length - 1 && i < items.length - 1 ? { breakLine: true } : {}) }));
  }).flat();
  s.addText(arr, { x: o.x, y: o.y, w: o.w, h: o.h, fontSize: o.fs || 13, color: o.color || C.text1, valign: "top", margin: o.margin ?? 0.05, isTextBox: true });
}
function img(s, file, x, y, w, h, alt, border = true) {
  s.addImage({ path: file, x, y, w, h, altText: alt });
  if (border) s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { type: "none" }, line: { color: "C9D2CE", width: 0.75 } });
}
const iconCache = {};
async function icon(name, hex) {
  const key = name + hex;
  if (!iconCache[key]) {
    const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(fa[name], { color: "#" + hex, size: 256 }));
    iconCache[key] = "image/png;base64," + (await sharp(Buffer.from(svg)).png().toBuffer()).toString("base64");
  }
  return iconCache[key];
}
async function iconCircle(s, name, x, y, d, fill, fg = "FFFFFF") {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { type: "none" } });
  const p = d * 0.25;
  s.addImage({ data: await icon(name, fg), x: x + p, y: y + p, w: d - 2 * p, h: d - 2 * p });
}
function arrow(s, x1, y1, x2, y2, color) {
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) || 0.001, h: Math.abs(y2 - y1) || 0.001,
    flipV: y2 < y1, line: { color: color || HEX.accent6, width: 1.5, endArrowType: "triangle" } });
}
const TH = (t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text2 }, fontSize: 10.5, valign: "middle" } });

let n = 0;
function notes(s) { s.addNotes(NOTES[n++]); }

(async () => {
// =========================== SECTION I ===========================
section("I. Introduction");
// 1 — Title
{
  const s = pres.addSlide({ masterName: "TITLE", sectionTitle });
  s.addText("PROJECT SHOWCASE", { x: M, y: 1.0, w: 7, h: 0.35, fontSize: 12, bold: true, color: C.accent3, charSpacing: 3, margin: 0, isTextBox: true });
  s.addText("Bangladesh National Agricultural Digital Twin", { x: M, y: 1.45, w: 7.3, h: 2.0, fontSize: 42, bold: true,
    fontFace: THEME.headFontFace, color: C.background1, margin: 0, valign: "top", isTextBox: true });
  s.addText("A Geographic Foundation for National Agricultural Intelligence, Simulation, and Decision Support",
    { x: M, y: 3.55, w: 7.0, h: 0.95, fontSize: 18, color: "BFD8D2", margin: 0, valign: "top", isTextBox: true });
  s.addText([
    { text: "Internal localhost build  ·  Evidence as of 31 October 2026", options: { breakLine: true } },
    { text: "Phase 2 engineering validated  ·  not government-certified  ·  not publicly deployed" },
  ], { x: M, y: 5.35, w: 7.2, h: 0.7, fontSize: 12, color: "B8C2D0", margin: 0, valign: "top", isTextBox: true, paraSpaceAfter: 4 });
  s.addImage({ path: RD("title_map.png"), x: 8.25, y: 0.35, w: 4.72, h: 6.6, altText: "Bangladesh administrative boundaries from COD-AB v03" });
  caption(s, 8.25, 6.98, 4.72, "COD-AB v03: 8 divisions (gold), 64 districts (teal), 507 upazilas. Rendered from the project's source file.", true);
  notes(s);
}
// 2 — Executive overview
{
  const s = newSlide("Executive overview", "A working geographic platform, built to grow into a digital twin");
  const cols = [
    ["FaGlobeAsia", "What it is", [ "A national geographic platform for Bangladesh agriculture: one map, one set of administrative codes, and reference layers with recorded sources and licences.", "Designed to host crop, climate, economic and policy modules as verified data and validated models arrive." ]],
    ["FaCheck", "What works today", [ "National 2D map: 8 divisions, 64 districts, 507 upazilas", "Search, district drawer and drill-down", "Land cover (ESA WorldCover) and rivers (HydroRIVERS), internal use", "Real 3D terrain for Bandarban", "Tested FastAPI + PostGIS data platform" ]],
    ["FaRoute", "Where it is going", [ "A 12-area national agricultural digital twin: land and soil, crops, climate, water, economics, finance, food security, logistics, markets, forecasting, simulation and decision support.", "Each area is added only with verified data and validated models." ]],
  ];
  for (let i = 0; i < 3; i++) {
    const x = M + i * 4.12, w = 3.9;
    card(s, x, 1.5, w, 3.25);
    await iconCircle(s, cols[i][0], x + 0.2, 1.65, 0.5, i === 1 ? HEX.accent1 : HEX.dk2);
    heading(s, x + 0.85, 1.73, w - 1, cols[i][1]);
    bullets(s, cols[i][2], { x: x + 0.2, y: 2.3, w: w - 0.4, h: 2.4, fs: 12.5, nobullet: i !== 1, gap: i === 1 ? 3 : 7 });
  }
  s.addText("Status is recorded as six separate states (requirements matrix, 30 Oct 2026)", { x: M, y: 4.98, w: CW, h: 0.3, fontSize: 12, bold: true, color: C.text2, margin: 0, isTextBox: true });
  const ladder = [["45", "of 144 requirements implemented", C.accent1], ["42", "with passing automated tests", C.accent1],
    ["0", "scientifically validated", C.accent4], ["No", "legally approved", C.accent4], ["No", "government-certified", C.accent4], ["No", "publicly deployed", C.accent4]];
  ladder.forEach((l, i) => {
    const x = M + i * 2.04, w = 1.9;
    card(s, x, 5.35, w, 1.45);
    s.addText(l[0], { x: x + 0.15, y: 5.42, w: w - 0.3, h: 0.7, fontSize: 34, bold: true, color: l[2], fontFace: THEME.headFontFace, margin: 0, isTextBox: true });
    s.addText(l[1], { x: x + 0.15, y: 6.12, w: w - 0.3, h: 0.6, fontSize: 11.5, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  });
  notes(s);
}
// 3 — Why
{
  const s = newSlide("The challenge", "Why Bangladesh needs integrated agricultural intelligence");
  s.addText("Decisions about land, water, crops and markets draw on information held by different institutions, in different formats, codes and update cycles. Before anyone can ask “what if”, it has to line up in one geographic frame.",
    { x: M, y: 1.4, w: CW, h: 0.75, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  const tiles = [["Administrative boundaries", 1], ["Land cover", 1], ["River network", 1], ["Elevation (one district so far)", 1],
    ["Crop area, production, yield", 0], ["Weather and climate", 0], ["Soil and salinity", 0], ["Prices and input costs", 0], ["Budgets and programmes", 0]];
  tiles.forEach((t, i) => {
    const col = i % 3, row = Math.floor(i / 3), x = M + col * 2.5, y = 2.4 + row * 1.12;
    s.addText(t[0], { x, y, w: 2.32, h: 0.95, shape: pres.shapes.RECTANGLE, fill: { color: t[1] ? C.accent1 : C.background1 },
      line: { color: t[1] ? HEX.accent1 : "AEB8B3", width: 1 }, color: t[1] ? C.background1 : C.text1, fontSize: 12.5, bold: !!t[1],
      align: "center", valign: "middle", margin: 0.08, isTextBox: true });
  });
  s.addShape(pres.shapes.RECTANGLE, { x: M, y: 5.88, w: 0.25, h: 0.2, fill: { color: C.accent1 }, line: { type: "none" } });
  s.addText("Integrated in the platform now", { x: M + 0.33, y: 5.83, w: 3, h: 0.3, fontSize: 11, color: C.text1, margin: 0, isTextBox: true });
  s.addShape(pres.shapes.RECTANGLE, { x: M + 3.3, y: 5.88, w: 0.25, h: 0.2, fill: { color: C.background1 }, line: { color: "AEB8B3", width: 1 } });
  s.addText("Recorded need; source not yet acquired", { x: M + 3.63, y: 5.83, w: 3.6, h: 0.3, fontSize: 11, color: C.text1, margin: 0, isTextBox: true });
  arrow(s, 8.2, 3.95, 8.75, 3.95, HEX.accent3);
  card(s, 8.95, 2.4, 3.78, 3.2, C.text2);
  s.addText("One consistent geographic frame", { x: 9.2, y: 2.55, w: 3.3, h: 0.4, fontSize: 15, bold: true, color: C.accent3, margin: 0, isTextBox: true });
  bullets(s, ["Shared administrative codes", "One map and one coordinate system", "Source, licence and checksum on every dataset", "Explicit units and data-nature labels", "Uncertainty and limits shown, not hidden"],
    { x: 9.2, y: 3.05, w: 3.35, h: 2.45, fs: 13, color: C.background1, gap: 6 });
  caption(s, M, 6.45, CW, "No statistics are quoted here: the platform has not yet ingested agricultural data that could quantify the problem.");
  notes(s);
}
// 4 — What is a digital twin
{
  const s = newSlide("Concept", "What is an agricultural digital twin?");
  const st = [["Observe", "Data about land, water, crops and markets", "PARTIAL", "Reference datasets only; no live feeds", "PAR"],
    ["Represent", "A consistent digital model of the system", "TODAY", "National geographic model and layers", "VER"],
    ["Simulate", "Test scenarios before acting", "FUTURE", "No models or scenarios yet", "PLA"],
    ["Decide", "Compare options with evidence and uncertainty", "FUTURE", "Decision support not started", "PLA"]];
  st.forEach((t, i) => {
    const x = M + i * 3.07, w = 2.85, today = i === 1;
    s.addShape(pres.shapes.RECTANGLE, { x, y: 1.5, w, h: 2.3, fill: { color: today ? C.accent1 : C.background2 }, line: { type: "none" } });
    s.addText(t[0], { x: x + 0.2, y: 1.62, w: w - 0.4, h: 0.5, fontSize: 22, bold: true, fontFace: THEME.headFontFace, color: today ? C.background1 : C.text2, margin: 0, isTextBox: true });
    s.addText(t[1], { x: x + 0.2, y: 2.15, w: w - 0.4, h: 0.65, fontSize: 12.5, color: today ? C.background1 : C.text1, margin: 0, valign: "top", isTextBox: true });
    chip(s, x + 0.2, 2.9, t[4], w - 0.4, t[2]);
    s.addText(t[3], { x: x + 0.2, y: 3.27, w: w - 0.4, h: 0.45, fontSize: 11, italic: true, color: today ? "DCEBE4" : C.accent6, margin: 0, valign: "top", isTextBox: true });
    if (i < 3) arrow(s, x + w + 0.02, 2.65, x + 3.05, 2.65, HEX.accent3);
  });
  s.addText("↺  Decisions change the real system, which is observed again", { x: M, y: 3.9, w: CW, h: 0.3, fontSize: 11.5, italic: true, color: C.accent6, align: "center", margin: 0, isTextBox: true });
  card(s, M, 4.45, 5.95, 2.35);
  heading(s, M + 0.25, 4.58, 5.5, "The vision");
  s.addText("A national model of Bangladesh's agricultural system that links geography, land, water, climate, crops, markets and public finance, so planners can test interventions and compare them with uncertainty before committing resources.",
    { x: M + 0.25, y: 5.0, w: 5.45, h: 1.7, fontSize: 13, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  card(s, M + 6.18, 4.45, 5.95, 2.35, "E3EEE7");
  heading(s, M + 6.43, 4.58, 5.5, "What exists today", C.accent1);
  s.addText("The Represent layer: a verified administrative geography, three integrated reference layers, terrain for one district, and the data, API and provenance infrastructure that every later stage reuses. It is a foundation, not yet a full digital twin.",
    { x: M + 6.43, y: 5.0, w: 5.45, h: 1.7, fontSize: 13, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  notes(s);
}

// =========================== SECTION II ===========================
section("II. What exists today");
// 5 — Status dashboard / maturity matrix
{
  const s = newSlide("Current development status", "Capability maturity: what is built, limited, planned or blocked");
  const R = (cap, k, ev, use, nx) => [ { text: cap, options: { bold: true } },
    { text: STAT[k].t, options: { bold: true, fontSize: 8.5, color: STAT[k].fg, fill: { color: STAT[k].c }, align: "center" } },
    { text: ev }, { text: use }, { text: nx } ];
  const rows = [
    ["Capability", "Status", "Verified evidence", "Practical use", "Next requirement"].map(TH),
    R("National 2D map (MapLibre)", "VER", "GEO-05 tested; Playwright desktop + mobile; browser capture 31 Oct", "Orient any audience to national geography", "Approved basemap (GEO-09)"),
    R("Administrative hierarchy 8 / 64 / 507", "VER", "COD-AB v03 import, 0 repairs; API totals match", "Shared codes; parent and child lookup", "Government acceptance; Bangla names"),
    R("Search and district drawer", "VER", "Search + ADM3 and all-districts specs pass; p50 ≈ 9 ms", "Find any unit by name, alias or code", "Rebuild image with listbox fix"),
    R("Layer panel and provenance", "VER", "GEO-07 tested; attribution rendered per layer", "Source, licence and limits on screen", "Multi-year timelines (GEO-14)"),
    R("ESA WorldCover land cover", "LIM", "6 tiles, SHA-256 match; internal publication only", "Broad 2021 land-cover context", "Legal review; validation for Bangladesh"),
    R("HydroRIVERS river network", "LIM", "25,341 reaches as vector tiles; internal only", "River context for any area", "Redistribution licence review"),
    R("3D terrain + 2D/3D switch", "LIM", "Bandarban v2: 755 tiles, decode checks pass; desktop only", "Relief visualisation, one district", "National DEM (2D-D); GEO-12"),
    R("Accessibility (WCAG 2.2 AA)", "PAR", "axe-core audit; fixes in source; no screen-reader pass", "Inclusive access", "Rebuild; live screen-reader test"),
    R("Nationwide 3D terrain", "BLK", "Catalogue research only; 27 land cells identified", "Not yet available", "Credentials, resources, processing plan"),
    R("Crop, climate, economic, policy modules", "PLA", "0 rows implemented in CROP, ENV, WATER, ECON, FIN, FOOD, MKT, FCST, SIM", "Not yet available", "Phase 0 data intake; Phases 3–6"),
    R("Legal approval, certification, public use", "BLK", "GOV-01 blocked; certification not requested; localhost only", "Not yet available", "Legal review; competent authority"),
  ];
  s.addTable(rows, { x: M, y: 1.42, w: CW, colW: [2.45, 1.95, 3.35, 2.3, 2.083], fontSize: 10, color: C.text1,
    border: { type: "solid", pt: 0.5, color: "D5DCD8" }, rowH: 0.4, valign: "middle", margin: [0.03, 0.06, 0.03, 0.06], autoPage: false });
  caption(s, M, 6.68, CW, "Verified = automated tests plus a real browser capture (engineering evidence only, not scientific validation). Sources: REQUIREMENTS_MATRIX.md, DEMO_FEATURE_STATUS.md, PHASE_2_COMPLETION.md.");
  notes(s);
}
// 6 — National map
{
  const s = newSlide("Working product · national map", "An interactive national map of Bangladesh");
  img(s, SS("app-2d-national-map-2026-10-31.png"), M, 1.42, 7.7, 4.97, "Real capture of the national MapLibre map with boundaries, land cover and rivers");
  caption(s, M, 6.45, 7.7, "Real application capture, 31 Oct 2026 (localhost, current source). Boundaries + WorldCover + HydroRIVERS.");
  chip(s, 8.65, 1.42, "VER", 2.6);
  heading(s, 8.65, 1.9, 4.08, "What the map shows");
  bullets(s, [
    [{ text: "COD-AB v03 boundaries ", options: { bold: true } }, { text: "as vector tiles" }],
    [{ text: "ESA WorldCover 2021 ", options: { bold: true } }, { text: "land cover as raster tiles" }],
    [{ text: "HydroRIVERS v1 ", options: { bold: true } }, { text: "river network as vector tiles" }],
    [{ text: "Attribution line ", options: { bold: true } }, { text: "generated from each layer's provenance" }],
  ], { x: 8.65, y: 2.28, w: 4.08, h: 1.4, fs: 12.5, gap: 4, nobullet: true });
  heading(s, 8.65, 3.75, 4.08, "How users navigate");
  bullets(s, ["Pan, zoom and click any district", "Pick from the 64-district list or search", "View state lives in the URL (unit, camera, layers), so views can be shared", "Clicking the country gives national context"],
    { x: 8.65, y: 4.13, w: 4.08, h: 2.2, fs: 12.5, gap: 4 });
  notes(s);
}
// 7 — Administrative geography
{
  const s = newSlide("Working product · administrative geography", "The complete administrative hierarchy, with source codes");
  s.addImage({ path: RD("admin_hierarchy.png"), x: M, y: 1.42, w: 8.5, h: 3.8, altText: "Divisions, districts and upazilas of Bangladesh from COD-AB v03" });
  [["8", "divisions (ADM1)"], ["64", "districts (ADM2)"], ["507", "upazilas (ADM3)"]].forEach((t, i) => {
    const x = M + i * 2.84;
    s.addText(t[0], { x, y: 5.3, w: 2.7, h: 0.62, fontSize: 36, bold: true, fontFace: THEME.headFontFace, color: C.accent1, align: "center", margin: 0, isTextBox: true });
    s.addText(t[1], { x, y: 5.92, w: 2.7, h: 0.3, fontSize: 12, color: C.text1, align: "center", margin: 0, isTextBox: true });
  });
  card(s, 9.45, 1.42, 3.28, 4.8);
  heading(s, 9.65, 1.55, 2.9, "Every unit carries");
  bullets(s, ["Source p-code (e.g. BD2003)", "Parent unit and children", "Boundary release (cod-ab-bgd-v03)", "Bounding box and label point", "Stored source geometry", "Bangla name only where the source verifies it"],
    { x: 9.65, y: 1.95, w: 2.95, h: 3.0, fs: 12, gap: 5 });
  chip(s, 9.65, 5.2, "LIM", 2.9, "APPROVED INTERNAL · NOT CERTIFIED");
  s.addText("Import: manifest-driven, checksummed, licence-gated, 0 geometry repairs", { x: 9.65, y: 5.58, w: 2.95, h: 0.55, fontSize: 10.5, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  caption(s, M, 6.45, CW, "Maps rendered for this deck from the COD-AB v03 source file (SHA-256 ec54c97c…ec9e5, matches the project record). Not an application screenshot.");
  notes(s);
}
// 8 — Search & selection
{
  const s = newSlide("Working product · search and selection", "Find any unit by name, alias or code, then drill down");
  img(s, SS("crop-district-drawer.png"), M, 1.42, 5.4, 4.92, "Real capture of the district list and Bandarban district drawer");
  caption(s, M, 6.42, 5.4, "Real application capture, 31 Oct 2026: district list and Bandarban drawer.");
  const steps = [
    ["Type", "a name, historical alias or source code into the search box (“Name, historical alias, or source code”)."],
    ["Query", "/api/v1/spatial/admin/search returns matching units. Warm median about 9 ms (n = 20)."],
    ["Select", "a result, a district in the list, or a polygon on the map. The drawer opens and the URL updates."],
    ["Drill down", "into ADM3 children (Bandarban has 7 upazilas) or return to national context."],
  ];
  steps.forEach((t, i) => {
    const y = 1.45 + i * 1.02;
    s.addText(String(i + 1), { x: 6.4, y, w: 0.5, h: 0.5, shape: pres.shapes.OVAL, fill: { color: C.accent1 }, color: C.background1, fontSize: 16, bold: true, align: "center", valign: "middle", margin: 0, isTextBox: true });
    s.addText([{ text: t[0] + " ", options: { bold: true, color: C.text2 } }, { text: t[1] }], { x: 7.1, y: y - 0.04, w: 5.63, h: 0.92, fontSize: 13, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  });
  card(s, 6.4, 5.55, 6.33, 0.8, "E3EEE7");
  s.addText([{ text: "Tested: ", options: { bold: true } }, { text: "search and ADM3, all-districts drawer, focus recovery (Playwright, production build). Keyboard: arrows, Home, End in current source." }],
    { x: 6.55, y: 5.6, w: 6.05, h: 0.7, fontSize: 11.5, color: C.text1, margin: 0, valign: "middle", isTextBox: true });
  caption(s, 6.4, 6.42, 6.33, "The search box is not in the capture. Its behaviour is described from source code and test specifications.");
  notes(s);
}
// 9 — Land cover
{
  const s = newSlide("Working product · land cover", "ESA WorldCover: 10 m land cover for 2021, in the map");
  img(s, SS("crop-landcover-west.png"), M, 1.42, 4.77, 4.95, "Real capture detail: WorldCover raster with administrative boundaries");
  caption(s, M, 6.45, 4.77, "Real capture detail, 31 Oct 2026. Colour beyond the border is source-tile extent.");
  card(s, 5.75, 1.42, 6.98, 2.75);
  heading(s, 5.95, 1.55, 6.6, "What WorldCover represents");
  bullets(s, ["Global land-cover map from the European Space Agency, derived from Sentinel-1 and Sentinel-2 imagery",
    "10 m pixels in 11 broad classes such as tree cover, cropland, built-up, permanent water and mangroves",
    "Version v200, reference year 2021; licence CC BY 4.0",
    "6 source tiles acquired; all SHA-256 values match; tiles read from unchanged source files"],
    { x: 5.95, y: 1.93, w: 6.6, h: 2.2, fs: 12.5, gap: 4 });
  card(s, 5.75, 4.32, 3.4, 2.05, "F6E7E2");
  heading(s, 5.95, 4.42, 3.1, "What it is not", C.accent4);
  bullets(s, ["Class 40 is cropland in general, not rice", "No crop type, yield or production", "No parcels or ownership", "Not the current season"],
    { x: 5.95, y: 4.8, w: 3.1, h: 1.55, fs: 12, gap: 3 });
  card(s, 9.33, 4.32, 3.4, 2.05);
  heading(s, 9.53, 4.42, 3.1, "In the application");
  bullets(s, ["Official class legend", "Opacity control", "Labelled as a 2021 reference year, no time slider", "Internal publication only"],
    { x: 9.53, y: 4.8, w: 3.1, h: 1.55, fs: 12, gap: 3 });
  chip(s, 9.83, 0.28, "LIM", 2.9);
  notes(s);
}
// 10 — Rivers
{
  const s = newSlide("Working product · river network", "HydroRIVERS: the mapped river network, in context");
  img(s, SS("crop-rivers-east.png"), M, 1.42, 4.34, 4.95, "Real capture detail: river network over land cover and boundaries");
  caption(s, M, 6.45, 4.6, "Real capture detail, 31 Oct 2026 (rivers in light blue).");
  [["25,341", "river reaches intersecting Bangladesh imported"], ["15″", "modelled drainage network (HydroSHEDS v1)"], ["Internal", "public redistribution not permitted"]].forEach((t, i) => {
    const x = 5.5 + i * 2.43;
    card(s, x, 1.42, 2.28, 1.45);
    s.addText(t[0], { x: x + 0.15, y: 1.5, w: 2.0, h: 0.62, fontSize: 28, bold: true, fontFace: THEME.headFontFace, color: C.accent2, margin: 0, isTextBox: true });
    s.addText(t[1], { x: x + 0.15, y: 2.12, w: 2.0, h: 0.7, fontSize: 11.5, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  });
  heading(s, 5.5, 3.1, 3.5, "What it enables");
  bullets(s, ["See which rivers cross or bound each district and upazila", "Read rivers against land-cover patterns", "Stream order controls detail at each zoom level", "Source reach IDs preserved for later joins"],
    { x: 5.5, y: 3.48, w: 3.55, h: 2.9, fs: 12.5, gap: 5 });
  card(s, 9.25, 3.1, 3.48, 3.27, "F6E7E2");
  heading(s, 9.45, 3.2, 3.1, "What it does not provide", C.accent4);
  bullets(s, ["Live discharge or gauge readings", "Flood forecasts or flood depth", "Routing or hydraulic modelling", "Surveyed channel geometry", "Discharge values are labelled as source estimates"],
    { x: 9.45, y: 3.58, w: 3.15, h: 2.75, fs: 12, gap: 4 });
  chip(s, 9.83, 0.28, "LIM", 2.9);
  notes(s);
}
// 11 — Multi-layer
{
  const s = newSlide("Working product · layer composition", "Multi-layer exploration on a single map instance");
  const layers = [["Administrative boundaries", "Vector tiles · COD-AB v03", C.text2, "Live"], ["Rivers", "Vector tiles · HydroRIVERS v1", C.accent2, "Live (internal)"],
    ["Land cover", "Raster tiles · WorldCover 2021", C.accent1, "Live (internal)"], ["Neutral background", "No approved basemap (GEO-09 blocked)", C.accent6, "Fallback"]];
  layers.forEach((l, i) => {
    const x = M + i * 0.32, y = 1.5 + i * 1.02;
    s.addShape(pres.shapes.RECTANGLE, { x, y, w: 5.2, h: 0.85, fill: { color: l[2] }, line: { color: "FFFFFF", width: 1.5 }, shadow: { type: "outer", blur: 4, offset: 2, angle: 45, color: "000000", opacity: 0.2 } });
    s.addText([{ text: l[0], options: { bold: true, fontSize: 14, breakLine: true } }, { text: l[1], options: { fontSize: 11 } }], { x: x + 0.2, y, w: 3.6, h: 0.85, color: C.background1, margin: 0, valign: "middle", isTextBox: true });
    s.addText(l[3], { x: x + 3.85, y: y + 0.25, w: 1.2, h: 0.35, fontSize: 10, bold: true, color: C.background1, align: "right", margin: 0, isTextBox: true });
  });
  s.addText("Planned layers (soil, climate, crops and others) are listed in the panel with the reason they are unavailable. No placeholder overlays are drawn.",
    { x: M, y: 5.65, w: 6.2, h: 0.65, fontSize: 11.5, italic: true, color: C.accent6, margin: 0, valign: "top", isTextBox: true });
  card(s, 7.3, 1.42, 5.43, 4.88);
  heading(s, 7.5, 1.52, 5.0, "Per-layer controls in the layer panel");
  bullets(s, ["Visibility checkbox and opacity slider", "Official legend (WorldCover classes)", "Source, version and attribution", "Availability and temporal coverage", "Limitations and uncertainty notice", "Visibility saved in the URL (?layers=)"],
    { x: 7.5, y: 1.9, w: 5.0, h: 2.3, fs: 12.5, gap: 4 });
  heading(s, 7.5, 4.25, 5.0, "Availability states shown to users");
  s.addText("Available  ·  Planned - source not acquired  ·  Restricted - agency agreement required  ·  Not published for this deployment",
    { x: 7.5, y: 4.62, w: 5.05, h: 0.9, fontSize: 11.5, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  caption(s, M, 6.45, CW, "Schematic built from LAYER_SYSTEM.md and LayerPanel.tsx, not a screenshot. See slide 6 for the live map with all three layers.");
  notes(s);
}
// 12 — 3D terrain
{
  const s = newSlide("Working product · 3D terrain", "Real 3D terrain for Bandarban in CesiumJS");
  img(s, SS("app-3d-bandarban-terrain-2026-10-31.png"), M, 1.42, 5.6, 3.62, "Real capture of Bandarban 3D terrain in CesiumJS");
  img(s, SS("app-3d-bandarban-production-image-2026-10-30.png"), 6.73, 1.42, 6.0, 3.62, "Real capture of Bandarban terrain from the production container");
  caption(s, M, 5.1, 5.6, "Real capture, 31 Oct 2026, current source (dev server).");
  caption(s, 6.73, 5.1, 6.0, "Real capture, 30 Oct 2026, production image b071af4c (Playwright run).");
  [["755", "terrain tiles, zoom 0–12, release bandarban-2024-1-v2 (immutable)"], ["2", "Copernicus GLO-30 cells (N21 E092, N22 E092)"],
    ["1.8 s", "2D → 3D switch, warm; 0.13 s back to 2D"], ["Desktop", "3D is desktop-only; mobile 3D not claimed"]].forEach((t, i) => {
    const x = M + i * 3.07;
    card(s, x, 5.62, 2.9, 1.18);
    s.addText(t[0], { x: x + 0.15, y: 5.66, w: 2.6, h: 0.5, fontSize: 24, bold: true, fontFace: THEME.headFontFace, color: C.accent2, margin: 0, isTextBox: true });
    s.addText(t[1], { x: x + 0.15, y: 6.16, w: 2.65, h: 0.6, fontSize: 11, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  });
  chip(s, 9.83, 0.28, "LIM", 2.9);
  notes(s);
}
// 13 — Terrain understanding
{
  const s = newSlide("Working product · terrain and elevation", "What the 3D terrain supports, and where it stops");
  s.addImage({ path: RD("coverage_locator.png"), x: M, y: 1.42, w: 3.5, h: 4.88, altText: "Bangladesh with Bandarban highlighted as the only 3D terrain coverage" });
  caption(s, M, 6.38, 3.6, "Gold = Bandarban, the only area with real terrain. Rendered from COD-AB v03.");
  const pipe = [["GLO-30 height H", "relative to EGM2008 geoid"], ["+ geoid N", "EGM2008 2.5′ grid"], ["h = H + N", "WGS84 ellipsoid height for Cesium"]];
  pipe.forEach((p, i) => {
    const x = 4.45 + i * 2.8;
    s.addText([{ text: p[0], options: { bold: true, fontSize: 14, breakLine: true } }, { text: p[1], options: { fontSize: 11 } }],
      { x, y: 1.42, w: 2.45, h: 0.95, shape: pres.shapes.RECTANGLE, fill: { color: i === 2 ? C.accent1 : C.text2 }, color: C.background1, align: "center", valign: "middle", margin: 0.05, isTextBox: true });
    if (i < 2) arrow(s, x + 2.47, 1.9, x + 2.78, 1.9, HEX.accent3);
  });
  caption(s, 4.45, 2.45, 8.3, "Two independent implementations (PROJ and GeographicLib) agree within 4.8 mm. Control samples 992 m, −60 m, 30.6 m decode within 0.01 m.");
  card(s, 4.45, 2.95, 4.05, 3.4, "E3EEE7");
  heading(s, 4.65, 3.05, 3.7, "Supports today", C.accent1);
  bullets(s, ["Relief, ridgelines and valleys of the Bandarban hill country", "Orbit, tilt and zoom on desktop", "Vertical scale 1.0 by default; 2.0 labelled display-only", "On-screen notice of datum, coverage and limits"],
    { x: 4.65, y: 3.43, w: 3.7, h: 2.85, fs: 12.5, gap: 5 });
  card(s, 8.68, 2.95, 4.05, 3.4, "F6E7E2");
  heading(s, 8.88, 3.05, 3.7, "Does not support", C.accent4);
  bullets(s, ["Bare-earth analysis: GLO-30 is a surface model (trees, buildings)", "Survey-grade heights, flood depth, irrigation or drainage design", "Terrain outside the outline (0 m filler there)", "Validated accuracy claims: GEO-12 not started"],
    { x: 8.88, y: 3.43, w: 3.7, h: 2.85, fs: 12.5, gap: 5 });
  notes(s);
}
// 14 — Data integration
{
  const s = newSlide("Working product · data integration", "Separate geospatial sources, one consistent interface");
  const rows = [
    ["Dataset", "Role in the platform", "Served as", "Licence / publication gate", "Integrity evidence"].map(TH),
    ["COD-AB Bangladesh v03 (OCHA)", "8 / 64 / 507 administrative units, codes, hierarchy", "API + vector tiles", "CC BY-IGO 3.0; approved internal", "SHA-256 recorded; counts match"],
    ["ESA WorldCover 10 m 2021 v200", "Land-cover reference layer", "PNG raster tiles", "CC BY 4.0; internal only", "6 COG SHA-256 values match"],
    ["HydroRIVERS v1 Asia (WWF, McGill)", "River-network reference layer", "Vector tiles", "HydroSHEDS v1; redistribution not permitted", "Archive SHA-256 match; 25,341 reaches"],
    ["Copernicus DEM GLO-30 (2 cells)", "Bandarban 3D terrain source", "Cesium heightmap tiles via API", "COP-DEM-GLO-30-F; public hosting not granted", "Cell SHA-256 match; 755 tiles verified"],
    ["EGM2008 2.5′ geoid grid (NGA)", "Vertical datum conversion", "Processing input only", "Public domain", "SHA-256 recorded; cross-checked"],
  ].map((r, i) => i === 0 ? r : r.map((c, j) => ({ text: c, options: j === 0 ? { bold: true } : {} })));
  s.addTable(rows, { x: M, y: 1.42, w: CW, colW: [2.75, 2.75, 2.0, 2.55, 2.083], fontSize: 11, color: C.text1, rowH: 0.56,
    border: { type: "solid", pt: 0.5, color: "D5DCD8" }, valign: "middle", margin: [0.04, 0.08, 0.04, 0.08] });
  heading(s, M, 5.05, CW, "Every dataset passes the same contract");
  ["Source URL", "Publisher", "Licence + named verifier", "Coverage", "Units", "Checksum", "Ingestion-run audit", "Data-nature label"].forEach((t, i) => {
    const x = M + (i % 4) * 3.07, y = 5.45 + Math.floor(i / 4) * 0.5;
    s.addText(t, { x, y, w: 2.9, h: 0.38, shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, fill: { color: "E3EEE7" }, color: C.accent1, bold: true, fontSize: 11.5, align: "center", valign: "middle", margin: 0, isTextBox: true });
  });
  caption(s, M, 6.5, CW, "Checksums rechecked read-only during Milestone 2E (30 Oct 2026). Sources: SPATIAL_DATASETS.md, DEMO_DATA_SOURCES.md, COPERNICUS_DEM.md, PHASE_2_COMPLETION.md §4.");
  notes(s);
}
// 15 — Architecture
{
  const s = newSlide("Working product · engineering infrastructure", "Implemented architecture: sources to screen");
  const cols = [
    ["Data sources", ["COD-AB v03", "ESA WorldCover", "HydroRIVERS v1", "Copernicus GLO-30", "EGM2008 geoid"], C.accent6, []],
    ["Ingestion and processing", ["bdtwin CLI: import, acquire, ingest", "Rasterio (GDAL), Shapely, PyProj, pyshp", "Checksum, CRS and licence gates", "Terrain: geoid, heightmap, verify"], C.accent2, []],
    ["Storage", ["PostgreSQL 16 + PostGIS 3.5", "External data volume, UUID-checked", "MinIO private objects*", "Redis readiness only*"], C.accent1, [2, 3]],
    ["API (FastAPI)", ["/api/v1, read-only, one envelope", "Admin units, catalogue, search", "Vector tiles (MVT), raster PNG", "Cesium terrain, audience-gated"], C.text2, []],
    ["Web interface", ["Next.js 16, React 19, TypeScript", "MapLibre GL 5.7.3 (2D)", "CesiumJS 1.146.0 (3D)", "Zod-checked API types"], C.accent3, []],
  ];
  const cw = 2.3, gap = 0.158;
  cols.forEach((c, i) => {
    const x = M + i * (cw + gap);
    s.addText(c[0], { x, y: 1.42, w: cw, h: 0.48, shape: pres.shapes.RECTANGLE, fill: { color: c[2] }, color: i === 4 ? C.text1 : C.background1, bold: true, fontSize: 12.5, align: "center", valign: "middle", margin: 0, isTextBox: true });
    c[1].forEach((t, j) => {
      const dashed = c[3].includes(j);
      s.addText(t, { x, y: 2.0 + j * 0.68, w: cw, h: 0.58, shape: pres.shapes.RECTANGLE, fill: { color: C.background2 },
        line: dashed ? { color: HEX.accent6, width: 1, dashType: "dash" } : { type: "none" }, color: C.text1, fontSize: 10.5, align: "center", valign: "middle", margin: 0.05, isTextBox: true });
    });
    if (i < 4) arrow(s, x + cw + 0.01, 1.66, x + cw + gap - 0.01, 1.66, HEX.accent3);
  });
  caption(s, M, 5.42, CW, "* Dashed: provisioned and health-checked, not yet used by application features (object storage PLAT-12, worker queue PLAT-13). Compose binds to 127.0.0.1 only.");
  const rel = [["168", "API tests passed (1 documented skip)"], ["55", "web unit tests passed"], ["24", "production browser tests passed (8 skipped by design)"], ["7", "scientific-package tests passed"]];
  rel.forEach((r, i) => {
    const x = M + i * 1.62;
    s.addText(r[0], { x, y: 5.78, w: 1.5, h: 0.5, fontSize: 24, bold: true, fontFace: THEME.headFontFace, color: C.accent1, margin: 0, isTextBox: true });
    s.addText(r[1], { x, y: 6.27, w: 1.5, h: 0.58, fontSize: 10, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  });
  card(s, 7.2, 5.78, 5.53, 1.05, "E3EEE7");
  s.addText("Also enforced: strict mypy and TypeScript, Ruff, ESLint, OpenAPI type-drift check, SHA-256 checksums, immutable terrain releases, path containment (22 tests), disk and swap preflight, public-audience 404.",
    { x: 7.35, y: 5.82, w: 5.25, h: 0.97, fontSize: 11, color: C.text1, margin: 0, valign: "middle", isTextBox: true });
  notes(s);
}

// =========================== SECTION III ===========================
section("III. Current practical value");
// 16 — What can users do
{
  const s = newSlide("Current practical value", "What users can do right now");
  const wf = [
    ["FaMapMarkedAlt", "Explore the national map", "Pan, zoom and click with boundaries, land cover and rivers.", "VER"],
    ["FaSitemap", "Drill down the hierarchy", "Division to district to upazila, with codes, parent and children.", "VER"],
    ["FaSearch", "Search any unit", "By name, historical alias or source code.", "VER"],
    ["FaLayerGroup", "Compose and inspect layers", "Toggle, fade, read legends, sources and limits.", "VER"],
    ["FaMountain", "Explore 3D terrain", "Switch to CesiumJS over Bandarban; orbit and tilt.", "LIM"],
    ["FaLink", "Share an exact view", "The URL carries unit, camera and active layers.", "VER"],
    ["FaDatabase", "Inspect dataset provenance", "Source, licence, verifier, coverage, checksum, ingestion.", "VER"],
    ["FaHeartbeat", "Check system readiness", "Database, migrations, Redis, storage and data volume.", "VER"],
  ];
  for (let i = 0; i < 8; i++) {
    const col = i % 4, row = Math.floor(i / 4), x = M + col * 3.08, y = 1.45 + row * 2.62, w = 2.88, h = 2.42;
    card(s, x, y, w, h);
    await iconCircle(s, wf[i][0], x + 0.2, y + 0.2, 0.55, wf[i][3] === "VER" ? HEX.accent1 : HEX.accent2);
    s.addText(wf[i][1], { x: x + 0.2, y: y + 0.85, w: w - 0.4, h: 0.4, fontSize: 13.5, bold: true, color: C.text2, margin: 0, isTextBox: true });
    s.addText(wf[i][2], { x: x + 0.2, y: y + 1.25, w: w - 0.4, h: 0.65, fontSize: 12, color: C.text1, margin: 0, valign: "top", isTextBox: true });
    chip(s, x + 0.2, y + h - 0.45, wf[i][3], w - 0.4);
  }
  caption(s, M, 6.68, CW, "All workflows run on the internal localhost build. There are no user accounts yet; authentication is planned for Phase 6.");
  notes(s);
}
// 17–19 — Use cases
async function useCase(kicker, title, problem, status, image, imgW, imgH, imgCap, steps, useful, needs) {
  const s = newSlide(kicker, title);
  card(s, M, 1.42, CW, 0.85, "E3EEE7");
  s.addText([{ text: "Problem  ", options: { bold: true, color: C.accent1 } }, { text: problem }], { x: M + 0.2, y: 1.45, w: 8.9, h: 0.8, fontSize: 13, color: C.text1, margin: 0, valign: "middle", isTextBox: true });
  chip(s, 9.83, 1.69, status, 2.7);
  img(s, image, M, 2.5, imgW, imgH, imgCap);
  caption(s, M, 2.55 + imgH, imgW, imgCap);
  const sx = M + imgW + 0.3, sw = 9.05 - sx;
  heading(s, sx, 2.5, sw, "Steps in the current application");
  steps.forEach((t, i) => {
    const y = 2.92 + i * 0.86;
    s.addText(String(i + 1), { x: sx, y, w: 0.4, h: 0.4, shape: pres.shapes.OVAL, fill: { color: C.accent1 }, color: C.background1, fontSize: 13, bold: true, align: "center", valign: "middle", margin: 0, isTextBox: true });
    s.addText(t, { x: sx + 0.55, y: y - 0.05, w: sw - 0.55, h: 0.8, fontSize: 12.5, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  });
  card(s, 9.25, 2.5, 3.48, 2.0);
  heading(s, 9.45, 2.58, 3.1, "Why it is useful now");
  bullets(s, useful, { x: 9.45, y: 2.95, w: 3.15, h: 1.5, fs: 12, gap: 3 });
  card(s, 9.25, 4.65, 3.48, 2.15, "F6E7E2");
  heading(s, 9.45, 4.73, 3.1, "Needed for deeper decisions", C.accent4);
  bullets(s, needs, { x: 9.45, y: 5.1, w: 3.15, h: 1.65, fs: 12, gap: 3 });
  notes(s);
}
await useCase("Use case 1 · operational now", "Regional geographic exploration",
  "Briefings, survey planning and analysis need a fast, shared picture of where places are and how they nest.", "VER",
  SS("app-2d-national-map-2026-10-31.png"), 3.7, 2.39, "Real capture, 31 Oct 2026.",
  ["Open the national map and choose a division", "Select a district on the map, in the list, or by search", "Read its p-code, parent, release and upazilas in the drawer", "Copy the URL to share that exact view"],
  ["Everyone works from the same codes", "Fast orientation for non-specialists", "Frames for surveys and data collection"],
  ["Verified crop statistics by district and season", "Any indicator attached to units (none yet)"]);
await useCase("Use case 2 · operational now (internal layers)", "Land-cover and river context for an area",
  "Field visits, proposals and programme concepts start with the broad landscape: land cover, rivers and administrative context.", "LIM",
  SS("crop-rivers-east.png"), 2.64, 3.01, "Real capture detail, 31 Oct 2026.",
  ["Switch on land cover and rivers in the layer panel", "Fade layers with the opacity sliders", "Read the WorldCover legend and each layer's limits", "Relate rivers and land cover to district boundaries"],
  ["Orientation and hypothesis generation", "Choosing where to look more closely", "Context is clearly labelled as 2021 reference"],
  ["Crop-type maps and observed flood extents", "Soil, salinity and irrigation data"]);
await useCase("Use case 3 · implemented but limited", "Terrain exploration in Bandarban",
  "In the hill districts, relief shapes access, settlement and where cultivation is practical.", "LIM",
  SS("app-3d-bandarban-oblique-2026-10-31.png"), 3.7, 2.39, "Real capture, 31 Oct 2026.",
  ["Select Bandarban and switch the view to 3D", "Orbit and tilt to read ridges and valleys", "Read the terrain notice: datum, coverage, limits", "Switch back to 2D; the selection is kept"],
  ["Communicates hill geography to any audience", "Field-planning orientation", "Proves the national terrain pipeline end to end"],
  ["Validated, ideally bare-earth, national elevation", "Soil and land-use data for slope or suitability"]);
// 20 — Value
{
  const s = newSlide("Current practical value", "Value for government, researchers and planners");
  s.addText("AVAILABLE NOW (internal build)", { x: 3.45, y: 1.42, w: 4.55, h: 0.36, shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, fill: { color: C.accent1 }, color: C.background1, bold: true, fontSize: 11, align: "center", valign: "middle", margin: 0, isTextBox: true });
  s.addText("FUTURE: needs data, validation and approvals", { x: 8.18, y: 1.42, w: 4.55, h: 0.36, shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, fill: { color: C.accent5 }, color: C.background1, bold: true, fontSize: 11, align: "center", valign: "middle", margin: 0, isTextBox: true });
  const rows = [
    ["FaLandmark", "Government agencies", "A working demonstrator of how national geographic information can be organised, sourced and governed in one platform", "Shared district indicators, scenario comparisons and reports with full provenance for planning cycles"],
    ["FaFlask", "Researchers and universities", "A provenance-tracked geographic frame with stable unit codes for joining their own data", "Backtested forecasts and model cards to test, critique and extend"],
    ["FaRoute", "Planners and development partners", "Orientation, briefings and a reference architecture to evaluate", "Comparing investments, such as irrigation, with uncertainty before funding"],
    ["FaCode", "Technical and IT teams", "An inspectable stack with tests, documentation and data-governance rules", "A hosted, secured service with authentication, audit and backups"],
  ];
  for (let i = 0; i < 4; i++) {
    const y = 1.95 + i * 1.2;
    card(s, M, y, CW, 1.08, i % 2 ? C.background1 : C.background2);
    await iconCircle(s, rows[i][0], M + 0.15, y + 0.24, 0.6, HEX.dk2);
    s.addText(rows[i][1], { x: M + 0.9, y, w: 1.85, h: 1.08, fontSize: 13, bold: true, color: C.text2, margin: 0, valign: "middle", isTextBox: true });
    s.addText(rows[i][2], { x: 3.45, y, w: 4.55, h: 1.08, fontSize: 12.5, color: C.text1, margin: 0.04, valign: "middle", isTextBox: true });
    s.addText(rows[i][3], { x: 8.18, y, w: 4.55, h: 1.08, fontSize: 12.5, color: C.text1, italic: true, margin: 0.04, valign: "middle", isTextBox: true });
  }
  caption(s, M, 6.8 - 0.1, CW, "Future uses depend on authoritative data agreements, validated models, legal approval and, for official use, government acceptance.");
  notes(s);
}

// =========================== SECTION IV ===========================
section("IV. Long-term national vision");
// 21 — Progression
{
  const s = newSlide("From foundation to digital twin", "From geographic platform to agricultural digital twin");
  const cats = ["M01 Geography", "M02 Crops", "M03 Land and soil", "M04 Climate", "M05 Water", "M06 Economics", "M07 Finance", "M08 Food security", "M09 Logistics, markets", "M10 Forecasting", "M11 Simulation", "M12 Decision support"];
  s.addChart(pres.charts.BAR, [
    { name: "Implemented", labels: cats, values: [12, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 2] },
    { name: "In progress", labels: cats, values: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0] },
    { name: "Blocked", labels: cats, values: [1, 3, 1, 3, 1, 1, 0, 0, 0, 0, 0, 0] },
    { name: "Not started", labels: cats, values: [1, 5, 2, 5, 5, 5, 5, 3, 5, 8, 8, 6] },
  ], { x: M, y: 1.42, w: 6.0, h: 5.3, barDir: "bar", barGrouping: "stacked", catAxisOrientation: "maxMin",
    chartColors: [HEX.accent1, HEX.accent3, HEX.accent4, "C9D2CE"], showLegend: true, legendPos: "b", legendFontSize: 10, legendFontFace: "+mn-lt",
    showTitle: true, title: "Module requirements by status (84 rows)", titleFontSize: 12, titleFontFace: "+mn-lt", titleColor: HEX.dk2,
    catAxisLabelFontSize: 10, valAxisLabelFontSize: 9, catAxisLabelColor: "4A5563", valAxisLabelColor: "6B7686", catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
    valGridLine: { color: "E1E6E3", size: 0.5 }, catGridLine: { style: "none" }, valAxisMaxVal: 14, valAxisMajorUnit: 2 });
  const box = (x, y, w, t, sub, fill, fg) => s.addText([{ text: t, options: { bold: true, fontSize: 12.5, breakLine: true } }, { text: sub, options: { fontSize: 10.5 } }],
    { x, y, w, h: 0.78, shape: pres.shapes.RECTANGLE, fill: { color: fill }, color: fg || C.background1, align: "center", valign: "middle", margin: 0.04, isTextBox: true });
  const X0 = 6.95, BW = 5.78, half = 2.79;
  box(X0, 1.42, half, "Phase 2 · Geography", "Built: maps, layers, terrain pilot", C.accent1);
  box(X0 + BW - half, 1.42, half, "Phase 0 · Research intake", "Verified sources, pilot crop: not done", C.background2, C.text1);
  box(X0 + 1.2, 2.5, BW - 2.4, "Phase 3 · Crop intelligence", "+ observations schema, model registry", C.accent5);
  box(X0, 3.58, half, "Phase 4 · Economic", "+ prices, costs, NPV", C.accent5);
  box(X0 + BW - half, 3.58, half, "Phase 5 · Environment, water", "+ climate series, rasters in storage", C.accent5);
  box(X0 + 1.2, 4.66, BW - 2.4, "Phase 6 · Policy laboratory", "+ worker, scenarios, auth and audit", C.accent5);
  box(X0 + 1.2, 5.74, BW - 2.4, "Phase 7 · Pilot", "Stakeholder, scientific, security review", C.text2);
  const c3 = X0 + BW / 2;
  arrow(s, X0 + half / 2, 2.21, c3 - 0.6, 2.49); arrow(s, X0 + BW - half / 2, 2.21, c3 + 0.6, 2.49);
  arrow(s, c3 - 0.6, 3.29, X0 + half / 2, 3.57); arrow(s, c3 + 0.6, 3.29, X0 + BW - half / 2, 3.57);
  arrow(s, X0 + half / 2, 4.37, c3 - 0.6, 4.65); arrow(s, X0 + BW - half / 2, 4.37, c3 + 0.6, 4.65);
  arrow(s, c3, 5.45, c3, 5.73);
  caption(s, X0, 6.6, BW, "Each phase ends with tests and explicit approval. Durations are illustrative.");
  notes(s);
}
// 22–24 — Future areas
function futureTable(kicker, title, rows, examples, colW) {
  const s = newSlide(kicker, title);
  chip(s, 9.03, 0.28, "FUT", 3.7);
  const head = ["Functional area", "Intended functionality", "Users", "Data required", "Models required", "Example output", "Status and dependencies"].map(TH);
  const body = rows.map((r) => r.map((c, j) => ({ text: c, options: j === 0 ? { bold: true, color: C.text2 } : j === 6 ? { color: C.accent4 } : {} })));
  const fs = rows.length > 3 ? 10 : 11;
  s.addTable([head, ...body], { x: M, y: 1.42, w: CW, colW: colW || [1.6, 2.05, 1.45, 1.95, 1.8, 1.75, 1.533], fontSize: fs, color: C.text1,
    border: { type: "solid", pt: 0.5, color: "D5DCD8" }, valign: "top", margin: [0.04, 0.06, 0.04, 0.06] });
  return s;
}
function exampleBand(s, y, items) {
  heading(s, M, y, CW, "Example future scenarios (illustrative, not operational)");
  const w = (CW - 0.2 * (items.length - 1)) / items.length;
  items.forEach((t, i) => {
    const x = M + i * (w + 0.2);
    card(s, x, y + 0.42, w, Math.min(1.6, 6.75 - (y + 0.42)), "E8EDF3");
    s.addText([{ text: t[0], options: { bold: true, color: C.accent5, breakLine: true } }, { text: t[1] }],
      { x: x + 0.15, y: y + 0.48, w: w - 0.3, h: Math.min(1.5, 6.7 - (y + 0.5)), fontSize: 11.5, color: C.text1, margin: 0, valign: "top", isTextBox: true, paraSpaceAfter: 3 });
  });
}
{
  const s = futureTable("Future capability · areas 2–3", "National crop, land and soil intelligence", [
    ["2 · Land and soil intelligence (M03)", "Soil properties, salinity, erosion indicators and crop-suitability assessment, on top of today's land-cover layer", "Extension planners, soil scientists, researchers", "Soil and salinity surveys (candidate sources unverified); land cover (2021 layer in place)", "Suitability method with documented thresholds", "District suitability and salinity maps with sources", "LAND-01 done (WorldCover). LAND-02 blocked on soil data; LAND-04 depends on it"],
    ["3 · Crop production modelling (M02)", "Area, production and yield by district and season; seasonal forecasts with ranges; process models later", "Ministry planners, statisticians, researchers", "Official crop series by district and season; weather features", "Production = area × yield; baselines, then RF/XGBoost; DSSAT/APSIM later", "Backtested district forecasts with model cards", "Blocked: pilot crop and districts undecided (CROP-02); Phase 3"],
  ]);
  exampleBand(s, 4.15, [
    ["Studying crop-production scenarios", "For a pilot crop (Boro rice is recommended in the blueprint) in 2–4 pilot districts: compare a baseline season with a hypothetical change in area or yield, shown with ranges."],
    ["Phase 3 exit gate", "A backtested district forecast with MAE, RMSE, per-region error, uncertainty and a complete model card, beating seasonal-naive and regression baselines."],
    ["Depends on", "Phase 0 verified source inventory; the crops, variables and observations schema; ENV-01 climate series for weather features."],
  ]);
  notes(s);
}
{
  const s = futureTable("Future capability · areas 6–7", "Climate, water and environmental simulation", [
    ["6 · Climate and environmental analysis (M04)", "Rainfall and temperature series; drought indices; heat stress; observed flood exposure; climate scenarios", "Climate and disaster planners, researchers", "Station or reanalysis series (candidate sources unverified); observed flood extents; CMIP6", "SPI / SPEI; documented heat thresholds; bias-corrected projections", "Drought exposure by district; scenario-labelled long-range outputs", "ENV-01 and ENV-02 blocked on data; others not started"],
    ["7 · Water, irrigation and hydrology (M05)", "Crop water requirement, irrigation needs, surface-water and groundwater constraints", "Irrigation and water-resource planners", "Kc by crop stage, ET0 inputs, irrigated area, river flows, groundwater levels", "FAO-56 ETc = Kc × ET0, Penman–Monteith; calibrated MODFLOW, HEC-RAS later", "Irrigation need by district and season", "Not started; WATER-04 blocked; depends on ENV-01"],
  ]);
  exampleBand(s, 4.15, [
    ["Examining regional drought exposure", "Standardised precipitation indices from long rainfall records, summarised by district and season."],
    ["Comparing alternative irrigation investments", "Crop water requirement against irrigated area, combined with costs from the economics module."],
    ["Food supply under hypothetical climate", "Long-range (2032–2035) outputs labelled as scenarios, never as forecasts."],
  ]);
  notes(s);
}
{
  const s = futureTable("Future capability · areas 4, 5, 8, 9, 10", "Agricultural economics, markets and food security", [
    ["4 · Agricultural economics (M06)", "Farm-gate prices, input costs, gross margins, sensitivity", "Agricultural economists, planners", "Price series; cited input costs", "Revenue = qty × price; profit = revenue − costs", "Transparent cost and revenue calculator", "ECON-01 blocked (prices); Phase 4"],
    ["5 · Government agricultural finance (M07)", "Programme budgets, subsidies, investment appraisal", "Finance and planning divisions", "Budget documents (access needed)", "NPV = Σ(benefit − cost)/(1+r)^t", "Auditable budget and NPV dashboards", "Not started; Phases 4 and 6"],
    ["8 · Food security (M08)", "Availability, consumption, imports, reserves; risk indicators", "Food planners, partners", "Food balance sources (not yet identified)", "Food-balance accounting", "Supply-gap indicators under scenarios", "Not started; needs crop outputs"],
    ["9 · Supply chains and logistics (M09)", "Roads, warehouses, markets; access, transport cost, losses", "Logistics and market planners", "Licensed transport and facility data; loss studies", "Accessibility metrics", "Access under disruption scenarios", "Later phase; not started"],
    ["10 · Markets and trade (M09)", "Commodity price forecasts; explicit supply and demand assumptions", "Market analysts", "Price, supply and demand series", "Seasonal naive, SARIMAX; XGBoost later", "Price ranges with uncertainty", "Not started; depends on ECON-01"],
  ]);
  exampleBand(s, 5.2, [
    ["Evaluating a fertiliser policy change", "Starts as a cost calculation with stated assumptions; causal claims need evaluated studies."],
    ["Exploring budget allocations", "NPV of alternative programmes with cited or user-entered flows."],
    ["Modelling transport disruptions", "Market access when routes close; needs licensed network data."],
  ]);
  notes(s);
}
// 25 — Policy sim & AI
{
  const s = futureTable("Future capability · areas 11–12", "Policy simulation and AI decision support", [
    ["11 · Policy simulation (M11)", "Baseline vs scenario lab; reproducible runs; optimisation later", "Policy analysts, ministries", "Dataset snapshots; all upstream outputs", "Simulation pipeline; LP/MIP and Monte Carlo later", "Baseline vs scenario with uncertainty; report", "Not started; region validation partly done (SIM-06)"],
    ["12 · AI forecasting and decision support (M10, M12)", "Forecasts with registry and drift checks; guided workflow, insights, alerts, export", "Decision makers, analysts", "Observations, model registry", "Baselines to XGBoost; backtests; bootstrap intervals", "Decision briefs with provenance and model cards", "Model-card contract and units library only; overview and provenance views built"],
  ]);
  heading(s, M, 4.1, CW, "Specified simulation pipeline (SIM-03)");
  const pipe = ["Validate", "Resolve snapshots", "Features", "Forecast", "Economics", "Food balance", "Aggregate", "Uncertainty", "Persist"];
  pipe.forEach((p, i) => {
    s.addText(p, { x: M + i * 1.35, y: 4.5, w: 1.3, h: 0.55, shape: pres.shapes.CHEVRON, fill: { color: i % 2 ? C.accent5 : C.text2 }, color: C.background1, fontSize: 10, bold: true, align: "center", valign: "middle", margin: 0, isTextBox: true });
  });
  card(s, M, 5.25, 5.95, 1.5, "E8EDF3");
  s.addText([{ text: "Example: comparing alternative government interventions", options: { bold: true, color: C.accent5, breakLine: true } },
    { text: "Region, crop and period → data quality → scenario → run → compare with baseline and uncertainty → export a report with full source and model metadata." }],
    { x: M + 0.15, y: 5.3, w: 5.65, h: 1.4, fontSize: 11.5, color: C.text1, margin: 0, valign: "top", isTextBox: true, paraSpaceAfter: 3 });
  card(s, M + 6.18, 5.25, 5.95, 1.5);
  s.addText([{ text: "Guardrails already written into the requirements", options: { bold: true, color: C.text2, breakLine: true } },
    { text: "Model card for every model · chronological splits, no leakage · uncertainty on every forecast · identical reruns with the same seed · correlation never shown as causal policy effect" }],
    { x: M + 6.33, y: 5.3, w: 5.65, h: 1.4, fontSize: 11.5, color: C.text1, margin: 0, valign: "top", isTextBox: true, paraSpaceAfter: 3 });
  notes(s);
}

// =========================== SECTION V ===========================
section("V. Implementation and conclusion");
// 26 — Roadmap
{
  const s = newSlide("Implementation", "Development roadmap");
  const bands = [
    ["Completed", C.accent1, "Phase 1 foundation · 1.5 stabilisation · 2A spatial foundation · 2B national 2D map · 2C layers · 2D 3D and Bandarban terrain · 2E validation (30 Oct 2026)"],
    ["Active engineering", C.accent2, "Production image rebuild (needs ≥ 10 GiB free) · Stage 2D-D national terrain: 25 cells, about 2.56 GiB · accessibility completion · least-privilege DB roles · first CI run (needs commit and remote)"],
    ["Planned", C.accent6, "Phase 0 research intake · 3 crop intelligence · 4 economic intelligence · 5 environment and water · 6 policy laboratory · 7 pilot"],
    ["Validation and approvals", C.accent4, "GEO-12 terrain validation · GOV-01 legal review · GEO-09 approved basemap · independent scientific and security review · government acceptance · public hosting last"],
  ];
  bands.forEach((b, i) => {
    const y = 1.42 + i * 1.33;
    s.addText(b[0], { x: M, y, w: 2.05, h: 1.18, shape: pres.shapes.RECTANGLE, fill: { color: b[1] }, color: C.background1, bold: true, fontSize: 13.5, align: "center", valign: "middle", margin: 0.05, isTextBox: true });
    card(s, M + 2.15, y, 6.25, 1.18);
    s.addText(b[2], { x: M + 2.3, y, w: 6.0, h: 1.18, fontSize: 12, color: C.text1, margin: 0, valign: "middle", isTextBox: true });
  });
  s.addImage({ path: RD("terrain_cells.png"), x: 9.45, y: 1.42, w: 3.28, h: 4.4, altText: "27 Copernicus cells covering Bangladesh land; two acquired" });
  s.addText([{ text: "Stage 2D-D: ", options: { bold: true } }, { text: "27 one-degree cells contain Bangladesh land (teal). 2 are acquired for Bandarban (gold); 25 remain." }],
    { x: 9.45, y: 5.9, w: 3.28, h: 0.9, fontSize: 11, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  notes(s);
}
// 27 — Accuracy & governance
{
  const s = newSlide("Implementation", "Scientific accuracy, data governance and limitations");
  const items = [
    ["FaSitemap", "Boundary provenance", "COD-AB v03 (CC BY-IGO 3.0), imported with checksums. Approved internally; not government-certified."],
    ["FaLeaf", "WorldCover limits", "2021, broad classes. Cropland is not rice; no yield, parcels or ownership; not validated here."],
    ["FaWater", "HydroRIVERS limits", "Modelled 15″ network. No live discharge, routing or flood forecasting. Redistribution not permitted."],
    ["FaMountain", "Copernicus DEM coverage", "A surface model (vegetation, buildings), not bare earth. Real terrain covers Bandarban only."],
    ["FaRulerVertical", "Vertical datum", "EGM2008 heights converted to WGS84 ellipsoid (h = H + N), cross-checked within 4.8 mm."],
    ["FaProjectDiagram", "Visualisation is not hydrology", "Terrain and rivers are context. No hydraulic, flood or irrigation model is implemented."],
    ["FaChartLine", "No validated forecasting", "0 of 144 requirements scientifically validated. No observations, forecasts or scenarios loaded."],
    ["FaBalanceScale", "Licensing and approvals", "GOV-01 blocked, including MinIO AGPL. Certification not requested. Localhost only."],
  ];
  for (let i = 0; i < 8; i++) {
    const col = i % 4, row = Math.floor(i / 4), x = M + col * 3.08, y = 1.45 + row * 2.62, w = 2.88, h = 2.42;
    card(s, x, y, w, h);
    await iconCircle(s, items[i][0], x + 0.2, y + 0.2, 0.5, HEX.accent4);
    s.addText(items[i][1], { x: x + 0.2, y: y + 0.8, w: w - 0.4, h: 0.38, fontSize: 13.5, bold: true, color: C.text2, margin: 0, isTextBox: true });
    s.addText(items[i][2], { x: x + 0.2, y: y + 1.2, w: w - 0.4, h: 1.15, fontSize: 12, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  }
  caption(s, M, 6.68, CW, "Certification preparation exists as a checklist (CERTIFICATION_READINESS.md). Preparation is not certification.");
  notes(s);
}
// 28 — Conclusion
{
  const s = newSlide("Conclusion", "What has been built, and what comes next", { dark: true });
  s.addText("Built and tested", { x: M, y: 1.5, w: 5.8, h: 0.4, fontSize: 16, bold: true, color: C.accent3, margin: 0, isTextBox: true });
  const built = ["National 2D map with 8 divisions, 64 districts and 507 upazilas", "Search, drill-down and shareable views", "Land-cover and river layers with on-screen provenance", "Real 3D terrain for Bandarban", "A tested, provenance-first data and API platform"];
  for (let i = 0; i < built.length; i++) {
    const y = 2.05 + i * 0.68;
    s.addImage({ data: await icon("FaCheckCircle", HEX.accent3), x: M, y: y + 0.05, w: 0.32, h: 0.32 });
    s.addText(built[i], { x: M + 0.5, y, w: 5.3, h: 0.45, fontSize: 14, color: C.background1, margin: 0, valign: "middle", isTextBox: true });
  }
  s.addShape(pres.shapes.RECTANGLE, { x: 6.85, y: 1.5, w: 5.88, h: 3.85, fill: { color: "1E3050" }, line: { type: "none" } });
  s.addText("Immediate next milestones", { x: 7.1, y: 1.6, w: 5.4, h: 0.4, fontSize: 16, bold: true, color: C.accent3, margin: 0, isTextBox: true });
  const next = ["Rebuild the production image; live screen-reader check", "Stage 2D-D: acquire and process national terrain", "Phase 0: verified data inventory; pilot crop and districts", "Legal review (GOV-01) and an approved basemap (GEO-09)", "Independent terrain validation (GEO-12)"];
  s.addText(next.map((t, i) => ({ text: t, options: { bullet: { type: "number" }, breakLine: i < next.length - 1, paraSpaceAfter: 8 } })),
    { x: 7.1, y: 2.1, w: 5.45, h: 3.1, fontSize: 14, color: C.background1, margin: 0.05, valign: "top", isTextBox: true });
  s.addText("The geographic foundation, which is the hardest part to retrofit, is in place. The next step is authoritative agricultural data, and partnership with the institutions that hold it.",
    { x: M, y: 5.65, w: CW, h: 0.95, fontSize: 17, italic: true, fontFace: THEME.headFontFace, color: "DCE6F0", margin: 0, valign: "middle", isTextBox: true });
  notes(s);
}

const file = path.join(OUT, "Bangladesh_Agricultural_Digital_Twin_Project_Showcase.pptx");
await pres.writeFile({ fileName: file });
await applyTheme(file, THEME);
console.log("wrote", file, "slides:", n);
})().catch((e) => { console.error(e); process.exit(1); });
