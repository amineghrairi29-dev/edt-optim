"use client";

import { useTranslations } from "next-intl";
import { useCallback } from "react";

import type { DaySlot, ScenarioChange } from "@/api/client";

export const CHANGE_TYPES = [
  "remove_room",
  "add_room",
  "teacher_unavailable",
  "close_slot",
  "open_slot",
  "set_weight",
  "add_group",
] as const satisfies readonly ScenarioChange["type"][];

export const WEIGHTS = [
  "group_gap",
  "teacher_gap",
  "teacher_day",
  "teacher_avoid",
  "lesson_spread",
  "late_slot",
  "saturday",
] as const;

/** A change in words: the admin's label, or what it does. */
export function useChangeText() {
  const t = useTranslations("scenarios.kinds");
  const days = useTranslations("days");
  const weights = useTranslations("settings");

  const slot = useCallback(
    (s: DaySlot) =>
      s.period === null || s.period === undefined
        ? t("wholeDay", { day: days(s.day) })
        : t("slot", { day: days(s.day), n: s.period + 1 }),
    [t, days],
  );

  return useCallback(
    (change: ScenarioChange): string => {
      if (change.label) return change.label;
      switch (change.type) {
        case "add_room":
          return t("add_room", { name: change.room.name, capacity: change.room.capacity });
        case "remove_room":
          return t("remove_room", { id: change.room_id });
        case "teacher_unavailable":
          return t("teacher_unavailable", {
            id: change.teacher_id,
            slots: change.slots.map(slot).join(", "),
          });
        case "close_slot":
          return t("close_slot", { slot: slot(change.slot) });
        case "open_slot":
          return t("open_slot", { slot: slot(change.slot) });
        case "set_weight":
          return t("set_weight", { criterion: weights(change.criterion), value: change.value });
        case "add_group":
          return t("add_group", { name: change.name, like: change.like_group_id });
      }
    },
    [t, slot, weights],
  );
}
