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
  const range = request.headers.get("range");
  if (range) headers.range = range;
  const ifNoneMatch = request.headers.get("if-none-match");
  if (ifNoneMatch) headers["if-none-match"] = ifNoneMatch;
  const contentType = request.headers.get("content-type");
  if (contentType) headers["content-type"] = contentType;
  const actorId = request.headers.get("x-actor-id");
  if (actorId) headers["x-actor-id"] = actorId;
  const actorRole = request.headers.get("x-actor-role");
  if (actorRole) headers["x-actor-role"] = actorRole;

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
  const acceptRanges = upstream.headers.get("accept-ranges");
  if (acceptRanges) headers.set("Accept-Ranges", acceptRanges);
  const contentRange = upstream.headers.get("content-range");
  if (contentRange) headers.set("Content-Range", contentRange);
  const contentLength = upstream.headers.get("content-length");
  if (contentLength) headers.set("Content-Length", contentLength);
  const contentDisposition = upstream.headers.get("content-disposition");
  if (contentDisposition) headers.set("Content-Disposition", contentDisposition);
  const etag = upstream.headers.get("etag");
  if (etag) headers.set("ETag", etag);
  return headers;
}
