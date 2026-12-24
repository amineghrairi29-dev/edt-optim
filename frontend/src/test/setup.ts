import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { navigation } from "./navigation";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
  navigation.pathname = "/";
  navigation.search = new URLSearchParams();
});

vi.mock("next/navigation", async () => {
  const { navigation: nav } = await import("./navigation");
  return {
    useRouter: () => ({
      push: nav.push,
      refresh: nav.refresh,
      replace: nav.replace,
      back: vi.fn(),
      prefetch: vi.fn(),
    }),
    usePathname: () => nav.pathname,
    useSearchParams: () => nav.search,
  };
});

// jsdom lacks these (Radix and the row highlight use them).
Element.prototype.scrollIntoView = vi.fn();
Element.prototype.hasPointerCapture ??= () => false;
Element.prototype.releasePointerCapture ??= () => undefined;
// Radix Checkbox measures itself.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
