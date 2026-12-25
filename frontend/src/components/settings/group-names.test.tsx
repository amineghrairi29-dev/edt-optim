import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { ExcelPreview, NamingReport, Schemas } from "@/api/client";
import { mockApi, renderWithProviders } from "@/test/render";

import { ExcelImport } from "./excel-import";
import { decideSection, options, sameChoices, sectionPick } from "./group-names";

const PREVIEW_URL = "/establishments/E1/excel/preview";
const COUNTS = {
  days: 5,
  periods: 4,
  teachers: 1,
  rooms: 1,
  sections: 0,
  groups: 5,
  subgroups: 0,
  subjects: 1,
  lessons: 5,
  unavailable: 0,
  avoid: 0,
};
const LECTURES = ["1Fin21", "1Fin22", "3Logi1"];
const NAMES = ["1Fin21", "1Fin22", "1Fin23", "1Fin24"];
const PROPOSAL: Schemas["SectionProposalRead"] = {
  by_lectures: { name: "1 Fin 2x", groups: LECTURES, reason: "shared_lectures", shared: 2 },
  by_names: [{ name: "1 Fin 2x", groups: NAMES, reason: "same_track", shared: 1 }],
  conflict: true,
  known: false,
};
// Synthetic names: the names say 1 Fin 2x, the shared lectures join 3 Logi 1.
const REPORT: NamingReport = {
  same_group: [
    {
      group_id: "1Fin24",
      group_name: "1 Fin 24",
      aliases: [
        { spelling: "1fin_24", confidence: "sure", in_groups_sheet: false, known: false },
        { spelling: "1Fn24", confidence: "probable", in_groups_sheet: false, known: false },
      ],
    },
  ],
  sections: [PROPOSAL],
  applied: {},
};
const INSTANCE = { grid: { days: ["MON"], periods: [] } } as unknown as ExcelPreview["instance"];

function preview(naming: NamingReport, valid = false): ExcelPreview {
  return {
    valid,
    counts: COUNTS,
    errors: valid
      ? []
      : [{ code: "unknown_group", message: "unknown group '1fin_24'", sheet: "Cours", row: 7 }],
    warnings: [],
    naming,
    ...(valid ? { instance: INSTANCE } : {}),
  };
}

async function upload() {
  const user = userEvent.setup();
  const file = new File([new Uint8Array(10)], "groupes.xlsx", {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  });
  await user.upload(screen.getByLabelText("Fichier Excel (.xlsx)"), file);
  return user;
}

/** The `naming` part of a multipart preview request. */
function namingSent(body: unknown): unknown {
  const match = /name="naming"\r\n\r\n(.*)\r\n/.exec(String(body));
  const json = match?.[1];
  return json ? JSON.parse(json) : undefined;
}

describe("GroupNames", () => {
  it("shows both sides of a conflict with their reasons, applies the choices, imports", async () => {
    const applied = {
      aliases: [{ spelling: "1fin_24", group_id: "1Fin24" }],
      refused_aliases: [],
      sections: [{ name: "Tronc commun", groups: LECTURES, reason: "shared_lectures" as const }],
      refused_sections: [],
    };
    let previews = 0;
    const { calls } = mockApi([
      {
        method: "POST",
        path: PREVIEW_URL,
        get body() {
          previews += 1;
          return previews === 1 ? preview(REPORT) : preview({ ...REPORT, applied }, true);
        },
      },
      {
        method: "POST",
        path: "/establishments/E1/excel/import",
        body: { replaced: false, teachers: 1, rooms: 1, sections: 1, groups: 5, subgroups: 0 },
      },
    ]);
    renderWithProviders(<ExcelImport establishmentId="E1" />);
    const user = await upload();

    const step = await screen.findByRole("region", { name: "Noms des groupes" });
    expect(step).toHaveTextContent("« 1fin_24 » = 1 Fin 24 (1Fin24)");
    // Names are isolated: Latin names stay whole inside an Arabic sentence.
    expect([...step.querySelectorAll("bdi")].map((b) => b.textContent).slice(0, 4)).toEqual([
      "1fin_24",
      "1 Fin 24 (1Fin24)",
      "1Fn24",
      "1 Fin 24 (1Fin24)",
    ]);
    expect(step).toHaveTextContent(
      "Les cours partagés et les noms ne proposent pas la même section : choisissez.",
    );
    const byLectures = within(step).getByRole("radio", {
      name: /^1 Fin 2x : 1Fin21, 1Fin22, 3Logi1\s*partagent 2 cours$/,
    });
    expect(
      within(step).getByRole("radio", {
        name: /^1 Fin 2x : 1Fin21, 1Fin22, 1Fin23, 1Fin24\s*même niveau et filière$/,
      }),
    ).not.toBeChecked();
    expect(screen.getByRole("button", { name: "Appliquer les choix" })).toBeDisabled();

    // Only the sure spelling is confirmed by the button; the probable one waits.
    await user.click(screen.getByRole("button", { name: "Confirmer la proposition sûre" }));
    const sure = within(step).getByRole("group", { name: "Orthographe « 1fin_24 »" });
    const probable = within(step).getByRole("group", { name: "Orthographe « 1Fn24 »" });
    expect(within(sure).getByRole("radio", { name: "Confirmer" })).toBeChecked();
    expect(within(probable).getByRole("radio", { name: "Confirmer" })).not.toBeChecked();

    await user.click(byLectures);
    const name = within(step).getByLabelText("Nom de la section");
    expect(name).toHaveValue("1 Fin 2x");
    await user.clear(name);
    expect(screen.getByRole("button", { name: "Appliquer les choix" })).toBeDisabled();
    await user.type(name, "Tronc commun");
    expect(screen.getByText("Appliquez vos choix avant d'importer.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Appliquer les choix" }));

    await waitFor(() => expect(previews).toBe(2));
    expect(namingSent(calls[1]?.body)).toEqual(applied);
    expect(await screen.findByText("Aucune erreur : le fichier peut être importé.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Importer" }));

    await waitFor(() =>
      expect(calls.at(-1)).toEqual({
        method: "POST",
        url: "/establishments/E1/excel/import?replace=false",
        body: { instance: INSTANCE, naming: applied },
      }),
    );
  });

  it("marks remembered decisions and blocks the import until a change is applied", async () => {
    const known: NamingReport = {
      same_group: [],
      sections: [{ ...PROPOSAL, known: true }],
      applied: {
        sections: [{ name: "1 Fin 2x", groups: NAMES, reason: "same_track" }],
      },
    };
    mockApi([{ method: "POST", path: PREVIEW_URL, body: preview(known, true) }]);
    renderWithProviders(<ExcelImport establishmentId="E1" />);
    const user = await upload();

    const step = await screen.findByRole("region", { name: "Noms des groupes" });
    expect(within(step).getByText("Mémorisé")).toBeInTheDocument();
    expect(
      within(step).getByRole("radio", { name: /1Fin23, 1Fin24\s*même niveau et filière/ }),
    ).toBeChecked();
    expect(screen.getByRole("button", { name: "Importer" })).toBeEnabled();

    await user.click(within(step).getByRole("radio", { name: "Aucune de ces sections" }));
    expect(screen.getByRole("button", { name: "Importer" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Appliquer les choix" })).toBeEnabled();
  });
});

describe("section choices", () => {
  const proposal = PROPOSAL;

  it("refusing every side sends each option, choosing one replaces the refusal", () => {
    const none = decideSection({}, proposal, "none");
    expect(none.refused_sections).toEqual([LECTURES, NAMES]);
    expect(sectionPick(none, proposal).pick).toBe("none");

    const [lectures = null, names = null] = options(proposal);
    const chosen = decideSection(none, proposal, names);
    expect(chosen.refused_sections).toEqual([]);
    expect(chosen.sections).toEqual([{ name: "1 Fin 2x", groups: NAMES, reason: "same_track" }]);
    expect(sectionPick(chosen, proposal)).toEqual({ pick: names, name: "1 Fin 2x" });

    const switched = decideSection(chosen, proposal, lectures, "S");
    expect(switched.sections).toEqual([{ name: "S", groups: LECTURES, reason: "shared_lectures" }]);
  });

  it("compares choices whatever their order", () => {
    const a = { sections: [], refused_sections: [NAMES, LECTURES] };
    const b = { refused_sections: [[...LECTURES].reverse(), NAMES] };
    expect(sameChoices(a, b)).toBe(true);
    expect(sameChoices(a, {})).toBe(false);
  });
});
