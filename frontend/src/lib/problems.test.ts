import { describe, expect, it } from "vitest";

import { problemToFieldErrors, rowIndexOf } from "./problems";

describe("problemToFieldErrors", () => {
  const fields = ["id", "name", "capacity", "slots"];
  const aliases = { unavailable: "slots", avoid: "slots" };

  it("places an item on the field named by loc", () => {
    const { fields: placed, rest } = problemToFieldErrors(
      [{ code: "greater_than", message: "capacity: must be > 0", loc: ["capacity"] }],
      fields,
    );
    expect(placed.capacity?.[0]?.code).toBe("greater_than");
    expect(rest).toEqual([]);
  });

  it("follows aliases for nested locs (a slot of a teacher)", () => {
    const { fields: placed } = problemToFieldErrors(
      [{ code: "int_parsing", message: "x", loc: ["unavailable", 0, "period"] }],
      fields,
      aliases,
    );
    expect(placed.slots).toHaveLength(1);
  });

  it("uses the code when there is no loc (409 duplicate id, consistency issues)", () => {
    const { fields: placed } = problemToFieldErrors(
      [
        {
          code: "duplicate_id",
          message: "teacher 'T1' already exists",
          entity: "teacher",
          id: "T1",
        },
        { code: "avoid_unavailable_overlap", message: "overlap", entity: "teacher", id: "T1" },
      ],
      fields,
      aliases,
    );
    expect(placed.id).toHaveLength(1);
    expect(placed.slots).toHaveLength(1);
  });

  it("keeps what no field can show", () => {
    const { fields: placed, rest } = problemToFieldErrors(
      [{ code: "unknown_teacher", message: "lesson 'L1': unknown teacher 'T9'" }],
      fields,
    );
    expect(placed).toEqual({});
    expect(rest).toHaveLength(1);
  });
});

describe("rowIndexOf", () => {
  it("returns the index after the list name", () => {
    expect(rowIndexOf({ code: "x", message: "", loc: ["periods", 2, "end"] }, "periods")).toBe(2);
    expect(rowIndexOf({ code: "x", message: "", loc: ["days"] }, "periods")).toBeUndefined();
  });
});
