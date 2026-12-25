import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { navigation } from "@/test/navigation";
import { INDEX, TOKEN, page } from "@/test/public-fixtures";
import { mockApi, renderWithProviders } from "@/test/render";

import { PublicScreen } from "./public-screen";

const P = `/public/${TOKEN}`;
const notFound = {
  status: 404,
  body: {
    type: "/problems/not-found",
    title: "Not found",
    status: 404,
    detail: "no such page",
    errors: [],
  },
};

function routes(overrides: { path: string | RegExp; status?: number; body: unknown }[] = []) {
  return [
    ...overrides,
    { path: P, body: INDEX },
    { path: `${P}/groups/G1`, body: page() },
    { path: `${P}/groups/G2`, body: page({ group: INDEX.groups[1]!, subgroup: null }) },
  ];
}

describe("PublicScreen", () => {
  beforeEach(() => window.localStorage.clear());

  it("asks for a group, then a subgroup, and remembers the choice", async () => {
    const { calls } = mockApi(routes());

    renderWithProviders(<PublicScreen token={TOKEN} />);

    expect(await screen.findByRole("heading", { name: "Votre groupe" })).toBeInTheDocument();
    expect(screen.getByText("2026-2027 S1")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Groupe 1" }));
    expect(screen.getByRole("heading", { name: /Votre sous-groupe/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "G1 A" }));

    expect(await screen.findByRole("heading", { name: /Groupe 1\s*·\s*G1 A/ })).toBeInTheDocument();
    expect(calls.some((c) => c.url === `${P}/groups/G1?subgroup=G1a`)).toBe(true);
    expect(JSON.parse(window.localStorage.getItem(`edt-optim.public.${TOKEN}`)!)).toEqual({
      group: "G1",
      subgroup: "G1a",
    });
  });

  it("opens on the stored group, and on the QR code's group first", async () => {
    window.localStorage.setItem(
      `edt-optim.public.${TOKEN}`,
      JSON.stringify({ group: "G1", subgroup: "G1a" }),
    );
    navigation.search = new URLSearchParams("g=G2");
    mockApi(routes());

    renderWithProviders(<PublicScreen token={TOKEN} />);

    expect(await screen.findByRole("heading", { name: "Groupe 2" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Changer de groupe" }));
    expect(await screen.findByRole("heading", { name: "Votre groupe" })).toBeInTheDocument();
    expect(window.localStorage.getItem(`edt-optim.public.${TOKEN}`)).toBeNull();
  });

  it("shows this week's sessions, today's day first, and next week's on demand", async () => {
    navigation.search = new URLSearchParams("g=G1");
    mockApi(routes());

    renderWithProviders(<PublicScreen token={TOKEN} />);

    const tuesday = await screen.findByRole("tabpanel");
    expect(screen.getByRole("tab", { name: "Mar" })).toHaveAttribute("aria-selected", "true");
    // Week A: the practical of week A, not week B's.
    expect(within(tuesday).getByText("Physique · TP")).toBeInTheDocument();
    expect(within(tuesday).queryByText(/Chimie/)).not.toBeInTheDocument();
    expect(within(tuesday).getByText("Sem. A")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("radio", { name: "Semaine prochaine · Semaine B" }));
    expect(within(screen.getByRole("tabpanel")).getByText("Chimie · TP")).toBeInTheDocument();
    expect(screen.getByText("semaine du 19 octobre")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Mer" }));
    expect(
      within(screen.getByRole("tabpanel")).getByText("Pas de cours ce jour-là."),
    ).toBeInTheDocument();
  });

  it("says when it is the holidays, and when classes resume", async () => {
    navigation.search = new URLSearchParams("g=G1");
    mockApi(
      routes([
        {
          path: `${P}/groups/G1`,
          body: page({
            week: {
              today: "2026-10-28",
              phase: "holiday",
              current: null,
              next: { number: 7, week: "A", monday: "2026-11-02" },
            },
          }),
        },
      ]),
    );

    renderWithProviders(<PublicScreen token={TOKEN} />);

    const status = await screen.findByText(/Vacances/);
    expect(status).toHaveTextContent("Vacances · Reprise le 2 novembre (semaine A)");
    expect(status).toHaveAttribute("data-phase", "holiday");
  });

  it("shows what changed for the group, and the calendar subscription", async () => {
    navigation.search = new URLSearchParams("g=G1");
    mockApi(routes());

    renderWithProviders(<PublicScreen token={TOKEN} />);

    const changes = (await screen.findByText("Ce qui a changé")).closest("details")!;
    expect(changes).toHaveAttribute("open");
    const item = within(changes).getByText("Physique").closest("li")!;
    expect(item).toHaveAttribute("data-change", "moved");
    expect(item).toHaveTextContent("Lundi 10:15");
    expect(item).toHaveTextContent("Mardi 08:30");

    const subscribe = screen.getByRole("link", { name: "S'abonner au calendrier" });
    expect(subscribe.getAttribute("href")).toMatch(
      /^webcal:\/\/.*\/api\/public\/tok\/groups\/G1\/calendar\.ics\?subgroup=G1a$/,
    );
  });

  it("explains a link that does not work any more", async () => {
    mockApi(routes([{ path: P, ...notFound }]));

    renderWithProviders(<PublicScreen token={TOKEN} />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Cette page n'existe pas ou n'est plus disponible.",
    );
  });

  it("asks to come back when the campus is too busy", async () => {
    mockApi(
      routes([
        {
          path: P,
          status: 429,
          body: {
            type: "/problems/too-many-requests",
            title: "Too many",
            status: 429,
            detail: "slow down",
            errors: [],
          },
        },
      ]),
    );

    renderWithProviders(<PublicScreen token={TOKEN} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("réessayez dans une minute");
  });
});
