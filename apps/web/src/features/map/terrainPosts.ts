import type { LngLatBounds } from "./types";

/**
 * Posts already checked against the immutable bandarban-2024-1-v2 release.
 * Indices are the ridge, lowland, and 22°N seam samples from terrain QA.
 * Coordinates are the heightmap post centres, not a new survey.
 */
export const TERRAIN_SAMPLE_POSTS = [
  { label: "ridge", z: 12, x: 6203, y: 2543, row: 11, col: 24 },
  { label: "lowland", z: 12, x: 6190, y: 2540, row: 17, col: 35 },
  { label: "seam", z: 12, x: 6205, y: 2548, row: 32, col: 32 },
] as const;

/** Geographic tiling, 2×1 at level 0, TMS y, 65×65 posts with edges on the tile boundary. */
export function heightmapPost(z: number, x: number, tmsY: number, row: number, col: number) {
  const dx = 360 / (2 << z);
  const dy = 180 / (1 << z);
  const schemeY = (1 << z) - tmsY - 1;
  const west = -180 + x * dx;
  const north = 90 - schemeY * dy;
  return { lon: west + (col * dx) / 64, lat: north - (row * dy) / 64 };
}

export function samplePostDegrees(post: (typeof TERRAIN_SAMPLE_POSTS)[number]) {
  return heightmapPost(post.z, post.x, post.y, post.row, post.col);
}

/** Display colour stretch only. It does not change vertex heights. */
export const ELEVATION_RAMP_MIN_M = -100;
export const ELEVATION_RAMP_MAX_M = 1100;

export function boundsIntersect(a: LngLatBounds, b: LngLatBounds): LngLatBounds | null {
  const west = Math.max(a[0], b[0]);
  const south = Math.max(a[1], b[1]);
  const east = Math.min(a[2], b[2]);
  const north = Math.min(a[3], b[3]);
  if (west >= east || south >= north) return null;
  return [west, south, east, north];
}

export function containsDegrees(bounds: LngLatBounds, lon: number, lat: number): boolean {
  return lon >= bounds[0] && lon <= bounds[2] && lat >= bounds[1] && lat <= bounds[3];
}
