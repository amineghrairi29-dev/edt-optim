import { describe, expect, it } from "vitest";

import { VALID, compact, run } from "@/test/timetable-fixtures";

import {
  compareIds,
  initialStream,
  streamReducer,
  type StreamAction,
  type StreamState,
} from "./solve-stream";

const event = (name: string, data: unknown, id = ""): StreamAction => ({
  type: "event",
  name,
  data: JSON.stringify(data),
  id,
});
const progress = (elapsed: number, objective: number, withSessions = true) => ({
  mode: "two_phase",
  elapsed_s: elapsed,
  objective_value: objective,
  best_bound: 0,
  gap_pct: 100,
  solution_count: Math.round(elapsed * 10),
  ...(withSessions ? { assignments: compact(VALID, false) } : {}),
});
const play = (...actions: StreamAction[]): StreamState =>
  actions.reduce(streamReducer, initialStream);

describe("solve stream", () => {
  it("orders stream ids by time, then sequence", () => {
    expect(compareIds("1-0", "1-1")).toBeLessThan(0);
    expect(compareIds("2-0", "10-0")).toBeLessThan(0);
    expect(compareIds("5-3", "5-3")).toBe(0);
  });

  it("follows state, status, progress and final", () => {
    const state = play(
      event("state", { run: run({ job_status: "queued" }), progress: null }),
      event("status", { job_status: "running" }, "1-0"),
      event("progress", progress(0.4, 90), "2-0"),
      event("progress", progress(0.9, 80, false), "3-0"),
      event("final", { job_status: "succeeded", status: "OPTIMAL" }, "4-0"),
    );

    expect(state.progress?.objective_value).toBe(80); // the score follows every solution
    expect(state.snapshots).toBe(1); // only one carried sessions
    expect(state.placements?.[0]).toEqual({
      lessonId: "L1",
      sessionIndex: 0,
      day: "MON",
      start: 0,
      roomId: null,
      week: null,
    });
    expect(state.final?.status).toBe("OPTIMAL");
    expect(state.connection).toBe("closed");
  });

  it("knows whether a solve worker runs: from the state, then worker events", () => {
    const queued = run({ job_status: "queued" });
    expect(initialStream.solveWorker).toBeNull();

    const none = play(event("state", { run: queued, progress: null, solve_worker: false }));
    expect(none.solveWorker).toBe(false);

    const back = play(
      event("state", { run: queued, progress: null, solve_worker: false }),
      event("worker", { solve_worker: true }),
    );
    expect(back.solveWorker).toBe(true);

    // A run that starts was taken by a worker, whatever the last check said.
    const started = play(
      event("state", { run: queued, progress: null, solve_worker: false }),
      event("status", { job_status: "running" }, "1-0"),
    );
    expect(started.solveWorker).toBe(true);
  });

  it("drops repeated events and progress older than the state's", () => {
    const state = play(
      event("progress", progress(0.4, 90), "2-0"),
      event("progress", progress(0.4, 90), "2-0"), // repeat after a reconnection
      // Reconnection without Last-Event-ID: the state carries the latest progress...
      event("state", { run: run({ job_status: "running" }), progress: progress(1.5, 60) }),
      // ...then the stream replays an older one.
      event("progress", progress(0.9, 80), "3-0"),
    );

    expect(state.snapshots).toBe(2);
    expect(state.progress?.objective_value).toBe(60);
    expect(state.lastEventId).toBe("3-0");
  });

  it("marks a lost connection until it reopens", () => {
    expect(play({ type: "lost" }).connection).toBe("reconnecting");
    expect(play({ type: "lost" }, { type: "open" }).connection).toBe("open");
  });
});
