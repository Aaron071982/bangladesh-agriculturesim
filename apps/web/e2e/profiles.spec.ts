import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

import { expect, test, type Page } from "@playwright/test";

import { apiData, childrenOf, publishedUnits } from "./helpers";

const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");

interface Figure {
  id: string;
  label_en: string;
  value: number | string | null;
}
interface Profile {
  crops: { items: Figure[] };
  landscape: { items: Figure[] };
}
interface Metrics {
  metrics: { id: string; label_en: string; unit: string; levels: string[] }[];
}
interface Batch {
  districts: {
    admin_name_en: string;
    outputs: { metric_code: string; baseline_value: number | null }[];
  }[];
}

/** No accessibility violations in `selector`, and nothing of it beyond the right edge. */
async function expectSound(page: Page, selector: string) {
  await page.evaluate(AXE);
  const violations = await page.evaluate(async (sel) => {
    const { axe } = window as unknown as {
      axe: { run: (s: string) => Promise<{ violations: { id: string; nodes: { html: string }[] }[] }> };
    };
    return (await axe.run(sel)).violations.map((v) => `${v.id}: ${v.nodes[0]?.html}`);
  }, selector);
  expect(violations).toEqual([]);
  const right = await page
    .locator(selector)
    .first()
    .evaluate((el) => el.getBoundingClientRect().right - window.innerWidth);
  expect(right).toBeLessThanOrEqual(1);
}

const shown = (value: number) =>
  new Intl.NumberFormat("en", {
    maximumFractionDigits: Math.abs(value) >= 10_000 ? 0 : 2,
  }).format(value);

test("profiles of three districts show the figures of the API", async ({ page }, testInfo) => {
  const districts = await publishedUnits("district");
  const chosen = [0, Math.floor(districts.length / 2), districts.length - 1].map((i) => districts[i]!);
  for (const unit of chosen) {
    const profile = await apiData<Profile>(`/admin-units/${unit.code}/profile`);
    await page.goto(`/map?unit=${unit.code}`);
    const drawer = page.getByTestId("district-drawer");
    await expect(drawer).toContainText(unit.name_en, { timeout: 15_000 });
    await drawer.getByRole("tab", { name: "Crops" }).click();
    const panel = drawer.getByRole("tabpanel");
    for (const item of profile.crops.items.filter((i) => typeof i.value === "number").slice(0, 3)) {
      await expect(panel).toContainText(item.label_en);
      await expect(panel).toContainText(shown(item.value as number));
    }
  }
  await expectSound(page, "[data-testid=district-drawer]");
  await page.screenshot({ path: testInfo.outputPath("district-profile.png") });
});

test("an upazila has its own profile and says what is only known for the district", async ({
  page,
}, testInfo) => {
  const district = (await publishedUnits("district")).find((d) => d.children_count > 1);
  expect(district).toBeDefined();
  for (const unit of (await childrenOf(district!.code)).slice(0, 2)) {
    await page.goto(`/map?unit=${unit.code}`);
    const drawer = page.getByTestId("district-drawer");
    await expect(drawer).toContainText(unit.name_en, { timeout: 15_000 });
    await expect(drawer).toContainText(district!.name_en);
  }
  await expectSound(page, "[data-testid=district-drawer]");
  await page.screenshot({ path: testInfo.outputPath("upazila-profile.png") });
});

test("the map takes the colours of three metrics", async ({ page }, testInfo) => {
  const { metrics } = await apiData<Metrics>("/map/metrics");
  test.skip(metrics.length < 3, "fewer than three metrics hold data here");
  const chosen = [metrics[0]!, metrics[Math.floor(metrics.length / 2)]!, metrics.at(-1)!];
  await page.goto("/map");
  await expect(page.getByTestId("maplibre-map")).toBeVisible({ timeout: 15_000 });
  for (const metric of chosen) {
    await page.getByRole("combobox", { name: "Colour by" }).click();
    await page.getByRole("option", { name: metric.label_en, exact: true }).click();
    await expect(page.getByTestId("map-legend")).toContainText(metric.label_en);
  }
  await expectSound(page, "[data-testid=national-map]");
  await page.screenshot({ path: testInfo.outputPath("coloured-map.png") });
});

test("three areas can be compared", async ({ page }) => {
  const units = (await publishedUnits("district")).slice(0, 3);
  await page.goto(`/map?pin=${units.map((u) => u.code).join(",")}`);
  const table = page.getByRole("region", { name: "Comparison" });
  for (const unit of units) {
    await expect(table.getByRole("columnheader", { name: new RegExp(unit.name_en) })).toBeVisible({
      timeout: 15_000,
    });
  }
  await expectSound(page, "[data-testid=national-map]");
});

// Runs on real data only: it needs crop baselines and the background worker.
test("one scenario runs over all districts and every district can be read", async ({
  page,
}, testInfo) => {
  test.setTimeout(90_000);
  const { metrics } = await apiData<Metrics>("/map/metrics");
  test.skip(!metrics.some((m) => m.id === "boro_yield"), "no crop baselines here");
  // One all-district run is allowed at a time, and both projects run at once.
  test.skip(testInfo.project.name !== "desktop-chromium", "the phone view has its own test");

  await page.goto("/scenarios");
  await page.getByLabel("Geography").selectOption({ label: "All 64 districts (run separately)" });
  await page.getByLabel("Scenario title").fill("E2E: all districts");
  const [created] = await Promise.all([
    page.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/scenarios")),
    page.getByTestId("run-scenario-btn").click(),
  ]);
  const runId = ((await created.json()) as { data: { run: { id: number } } }).data.run.id;
  await expect(page.getByRole("heading", { name: "Results by district" })).toBeVisible({
    timeout: 60_000,
  });
  await expect(page.getByTestId("map-legend")).toContainText("Boro rice milled production");
  await expect(page.getByText(/mostly uniform national coefficients/)).toBeVisible();

  const { districts } = await apiData<Batch>(`/scenarios/runs/${runId}/districts`);
  expect(districts).toHaveLength(64);
  const district = districts[10]!;
  const production = district.outputs.find((o) => o.metric_code === "production_mt")!;
  await page.getByText("Show as a table").click();
  await page.getByRole("button", { name: district.admin_name_en, exact: true }).click();
  await expect(
    page
      .getByRole("table", { name: district.admin_name_en })
      .getByRole("row", { name: /Boro rice milled production/ }),
  ).toContainText(shown(production.baseline_value!));
  await expectSound(page, "[data-testid=scenario-lab-workspace]");
  await page.screenshot({ path: testInfo.outputPath("district-results.png"), fullPage: true });
});

test("district results fit a phone", async ({ page, isMobile }, testInfo) => {
  test.skip(!isMobile, "checked on the mobile project");
  const scenarios = await apiData<{ scope: string; latest_run_id: number; latest_run_status: string }[]>(
    "/scenarios",
  );
  const done = scenarios.find((s) => s.scope === "all_districts" && s.latest_run_status === "succeeded");
  test.skip(!done, "no finished all-district run here");
  await page.goto(`/scenarios?run=${done!.latest_run_id}`);
  await expect(page.getByTestId("map-legend")).toBeVisible({ timeout: 15_000 });
  await expectSound(page, "[data-testid=scenario-results-panel]");
  await page.screenshot({ path: testInfo.outputPath("district-results-phone.png"), fullPage: true });
});
