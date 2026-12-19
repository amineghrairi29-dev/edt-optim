import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { mockApi, renderWithProviders } from "@/test/render";

import { PasswordScreen } from "./password-screen";

const ME = {
  id: "u1",
  email: "amel@centre.tn",
  name: "Amel",
  is_superadmin: false,
  memberships: [],
};

const problem = (code: string, field: string, message = code) => ({
  method: "POST",
  path: "/auth/password",
  status: 422,
  body: {
    type: "/problems/validation-error",
    title: "Unprocessable",
    status: 422,
    detail: message,
    errors: [{ code, message, loc: ["body", field] }],
  },
});

async function fill(current: string, next: string, confirm = next) {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Mot de passe actuel"), current);
  await user.type(screen.getByLabelText("Nouveau mot de passe"), next);
  await user.type(screen.getByLabelText("Confirmer le mot de passe"), confirm);
  await user.click(screen.getByRole("button", { name: "Changer le mot de passe" }));
}

describe("password screen", () => {
  it("changes the password, says the other sessions ended, and empties the form", async () => {
    const { calls } = mockApi([
      { path: "/auth/me", body: ME },
      { method: "POST", path: "/auth/password", status: 204, body: null },
    ]);
    renderWithProviders(<PasswordScreen />);

    await fill("old password 1", "new password 22");

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Mot de passe changé. Vos autres sessions ont été déconnectées.",
    );
    expect(calls.find((c) => c.method === "POST")!.body).toEqual({
      current_password: "old password 1",
      new_password: "new password 22",
    });
    expect(screen.getByLabelText("Mot de passe actuel")).toHaveValue("");
    expect(screen.getByLabelText("Nouveau mot de passe")).toHaveValue("");
  });

  it("refuses two different new passwords without calling the API", async () => {
    const { calls } = mockApi([{ path: "/auth/me", body: ME }]);
    renderWithProviders(<PasswordScreen />);

    await fill("old password 1", "new password 22", "new password 23");

    expect(screen.getByText("Les deux mots de passe sont différents.")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("shows a wrong current password under its field", async () => {
    mockApi([{ path: "/auth/me", body: ME }, problem("wrong_password", "current_password")]);
    renderWithProviders(<PasswordScreen />);

    await fill("not it at all", "new password 22");

    expect(await screen.findByText("Mot de passe actuel incorrect.")).toBeInTheDocument();
    expect(screen.getByLabelText("Mot de passe actuel")).toHaveAttribute("aria-invalid", "true");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows a refused new password under its field", async () => {
    mockApi([{ path: "/auth/me", body: ME }, problem("password_is_email", "new_password")]);
    renderWithProviders(<PasswordScreen />);

    await fill("old password 1", "amel@centre.tn");

    expect(
      await screen.findByText("Le mot de passe ne peut pas être l'adresse e-mail."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Nouveau mot de passe")).toHaveAttribute("aria-invalid", "true");
  });

  it("is reached from the user menu", async () => {
    const user = userEvent.setup();
    mockApi([{ path: "/auth/me", body: ME }]);
    renderWithProviders(<PasswordScreen />);

    await user.click(await screen.findByRole("button", { name: "Compte : Amel" }));

    const menu = await screen.findByRole("menu");
    expect(
      within(menu).getByRole("menuitem", { name: "Changer mon mot de passe" }),
    ).toHaveAttribute("href", "/account/password");
  });
});
