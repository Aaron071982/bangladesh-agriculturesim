import { describe, expect, it } from "vitest";

import { classify, type ClassifyMethod } from "@/features/map/choropleth";

const codes = (values: (number | null)[]) =>
  Object.fromEntries(values.map((v, i) => [`U${i}`, v])) as Record<string, number | null>;
const METHODS: ClassifyMethod[] = ["quantile", "equal"];

function expectSound(values: Record<string, number | null>, method: ClassifyMethod, diverging: boolean) {
  const { classes, classByCode } = classify(values, method, { diverging });
  const members = classes.map(() => 0);
  for (const [code, value] of Object.entries(values)) {
    const index = classByCode[code];
    if (value === null || !Number.isFinite(value)) {
      expect(index).toBeNull();
      continue;
    }
    const cls = classes[index!]!;
    expect(value).toBeGreaterThanOrEqual(cls.min);
    expect(value).toBeLessThanOrEqual(cls.max);
    members[index!]! += 1;
  }
  expect(members.every((n) => n > 0)).toBe(true);
  for (let i = 1; i < classes.length; i++) expect(classes[i]!.min).toBeGreaterThan(classes[i - 1]!.max);
  expect(new Set(classes.map((c) => c.color)).size).toBe(classes.length);
  return { classes, classByCode };
}

describe.each(METHODS)("classify (%s)", (method) => {
  it("gives five classes for spread data", () => {
    const { classes } = expectSound(codes(Array.from({ length: 50 }, (_, i) => i)), method, false);
    expect(classes).toHaveLength(5);
    expect([classes[0]!.min, classes[4]!.max]).toEqual([0, 49]);
  });

  it("gives one class when every value is equal", () => {
    const { classes } = expectSound(codes([3.2, 3.2, 3.2]), method, false);
    expect(classes).toMatchObject([{ min: 3.2, max: 3.2 }]);
  });

  it("keeps ties together without empty or overlapping classes", () => {
    expectSound(codes([0, 0, 0, 0, 0, 0, 0, 1, 1, 9]), method, false);
    expectSound(codes([5, 5, 5, 5, 6]), method, false);
  });

  it("leaves units without a finite value out of every class", () => {
    const { classByCode } = expectSound(codes([1, null, 2, Number.NaN, Infinity, 3]), method, false);
    expect(classByCode).toMatchObject({ U1: null, U3: null, U4: null });
  });

  it("returns no classes when nothing has a value", () => {
    expect(classify(codes([null, null]), method, { diverging: false })).toEqual({
      classes: [],
      classByCode: { U0: null, U1: null },
    });
  });

  it("centres signed metrics on zero", () => {
    const values = codes([-9, -4, -1, 0, 2, 3, 30]);
    const { classes, classByCode } = expectSound(values, method, true);
    for (const c of classes) expect(c.min < 0 && c.max > 0).toBe(false);
    expect(classes[classByCode.U3!]).toMatchObject({ min: 0, max: 0 });
    const below = classes.filter((c) => c.max < 0).map((c) => c.color);
    const above = classes.filter((c) => c.min > 0).map((c) => c.color);
    expect(below.length).toBeGreaterThan(0);
    expect(above.some((color) => below.includes(color))).toBe(false);
  });

  it("gives a side the same colours whatever the other side holds", () => {
    const side = (values: number[], sign: number) =>
      expectSound(codes(values), method, true)
        .classes.filter((c) => c.min * sign > 0)
        .map((c) => c.color);
    const [negative, positive] = [[-8, -2], [1, 5]];
    expect(side(negative!, -1)).toEqual(side([...negative!, ...positive!], -1));
    expect(side(positive!, 1)).toEqual(side([...negative!, ...positive!], 1));
  });

  it("gives a lone value on either side the paler colour", () => {
    const colors = classify(codes([-3, 3]), method, { diverging: true }).classes.map((c) => c.color);
    expect(colors).toEqual(["#d99a4e", "#4fa3d6"]);
  });

  it("handles data that is only negative without a signed scale", () => {
    expect(expectSound(codes([-10, -8, -6, -4, -2]), method, false).classes).toHaveLength(5);
  });
});
