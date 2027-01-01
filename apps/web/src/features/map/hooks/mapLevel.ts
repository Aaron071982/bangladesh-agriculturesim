import type { AdminMapLevel } from "../types";

/**
 * The level to draw. A manual choice always wins. Otherwise the zoom decides, but only among the
 * levels the metric has data for; `levels` is null when nothing is coloured.
 */
export function resolveLevel({
  manual,
  zoom,
  levels,
}: {
  manual: AdminMapLevel | null;
  zoom: number;
  levels: readonly string[] | null;
}): AdminMapLevel {
  if (manual) return manual;
  const wanted: AdminMapLevel = zoom < 5.2 ? "division" : zoom < 8.8 ? "district" : "upazila";
  return levels && !levels.includes(wanted) ? "district" : wanted;
}
