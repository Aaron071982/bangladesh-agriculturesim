const API_URL = (process.env.E2E_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export interface AdminUnitLite {
  code: string;
  name_en: string;
  name_bn?: string | null;
  level: string;
  children_count: number;
}

export interface DatasetLite {
  slug: string;
  title: string;
  is_demo: boolean;
}

function apiHeaders(): HeadersInit {
  const token = process.env.INTERNAL_ACCESS_TOKEN?.trim();
  return token ? { authorization: `Bearer ${token}` } : {};
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_URL}/api/v1${path}`, {
    headers: apiHeaders(),
    signal: AbortSignal.timeout(10_000),
  });
  if (!res.ok) {
    throw new Error(`API ${path} returned HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export async function apiData<T>(path: string): Promise<T> {
  return (await getJson<{ data: T }>(path)).data;
}

export async function publishedUnits(
  level: "division" | "district" | "upazila",
): Promise<AdminUnitLite[]> {
  const body = await getJson<{ data: AdminUnitLite[] }>(`/admin-units?level=${level}&limit=500`);
  return body.data;
}

export async function childrenOf(code: string): Promise<AdminUnitLite[]> {
  const body = await getJson<{ data: AdminUnitLite[] }>(
    `/admin-units/${encodeURIComponent(code)}/children?limit=500`,
  );
  return body.data;
}

export interface TerrainStatusLite {
  surface: string;
  available: boolean;
  provider_url: string | null;
  version: string | null;
  vertical_datum: string | null;
  attribution: string | null;
}

export async function terrainStatus(): Promise<TerrainStatusLite> {
  const body = await getJson<{ data: TerrainStatusLite }>("/spatial/terrain/status");
  return body.data;
}

/** Geographic tiling (2x1 at level 0), TMS y, 65x65 posts with edges on the tile boundary. */
export function heightmapPost(z: number, x: number, tmsY: number, row: number, col: number) {
  const dx = 360 / (2 << z);
  const dy = 180 / (1 << z);
  const schemeY = (1 << z) - tmsY - 1;
  const west = -180 + x * dx;
  const north = 90 - schemeY * dy;
  return { lon: west + (col * dx) / 64, lat: north - (row * dy) / 64 };
}

/** Fetch one published heightmap-1.0 tile and decode a post independently of Cesium. */
export async function decodedHeightmapPost(
  version: string,
  z: number,
  x: number,
  tmsY: number,
  row: number,
  col: number,
): Promise<number> {
  const res = await fetch(
    `${API_URL}/api/v1/spatial/terrain/${version}/${z}/${x}/${tmsY}.terrain`,
    {
      headers: apiHeaders(),
      signal: AbortSignal.timeout(10_000),
    },
  );
  if (!res.ok) throw new Error(`terrain tile ${z}/${x}/${tmsY} returned HTTP ${res.status}`);
  const view = new DataView(await res.arrayBuffer());
  return view.getUint16((row * 65 + col) * 2, true) / 5 - 1000;
}

export async function catalogDatasets(): Promise<DatasetLite[]> {
  const body = await getJson<{ data: DatasetLite[] }>("/datasets?limit=50");
  return body.data;
}
