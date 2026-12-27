# Demonstration script (nontechnical audience)

About 10–12 minutes. Everything runs on this laptop at http://127.0.0.1:3000.
Nothing on this tour is government-certified, scientifically validated, or publicly hosted.

## Before you begin

```bash
make demo-up
```

Confirm the banner says the system is a Phase 2 engineering build and is **not**
government-certified or scientifically validated.

## 1. National geographic foundation (about 7 minutes)

Open **http://127.0.0.1:3000/map**.

1. **National map.** Point to the whole country. Explain: this is Bangladesh’s
   administrative geography on a real map engine, not a mockup.
2. **Divisions and districts.** Open the district list. Select a few districts in
   different regions. Say: eight divisions, sixty-four districts, five hundred seven
   upazilas are loaded from the COD-AB boundary release.
3. **Search.** Type `Bandarban`. Select the district. Say: search finds the district and
   its upazilas by official codes and names.
4. **Upazilas.** Open the drawer / children for Bandarban. Say: users can drill from
   division → district → upazila without leaving the map.
5. **Layers.** Turn on land cover and rivers briefly. Read the on-screen attribution.
   Say clearly:
   - Land cover is ESA WorldCover (satellite land classes). It is **not** a crop map and
     not a yield forecast.
   - Rivers are HydroRIVERS (a reference network). They are **not** live gauges.
6. **3D terrain.** Switch to 3D. Stay on Bandarban. Say: the hills you see are built from
   an official Copernicus GLO-30 surface model for Bandarban only, release
   `bandarban-2024-1-v2`. This is a digital surface model (includes trees and buildings),
   not a surveyed flood map. Nationwide 3D terrain is planned next; it is not loaded yet.
7. **Return to 2D.** Show that the same district selection stays in sync.

## 2. What exists behind the map (about 2 minutes)

Open **http://127.0.0.1:3000/geography** or **Datasets**.

- Boundaries carry provenance (source, version, licence).
- System status shows the database, migrations, and the verified external data disk.
- Every served layer records attribution.

Say: the engineering foundation is real. The agricultural intelligence modules are not
filled with numbers yet.

## 3. Planned capabilities (about 3 minutes) — say “planned”

Do **not** invent charts or statistics.

Open the placeholder pages for crops and scenarios if useful, and state that they are
labelled “not implemented.”

Describe the roadmap in plain language:

| Later module | What it will do | What it will not do tonight |
| --- | --- | --- |
| Crop intelligence | District-level crop variables with cited sources and model cards | No forecasts are shown as observations |
| Economic intelligence | Cost, revenue, and NPV calculators with cited prices | No fabricated market prices |
| Environment and water | Climate, hazard, soil, and irrigation overlays from licensed data | No flood depths from the Bandarban DSM |
| Policy laboratory | Scenario comparison with uncertainty and reproducible runs | No policy recommendation tonight |

Close with: the long-term goal is a complete national agricultural digital twin. Public
hosting comes last, after legal review, scientific validation, and certification
readiness. Tonight’s build is the geographic foundation on localhost.

## Phrases to avoid

- “Official government system”
- “Certified”
- “Validated crop forecast”
- “Nationwide 3D terrain is finished”
- Any number presented as a live agricultural statistic that is not loaded in the database
