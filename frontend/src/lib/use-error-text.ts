"use client";

import { useTranslations } from "next-intl";
import { useCallback } from "react";

import type { ErrorItem } from "@/api/client";

type Translate = ((key: string, values?: Record<string, string>) => string) & {
  has: (key: string) => boolean;
};

/**
 * Text of an API error item in the interface language: the translation of its code when
 * there is one, otherwise the API's own message (always present).
 */
export function useErrorText() {
  // Codes come from the API at runtime: the keys are dynamic, hence the looser type.
  const t = useTranslations("errors") as unknown as Translate;
  const fields = useTranslations("fields") as unknown as Translate;

  const message = useCallback(
    (item: ErrorItem) => {
      const key = `codes.${item.code}`;
      return t.has(key) ? t(key) : item.message;
    },
    [t],
  );

  /** "Enseignant T1" for an item of `validate`. */
  const where = useCallback(
    (item: ErrorItem) => {
      const key = `entity.${item.entity ?? ""}`;
      const entity = item.entity && t.has(key) ? t(key) : (item.entity ?? "");
      return t("where", { entity, id: item.id ?? "" }).trim();
    },
    [t],
  );

  /** Label of the field an item points at (last string part of loc), if known. */
  const field = useCallback(
    (item: ErrorItem) => {
      const name = [...(item.loc ?? [])].reverse().find((p) => typeof p === "string");
      return typeof name === "string" && fields.has(name) ? fields(name) : undefined;
    },
    [fields],
  );

  return { message, where, field };
}
