import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { navigation } from "@/test/navigation";
import { mockApi, renderWithProviders } from "@/test/render";

import { LoginScreen } from "./login-screen";

const ME = {
  id: "u1",
  email: "amel@centre.tn",
  name: "Amel",
  is_superadmin: false,
  memberships: [],
};

async function fill() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Adresse e-mail"), "amel@centre.tn");
  await user.type(screen.getByLabelText("Mot de passe"), "correct horse battery");
  await user.click(screen.getByRole("button", { name: "Se connecter" }));
}

describe("login screen", () => {
  it("signs in and goes back to the page asked for", async () => {
    navigation.search = new URLSearchParams("next=/e/1/rooms");
    const { calls } = mockApi([{ method: "POST", path: "/auth/login", body: ME }]);
    renderWithProviders(<LoginScreen />);

    await fill();

    expect(calls[0]!.body).toEqual({ email: "amel@centre.tn", password: "correct horse battery" });
    expect(navigation.replace).toHaveBeenCalledWith("/e/1/rooms");
  });

  it("never follows a next pointing at another site", async () => {
    navigation.search = new URLSearchParams("next=//evil.example");
    mockApi([{ method: "POST", path: "/auth/login", body: ME }]);
    renderWithProviders(<LoginScreen />);

    await fill();

    expect(navigation.replace).toHaveBeenCalledWith("/");
  });

  it("says the same thing for a wrong password and an unknown email", async () => {
    mockApi([
      {
        method: "POST",
        path: "/auth/login",
        status: 401,
        body: {
          type: "/problems/invalid-credentials",
          title: "Invalid credentials",
          status: 401,
          detail: "wrong email or password",
          errors: [{ code: "invalid_credentials", message: "wrong email or password" }],
        },
      },
    ]);
    renderWithProviders(<LoginScreen />);

    await fill();

    expect(await screen.findByRole("alert")).toHaveTextContent("E-mail ou mot de passe incorrect.");
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("explains the lock-out after too many attempts", async () => {
    mockApi([
      {
        method: "POST",
        path: "/auth/login",
        status: 429,
        body: {
          type: "/problems/too-many-attempts",
          title: "Too many attempts",
          status: 429,
          detail: "x",
          errors: [{ code: "too_many_attempts", message: "x" }],
        },
      },
    ]);
    renderWithProviders(<LoginScreen />);

    await fill();

    expect(await screen.findByRole("alert")).toHaveTextContent("Trop de tentatives");
  });
});
