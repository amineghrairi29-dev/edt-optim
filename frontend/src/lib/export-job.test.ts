import { describe, expect, it } from "vitest";

import type { ExportJob } from "@/api/client";

import { waitForExport } from "./export-job";

const JOB: ExportJob = {
  id: "X1",
  establishment_id: "E1",
  solve_id: "R1",
  status: "queued",
  format: "pdf",
  view: "group",
  locale: "fr",
  pages: 2,
  file_name: "edt-groupes.pdf",
  size: null,
  error: null,
};

/** A fake clock: sleeping only moves time forward. */
function clock() {
  let t = 0;
  return { sleep: async (ms: number) => void (t += ms), now: () => t };
}

describe("waitForExport", () => {
  it("polls until the job is done", async () => {
    const statuses: ExportJob["status"][] = ["running", "running", "done"];
    const asked: string[] = [];
    const outcome = await waitForExport(
      JOB,
      async (id) => {
        asked.push(id);
        return { ...JOB, status: statuses.shift()!, size: 10 };
      },
      clock(),
    );

    expect(outcome).toEqual({ kind: "done", job: { ...JOB, status: "done", size: 10 } });
    expect(asked).toEqual(["X1", "X1", "X1"]);
  });

  it("reports a failed job", async () => {
    const outcome = await waitForExport(
      JOB,
      async () => ({ ...JOB, status: "failed", error: "boom" }),
      clock(),
    );
    expect(outcome.kind).toBe("failed");
  });

  it("gives up when no worker takes the job", async () => {
    let calls = 0;
    const outcome = await waitForExport(
      JOB,
      async () => {
        calls += 1;
        return JOB;
      },
      { ...clock(), pollMs: 400, timeoutMs: 2000 },
    );
    expect(outcome).toEqual({ kind: "timeout" });
    expect(calls).toBe(5);
  });

  it("does not poll a job already done", async () => {
    const outcome = await waitForExport({ ...JOB, status: "done" }, async () => {
      throw new Error("no call expected");
    });
    expect(outcome.kind).toBe("done");
  });
});
