/** Class breaks and colours for thematic maps. Pure functions: no map engine imports. */

export type ClassifyMethod = "quantile" | "equal";

export interface ValueClass {
  /** Smallest and largest value in the class, so ranges never overlap. */
  min: number;
  max: number;
  color: string;
}

export interface Classification {
  classes: ValueClass[];
  /** Index into `classes`; null for a unit without a finite value. */
  classByCode: Record<string, number | null>;
}

// Checked with the dataviz palette validator against the map background (#e8eef4):
// monotone lightness, one hue per ramp, and every pair distinct under colour-vision deficiency.
const SEQUENTIAL = ["#74b798", "#4b9d7a", "#257f5d", "#07614a", "#003a29"] as const;
const BELOW_ZERO = ["#8a4b08", "#d99a4e"] as const; // furthest from zero first
const ABOVE_ZERO = ["#4fa3d6", "#0f5c8c"] as const;
const ZERO = "#c3c9d1";

/** Splits values into at most `colors.length` groups. Equal values always share a group. */
function split(
  values: number[],
  colors: readonly string[],
  method: ClassifyMethod,
  loneColor = Math.floor(colors.length / 2),
): ValueClass[] {
  const sorted = [...values].sort((a, b) => a - b);
  const first = sorted[0];
  const last = sorted.at(-1);
  if (first === undefined || last === undefined) return [];
  const bin = (value: number) => {
    if (first === last) return loneColor;
    const rank =
      method === "equal"
        ? (value - first) / (last - first)
        : sorted.indexOf(value) / sorted.length;
    return Math.min(colors.length - 1, Math.floor(rank * colors.length));
  };
  const groups = new Map<number, ValueClass>();
  for (const value of sorted) {
    const index = bin(value);
    const group = groups.get(index);
    if (group) group.max = value;
    else groups.set(index, { min: value, max: value, color: colors[index]! });
  }
  return [...groups.values()];
}

/**
 * Up to five classes. With `diverging`, zero is the centre: values below and above it are split
 * separately and never share a class or a colour.
 */
export function classify(
  values: Record<string, number | null>,
  method: ClassifyMethod,
  { diverging }: { diverging: boolean },
): Classification {
  const finite = Object.values(values).filter((v): v is number => v !== null && Number.isFinite(v));
  const classes = diverging
    ? [
        ...split(finite.filter((v) => v < 0), BELOW_ZERO, method),
        ...split(finite.filter((v) => v === 0), [ZERO], method),
        ...split(finite.filter((v) => v > 0), ABOVE_ZERO, method, 0),
      ]
    : split(finite, SEQUENTIAL, method);
  const classOf = (value: number | null) => {
    if (value === null || !Number.isFinite(value)) return null;
    return classes.findIndex((c) => value >= c.min && value <= c.max);
  };
  return {
    classes,
    classByCode: Object.fromEntries(Object.entries(values).map(([code, v]) => [code, classOf(v)])),
  };
}
