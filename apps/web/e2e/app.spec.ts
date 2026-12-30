import { expect, test, type Page } from "@playwright/test";

import { catalogDatasets, childrenOf, publishedUnits } from "./helpers";

async function openNav(page: Page) {
  const toggle = page.getByRole("button", { name: "Menu" });
  if (await toggle.isVisible()) {
    await page.evaluate(() => window.scrollTo(0, 0));
    await toggle.click();
    await expect(page.getByRole("navigation", { name: "Primary" })).toBeVisible();
  }
}

test("national overview renders live status, national rice KPIs and remaining placeholders", async ({ page }) => {
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { level: 1, name: "National overview" })).toBeVisible();
  await expect(page.getByText("Phases 3-6 — Full National Digital Twin Prototype")).toBeVisible();

  const status = page.getByRole("region", { name: "Platform status" });
  await expect(status.getByText("Ready", { exact: true })).toBeVisible();

  const geo = page.getByRole("region", { name: "Administrative geography" });
  await expect(geo.getByText("Districts", { exact: true })).toBeVisible();

  const placeholders = page.getByTestId("placeholder-panel");
  const placeholderCount = await placeholders.count();
  // Live stack has 0 remaining placeholders; CI demo-only grid has 5.
  expect([0, 5]).toContain(placeholderCount);
  await expect(page.getByTestId("national-map")).toBeVisible();
});

test("language toggle switches UI between English and Bangla cleanly", async ({ page }) => {
  await page.goto("/", { waitUntil: "domcontentloaded" });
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
  test.setTimeout(90_000);
  const sections: [string, string, string][] = [
    ["Administrative units", "/geography", "Administrative units"],
    ["Crop intelligence", "/crops", "Crop intelligence"],
    ["Economics & finance", "/economics", "Economics & finance"],
    ["Water, climate & soil", "/water", "Water, climate & soil"],
    ["Food security", "/food-security", "Food security & national balance"],
    ["Scenario lab", "/scenarios", "Policy scenario laboratory"],
    ["Advanced analytics", "/analytics", "Advanced analytics & decision support"],
    ["Data & provenance", "/datasets", "Data & provenance"],
    ["System status", "/system", "System status"],
    ["Map workspace", "/map", "Map workspace"],
  ];
  await page.goto("/system");
  await expect(page.getByRole("heading", { level: 1, name: "System status" })).toBeVisible();
  for (const [link, path, heading] of sections) {
    await openNav(page);
    await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: new RegExp(link) }).click();
    await expect(page).toHaveURL(new RegExp(`${path}(?:\\?|$)`), { timeout: 15_000 });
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

test("food security workspace renders FAOSTAT balance charts when loaded", async ({ page }) => {
  await page.goto("/food-security");
  await expect(page.getByTestId("food-security-workspace")).toBeVisible();
  if ((await page.getByTestId("fbs-supply-chart").count()) > 0) {
    await expect(page.getByTestId("fbs-supply-chart")).toBeVisible();
    await expect(page.getByTestId("fbs-ratio-chart")).toBeVisible();
  }
});

test("policy scenario lab renders builder, hypothetical banner, and executes live simulation with PDF brief", async ({
  page,
}) => {
  await page.goto("/scenarios");
  await expect(page.getByTestId("scenario-lab-workspace")).toBeVisible();
  await expect(page.getByTestId("scenario-hypothetical-banner")).toContainText(
    "supports_causal_claims = false",
  );
  await expect(page.getByTestId("scenario-builder-form")).toBeVisible();

  // When real crops are loaded (live stack), verify results panel & PDF brief link.
  if ((await page.getByTestId("scenario-results-panel").count()) > 0) {
    await expect(page.getByTestId("scenario-water-chart")).toBeVisible();
    await expect(page.getByTestId("scenario-delta-chart")).toBeVisible();
    const pdfBtn = page.getByTestId("open-scenario-pdf-brief");
    if (await pdfBtn.isVisible()) {
      await pdfBtn.click();
      await expect(page.getByTestId("scenario-policy-brief")).toBeVisible();
      await expect(page.getByTestId("print-pdf-button")).toBeVisible();
    }
  }
});
