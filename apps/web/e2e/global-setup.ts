/**
 * Fails fast, with an actionable message, if the backend the UI depends on is not ready.
 * Runs before any browser starts so a missing API shows up as one clear error rather than as
 * many unrelated locator timeouts.
 */
const API_URL = (process.env.E2E_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
const READY_DEADLINE_MS = 60_000;

async function getJson(url: string): Promise<{ status: number; body: unknown }> {
  const res = await fetch(url, { signal: AbortSignal.timeout(5_000) });
  return { status: res.status, body: await res.json().catch(() => null) };
}

async function waitForApi(): Promise<void> {
  const deadline = Date.now() + READY_DEADLINE_MS;
  let last = "no response";
  while (Date.now() < deadline) {
    try {
      const { status, body } = await getJson(`${API_URL}/api/v1/health/ready`);
      if (status === 200) return;
      last = `HTTP ${status}: ${JSON.stringify(body)}`;
    } catch (err) {
      last = err instanceof Error ? err.message : String(err);
    }
    await new Promise((r) => setTimeout(r, 1_000));
  }
  throw new Error(
    `API at ${API_URL} was not ready within ${READY_DEADLINE_MS / 1000}s (last: ${last}). ` +
      "Start it with `make up` (or set E2E_API_URL).",
  );
}

async function requirePublishedBoundaries(): Promise<void> {
  const { status, body } = await getJson(`${API_URL}/api/v1/boundary-versions`);
  const codes = ((body as { data?: { code: string }[] } | null)?.data ?? []).map((v) => v.code);
  if (status !== 200 || codes.length === 0) {
    throw new Error(
      "E2E tests need a boundary version published for this deployment " +
        `(HTTP ${status}, found: [${codes.join(", ")}]). ` +
        "For the synthetic fixture run `make seed-demo`. For COD-AB, import and approve_internal.",
    );
  }
}

export default async function globalSetup(): Promise<void> {
  await waitForApi();
  await requirePublishedBoundaries();
}
