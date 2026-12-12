import { act, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { installEventSource, waitForStream } from "@/test/event-source";
import { renderWithProviders } from "@/test/render";
import { E, VALID, compact, liveRun, progress } from "@/test/timetable-fixtures";

import { TimetableScreen } from "./timetable-screen";

/*
 * Motion's animation clock, faked like the backend's FakeClock: frames
 * (requestAnimationFrame) and time (performance.now) only move when the test advances them,
 * so what a tile looks like at a given moment does not depend on the machine's load.
 *
 * Its own file, installed before any import: Motion reads requestAnimationFrame once, when
 * its frame loop module loads (motion-dom/frameloop/frame). setTimeout stays real, so
 * findBy/waitFor keep working.
 */
vi.hoisted(() => {
  vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame", "performance"] });
});

const tile = (key: string) => document.querySelector<HTMLElement>(`li[data-key="${key}"]`);
const keys = ["L2#0", "L2#1", "L1#0", "L1#1", "L3#0"]; // order of arrival below
const turnedOver = (key: string) => tile(key)?.style.transform.includes("rotateX(-85deg)");
const landed = (key: string) => {
  const style = tile(key)?.style;
  return style?.opacity === "1" && !/rotateX\((?!0deg)/.test(style.transform);
};

describe("first solution, frame by frame", () => {
  beforeEach(installEventSource);

  it("tiles start turned over, then land flat one after the other", async () => {
    liveRun();
    renderWithProviders(<TimetableScreen establishmentId={E} />);
    const source = await waitForStream();
    await screen.findByRole("group", { name: "Emploi du temps : Groupe 1" }); // empty, running
    const arrival = [VALID[2], VALID[3], VALID[0], VALID[1], VALID[4]].filter(
      (a) => a !== undefined,
    );

    source.emit("progress", progress(0.5, 90, compact(arrival, false)), "2-0");

    // t = 0: every tile is turned over (rotateX -85°), none has started.
    expect(keys.map(turnedOver)).toEqual([true, true, true, true, true]);

    // t = 300 ms: delays are 0, 110, 220, 330 and 440 ms. The first three are turning,
    // the last two have not started yet.
    await act(() => vi.advanceTimersByTimeAsync(300));
    expect(keys.map(turnedOver)).toEqual([false, false, false, true, true]);
    expect(keys.map(landed)).toEqual([false, false, false, false, false]);

    // t = 1300 ms: past the last delay (440 ms) plus the flip (500 ms): all flat.
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(keys.map(landed)).toEqual([true, true, true, true, true]);
  });
});
