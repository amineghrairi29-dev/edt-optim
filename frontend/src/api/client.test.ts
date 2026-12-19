import { afterEach, describe, expect, it, vi } from "vitest";

import { establishments } from "./endpoints";
import { csrfToken, safeNext } from "./client";
import { mockApi } from "@/test/render";

describe("csrfToken", () => {
  it("reads the CSRF cookie set at sign-in", () => {
    expect(csrfToken("NEXT_LOCALE=fr; __Host-edt_csrf=abc%3D; other=1")).toBe("abc=");
    expect(csrfToken("edt_csrf=plain")).toBe("plain");
    expect(csrfToken("NEXT_LOCALE=fr")).toBeNull();
  });
});

describe("safeNext", () => {
  it("keeps local paths and refuses other sites", () => {
    expect(safeNext("/e/1/teachers?x=1")).toBe("/e/1/teachers?x=1");
    expect(safeNext("/invite#token")).toBe("/invite#token");
    for (const bad of ["https://evil.example", "//evil.example", "/\\evil.example", "", null]) {
      expect(safeNext(bad)).toBe("/");
    }
  });
});

describe("api middleware", () => {
  afterEach(() => {
    document.cookie = "edt_csrf=; max-age=0";
  });

  it("echoes the CSRF cookie on state-changing requests only", async () => {
    // jsdom runs on http://: it refuses __Host- cookies (Secure only), so the plain name.
    document.cookie = "edt_csrf=tok";
    const { fetchMock } = mockApi([
      { method: "POST", path: "/establishments", status: 201, body: { id: "1" } },
      { path: "/establishments", body: [] },
    ]);

    await establishments.create({ name: "X" });
    await establishments.list();

    const [post, get] = fetchMock.mock.calls.map(([request]) => request as Request);
    expect(post!.headers.get("X-CSRF-Token")).toBe("tok");
    expect(get!.headers.get("X-CSRF-Token")).toBeNull();
  });

  it("sends the page to the login page on a 401, coming back afterwards", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", {
      ...window.location,
      origin: window.location.origin,
      pathname: "/e/1/rooms",
      search: "?highlight=R1",
      hash: "",
      assign,
    });
    mockApi([
      {
        path: "/establishments",
        status: 401,
        body: { type: "/problems/not-authenticated", title: "x", status: 401, detail: "x" },
      },
    ]);

    await expect(establishments.list()).rejects.toMatchObject({ status: 401 });

    expect(assign).toHaveBeenCalledWith(
      `/login?next=${encodeURIComponent("/e/1/rooms?highlight=R1")}`,
    );
  });
});
