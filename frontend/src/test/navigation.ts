import { vi } from "vitest";

/** State of the mocked next/navigation; tests set `search` and `pathname`. */
export const navigation = {
  push: vi.fn(),
  refresh: vi.fn(),
  replace: vi.fn(),
  pathname: "/",
  search: new URLSearchParams(),
};
