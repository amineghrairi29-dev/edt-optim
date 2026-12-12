import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { installEventSource, outsideHistory, waitForStream } from "@/test/event-source";
import { renderWithProviders } from "@/test/render";
import { E, VALID, compact, liveRun, progress } from "@/test/timetable-fixtures";

import { TimetableScreen } from "./timetable-screen";

const tile = (key: string) => document.querySelector<HTMLElement>(`li[data-key="${key}"]`);
const keysInGrid = () =>
  [...document.querySelectorAll<HTMLElement>("li[data-key]")].map((li) => li.dataset.key);

/** VALID with one session changed. */
function changed(lesson: string, index: number, update: Partial<(typeof VALID)[number]>) {
  return VALID.map((a) =>
    a.lesson_id === lesson && a.session_index === index ? { ...a, ...update } : a,
  );
}

async function following() {
  const api = liveRun();
  renderWithProviders(<TimetableScreen establishmentId={E} />);
  return { ...api, source: await waitForStream() };
}

describe("tile animation", () => {
  beforeEach(installEventSource);

  it("first solution: tiles land one after the other, in order of arrival", async () => {
    const { source } = await following();
    // Arrival order of the event: L2 first, then L1, then the double L3.
    const arrival = [VALID[2], VALID[3], VALID[0], VALID[1], VALID[4]].filter(
      (a) => a !== undefined,
    );

    source.emit("progress", progress(0.5, 90, compact(arrival, false)), "2-0");

    await screen.findByRole("group", { name: "Emploi du temps : Groupe 1" });
    expect(keysInGrid()).toEqual(["L2#0", "L2#1", "L1#0", "L1#1", "L3#0"]);
    const delays = keysInGrid().map((key) => tile(key ?? "")?.dataset.delayMs);
    expect(delays).toEqual(["0", "110", "220", "330", "440"]);
    expect(document.querySelectorAll("li[data-entering]")).toHaveLength(5);
    // The turn-over itself, frame by frame: tile-landing.test.tsx (fake animation clock).
  });

  it("better solution: only the tile that changes slot slides, as the same element", async () => {
    const { source } = await following();
    source.emit("progress", progress(0.5, 90), "2-0");
    await screen.findByRole("group", { name: "Emploi du temps : Groupe 1" });
    const before = tile("L1#0");
    expect(before?.style.gridColumn).toBe("2"); // Monday

    // L1's Monday session moves to Thursday; the solver renumbers: Tuesday becomes #0.
    const next = VALID.map((a) =>
      a.lesson_id !== "L1"
        ? a
        : a.day === "MON"
          ? { ...a, day: "THU" as const, session_index: 1 }
          : { ...a, session_index: 0 },
    );
    source.emit("progress", progress(1.0, 80, compact(next, false)), "3-0");

    await waitFor(() => expect(tile("L1#0")?.style.gridColumn).toBe("5")); // Thursday
    expect(tile("L1#0")).toBe(before); // same element: it slides, it is not replaced
    expect(tile("L1#0")?.dataset.moved).toBe("true");
    expect(document.querySelectorAll("li[data-moved]")).toHaveLength(1); // Tuesday's stays
    expect(document.querySelectorAll("li[data-entering]")).toHaveLength(0);
    expect(screen.getByRole("status", { name: "Score" })).toHaveTextContent("80");
  });

  it("a tile changing room fades out of one room view and turns into the other", async () => {
    const user = userEvent.setup();
    const { source } = await following();
    source.emit("progress", progress(0.5, 90, compact(VALID)), "2-0"); // rooms known (direct)
    await user.click(await screen.findByRole("radio", { name: "Salle" }));
    expect(tile("L1#0")).not.toBeNull(); // in Salle 1

    source.emit(
      "progress",
      progress(1.0, 85, compact(changed("L1", 0, { room_id: "LAB" }))),
      "3-0",
    );

    // Not removed at once: it fades out, then leaves the DOM.
    const leaving = tile("L1#0");
    expect(leaving).not.toBeNull();
    await waitFor(() => expect(tile("L1#0")).toBeNull());

    await user.click(screen.getByRole("combobox", { name: "Salle" }));
    await user.click(await screen.findByRole("option", { name: "Labo info" }));
    // A view switch shows the tiles in place: no arrival is replayed.
    expect(tile("L1#0")).not.toBeNull();
    expect(tile("L1#0")?.dataset.entering).toBeUndefined();

    source.emit("progress", progress(1.5, 84, compact(VALID)), "4-0"); // back to R1
    await waitFor(() => expect(tile("L1#0")).toBeNull());
    source.emit(
      "progress",
      progress(2.0, 83, compact(changed("L1", 0, { room_id: "LAB" }))),
      "5-0",
    );
    await waitFor(() => expect(tile("L1#0")?.dataset.entering).toBe("true"));
  });

  it("rooms assigned at the end: the room view fills with landing tiles", async () => {
    const user = userEvent.setup();
    const { source, finish } = await following();
    source.emit("progress", progress(0.5, 90), "2-0"); // slot phase: no rooms
    await user.click(await screen.findByRole("radio", { name: "Salle" }));
    const grid = screen.getByRole("group", { name: "Emploi du temps : Salle 1" });
    expect(within(grid).getByRole("status")).toHaveTextContent(/attribuées à la fin/);

    finish();
    source.emit("final", { job_status: "succeeded", status: "OPTIMAL" }, "3-0");

    await waitFor(() => expect(keysInGrid()).toHaveLength(8));
    expect(document.querySelectorAll("li[data-entering]")).toHaveLength(8);
    expect(within(grid).queryByText(/attribuées à la fin/)).toBeNull();
  });

  it("the Optimal badge pops at the end of a live generation only", async () => {
    const { source, finish } = await following();
    source.emit("progress", progress(0.5, 76), "2-0");
    finish();

    source.emit("final", { job_status: "succeeded", status: "OPTIMAL" }, "3-0");

    await waitFor(() => expect(outsideHistory("Optimal")).toHaveLength(1));
    expect(outsideHistory("Optimal")[0]?.closest("[data-celebrate]")).not.toBeNull();
  });
});
