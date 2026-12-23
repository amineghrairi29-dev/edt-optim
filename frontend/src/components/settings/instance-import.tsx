"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import type { ApiProblem } from "@/api/client";
import { instance } from "@/api/endpoints";
import { keys } from "@/api/queries";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";

type Doc = Record<string, unknown>;

/**
 * Writes an Instance document (from a JSON file or an Excel preview) with `POST .../import`.
 * An establishment that already has data answers 409: the document waits in `pending`
 * until the user confirms the replacement (`ReplaceDialog`).
 */
export function useInstanceImport(
  e: string,
  { onDone, onError }: { onDone: () => void; onError: (problem: ApiProblem) => void },
) {
  const t = useTranslations("settings");
  const client = useQueryClient();
  const [pending, setPending] = useState<Doc | null>(null);
  const [busy, setBusy] = useState(false);

  const send = async (doc: Doc, replace: boolean) => {
    setBusy(true);
    try {
      const {
        replaced: _replaced,
        converted_groups,
        ...counts
      } = await instance.import(e, doc, replace);
      void _replaced;
      toast.success(t("importDone", counts));
      if (converted_groups?.length)
        toast.info(t("importConverted", { count: converted_groups.length }));
      onDone();
      client.setQueryData(keys.validation(e), null);
      await client.invalidateQueries({ queryKey: keys.establishment(e) });
    } catch (error) {
      const problem = error as ApiProblem;
      if (problem.status === 409 && !replace) setPending(doc);
      else onError(problem);
    } finally {
      setBusy(false);
    }
  };

  const dialog = {
    open: pending !== null,
    onCancel: () => setPending(null),
    onConfirm: () => {
      const doc = pending;
      setPending(null);
      if (doc) void send(doc, true);
    },
  };
  return { send, busy, dialog };
}

export function ReplaceDialog({
  open,
  onCancel,
  onConfirm,
}: {
  open: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const t = useTranslations("settings");
  const tc = useTranslations("common");
  return (
    <AlertDialog open={open} onOpenChange={(value) => !value && onCancel()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{t("replaceTitle")}</AlertDialogTitle>
          <AlertDialogDescription>{t("replaceBody")}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel onClick={onCancel}>{tc("cancel")}</AlertDialogCancel>
          <AlertDialogAction variant="destructive" onClick={onConfirm}>
            {t("replace")}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
