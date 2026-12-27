import { expect, test, type Page } from "@playwright/test";

import { catalogDatasets, childrenOf, publishedUnits } from "./helpers";

async function openNav(page: Page) {
  const toggle = page.getByRole("button", { name: "Menu" });
  if (await toggle.isVisible()) await toggle.click();
}

test("national overview renders live status and labelled placeholders", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "National overview" })).toBeVisible();
  await expect(page.getByText("Phase 2 — Engineering Validated.")).toBeVisible();

  const status = page.getByRole("region", { name: "Platform status" });
  await expect(status.getByText("Ready", { exact: true })).toBeVisible();

  const geo = page.getByRole("region", { name: "Administrative geography" });
  await expect(geo.getByText("Districts", { exact: true })).toBeVisible();

  const placeholders = page.getByTestId("placeholder-panel");
  await expect(placeholders).toHaveCount(4);
  await expect(page.getByTestId("national-map")).toBeVisible();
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
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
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
  await page.getByRole("link", { name: new RegExp(dataset.title) }).click();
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
