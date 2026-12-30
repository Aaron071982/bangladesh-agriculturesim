"use client";

import type { TerrainDescriptor } from "./types";

const COPY: Record<string, string> = {
  ellipsoid:
    "Ellipsoid fallback — WGS84 ellipsoid without licensed elevation. This is not Copernicus DEM and not a flood or irrigation surface.",
  preview:
    "Preview terrain — reduced-resolution visualisation of a licensed DEM subset. Not a national quality statement.",
  dem: "Copernicus DEM GLO-30 digital surface model. Heights are WGS84 ellipsoidal after a spatially varying EGM2008 geoid correction (h = H + N). Not bare-earth, not survey-grade, not flood depth, not irrigation design, not river bathymetry.",
  restricted: "Terrain is restricted for this deployment. 3D uses the WGS84 ellipsoid.",
  missing: "No licensed DEM is published. 3D uses the WGS84 ellipsoid.",
};

export function TerrainNotice({
  terrain,
  exaggeration = 1,
  onExaggeration,
}: {
  terrain: TerrainDescriptor | null;
  exaggeration?: 1 | 2;
  onExaggeration?: (value: 1 | 2) => void;
}) {
  const surface = terrain?.surface ?? "ellipsoid";
  const shaded = surface === "dem" || surface === "preview";
  return (
    <div className="mt-2 text-xs text-slate-700">
      <p data-testid="terrain-surface" data-surface={surface}>
        {COPY[surface] ?? COPY.ellipsoid}
        {terrain?.verticalDatum ? ` Vertical datum: ${terrain.verticalDatum}.` : ""}
        {terrain?.resolution ? ` Source sampling: ${terrain.resolution}.` : ""}
        {terrain?.attribution ? ` ${terrain.attribution}` : ""}
        {shaded
          ? " Colour shows ellipsoidal height for display only, from −100 m to 1,100 m. It is not a land-cover or hazard map. Vertical scale defaults to 1.0."
          : ""}
        {shaded
          ? " Elevation is measured only inside the outlined terrain coverage; outside it the surface is 0 m WGS84 ellipsoid filler, not terrain."
          : ""}
        {shaded
          ? " HydroRIVERS is not draped in 3D (not a routing model). WorldCover class 40 is cropland, not rice."
          : " HydroRIVERS is not draped in 3D."}
      </p>
      {shaded && onExaggeration ? (
        <label className="mt-2 flex items-center gap-2" htmlFor="terrain-exaggeration">
          Vertical scale
          <select
            id="terrain-exaggeration"
            data-testid="terrain-exaggeration"
            className="rounded border border-slate-300 bg-surface px-2 py-1"
            value={exaggeration}
            onChange={(event) => onExaggeration(event.target.value === "2" ? 2 : 1)}
          >
            <option value="1">1.0 measured scale</option>
            <option value="2">2.0 display only, not measured terrain</option>
          </select>
        </label>
      ) : null}
    </div>
  );
}
