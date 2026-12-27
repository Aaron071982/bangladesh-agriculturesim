/**
 * Country-level geographic context for Bangladesh.
 *
 * Vector tiles may emit a synthetic country feature with ISO3 code `BGD` and
 * `level=country` (union of divisions). That is not an ADM1/ADM2/ADM3 unit in
 * COD-AB and must never be looked up via `/admin-units/{code}`.
 */

export const COUNTRY_ISO3 = "BGD";

/** True when `code` is the national ISO3 country context (case-insensitive). */
export function isCountryCode(code: string | null | undefined): boolean {
  return typeof code === "string" && code.trim().toUpperCase() === COUNTRY_ISO3;
}

/** True when a map feature or selection represents country-level context. */
export function isCountrySelection(selection: {
  code: string;
  level?: string | null;
}): boolean {
  return selection.level === "country" || isCountryCode(selection.code);
}
