import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { PublicGroup } from "@/api/client";

import { initialChoice, loadChoice, saveChoice } from "./public-choice";

const GROUPS: PublicGroup[] = [
  { id: "G1", name: "Groupe 1", subgroups: [{ id: "G1a", name: "A" }] },
  { id: "G2", name: "Groupe 2", subgroups: [] },
];

describe("the choice kept on the device", () => {
  beforeEach(() => window.localStorage.clear());
  afterEach(() => vi.restoreAllMocks());

  it("is saved and read back, per token", () => {
    saveChoice("tok", { group: "G1", subgroup: "G1a" });
    expect(loadChoice("tok")).toEqual({ group: "G1", subgroup: "G1a" });
    expect(loadChoice("other")).toBeNull();
    saveChoice("tok", null);
    expect(loadChoice("tok")).toBeNull();
  });

  it("ignores a value it did not write", () => {
    window.localStorage.setItem("edt-optim.public.tok", "{not json");
    expect(loadChoice("tok")).toBeNull();
    window.localStorage.setItem("edt-optim.public.tok", JSON.stringify({ group: 3 }));
    expect(loadChoice("tok")).toBeNull();
  });

  it("never throws when storage is refused (private browsing)", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("denied", "SecurityError");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });
    expect(() => saveChoice("tok", { group: "G1", subgroup: null })).not.toThrow();
    expect(loadChoice("tok")).toBeNull();
  });
});

describe("the choice to start from", () => {
  it("takes the QR code's group first, the stored subgroup only if it is that group's", () => {
    expect(initialChoice(GROUPS, "G2", { group: "G1", subgroup: "G1a" })).toEqual({
      group: "G2",
      subgroup: null,
    });
    expect(initialChoice(GROUPS, "G1", { group: "G1", subgroup: "G1a" })).toEqual({
      group: "G1",
      subgroup: "G1a",
    });
  });

  it("then the stored one, if the timetable still has it", () => {
    expect(initialChoice(GROUPS, null, { group: "G1", subgroup: "G1a" })).toEqual({
      group: "G1",
      subgroup: "G1a",
    });
    expect(initialChoice(GROUPS, null, { group: "G1", subgroup: "gone" })).toEqual({
      group: "G1",
      subgroup: null,
    });
    expect(initialChoice(GROUPS, null, { group: "gone", subgroup: null })).toBeNull();
    expect(initialChoice(GROUPS, "gone", null)).toBeNull();
    expect(initialChoice(GROUPS, null, null)).toBeNull();
  });
});
