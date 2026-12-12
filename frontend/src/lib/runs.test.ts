import { describe, expect, it } from "vitest";

import { run } from "@/test/timetable-fixtures";

import { displayStatus, durationS, hasTimetable, pickRun } from "./runs";

describe("runs", () => {
  const ok = run({ id: "ok" });
  const infeasible = run({ id: "infeasible", status: "INFEASIBLE" });
  const running = run({ id: "running", job_status: "running", status: null, finished_at: null });
  const cancelled = run({ id: "cancelled", job_status: "cancelled", status: "FEASIBLE" });

  it("shows the run in progress first, else the latest succeeded one with a timetable", () => {
    expect(pickRun([infeasible, running, ok])?.id).toBe("running");
    expect(pickRun([infeasible, cancelled, ok])?.id).toBe("ok");
    expect(pickRun([infeasible])).toBeNull();
  });

  it("a cancelled run keeps its best solution", () => {
    expect(hasTimetable(cancelled)).toBe(true);
    expect(hasTimetable(run({ job_status: "cancelled", status: null }))).toBe(false);
  });

  it("says one word per run", () => {
    expect(displayStatus(ok)).toBe("optimal");
    expect(displayStatus(run({ status: "FEASIBLE" }))).toBe("done");
    expect(displayStatus(infeasible)).toBe("infeasible");
    expect(displayStatus(run({ status: "UNKNOWN" }))).toBe("noSolution");
    expect(displayStatus(running)).toBe("running");
    expect(displayStatus(cancelled)).toBe("cancelled");
  });

  it("measures the duration from start to end", () => {
    expect(durationS(ok)).toBe(3.5);
    expect(durationS(running)).toBeNull();
  });
});
