import { headers } from "next/headers";

/**
 * A GET to the API from a server component (the browser goes through the /api rewrite,
 * next.config.ts). The visitor's cookie goes along, so the API applies its own rules, and so
 * does their address: the API trusts X-Forwarded-For from this server, for its rate limits.
 * Any failure gives null: the page then renders without what it asked for.
 */
export async function serverGet<T>(path: string): Promise<T | null> {
  const incoming = await headers();
  const forwarded: Record<string, string> = { accept: "application/json" };
  for (const name of ["cookie", "x-forwarded-for", "accept-language"]) {
    const value = incoming.get(name);
    if (value) forwarded[name] = value;
  }
  const origin = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";
  try {
    const response = await fetch(`${origin}${path}`, {
      headers: forwarded,
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    return response.ok ? ((await response.json()) as T) : null;
  } catch {
    return null;
  }
}
