/**
 * Same-origin → API hop headers.
 *
 * Authorization is taken from the incoming request when present. Otherwise the
 * Next.js server may attach INTERNAL_ACCESS_TOKEN from its own environment.
 * NEXT_PUBLIC_* values are never used and must never grant access.
 */
export function upstreamApiHeaders(
  request: { headers: { get(name: string): string | null } },
  env: Record<string, string | undefined> = process.env,
): Record<string, string> {
  const headers: Record<string, string> = {
    accept: request.headers.get("accept") ?? "*/*",
  };
  const requestId = request.headers.get("x-request-id");
  if (requestId) headers["x-request-id"] = requestId;

  const incoming = request.headers.get("authorization");
  if (incoming) {
    headers.authorization = incoming;
    return headers;
  }
  const hopToken = env.INTERNAL_ACCESS_TOKEN?.trim();
  if (hopToken) {
    headers.authorization = `Bearer ${hopToken}`;
  }
  return headers;
}

export function proxyResponseHeaders(upstream: Response): Headers {
  const headers = new Headers();
  headers.set("Cache-Control", upstream.headers.get("cache-control") ?? "private, no-store");
  const audience = upstream.headers.get("x-spatial-audience");
  if (audience) headers.set("X-Spatial-Audience", audience);
  const contentType = upstream.headers.get("content-type");
  if (contentType) headers.set("Content-Type", contentType);
  const requestId = upstream.headers.get("x-request-id");
  if (requestId) headers.set("X-Request-ID", requestId);
  const challenge = upstream.headers.get("www-authenticate");
  if (challenge) headers.set("WWW-Authenticate", challenge);
  return headers;
}
