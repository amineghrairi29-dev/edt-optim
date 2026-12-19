import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { mockApi, renderWithProviders } from "@/test/render";

import { MembersScreen } from "./members-screen";

const E = "/establishments/E1";
const MEMBERS = [
  {
    user_id: "u1",
    email: "owner@centre.tn",
    name: "Owner",
    role: "admin",
    since: "2026-12-01T10:00:00Z",
  },
  {
    user_id: "u2",
    email: "rim@centre.tn",
    name: "Rim",
    role: "reader",
    since: "2026-12-02T10:00:00Z",
  },
];
const LINK = {
  id: "i1",
  kind: "invite",
  email: "nour@centre.tn",
  token: "tok-123",
  expires_at: "2026-12-26T10:00:00Z",
};

describe("members screen", () => {
  it("invites someone and shows the link once, with the token in the fragment", async () => {
    const { calls } = mockApi([
      { path: `${E}/members`, body: MEMBERS },
      { path: `${E}/invitations`, body: [] },
      {
        path: "/auth/me",
        body: {
          id: "u1",
          email: "owner@centre.tn",
          name: "Owner",
          is_superadmin: false,
          memberships: [],
        },
      },
      { method: "POST", path: `${E}/invitations`, status: 201, body: LINK },
    ]);
    const user = userEvent.setup();
    renderWithProviders(<MembersScreen establishmentId="E1" />);

    const row = (await screen.findByText("Rim")).closest("tr")!;
    expect(within(row).getByText("rim@centre.tn")).toBeInTheDocument();
    expect(screen.getByText("(vous)")).toBeInTheDocument();

    await user.type(screen.getByLabelText("E-mail"), "nour@centre.tn");
    await user.click(screen.getByRole("button", { name: "Créer le lien d'invitation" }));

    expect(calls.find((c) => c.method === "POST")!.body).toEqual({
      email: "nour@centre.tn",
      role: "reader",
    });
    expect(await screen.findByTestId("created-link")).toHaveValue(
      `${window.location.origin}/invite#tok-123`,
    );
  });

  it("is kept for admins", async () => {
    mockApi([{ path: E, body: { id: "E1", name: "Centre", role: "reader" } }]);
    renderWithProviders(<MembersScreen establishmentId="E1" />);

    expect(
      await screen.findByText("Cette page est réservée aux administrateurs de l'établissement."),
    ).toBeInTheDocument();
  });
});
