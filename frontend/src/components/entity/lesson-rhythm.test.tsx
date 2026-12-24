import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { GRID, mockApi, renderWithProviders } from "@/test/render";
import { DEFAULT_RHYTHMS } from "@/lib/rhythm";

import { EntityScreen } from "./entity-screen";

const E = "/establishments/E1";
const LESSONS = [
  {
    id: "C1",
    group_id: "G1",
    subject_id: "MATH",
    teacher_id: "T1",
    sessions_per_week: 1,
    fortnightly_sessions: 1,
    duration: 1,
    kind: "TD",
  },
  // Given in hours: the API keeps placeholder sessions, the table gives the rhythm.
  {
    id: "C2",
    group_id: "G1",
    subject_id: "MATH",
    teacher_id: "T1",
    sessions_per_week: 0,
    fortnightly_sessions: 0,
    volume_h: 31.5,
    duration: 1,
    kind: "C",
  },
  {
    id: "C3",
    group_id: "G1",
    subject_id: "MATH",
    teacher_id: "T1",
    sessions_per_week: 0,
    fortnightly_sessions: 0,
    volume_h: 25,
    duration: 1,
    kind: "C",
  },
];
const ROUTES = [
  { path: `${E}/lessons`, body: LESSONS },
  { path: `${E}/grid`, body: GRID },
  { path: `${E}/sections`, body: [{ id: "S1", name: "L1" }] },
  { path: `${E}/groups`, body: [{ id: "G1", name: "Groupe 1", section_id: "S1", size: 20 }] },
  { path: `${E}/subgroups`, body: [] },
  { path: `${E}/subjects`, body: [{ id: "MATH", name: "Maths" }] },
  { path: `${E}/subject-colours`, body: [] },
  { path: `${E}/teachers`, body: [{ id: "T1", name: "Mme Ben Salah" }] },
  {
    path: `${E}/semester`,
    body: { weeks: 14, period_hours: 1.5, start: null, rhythms: [...DEFAULT_RHYTHMS] },
  },
];

describe("lesson rhythm", () => {
  it("lists a rhythm, or a volume with the rhythm the table gives it", async () => {
    mockApi(ROUTES);
    renderWithProviders(<EntityScreen establishmentId="E1" kind="lessons" />);

    const row = async (id: string) => (await screen.findByText(id)).closest("tr")!;
    expect(await row("C1")).toHaveTextContent("1+Q");
    await waitFor(async () => expect(await row("C2")).toHaveTextContent("31,5 h · 1+Q"));
    expect(await row("C3")).toHaveTextContent("25 h · hors table");
  });

  it("sends a volume, or a rhythm read as weekly and fortnightly sessions", async () => {
    const { calls } = mockApi([
      ...ROUTES,
      { method: "PATCH", path: `${E}/lessons/C1`, body: LESSONS[0] },
    ]);
    renderWithProviders(<EntityScreen establishmentId="E1" kind="lessons" />);
    const user = userEvent.setup();
    const edit = async () => {
      const row = (await screen.findByText("C1")).closest("tr")!;
      await user.click(within(row).getByRole("button", { name: /Modifier/ }));
      return screen.getByRole("dialog");
    };

    let dialog = await edit();
    expect(within(dialog).getByLabelText("Rythme")).toHaveValue("1+Q");
    await user.clear(within(dialog).getByLabelText("Rythme"));
    await user.type(within(dialog).getByLabelText("Rythme"), "Q");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    const patches = () => calls.filter((c) => c.method === "PATCH").map((c) => c.body);
    await waitFor(() => expect(patches()).toHaveLength(1));
    expect(patches()[0]).toMatchObject({ sessions_per_week: 0, fortnightly_sessions: 1 });
    expect(patches()[0]).not.toHaveProperty("volume_h");

    dialog = await edit();
    await user.type(within(dialog).getByLabelText("Volume du semestre (h)"), "10,5");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(patches()).toHaveLength(2));
    expect(patches()[1]).toMatchObject({ volume_h: 10.5 });
    expect(patches()[1]).not.toHaveProperty("sessions_per_week");
  });
});
