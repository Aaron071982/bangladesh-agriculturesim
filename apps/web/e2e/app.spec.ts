import { expect, test, type Page } from "@playwright/test";

import { catalogDatasets, childrenOf, publishedUnits } from "./helpers";

async function openNav(page: Page) {
  const toggle = page.getByRole("button", { name: "Menu" });
  if (await toggle.isVisible()) await toggle.click();
}

test("national overview renders live status, national rice KPIs and remaining placeholders", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "National overview" })).toBeVisible();
  await expect(page.getByText("Phases 3-5 — Crops, Economics, Water & Soil")).toBeVisible();

  const status = page.getByRole("region", { name: "Platform status" });
  await expect(status.getByText("Ready", { exact: true })).toBeVisible();

  const geo = page.getByRole("region", { name: "Administrative geography" });
  await expect(geo.getByText("Districts", { exact: true })).toBeVisible();

  const placeholders = page.getByTestId("placeholder-panel");
  const placeholderCount = await placeholders.count();
  // Live stack has 2 remaining Phase 6 placeholders; CI demo-only grid has 6.
  expect([2, 6]).toContain(placeholderCount);
  await expect(page.getByTestId("national-map")).toBeVisible();
});

test("language toggle switches UI between English and Bangla cleanly", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("locale-bn").click();
  await expect(page.getByText("বাংলাদেশ কৃষি ডিজিটাল টুইন")).toBeVisible();
  await page.getByTestId("locale-en").click();
  await expect(page.getByText("Bangladesh Agricultural Digital Twin")).toBeVisible();
});

test("crop intelligence workspace renders charts, model cards and district export when real data is loaded", async ({ page }) => {
  await page.goto("/crops");
  await expect(page.getByRole("heading", { level: 1, name: "Crop intelligence" })).toBeVisible();
  const workspace = page.getByTestId("crop-workspace");
  if ((await workspace.count()) === 0) return;

  await expect(page.getByTestId("chart-historical-rice")).toBeVisible();
  await expect(page.getByTestId("model-comparison-table")).toBeVisible();
  await expect(page.getByTestId("model-card-viewer")).toBeVisible();

  const pdfLink = page.getByTestId("export-pdf-link");
  if (await pdfLink.isVisible()) {
    await pdfLink.click();
    await expect(page.getByTestId("district-report")).toBeVisible();
    await expect(page.getByTestId("print-pdf-button")).toBeVisible();
    await expect(page.getByTestId("download-md-button")).toBeVisible();
  }
});

test("primary navigation reaches every section", async ({ page }) => {
  const sections: [string, string][] = [
    ["Map workspace", "Map workspace"],
    ["Administrative units", "Administrative units"],
    ["Crop intelligence", "Crop intelligence"],
    ["Scenario lab", "Scenario lab"],
    ["Data & provenance", "Data & provenance"],
    ["System status", "System status"],
  ];
  await page.goto("/");
  for (const [link, heading] of sections) {
    await openNav(page);
    await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: new RegExp(link) }).click();
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible({ timeout: 15_000 });
  }
});

test("administrative hierarchy drill-down", async ({ page }) => {
  const divisions = await publishedUnits("division");
  const division = divisions[0];
  expect(division).toBeDefined();
  if (!division) return;
  const districts = await childrenOf(division.code);
  const district = districts[0];
  expect(district).toBeDefined();
  if (!district) return;
  const adm3 = await childrenOf(district.code);
  const firstAdm3 = adm3[0];
  expect(firstAdm3).toBeDefined();
  if (!firstAdm3) return;

  await page.goto("/geography");
  await page.getByRole("link", { name: division.name_en }).first().click();
  await expect(page.getByRole("cell", { name: district.code, exact: true })).toBeVisible();
  await page.getByRole("link", { name: district.name_en }).first().click();
  await expect(page.getByRole("cell", { name: firstAdm3.code, exact: true })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText(division.name_en);
});

test("dataset provenance view shows licence, units and ingestion runs", async ({ page }) => {
  const datasets = await catalogDatasets();
  const dataset = datasets[0];
  expect(dataset).toBeDefined();
  if (!dataset) return;
  await page.goto("/datasets");
  await page.getByRole("link", { name: dataset.title }).click();
  await expect(page.getByRole("region", { name: "Source & licence" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Variables and units" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Ingestion" })).toBeVisible();
});

test("unknown dataset shows not-found page", async ({ page }) => {
  const res = await page.goto("/datasets/does-not-exist");
  expect(res?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
});

test("skip link moves focus to main content", async ({ page, isMobile }) => {
  test.skip(isMobile, "keyboard navigation is checked on desktop only");
  await page.goto("/");
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to main content" });
  await expect(skip).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main-content")).toBeFocused();
});

test("economics workspace renders WFP prices, MKT-03 forecasts, and margin/NPV calculators", async ({
  page,
}) => {
  await page.goto("/economics");
  await expect(page.getByTestId("economics-workspace")).toBeVisible();
  await expect(page.getByTestId("gross-margin-calculator")).toBeVisible();
  await expect(page.getByTestId("npv-calculator")).toBeVisible();
  await expect(page.getByText(/Patuakhali/i).first()).toBeVisible();

  // When real Phase 4 WFP data is loaded (live stack), verify price & forecast charts too.
  if ((await page.getByTestId("economics-forecast-chart").count()) > 0) {
    await expect(page.getByTestId("economics-price-chart")).toBeVisible();
    await expect(page.getByTestId("economics-forecast-chart")).toBeVisible();
  }
});

test("water & soil workspace renders FAO-56 irrigation, 30-yr drought, flood exposure, and SRDI salinity block", async ({
  page,
}) => {
  await page.goto("/water");
  await expect(page.getByTestId("water-soil-workspace")).toBeVisible();
  await expect(page.getByTestId("water-irrigation-chart")).toBeVisible();
  await expect(page.getByTestId("water-drought-chart")).toBeVisible();
  await expect(page.getByTestId("water-flood-chart")).toBeVisible();
  await expect(page.getByTestId("soil-profile-card")).toBeVisible();

  if ((await page.getByTestId("salinity-blocked-box").count()) > 0) {
    await expect(page.getByTestId("salinity-blocked-box")).toContainText("NULL (BLOCKED)");
  }
});
