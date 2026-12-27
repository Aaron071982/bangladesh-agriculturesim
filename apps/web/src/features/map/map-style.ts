/**
 * Neutral MapLibre style. No public OpenStreetMap raster tiles are referenced.
 * Administrative geometry arrives from versioned, audience-gated vector tiles.
 */
export const NEUTRAL_MAP_STYLE = {
  version: 8 as const,
  name: "bdtwin-neutral",
  sources: {},
  layers: [
    {
      id: "background",
      type: "background" as const,
      paint: { "background-color": "#e8eef4" },
    },
  ],
};

export const ADMIN_SOURCE_ID = "admin-boundaries";
export const ADMIN_SOURCE_LAYER = "admin";
