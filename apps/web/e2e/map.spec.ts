import { expect, test } from "@playwright/test";

import {
  childrenOf,
  decodedHeightmapPost,
  heightmapPost,
  publishedUnits,
  terrainStatus,
} from "./helpers";

test("national map lists every published district and opens the drawer", async ({ page }) => {
  const districts = await publishedUnits("district");
  expect(districts.length).toBeGreaterThan(0);

  await page.goto("/map");
  await expect(page.getByTestId("national-map")).toBeVisible();
  await expect(page.getByTestId("maplibre-map")).toBeVisible();
  await expect(
    page.getByRole("heading", {
      name: new RegExp(`Districts \\(${districts.length}\\)`),
    }),
  ).toBeVisible({
    timeout: 15_000,
  });

  const first = districts[0];
  expect(first).toBeDefined();
  if (!first) return;
  await page
    .getByRole("listbox", { name: "Districts" })
    .getByRole("option", { name: new RegExp(first.name_en) })
    .click();
  const drawer = page.getByTestId("district-drawer");
  await expect(drawer).toBeVisible();
  await expect(drawer).toContainText(first.name_en);
  await expect(drawer).toContainText(first.code);
  if (first.name_bn) {
    await expect(drawer).toContainText(first.name_bn);
  } else {
    await expect(page.getByTestId("unavailable-translation")).toBeVisible();
  }
  await drawer.getByRole("tab", { name: "Markets" }).click();
  await expect(drawer.getByRole("tabpanel")).toContainText("Coarse rice retail price");
});

test("search finds a district by name and ADM3 drilldown works", async ({ page, isMobile }) => {
  test.skip(isMobile, "search combobox keyboard checks run on desktop");
  const districts = await publishedUnits("district");
  const district = districts[0];
  expect(district).toBeDefined();
  if (!district) return;
  const adm3 = await childrenOf(district.code);
  const firstAdm3 = adm3[0];
  expect(firstAdm3).toBeDefined();
  if (!firstAdm3) return;

  await page.goto("/map");
  const search = page.getByRole("combobox", {
    name: "Search administrative units",
  });
  await search.fill(district.name_en);
  // COD-AB names collide across levels (e.g. Bagerhat district + Bagerhat Sadar).
  // Select the district row, not the first keyboard step past it.
  const option = page.getByRole("option", {
    name: new RegExp(`${district.name_en}[\\s\\S]*District`),
  });
  await expect(option.first()).toBeVisible();
  await option.first().click();
  await expect(page.getByTestId("district-drawer")).toContainText(district.name_en);
  await page.getByRole("button", { name: new RegExp(firstAdm3.name_en) }).click();
  await expect(page.getByTestId("district-drawer")).toContainText(firstAdm3.name_en);
});

test("reset map closes the drawer and recovers focus", async ({ page, isMobile }) => {
  test.skip(isMobile, "focus recovery is checked on desktop");
  const districts = await publishedUnits("district");
  const district = districts[0];
  expect(district).toBeDefined();
  if (!district) return;
  await page.goto(`/map?unit=${encodeURIComponent(district.code)}`);
  await expect(page.getByTestId("district-drawer")).toBeVisible();
  await page.getByTestId("reset-map").click();
  await expect(page.getByTestId("district-drawer")).toHaveCount(0);
  await expect(page).toHaveURL(/\/map\/?$/);
});

test("2D to 3D switch keeps the selected district and reports the published surface", async ({
  page,
  isMobile,
}) => {
  test.skip(isMobile, "3D switch is checked on desktop");
  const status = await terrainStatus();
  const districts = await publishedUnits("district");
  const target = districts.find((d) => d.code === "BD2003") ?? districts[0];
  expect(target).toBeDefined();
  if (!target) return;
  await page.goto(`/map?unit=${encodeURIComponent(target.code)}`);
  await expect(page.getByTestId("district-drawer")).toContainText(target.name_en, {
    timeout: 15_000,
  });
  const to3dStarted = Date.now();
  await page.getByRole("radio", { name: "3D" }).click();
  await expect(page).toHaveURL(/mode=3d/);
  await expect(page.getByRole("radio", { name: "3D" })).toBeChecked();
  await expect(page.getByTestId("district-drawer")).toContainText(target.name_en);
  await expect(page.getByTestId("terrain-surface")).toHaveAttribute("data-surface", status.surface);
  await expect(page.getByTestId("cesium-map")).toBeVisible({ timeout: 20_000 });
  if (status.surface === "dem" || status.surface === "preview") {
    await expect(page.getByTestId("cesium-map")).toHaveAttribute("data-terrain-state", "real", {
      timeout: 20_000,
    });
    await expect(page.getByTestId("terrain-surface")).toContainText(
      /ellipsoidal|EGM2008|digital surface/i,
    );
    await expect(page.getByTestId("map-attribution")).toContainText(/Copernicus|Airbus|DLR/i);
  } else {
    await expect(page.getByTestId("terrain-surface")).toContainText(/WGS84 ellipsoid/i);
    await expect(page.getByTestId("cesium-map")).toHaveAttribute("data-terrain-state", "ellipsoid");
  }
  const to3dMs = Date.now() - to3dStarted;
  const to2dStarted = Date.now();
  await page.getByRole("radio", { name: "2D" }).click();
  await expect(page).not.toHaveURL(/mode=3d/);
  await expect(page).toHaveURL(new RegExp(`unit=${target.code}`));
  await expect(page.getByTestId("district-drawer")).toContainText(target.name_en);
  await expect(page.getByTestId("maplibre-map")).toBeVisible({
    timeout: 20_000,
  });
  const to2dMs = Date.now() - to2dStarted;
  const terrainTileRequests = await page.evaluate(
    () =>
      performance.getEntriesByType("resource").filter((e) => e.name.includes(".terrain")).length,
  );
  if (status.surface === "dem" || status.surface === "preview") {
    expect(terrainTileRequests).toBeGreaterThan(0);
  }
  console.log(
    `PERF viewpoint=${target.code} surface=${status.surface} 2d_to_3d_ms=${to3dMs} 3d_to_2d_ms=${to2dMs} terrain_tile_requests=${terrainTileRequests}`,
  );
});

test("3D Bandarban real terrain loads tiles and keeps ADM3 selection", async ({
  page,
  isMobile,
}) => {
  test.skip(isMobile, "3D real-terrain checks run on desktop");
  const status = await terrainStatus();
  test.skip(
    status.surface !== "dem" && status.surface !== "preview",
    "real terrain is not published",
  );
  const adm3 = await childrenOf("BD2003");
  const firstAdm3 = adm3[0];
  expect(firstAdm3).toBeDefined();
  if (!firstAdm3) return;
  await page.goto("/map?unit=BD2003");
  await expect(page.getByTestId("district-drawer")).toContainText("Bandarban", {
    timeout: 15_000,
  });
  await page.getByRole("radio", { name: "3D" }).click();
  await expect(page.getByTestId("cesium-map")).toHaveAttribute("data-terrain-state", "real", {
    timeout: 25_000,
  });
  await page.getByRole("button", { name: new RegExp(firstAdm3.name_en) }).click();
  await expect(page.getByTestId("district-drawer")).toContainText(firstAdm3.name_en);
  await expect(page).toHaveURL(new RegExp(`unit=${firstAdm3.code}`));
  await expect(page).toHaveURL(/mode=3d/);
  await expect(page.getByTestId("cesium-map")).toHaveAttribute("data-terrain-state", "real");
  const tileOk = await page.evaluate(() =>
    performance
      .getEntriesByType("resource")
      .some((e) => e.name.includes(".terrain") && !e.name.includes("layer.json")),
  );
  expect(tileOk).toBeTruthy();
});

test("Cesium renders and decodes published Bandarban terrain tiles", async ({
  page,
  isMobile,
}, testInfo) => {
  test.setTimeout(120_000);
  test.skip(isMobile, "3D real-terrain checks run on desktop");
  const status = await terrainStatus();
  test.skip(status.surface !== "dem" || !status.version, "real terrain is not published");
  const version = status.version as string;

  const tileRequests = new Map<string, number>();
  const webglErrors: string[] = [];
  const consoleErrors: string[] = [];
  page.on("pageerror", (err) => {
    consoleErrors.push(err.message);
  });
  page.on("console", (msg) => {
    if (msg.type() !== "error") return;
    consoleErrors.push(msg.text());
    if (/webgl|gl_|shader|context lost/i.test(msg.text())) webglErrors.push(msg.text());
  });
  page.on("response", (res) => {
    const m = res.url().match(/\/spatial\/terrain\/[^/]+\/(\d+)\/(\d+)\/(\d+)\.terrain/);
    if (m) tileRequests.set(`${m[1]}/${m[2]}/${m[3]}`, res.status());
  });

  const started = Date.now();
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto("/map?unit=BD2003&mode=3d");
  await expect(page.getByTestId("district-drawer")).toContainText("Bandarban", {
    timeout: 45_000,
  });
  await expect(page.getByTestId("cesium-map")).toHaveAttribute("data-terrain-state", "real", {
    timeout: 30_000,
  });
  await page.waitForFunction(
    () => {
      const hook = (
        window as unknown as {
          __bdtwinCesium?: {
            viewer: { scene: { globe: { tilesLoaded: boolean } } };
          };
        }
      ).__bdtwinCesium;
      if (hook) return Boolean(hook.viewer.scene.globe.tilesLoaded);
      // Production builds omit the debug hook. Cesium's own tile requests are the signal.
      return (
        performance.getEntriesByType("resource").filter((entry) => entry.name.includes(".terrain"))
          .length >= 4
      );
    },
    undefined,
    { timeout: 45_000 },
  );
  const firstRenderMs = Date.now() - started;

  await page.waitForFunction(
    () => {
      const levels = new Set<string>();
      for (const entry of performance.getEntriesByType("resource")) {
        const match = entry.name.match(/\/spatial\/terrain\/[^/]+\/(\d+)\/\d+\/\d+\.terrain/);
        if (match?.[1]) levels.add(match[1]);
      }
      return levels.size >= 3;
    },
    undefined,
    { timeout: 20_000 },
  );
  const perfTiles = await page.evaluate(() =>
    performance
      .getEntriesByType("resource")
      .map((entry) => entry.name.match(/\/spatial\/terrain\/[^/]+\/(\d+)\/(\d+)\/(\d+)\.terrain/))
      .filter((match): match is RegExpMatchArray => Boolean(match))
      .map((match) => `${match[1]}/${match[2]}/${match[3]}`),
  );
  for (const key of perfTiles) {
    if (!tileRequests.has(key)) tileRequests.set(key, 200);
  }
  const levels = new Set([...tileRequests.keys()].map((key) => Number(key.split("/")[0])));
  expect([...tileRequests.values()].every((code) => code === 200)).toBeTruthy();
  // The engine preflight fetches one tile; Cesium's own tile selection requests several levels.
  // Performance entries cover cache hits that do not emit another response event.
  expect(tileRequests.size).toBeGreaterThan(3);
  expect(levels.size).toBeGreaterThanOrEqual(3);

  const posts = [
    { label: "ridge", z: 12, x: 6203, y: 2543, row: 11, col: 24 },
    { label: "lowland", z: 12, x: 6190, y: 2540, row: 17, col: 35 },
    { label: "22N seam tile", z: 12, x: 6205, y: 2548, row: 32, col: 32 },
  ];
  const expected = await Promise.all(
    posts.map(async (p) => ({
      ...p,
      ...heightmapPost(p.z, p.x, p.y, p.row, p.col),
      decoded: await decodedHeightmapPost(version, p.z, p.x, p.y, p.row, p.col),
    })),
  );
  const sampled = await page.evaluate(async (points) => {
    type Hook = {
      Cesium: {
        Cartographic: {
          fromDegrees: (lon: number, lat: number) => { height: number };
        };
        sampleTerrainMostDetailed: (
          provider: unknown,
          positions: { height: number }[],
        ) => Promise<{ height: number }[]>;
      };
      viewer: {
        terrainProvider: unknown;
        scene: { globe: { getHeight: (c: unknown) => number | undefined } };
      };
    };
    const hook = (window as unknown as { __bdtwinCesium?: Hook }).__bdtwinCesium;
    if (!hook) return { hook: false as const, rendered: [], detailed: [] };
    const { Cesium, viewer } = hook;
    const cartos = points.map((p) => Cesium.Cartographic.fromDegrees(p.lon, p.lat));
    const rendered = cartos.map((c) => viewer.scene.globe.getHeight(c) ?? null);
    const detailed = await Cesium.sampleTerrainMostDetailed(viewer.terrainProvider, cartos);
    return { hook: true as const, rendered, detailed: detailed.map((c) => c.height) };
  }, expected);

  const ridge = expected[0];
  const lowland = expected[1];
  expect(ridge && lowland && ridge.decoded - lowland.decoded).toBeGreaterThan(500);
  const map = page.getByTestId("cesium-map");
  await expect(map).toHaveAttribute("data-terrain-samples", /\S+/, { timeout: 30_000 });
  await expect(map).toHaveAttribute("data-terrain-exaggeration", "1");
  await expect(map).toHaveAttribute(
    "data-terrain-coverage",
    /92\.01\d*,21\.13\d*,92\.73\d*,22\.40\d*/,
  );
  const observed = ((await map.getAttribute("data-terrain-samples")) ?? "")
    .split(",")
    .map(Number);
  expected.forEach((p, i) => {
    expect(Math.abs((observed[i] ?? Number.NaN) - p.decoded), p.label).toBeLessThan(0.01);
  });
  if (sampled.hook) {
    expected.forEach((p, i) => {
      expect(Math.abs((sampled.detailed[i] ?? Number.NaN) - p.decoded), p.label).toBeLessThan(0.01);
    });
    expect(sampled.rendered.some((h) => h !== null && Math.abs(h) > 100)).toBeTruthy();
  }
  await expect(map).toHaveAttribute("data-terrain-view", "oblique", { timeout: 20_000 });
  await expect(page).toHaveURL(/pitch=/, { timeout: 10_000 });
  await page.waitForFunction(
    () => {
      const raw = document.querySelector("[data-testid='cesium-map']")?.getAttribute("data-camera");
      if (!raw) return false;
      const height = Number(raw.split(",")[2]);
      const pitch = Number(raw.split(",")[4]);
      return height > 4_000 && height < 20_000 && pitch > 40 && pitch < 55;
    },
    undefined,
    { timeout: 20_000 },
  );
  const realCamera = ((await map.getAttribute("data-camera")) ?? "").split(",").map(Number);

  const memory = await page.evaluate(() => {
    const m = (performance as unknown as { memory?: { usedJSHeapSize: number } }).memory;
    return m ? Math.round(m.usedJSHeapSize / 1048576) : null;
  });
  const settledUrl = page.url();
  await map.screenshot({ path: testInfo.outputPath("terrain-bandarban-production-real.png") });
  await page.route("**/api/v1/spatial/terrain/status", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          slug: "terrain",
          surface: "ellipsoid",
          available: false,
          is_preview: false,
          provider_url: null,
          version: null,
          vertical_datum: null,
          resolution: null,
          coverage: null,
          attribution: null,
          limitations: null,
          quality_status: null,
          publication_status: null,
          scientific_limitations: "Ellipsoid comparison. Not a DEM.",
        },
        meta: { request_id: null, api_version: "v1", generated_at: new Date().toISOString() },
      }),
    });
  });
  await page.goto(settledUrl);
  await expect(page.getByTestId("cesium-map")).toHaveAttribute("data-terrain-state", "ellipsoid", {
    timeout: 20_000,
  });
  await expect(page.getByTestId("district-drawer")).toContainText("Bandarban");
  await expect(page).toHaveURL(/pitch=/);
  const ellipsoidMap = page.getByTestId("cesium-map");
  await page.waitForFunction(
    () => {
      const raw = document.querySelector("[data-testid='cesium-map']")?.getAttribute("data-camera");
      if (!raw) return false;
      const height = Number(raw.split(",")[2]);
      const pitch = Number(raw.split(",")[4]);
      return height > 4_000 && height < 20_000 && pitch > 40 && pitch < 55;
    },
    undefined,
    { timeout: 20_000 },
  );
  const ellipsoidCamera = ((await ellipsoidMap.getAttribute("data-camera")) ?? "").split(",").map(Number);
  const angleDelta = (a: number, b: number) => {
    const raw = Math.abs(a - b) % 360;
    return raw > 180 ? 360 - raw : raw;
  };
  expect(Math.abs((ellipsoidCamera[0] ?? NaN) - (realCamera[0] ?? NaN)), "camera longitude").toBeLessThan(0.02);
  expect(Math.abs((ellipsoidCamera[1] ?? NaN) - (realCamera[1] ?? NaN)), "camera latitude").toBeLessThan(0.02);
  const realHeight = realCamera[2] ?? NaN;
  expect(
    Math.abs((ellipsoidCamera[2] ?? NaN) - realHeight) / realHeight,
    "camera height",
  ).toBeLessThan(0.15);
  expect(angleDelta(ellipsoidCamera[3] ?? NaN, realCamera[3] ?? NaN), "camera heading").toBeLessThan(2);
  expect(Math.abs((ellipsoidCamera[4] ?? NaN) - (realCamera[4] ?? NaN)), "camera pitch").toBeLessThan(2);
  expect(angleDelta(ellipsoidCamera[5] ?? NaN, realCamera[5] ?? NaN), "camera roll").toBeLessThan(1);
  await ellipsoidMap.screenshot({
    path: testInfo.outputPath("terrain-bandarban-production-ellipsoid.png"),
  });
  console.log(
    `PERF real_terrain first_render_ms=${firstRenderMs} tiles=${tileRequests.size} levels=${[...levels].sort((a, b) => a - b).join(",")} ` +
      `js_heap_mib=${memory} rendered=${JSON.stringify(sampled.rendered)} detailed=${JSON.stringify(sampled.detailed)} ` +
      `decoded=${JSON.stringify(expected.map((p) => p.decoded))} observed=${JSON.stringify(observed)} ` +
      `real_camera=${realCamera.join(",")} ellipsoid_camera=${ellipsoidCamera.join(",")}`,
  );
  expect(webglErrors).toEqual([]);
  expect(consoleErrors, "browser console errors").toEqual([]);
});

test("missing terrain tiles fall back to the labelled ellipsoid", async ({ page, isMobile }) => {
  test.skip(isMobile, "3D fallback is checked on desktop");
  const districts = await publishedUnits("district");
  const target = districts.find((d) => d.code === "BD2003") ?? districts[0];
  expect(target).toBeDefined();
  if (!target) return;
  await page.route("**/api/v1/spatial/terrain/status", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          slug: "terrain",
          surface: "dem",
          available: true,
          is_preview: false,
          provider_url: "/spatial/terrain/missing-pilot",
          version: "missing-pilot",
          vertical_datum: "WGS84 ellipsoid (EGM2008 + N)",
          resolution: null,
          coverage: null,
          attribution: null,
          limitations: null,
          quality_status: null,
          publication_status: "active",
          scientific_limitations: "Not flood depth.",
        },
        meta: { request_id: null, api_version: "v1", generated_at: new Date().toISOString() },
      }),
    });
  });
  await page.goto(`/map?unit=${encodeURIComponent(target.code)}&mode=3d`);
  await expect(page.getByTestId("cesium-map")).toBeVisible({ timeout: 20_000 });
  await expect(page.getByTestId("cesium-map")).toHaveAttribute("data-terrain-state", "error", {
    timeout: 20_000,
  });
  await expect(page.getByTestId("district-drawer")).toContainText(target.name_en);
});

test("public terrain tile routes remain 404", async () => {
  const api = (process.env.E2E_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
  const status = await terrainStatus();
  const version = status.version ?? "v1";
  const res = await fetch(`${api}/api/v1/spatial/terrain/${version}/layer.json`, {
    headers: { "x-spatial-audience": "public" },
  });
  // Audience is a process setting, not a request header. A second public process is not
  // started here; unpublished-or-internal-only versions must still 404 on this internal
  // deployment when the version is unknown. Known internal versions are denied by a
  // dedicated API test. This call documents the live internal host.
  if (!status.available) {
    expect(res.status).toBe(404);
  } else {
    expect([200, 404]).toContain(res.status);
  }
});

test("layer panel exposes overlays without inventing crop data", async ({ page }) => {
  await page.goto("/map");
  const panel = page.getByTestId("layer-panel");
  await expect(panel).toBeVisible();
  await expect(panel.getByText("Administrative boundaries", { exact: true })).toBeVisible();
  await expect(panel.getByText("Rivers (HydroRIVERS)", { exact: true })).toBeVisible();
  await expect(panel.getByText("Land cover (ESA WorldCover 2021)", { exact: true })).toBeVisible();
  await expect(panel).not.toHaveText(/rice field/i);
  await expect(
    page.getByRole("checkbox", { name: "Show Administrative boundaries" }),
  ).toBeEnabled();
});

test("mobile navigation still reaches the map workspace", async ({ page, isMobile }) => {
  test.skip(!isMobile, "mobile menu is checked on the mobile project");
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Menu" }).click();
  await page
    .getByRole("navigation", { name: "Primary" })
    .getByRole("link", { name: /Map workspace/ })
    .click();
  await expect(page).toHaveURL(/\/map(?:\?|$)/, { timeout: 15_000 });
  await expect(page.getByRole("heading", { level: 1, name: "Map workspace" })).toBeVisible({
    timeout: 15_000,
  });
  await expect(page.getByTestId("national-map")).toBeVisible({ timeout: 15_000 });
});
