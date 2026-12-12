import { screen } from "@testing-library/react";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { FakeEventSource, installEventSource } from "@/test/event-source";
import { renderWithProviders } from "@/test/render";
import { E, liveRun, progress } from "@/test/timetable-fixtures";

import { TimetableScreen } from "./timetable-screen";

// Its own file: Motion reads the media query once per module instance.
beforeAll(() => {
  vi.stubGlobal(
    "matchMedia",
    (query: string) =>
      ({
        matches: query.includes("prefers-reduced-motion"),
        media: query,
        addEventListener: () => undefined,
        removeEventListener: () => undefined,
        addListener: () => undefined,
        removeListener: () => undefined,
      }) as unknown as MediaQueryList,
  );
});

describe("prefers-reduced-motion", () => {
  beforeEach(installEventSource);

  it("places tiles directly, without turning them over, and no badge pop", async () => {
    const { finish } = liveRun();
    renderWithProviders(<TimetableScreen establishmentId={E} />);
    await screen.findByText("Génération en cours");

    FakeEventSource.last.emit("progress", progress(0.5, 76), "2-0");

    const tiles = await screen.findAllByRole("listitem");
    for (const li of tiles) {
      expect(li.style.transform).not.toContain("rotateX");
      expect(li.style.opacity).not.toBe("0");
    }
    finish();
    FakeEventSource.last.emit("final", { job_status: "succeeded", status: "OPTIMAL" }, "3-0");
    const badge = await screen.findByText("Optimal");
    expect(badge.closest("[data-celebrate]")).toBeNull();
  });
});
