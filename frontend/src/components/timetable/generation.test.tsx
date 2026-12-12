import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FakeEventSource, installEventSource } from "@/test/event-source";
import { navigation } from "@/test/navigation";
import { mockApi, renderWithProviders } from "@/test/render";
import { E, MINI, VALID, compact, run } from "@/test/timetable-fixtures";

import { TimetableScreen } from "./timetable-screen";

const LIST = `/establishments/${E}/solves`;
const BASE = `${LIST}/live`;

const progress = (elapsed: number, objective: number, assignments = compact(VALID, false)) => ({
  mode: "two_phase",
  elapsed_s: elapsed,
  objective_value: objective,
  best_bound: 0,
  gap_pct: 100,
  solution_count: 3,
  assignments,
});

/** A run in progress, its routes, and how to end it (the API then stores the result). */
function liveRun(jobStatus: "queued" | "running" = "running") {
  const active = run({
    id: "live",
    job_status: jobStatus,
    status: null,
    objective_value: null,
    score: null,
    finished_at: null,
  });
  const detail = { path: BASE, body: active as unknown };
  const list = { path: LIST, body: [active] as unknown };
  const api = mockApi([
    list,
    detail,
    { path: `${BASE}/instance`, body: MINI },
    { path: `${BASE}/assignments`, body: VALID },
    { method: "POST", path: `${BASE}/cancel`, status: 202, body: active },
  ]);
  const finish = (overrides: Parameters<typeof run>[0] = {}) => {
    const done = run({ id: "live", ...overrides });
    detail.body = done;
    list.body = [done];
  };
  return { api, finish };
}

describe("generation", () => {
  beforeEach(installEventSource);
  afterEach(() => vi.useRealTimers());

  it("starts with the chosen duration and shows the new run", async () => {
    const user = userEvent.setup();
    const { calls } = mockApi([
      { path: LIST, body: [] },
      { method: "POST", path: LIST, status: 202, body: run({ id: "new", job_status: "queued" }) },
    ]);
    renderWithProviders(<TimetableScreen establishmentId={E} />);

    await user.click(await screen.findByRole("radio", { name: /Rapide/ }));
    await user.click(screen.getByRole("button", { name: "Générer" }));

    await waitFor(() =>
      expect(navigation.replace).toHaveBeenCalledWith("/?run=new", { scroll: false }),
    );
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      time_limit_s: 30,
      mode: "auto",
      seed: 0,
    });
  });

  it("explains a refused start", async () => {
    const user = userEvent.setup();
    mockApi([
      { path: LIST, body: [] },
      {
        method: "POST",
        path: LIST,
        status: 422,
        body: {
          type: "/problems/validation",
          title: "Invalid",
          status: 422,
          detail: "x",
          errors: [],
        },
      },
    ]);
    renderWithProviders(<TimetableScreen establishmentId={E} />);

    await user.click(await screen.findByRole("button", { name: "Générer" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/Lancez « Vérifier »/);
  });

  it("follows a generation: sessions without rooms, then the verified result", async () => {
    const { finish } = liveRun("queued");
    renderWithProviders(<TimetableScreen establishmentId={E} />);
    expect(await screen.findByText(/En attente d'un poste de calcul/)).toBeInTheDocument();
    const source = FakeEventSource.last;
    expect(source.url).toBe(`/api${BASE}/events`);

    source.open();
    source.emit("state", { run: run({ job_status: "queued" }), progress: null });
    source.emit("status", { job_status: "running" }, "1-0");
    source.emit("progress", progress(0.5, 90), "2-0");

    const grid = await screen.findByRole("group", { name: "Emploi du temps : Groupe 1" });
    expect(within(grid).getAllByRole("article")).toHaveLength(5);
    expect(within(grid).getAllByText("salle en attente")).toHaveLength(5);
    expect(screen.getByRole("status", { name: "Score" })).toHaveTextContent("90");
    expect(screen.getByText("Solution n° 3")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuemax", "60");
    expect(screen.getByRole("button", { name: "Annuler" })).toBeInTheDocument();
    expect(screen.queryByText("0 conflit, vérifié")).not.toBeInTheDocument();

    finish();
    source.emit("final", { job_status: "succeeded", status: "OPTIMAL" }, "3-0");

    expect(await screen.findByText("0 conflit, vérifié")).toBeInTheDocument();
    await waitFor(() => expect(within(grid).queryByText("salle en attente")).toBeNull());
    expect(within(grid).getAllByText("Salle 1")).toHaveLength(4);
    expect(screen.getByRole("status", { name: "Score" })).toHaveTextContent("76");
    expect(await screen.findByRole("button", { name: "Générer" })).toBeInTheDocument();
  });

  it("in a room view, says rooms come at the end instead of an empty grid", async () => {
    const user = userEvent.setup();
    liveRun();
    renderWithProviders(<TimetableScreen establishmentId={E} />);
    await screen.findByText("Génération en cours");
    FakeEventSource.last.emit("progress", progress(0.5, 90), "2-0");

    await user.click(await screen.findByRole("radio", { name: "Salle" }));

    const grid = screen.getByRole("group", { name: "Emploi du temps : Salle 1" });
    expect(within(grid).getByRole("status")).toHaveTextContent(
      "Les salles sont attribuées à la fin de la génération.",
    );
    expect(within(grid).queryAllByRole("article")).toHaveLength(0);
  });

  it("resumes after the last event, whether the browser or the page reconnects", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    liveRun();
    renderWithProviders(<TimetableScreen establishmentId={E} />);
    await screen.findByText("Génération en cours");
    const first = FakeEventSource.last;
    first.open();
    first.emit("progress", progress(0.5, 90), "2-0");

    // Network cut: the browser retries with the same object (and Last-Event-ID).
    first.drop();
    expect(await screen.findByText(/Connexion perdue/)).toBeInTheDocument();
    first.open();
    first.emit("progress", progress(0.5, 90), "2-0"); // repeated: ignored
    expect(FakeEventSource.instances).toHaveLength(1);
    expect(screen.queryByText(/Connexion perdue/)).toBeNull();

    // HTTP error: the browser gives up; the page opens a new one after a delay.
    first.fail();
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(FakeEventSource.instances).toHaveLength(2);
    expect(FakeEventSource.last.url).toBe(`/api${BASE}/events?last_event_id=2-0`);
    FakeEventSource.last.emit("progress", progress(1.2, 70), "3-0");
    expect(screen.getByRole("status", { name: "Score" })).toHaveTextContent("70");
  });

  it("cancels and keeps the best solution", async () => {
    const user = userEvent.setup();
    const { api, finish } = liveRun();
    renderWithProviders(<TimetableScreen establishmentId={E} />);
    await screen.findByText("Génération en cours");
    FakeEventSource.last.emit("progress", progress(0.5, 90), "2-0");

    await user.click(screen.getByRole("button", { name: "Annuler" }));

    expect(api.calls.some((c) => c.method === "POST" && c.url === `${BASE}/cancel`)).toBe(true);
    expect(await screen.findByRole("button", { name: "Annulation…" })).toBeDisabled();
    finish({ job_status: "cancelled", status: "FEASIBLE", reason: "cancelled" });
    FakeEventSource.last.emit("final", { job_status: "cancelled", status: "FEASIBLE" }, "3-0");

    expect(await screen.findByText(/meilleure solution trouvée est conservée/)).toBeInTheDocument();
    expect(screen.getByText("Annulé")).toBeInTheDocument();
    expect(FakeEventSource.last.readyState).toBe(FakeEventSource.CLOSED);
  });
});
