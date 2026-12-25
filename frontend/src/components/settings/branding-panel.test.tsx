import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { mockApi, renderWithProviders } from "@/test/render";
import { navigation } from "@/test/navigation";
import { E } from "@/test/timetable-fixtures";

import { BrandingPanel } from "./branding-panel";

const B = `/establishments/${E}/branding`;
const swatch = (color: string, ink: string) => ({ color, ink });
const ZELLIGE = {
  night: {
    primary: swatch("#F2B705", "#1A1406"),
    secondary: swatch("#F2B705", "#1A1406"),
    accent: swatch("#F2B705", "#1A1406"),
  },
  day: {
    primary: swatch("#E2582B", "#FFFFFF"),
    secondary: swatch("#E2582B", "#FFFFFF"),
    accent: swatch("#E2582B", "#FFFFFF"),
  },
  print: {
    primary: swatch("#C2410C", "#FFFFFF"),
    secondary: swatch("#C2410C", "#FFFFFF"),
    accent: swatch("#C2410C", "#FFFFFF"),
  },
  adjustments: [],
};
const DEFAULT = {
  custom: false,
  primary: null,
  secondary: null,
  accent: null,
  font_heading: "reem-kufi-kufam",
  font_text: "inter-cairo",
  preset: null,
  palette: ZELLIGE,
  logo: null,
  updated_at: null,
};
const OCEAN_PALETTE = {
  ...ZELLIGE,
  night: { ...ZELLIGE.night, primary: swatch("#4A9FEE", "#111111") },
  adjustments: [
    { role: "primary", theme: "night", requested: "#0069B4", applied: "#4A9FEE", ratio: 4.5 },
  ],
};
const CATALOGUE = {
  fonts: [
    { key: "inter-cairo", label: "Inter / Cairo", latin: "Inter", arabic: "Cairo" },
    { key: "reem-kufi-kufam", label: "Reem Kufi / Kufam", latin: "Reem Kufi", arabic: "Kufam" },
    { key: "poppins-tajawal", label: "Poppins / Tajawal", latin: "Poppins", arabic: "Tajawal" },
    {
      key: "montserrat-alexandria",
      label: "Montserrat / Alexandria",
      latin: "Montserrat",
      arabic: "Alexandria",
    },
  ],
  presets: [
    {
      key: "ocean",
      label: "Océan",
      primary: "#0069B4",
      secondary: "#33AACF",
      accent: "#F09028",
      font_heading: "poppins-tajawal",
      font_text: "montserrat-alexandria",
    },
  ],
};
const OCEAN = {
  primary: "#0069B4",
  secondary: "#33AACF",
  accent: "#F09028",
  font_heading: "poppins-tajawal",
  font_text: "montserrat-alexandria",
  preset: "ocean",
};

describe("BrandingPanel", () => {
  it("applies a preset, shows the corrections, saves and refreshes the server render", async () => {
    const { calls } = mockApi([
      { path: B, body: DEFAULT },
      { path: "/branding/catalogue", body: CATALOGUE },
      { method: "POST", path: `${B}/preview`, body: OCEAN_PALETTE },
      {
        method: "PUT",
        path: B,
        body: {
          ...DEFAULT,
          ...OCEAN,
          custom: true,
          palette: OCEAN_PALETTE,
          updated_at: "2026-12-25T10:00:00Z",
        },
      },
    ]);
    renderWithProviders(<BrandingPanel establishmentId={E} />);

    // Without a charter: the Zellige colours, and nothing to reset.
    expect(await screen.findByLabelText("Couleur principale")).toHaveValue("#F2B705");
    expect(screen.getByRole("button", { name: "Par défaut" })).toBeDisabled();

    await userEvent.click(screen.getByRole("button", { name: /Océan/ }));
    expect(screen.getByRole("button", { name: /Océan/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByLabelText("Couleur secondaire")).toHaveValue("#33AACF");

    // The API's correction is shown: requested, applied, contrast.
    expect(await screen.findByText(/Couleurs ajustées/)).toBeInTheDocument();
    expect(screen.getByRole("listitem")).toHaveTextContent(
      "Couleur principale · thème Nuit#0069B4→devient#4A9FEEcontraste 4.5:1",
    );
    expect(screen.getByText("contraste 4.5:1")).toBeInTheDocument();
    const preview = calls.find((c) => c.method === "POST");
    expect(preview?.body).toEqual(OCEAN);

    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(navigation.refresh).toHaveBeenCalled());
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual(OCEAN);
  });

  it("a typed colour leaves the preset; an invalid one blocks the save", async () => {
    mockApi([
      { path: B, body: { ...DEFAULT, ...OCEAN, custom: true, updated_at: "2026-12-25T10:00Z" } },
      { path: "/branding/catalogue", body: CATALOGUE },
      { method: "POST", path: `${B}/preview`, body: ZELLIGE },
    ]);
    renderWithProviders(<BrandingPanel establishmentId={E} />);

    const field = await screen.findByLabelText("Couleur d'accent");
    expect(screen.getByRole("button", { name: /Océan/ })).toHaveAttribute("aria-pressed", "true");
    await userEvent.clear(field);
    await userEvent.type(field, "#12");
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("button", { name: /Océan/ })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "Enregistrer" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Par défaut" })).toBeEnabled();
  });

  it("uploads a PNG logo and says why one is refused", async () => {
    const { calls } = mockApi([
      { path: B, body: DEFAULT },
      { path: "/branding/catalogue", body: CATALOGUE },
      { method: "POST", path: `${B}/preview`, body: ZELLIGE },
      {
        method: "PUT",
        path: `${B}/logo`,
        status: 415,
        body: {
          type: "about:blank",
          title: "Invalid logo",
          status: 415,
          detail: "not a PNG",
          errors: [{ code: "logo_not_png", message: "not a PNG" }],
        },
      },
    ]);
    renderWithProviders(<BrandingPanel establishmentId={E} />);

    const input = await screen.findByLabelText("Ajouter un logo (PNG)");
    expect(input).toHaveAttribute("accept", "image/png");
    await userEvent.upload(input, new File(["GIF89a"], "logo.png", { type: "image/png" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Le logo doit être une image PNG.");
    expect(calls.some((c) => c.method === "PUT" && c.url === `${B}/logo`)).toBe(true);
  });

  it("shows the stored logo with a way to remove it", async () => {
    mockApi([
      {
        path: B,
        body: { ...DEFAULT, logo: { sha256: "ab".repeat(32), width: 200, height: 100 } },
      },
      { path: "/branding/catalogue", body: CATALOGUE },
    ]);
    renderWithProviders(<BrandingPanel establishmentId={E} />);

    expect(await screen.findByRole("img", { name: "Logo de l'établissement" })).toHaveAttribute(
      "src",
      `/api${B}/logo?v=${"ab".repeat(8)}`,
    );
    expect(screen.getByRole("button", { name: "Retirer le logo" })).toBeInTheDocument();
    expect(screen.getByLabelText("Remplacer le logo")).toBeInTheDocument();
  });
});
