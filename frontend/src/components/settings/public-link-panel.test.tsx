import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { mockApi, renderWithProviders } from "@/test/render";
import { E } from "@/test/timetable-fixtures";

import { PublicLinkPanel } from "./public-link-panel";

const L = `/establishments/${E}/public-link`;
const LINK = {
  token: "abc",
  url: "http://localhost:3000/p/abc",
  created_at: "2026-12-20T10:00:00Z",
};
const GROUPS = [
  { id: "G1", name: "Groupe 1", size: 30, section_id: "S1", subgroups: [] },
  { id: "G2", name: "Groupe 2", size: 28, section_id: "S1", subgroups: [] },
];

describe("PublicLinkPanel", () => {
  it("creates the link, then shows it with a QR code per group", async () => {
    const routes: Parameters<typeof mockApi>[0] = [
      { method: "POST", path: L, status: 201, body: LINK },
      { path: `/establishments/${E}/groups`, body: GROUPS },
    ];
    const { calls } = mockApi(routes);

    renderWithProviders(<PublicLinkPanel establishmentId={E} />);

    expect(await screen.findByText("Aucun lien public pour l'instant.")).toBeInTheDocument();
    routes.unshift({ path: L, body: LINK });
    await userEvent.click(screen.getByRole("button", { name: "Créer le lien public" }));

    const shown = await screen.findByText(LINK.url);
    expect(shown).toHaveAttribute("data-public-url");
    // A URL reads left to right, in Arabic too.
    expect(shown).toHaveAttribute("dir", "ltr");
    expect(calls.filter((c) => c.method === "POST" && c.url === L)).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Ouvrir" })).toHaveAttribute("href", LINK.url);
    expect(
      await screen.findByRole("img", { name: "QR code de la page de Groupe 1" }),
    ).toHaveAttribute("src", `/api${L}/qr.svg?group_id=G1`);
  });

  it("asks before regenerating: the printed codes stop working", async () => {
    const { calls } = mockApi([
      { path: L, body: LINK },
      { method: "POST", path: L, status: 201, body: { ...LINK, token: "new" } },
      { path: `/establishments/${E}/groups`, body: GROUPS },
    ]);

    renderWithProviders(<PublicLinkPanel establishmentId={E} />);

    await userEvent.click(await screen.findByRole("button", { name: "Régénérer" }));
    const confirm = await screen.findByRole("alertdialog", { name: "Régénérer le lien ?" });
    expect(confirm).toHaveTextContent("QR codes déjà imprimés cesseront de fonctionner");
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    await userEvent.click(within(confirm).getByRole("button", { name: "Régénérer" }));

    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url === L)).toBe(true));
  });

  it("says when there is no published timetable to print", async () => {
    mockApi([
      { path: L, body: LINK },
      { path: `/establishments/${E}/groups`, body: GROUPS },
      {
        method: "POST",
        path: `${L}/qr-codes`,
        status: 409,
        body: {
          title: "Conflict",
          status: 409,
          detail: "nothing published",
          errors: [
            { loc: [], msg: "nothing published", type: "conflict", code: "nothing_published" },
          ],
        },
      },
    ]);

    renderWithProviders(<PublicLinkPanel establishmentId={E} />);

    await userEvent.click(
      await screen.findByRole("button", { name: "Imprimer les QR codes (PDF)" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Aucun emploi du temps publié : publiez une version d'abord.",
    );
  });
});
