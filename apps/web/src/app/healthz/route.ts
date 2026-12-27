export const dynamic = "force-dynamic";

/** Liveness of the web server itself; deliberately independent of the API. */
export function GET() {
  return Response.json({ status: "ok", service: "bdtwin-web" });
}
