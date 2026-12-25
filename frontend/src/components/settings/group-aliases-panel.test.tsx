import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { GroupAlias } from "@/api/client";
import { mockApi, renderWithProviders } from "@/test/render";

import { GroupAliasesPanel } from "./group-aliases-panel";

const URL = "/establishments/E1/group-aliases";
const ROWS: GroupAlias[] = [
  {
    id: "a1",
    kind: "alias",
    decision: "accepted",
    alias_key: "1 fin 24",
    group_key: "1 fin 24",
    group_keys: null,
    section_name: null,
    created_at: "2026-12-25T10:00:00Z",
  },
  {
    id: "s1",
    kind: "section",
    decision: "refused",
    alias_key: null,
    group_key: null,
    group_keys: ["1 fin 21", "1 fin 22"],
    section_name: null,
    created_at: "2026-12-25T10:00:00Z",
  },
];

describe("GroupAliasesPanel", () => {
  it("lists the remembered decisions and forgets one", async () => {
    let rows = ROWS;
    const { calls } = mockApi([
      {
        path: URL,
        get body() {
          return rows;
        },
      },
      { method: "DELETE", path: `${URL}/s1`, status: 204, body: null },
    ]);
    renderWithProviders(<GroupAliasesPanel establishmentId="E1" />);

    const alias = await screen.findByRole("row", { name: /Orthographe/ });
    expect(alias).toHaveTextContent("OrthographeAcceptée« 1 fin 24 » → 1 fin 24");
    const section = screen.getByRole("row", { name: /Section/ });
    expect(section).toHaveTextContent("SectionRefusée1 fin 21, 1 fin 22");

    rows = ROWS.slice(0, 1);
    const user = userEvent.setup();
    await user.click(within(section).getByRole("button", { name: "Oublier : 1 fin 21, 1 fin 22" }));

    await waitFor(() =>
      expect(screen.queryByRole("row", { name: /Refusée/ })).not.toBeInTheDocument(),
    );
    expect(calls.map((c) => [c.method, c.url])).toEqual([
      ["GET", URL],
      ["DELETE", `${URL}/s1`],
      ["GET", URL],
    ]);
  });

  it("says when nothing is remembered", async () => {
    mockApi([{ path: URL, body: [] }]);
    renderWithProviders(<GroupAliasesPanel establishmentId="E1" />);
    expect(await screen.findByText("Aucune décision mémorisée.")).toBeInTheDocument();
  });
});
