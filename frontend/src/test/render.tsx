import { QueryClientProvider } from "@tanstack/react-query";
import { render, type RenderOptions } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { Direction } from "radix-ui";
import type { ReactElement, ReactNode } from "react";
import { vi } from "vitest";

import { makeQueryClient } from "@/components/providers";
import fr from "../../messages/fr.json";

export function renderWithProviders(
  ui: ReactElement,
  { dir = "ltr", ...options }: { dir?: "ltr" | "rtl" } & RenderOptions = {},
) {
  const client = makeQueryClient();
  client.setDefaultOptions({ queries: { retry: false, staleTime: Infinity } });
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <NextIntlClientProvider locale="fr" messages={fr} timeZone="Africa/Tunis">
      <QueryClientProvider client={client}>
        <Direction.Provider dir={dir}>{children}</Direction.Provider>
      </QueryClientProvider>
    </NextIntlClientProvider>
  );
  return { client, ...render(ui, { wrapper: Wrapper, ...options }) };
}

type Route = { method?: string; path: string | RegExp; status?: number; body: unknown };

/** Replaces fetch: each request is answered by the first matching route (else 404). */
export function mockApi(routes: Route[]) {
  const calls: { method: string; url: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const request = input instanceof Request ? input : new Request(input);
    const url = new URL(request.url);
    const path = url.pathname.replace(/^\/api/, "");
    const text = request.method === "GET" ? "" : await request.text();
    calls.push({
      method: request.method,
      url: path + url.search,
      body: text ? parseBody(text) : null,
    });
    const route = routes.find(
      (r) =>
        (r.method ?? "GET") === request.method &&
        (typeof r.path === "string" ? r.path === path : r.path.test(path)),
    );
    // An establishment read without a route of its own: the signed-in user is its admin.
    const establishment =
      !route && request.method === "GET" && /^\/establishments\/[^/]+$/.test(path)
        ? { id: path.split("/")[2], name: "Centre", role: "admin" }
        : undefined;
    const status = route?.status ?? (route || establishment ? 200 : 404);
    const body = establishment
      ? establishment
      : route
        ? route.body
        : {
            type: "/problems/not-found",
            title: "Not found",
            status: 404,
            detail: path,
            errors: [],
          };
    return new Response(status === 204 ? null : JSON.stringify(body), {
      status,
      headers: { "content-type": status >= 400 ? "application/problem+json" : "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

/** JSON bodies parsed; others (multipart uploads) kept as text. */
function parseBody(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

export const GRID = {
  days: ["MON", "TUE", "WED"],
  periods: [
    { start: "08:30:00", end: "10:00:00", starts_block: true },
    { start: "10:15:00", end: "11:45:00", starts_block: false },
  ],
} as const;
