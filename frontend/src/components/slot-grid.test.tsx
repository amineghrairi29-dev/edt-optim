import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import type { TimeGrid } from "@/api/client";
import { GRID, renderWithProviders } from "@/test/render";

import { cycle, SlotGrid, type SlotState, type SlotValue } from "./slot-grid";

function Harness({
  states,
  onChange,
}: {
  states: readonly SlotState[];
  onChange?: (v: SlotValue) => void;
}) {
  const [value, setValue] = useState<SlotValue>({ unavailable: [], avoid: [] });
  return (
    <>
      <span id="label">Créneaux</span>
      <SlotGrid
        grid={GRID as unknown as TimeGrid}
        states={states}
        value={value}
        onChange={(next) => {
          setValue(next);
          onChange?.(next);
        }}
        labelledBy="label"
      />
    </>
  );
}

describe("cycle", () => {
  it("goes free -> unavailable -> avoid -> free for a teacher", () => {
    const states = ["unavailable", "avoid"] as const;
    let value: SlotValue = { unavailable: [], avoid: [] };
    value = cycle(value, states, "MON", 0);
    expect(value).toEqual({ unavailable: [{ day: "MON", period: 0 }], avoid: [] });
    value = cycle(value, states, "MON", 0);
    expect(value).toEqual({ unavailable: [], avoid: [{ day: "MON", period: 0 }] });
    value = cycle(value, states, "MON", 0);
    expect(value).toEqual({ unavailable: [], avoid: [] });
  });
});

describe("SlotGrid", () => {
  it("labels each slot with its day, hours and state, and cycles on click", async () => {
    const onChange = vi.fn();
    renderWithProviders(<Harness states={["unavailable", "avoid"]} onChange={onChange} />);
    const slot = screen.getByRole("button", { name: "Lundi, 08:30–10:00 : libre" });
    await userEvent.click(slot);
    expect(slot).toHaveAccessibleName("Lundi, 08:30–10:00 : indisponible");
    await userEvent.click(slot);
    expect(slot).toHaveAccessibleName("Lundi, 08:30–10:00 : à éviter");
    expect(onChange).toHaveBeenLastCalledWith({
      unavailable: [],
      avoid: [{ day: "MON", period: 0 }],
    });
    await userEvent.click(slot);
    expect(slot).toHaveAttribute("data-state", "free");
  });

  it("has two states only for rooms and groups", async () => {
    renderWithProviders(<Harness states={["unavailable"]} />);
    const slot = screen.getByRole("button", { name: /Mardi, 10:15–11:45/ });
    await userEvent.click(slot);
    expect(slot).toHaveAttribute("data-state", "unavailable");
    await userEvent.click(slot);
    expect(slot).toHaveAttribute("data-state", "free");
  });

  it("is one tab stop, and arrow keys move between slots", async () => {
    renderWithProviders(<Harness states={["unavailable"]} />);
    await userEvent.tab();
    expect(screen.getByRole("button", { name: /Lundi, 08:30/ })).toHaveFocus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("button", { name: /Mardi, 08:30/ })).toHaveFocus();
    await userEvent.keyboard("{ArrowDown}");
    expect(screen.getByRole("button", { name: /Mardi, 10:15/ })).toHaveFocus();
    await userEvent.keyboard("{End}");
    expect(screen.getByRole("button", { name: /Mercredi, 10:15/ })).toHaveFocus();
    await userEvent.keyboard(" ");
    expect(screen.getByRole("button", { name: /Mercredi, 10:15/ })).toHaveAttribute(
      "data-state",
      "unavailable",
    );
  });

  it("reverses left and right in RTL", async () => {
    renderWithProviders(<Harness states={["unavailable"]} />, { dir: "rtl" });
    await userEvent.tab();
    await userEvent.keyboard("{ArrowLeft}");
    expect(screen.getByRole("button", { name: /Mardi, 08:30/ })).toHaveFocus();
  });
});
