/** Reject browser cross-origin writes and parse bounded UTF-8 JSON before proxying. */
export class RequestRejected extends Error {
  constructor(public readonly status: number, message: string) { super(message); }
}

// Deployed host names, comma-separated, e.g. "nabz.vercel.app". Local hosts are always allowed.
const deployedHosts = (process.env.NABZ_ALLOWED_HOSTS ?? "")
  .split(",").map((h) => h.trim().toLowerCase()).filter((h) => h !== "" && h !== "*");

function hostAllowed(host: string): boolean {
  if (/^(localhost|127\.0\.0\.1|\[::1\])(?::\d{1,5})?$/.test(host)) return true;
  return deployedHosts.includes(host.toLowerCase());
}

export async function readLocalJson(request: Request, limit: number): Promise<unknown> {
  const host = request.headers.get("host");
  if (!host || !hostAllowed(host)) {
    throw new RequestRejected(403, "Local demonstration host required");
  }
  const origin = request.headers.get("origin");
  if (request.headers.get("sec-fetch-site") === "cross-site" ||
      (origin !== null && origin !== new URL(request.url).protocol + "//" + host)) {
    throw new RequestRejected(403, "Cross-origin write denied");
  }
  const length = request.headers.get("content-length");
  if (length !== null && (!/^\d{1,12}$/.test(length) || Number(length) > limit)) {
    throw new RequestRejected(413, "Request too large");
  }
  const reader = request.body?.getReader();
  if (!reader) throw new RequestRejected(422, "Invalid fictional request");
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let size = 0;
  let text = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.length;
      if (size > limit) {
        await reader.cancel().catch(() => undefined);
        throw new RequestRejected(413, "Request too large");
      }
      text += decoder.decode(value, { stream: true });
    }
    text += decoder.decode();
    return JSON.parse(text);
  } finally {
    reader.releaseLock();
  }
}
