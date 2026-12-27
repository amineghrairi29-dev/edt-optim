import { renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

import type { NlpInterpretation, ScenarioChange, TimeGrid } from "@/api/client";
import { GRID, mockApi, renderWithProviders } from "@/test/render";

import { intlLocaleOf } from "@/i18n/config";
import ar from "../../../messages/ar.json";
import { NaturalInput, type NlpContext, useNlpChangeText } from "./natural-input";
import { withTeacherChanges } from "./teacher-changes";

const E = "E1";
const URL = `/establishments/${E}/nlp/interpretations`;
const NAMES: Record<string, string> = { T1: "Selma Bou Zarnad", T2: "Karim Haddouri" };
const CONTEXT: NlpContext = {
  grid: GRID as unknown as TimeGrid,
  teacherName: (id) => NAMES[id] ?? id,
  roomName: (id) => id,
  rooms: [],
};
const MONDAY_MORNING: ScenarioChange = {
  type: "teacher_unavailable",
  label: null,
  teacher_id: "T2",
  slots: [
    { day: "MON", period: 0 },
    { day: "MON", period: 1 },
  ],
};

function read(overrides: Partial<NlpInterpretation> = {}): NlpInterpretation {
  return {
    id: "i1",
    target: "unavailability",
    status: "succeeded",
    sentence: "Karim Haddouri absent lundi matin",
    sent: null,
    provider: "rules",
    model: null,
    result: { changes: [MONDAY_MORNING], questions: [] },
    error: null,
    decisions: null,
    created_at: "2026-12-27T10:00:00Z",
    finished_at: "2026-12-27T10:00:00Z",
    ...overrides,
  };
}

function setup(
  first: NlpInterpretation,
  then: NlpInterpretation = first,
  onOpenForm?: (teacherId: string | undefined) => void,
) {
  const api = mockApi([
    { method: "POST", path: URL, status: first.status === "queued" ? 202 : 200, body: first },
    { path: `${URL}/i1`, body: then },
    { method: "PUT", path: `${URL}/i1/decisions`, body: then },
  ]);
  const onApply = vi.fn(async () => undefined);
  renderWithProviders(
    <NaturalInput
      establishmentId={E}
      target="unavailability"
      context={CONTEXT}
      onApply={onApply}
      onOpenForm={onOpenForm}
    />,
  );
  return { ...api, onApply };
}

async function type(sentence: string) {
  await userEvent.type(screen.getByLabelText("Contrainte en une phrase"), sentence);
  await userEvent.click(screen.getByRole("button", { name: "Lire la phrase" }));
}

describe("NaturalInput", () => {
  it("shows what was understood with the exact times, saved only once decided", async () => {
    const { calls, onApply } = setup(read());
    await type("Karim Haddouri absent lundi matin");

    const card = await screen.findByRole("region", { name: "Ce qui a été compris" });
    expect(card).toHaveTextContent("Lu par les règles");
    expect(card).toHaveTextContent("Karim Haddouri indisponible : Lundi 08:30–10:00, 10:15–11:45");
    const save = within(card).getByRole("button", { name: "Terminer" });
    expect(save).toBeDisabled();
    expect(card).toHaveTextContent("Encore 1 changement à décider.");
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      sentence: "Karim Haddouri absent lundi matin",
      target: "unavailability",
      term_id: null,
      scenario_id: null,
    });

    await userEvent.click(within(card).getByRole("button", { name: /^Valider :/ }));
    await userEvent.click(within(card).getByRole("button", { name: "Enregistrer 1 changement" }));
    await waitFor(() => expect(onApply).toHaveBeenCalledWith([MONDAY_MORNING]));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ decisions: ["accepted"] }),
    );
    // Done: the card closes and the field is empty again.
    await waitFor(() =>
      expect(
        screen.queryByRole("region", { name: "Ce qui a été compris" }),
      ).not.toBeInTheDocument(),
    );
    expect(screen.getByLabelText("Contrainte en une phrase")).toHaveValue("");
  });

  it("corrects the periods on the grid before keeping a change", async () => {
    const { calls, onApply } = setup(read());
    await type("Karim Haddouri absent lundi matin");
    const card = await screen.findByRole("region", { name: "Ce qui a été compris" });

    await userEvent.click(within(card).getByRole("button", { name: /^Corriger :/ }));
    // A second click on a slot frees it (one state only: unavailable).
    await userEvent.click(within(card).getByRole("button", { name: /Lundi, 10:15–11:45/ }));
    await userEvent.click(within(card).getByRole("button", { name: "Garder la correction" }));
    expect(card).toHaveTextContent("Karim Haddouri indisponible : Lundi 08:30–10:00");
    expect(card).toHaveTextContent("Corrigé");

    await userEvent.click(within(card).getByRole("button", { name: "Enregistrer 1 changement" }));
    await waitFor(() =>
      expect(onApply).toHaveBeenCalledWith([
        { ...MONDAY_MORNING, slots: [{ day: "MON", period: 0 }] },
      ]),
    );
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ decisions: ["corrected"] }),
    );
  });

  it("refuses without saving anything", async () => {
    const { calls, onApply } = setup(read());
    await type("Karim Haddouri absent lundi matin");
    const card = await screen.findByRole("region", { name: "Ce qui a été compris" });
    await userEvent.click(within(card).getByRole("button", { name: /^Refuser :/ }));
    await userEvent.click(within(card).getByRole("button", { name: "Terminer" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ decisions: ["refused"] }),
    );
    expect(onApply).not.toHaveBeenCalled();
  });

  it("asks about a name it cannot tell apart, by name", async () => {
    setup(
      read({
        result: {
          changes: [],
          questions: [
            {
              code: "ambiguous_name",
              about: "Karim",
              candidates: [
                { id: "T1", kind: "teacher" },
                { id: "T2", kind: "teacher" },
              ],
            },
          ],
        },
      }),
    );
    await type("Karim absent lundi");
    const card = await screen.findByRole("region", { name: "Ce qui a été compris" });
    expect(card).toHaveTextContent(
      "« Karim » désigne plusieurs personnes : Selma Bou Zarnad, Karim Haddouri. Écrivez le nom complet.",
    );
  });

  it("says a precise date is not handled yet and opens the teacher's form", async () => {
    const onOpenForm = vi.fn();
    const dated = (candidates: { id: string; kind: "teacher" }[]) =>
      read({
        result: {
          changes: [],
          questions: [{ code: "one_off_date", about: "le 12/03", candidates }],
        },
      });
    setup(dated([{ id: "T2", kind: "teacher" }]), undefined, onOpenForm);
    await type("Karim Haddouri absent le 12/03");
    const card = await screen.findByRole("region", { name: "Ce qui a été compris" });
    expect(card).toHaveTextContent(
      "« le 12/03 » : indisponibilité ponctuelle (une date précise), pas encore gérée.",
    );
    expect(within(card).queryByRole("list", { name: "Ce qui a été compris" })).toBeNull();
    await userEvent.click(within(card).getByRole("button", { name: "Ouvrir le formulaire" }));
    expect(onOpenForm).toHaveBeenCalledWith("T2");
  });

  it("offers no teacher's form when the date names no teacher", async () => {
    setup(
      read({
        result: {
          changes: [],
          questions: [{ code: "one_off_date", about: "demain", candidates: [] }],
        },
      }),
      undefined,
      vi.fn(),
    );
    await type("absent demain");
    const card = await screen.findByRole("region", { name: "Ce qui a été compris" });
    expect(card).toHaveTextContent("« demain » : indisponibilité ponctuelle");
    expect(within(card).queryByRole("button", { name: "Ouvrir le formulaire" })).toBeNull();
  });

  it("waits for the language model, then shows its reading", async () => {
    setup(
      read({ status: "queued", provider: null, result: null, finished_at: null }),
      read({ provider: "ollama", sent: "T2 absent lundi matin" }),
    );
    await type("Karim Haddouri ma yjich nhar el thnin sbe7");
    const card = await screen.findByRole(
      "region",
      { name: "Ce qui a été compris" },
      { timeout: 4000 },
    );
    expect(card).toHaveTextContent("Lu par le modèle local");
  });

  it("says when no model can read what the rules left", async () => {
    setup(read({ status: "failed", provider: null, result: null, error: "no_model" }));
    await type("Karim Haddouri absent lundi ou mardi");
    expect(
      await screen.findByText(/aucun modèle de langue n'est disponible : utilisez le formulaire/),
    ).toBeInTheDocument();
  });
});

describe("withTeacherChanges", () => {
  const grid = GRID as unknown as TimeGrid;
  it("adds the slots to each teacher once, unavailable winning over avoid", () => {
    const teachers = [
      { id: "T1", unavailable: [{ day: "MON" as const, period: 0 }], avoid: [] },
      { id: "T2", unavailable: [], avoid: [{ day: "TUE" as const, period: 1 }] },
    ];
    const updates = withTeacherChanges(
      teachers,
      [
        { ...MONDAY_MORNING, teacher_id: "T1" },
        {
          type: "teacher_avoid",
          label: null,
          teacher_id: "T1",
          slots: [
            { day: "MON", period: 1 },
            { day: "WED", period: 0 },
          ],
        },
        {
          type: "teacher_unavailable",
          label: null,
          teacher_id: "T2",
          slots: [{ day: "TUE", period: null }],
        },
        { type: "close_slot", label: null, slot: { day: "FRI" } },
      ],
      grid,
    );
    expect(updates).toEqual([
      {
        id: "T1",
        unavailable: [
          { day: "MON", period: 0 },
          { day: "MON", period: 1 },
        ],
        avoid: [{ day: "WED", period: 0 }],
      },
      {
        id: "T2",
        unavailable: [
          { day: "TUE", period: 0 },
          { day: "TUE", period: 1 },
        ],
        avoid: [],
      },
    ]);
  });
});

describe("useNlpChangeText", () => {
  it("isolates names and times in Arabic, so the bidi order cannot scramble them", () => {
    const wrapper = ({ children }: { children: ReactNode }) => (
      <NextIntlClientProvider locale={intlLocaleOf("ar")} messages={ar} timeZone="Africa/Tunis">
        {children}
      </NextIntlClientProvider>
    );
    const { result } = renderHook(() => useNlpChangeText(CONTEXT), { wrapper });
    const text = result.current(MONDAY_MORNING);
    expect(text).toContain("\u2068Karim Haddouri\u2069");
    expect(text).toContain("\u206608:30–10:00\u2069\u060C \u206610:15–11:45\u2069");
  });
});
