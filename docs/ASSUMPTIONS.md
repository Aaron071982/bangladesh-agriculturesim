# Assumptions

Each assumption should be confirmed or replaced by the product owner or a data steward.

## Scope

1. Phase 1 follows the 15-item "Platform Foundation" brief. The blueprint's milestone-1 items
   that depend on real data (a 64-district interactive map, boundary import with a verified
   licence, district details) are covered by tooling and DEMO fixtures only, because no verified
   boundary source or licence was provided.
2. No verified research inventory (CSV/JSON source list) was supplied with the blueprint, so no
   source is treated as verified.

## Geography

3. The administrative hierarchy is division → district → upazila. Unions, city corporations
   and paurashavas are out of scope until a requirement exists.
4. Administrative codes are strings of up to 32 characters (`[A-Za-z0-9_.-]`), unique within a
   boundary version. P-code formats are not assumed.
5. Boundaries are stored in EPSG:4326 (WGS 84). Area or distance calculations will need an
   appropriate projected CRS (e.g. a UTM zone covering Bangladesh) when introduced.
6. A boundary release is immutable; boundary changes produce a new version.

## Data and units

7. Units are UCUM-style strings. The scientific package defines exact conversions for ha, km²,
   international acre, t, kg, t/ha, kg/ha, t/acre, mm, m, °C, %, 1. Local units (e.g. *decimal*,
   *bigha*, *maund*) are deliberately **not** defined because their values vary regionally; they
   must be added with a cited definition when a dataset requires them.
8. Licence status `verified` means a named person reviewed the licence for the intended use; it
   is not legal advice.

## Platform

9. Phase 1 has no authentication; the API is read-only and binds to localhost.
10. Redis and MinIO are provisioned for later phases (job queue, artifacts) and are only
    health-checked now.
11. The prototype UI is English-first; Bengali names are stored when the source provides them.
    Full Bengali localisation is a later requirement.
12. The initial map view centre (90.35°E, 23.68°N, zoom 6) is only a framing choice.
