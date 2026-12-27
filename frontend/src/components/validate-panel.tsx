"use client";

import { CircleCheck, ShieldCheck } from "lucide-react";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useRef, useState } from "react";

import type { ErrorItem } from "@/api/client";
import { useRunValidation, useValidation } from "@/api/queries";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { hrefOfError } from "@/lib/routes";
import { useErrorText } from "@/lib/use-error-text";

/** Same entity, id and text: one line with a count (four slots outside the grid, etc.). */
function groupErrors(items: readonly ErrorItem[], textOf: (item: ErrorItem) => string) {
  const groups = new Map<string, { item: ErrorItem; text: string; count: number }>();
  for (const item of items) {
    const line = textOf(item);
    const key = `${item.entity ?? ""}|${item.id ?? ""}|${line}`;
    const group = groups.get(key);
    if (group) group.count += 1;
    else groups.set(key, { item, text: line, count: 1 });
  }
  return [...groups.values()];
}

/** "Vérifier": runs POST validate and lists its structured errors, each one a link to its row. */
export function ValidatePanel({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("validate");
  const te = useTranslations("errors");
  const text = useErrorText();
  const [open, setOpen] = useState(false);
  // Closed by following an error: the row it leads to takes the focus, not "Vérifier" (the
  // focus Radix gives back on close would take it from the row once its data is cached).
  const followed = useRef(false);
  const report = useValidation(e);
  const run = useRunValidation(e);

  const start = () => run.mutate();

  return (
    <Sheet
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (next) start();
      }}
    >
      <SheetTrigger asChild>
        <Button variant="outline" size="sm">
          <ShieldCheck aria-hidden="true" />
          {t("button")}
        </Button>
      </SheetTrigger>
      <SheetContent
        className="flex w-full flex-col gap-4 overflow-y-auto sm:max-w-md"
        onCloseAutoFocus={(event) => {
          if (followed.current) event.preventDefault();
          followed.current = false;
        }}
      >
        <SheetHeader>
          <SheetTitle className="font-heading text-[20px]">{t("title")}</SheetTitle>
          <SheetDescription>{t("description")}</SheetDescription>
        </SheetHeader>
        <div className="flex flex-col gap-4 px-4 pb-4" aria-live="polite" aria-busy={run.isPending}>
          <Button
            variant="outline"
            size="sm"
            onClick={start}
            disabled={run.isPending}
            className="self-start"
          >
            {run.isPending ? t("running") : t("run")}
          </Button>
          {run.isError ? (
            <ErrorState error={run.error} onRetry={start} />
          ) : !report.data ? (
            <p className="text-muted-foreground">{run.isPending ? t("running") : t("notRun")}</p>
          ) : report.data.valid ? (
            <p className="flex items-center gap-2 rounded-xl border border-success p-3 text-success">
              <CircleCheck className="size-5 shrink-0" aria-hidden="true" />
              {t("valid")}
            </p>
          ) : (
            <>
              <p className="font-semibold text-danger">
                {t("invalid", { count: report.data.errors?.length ?? 0 })}
              </p>
              <ul className="flex flex-col gap-2">
                {groupErrors(report.data.errors ?? [], (item) => {
                  const field = text.field(item);
                  const message = text.message(item);
                  return field ? te("fieldMessage", { field, message }) : message;
                }).map(({ item, text: line, count }, i) => (
                  <li key={i}>
                    <Link
                      href={hrefOfError(e, item.entity, item.id)}
                      onClick={() => {
                        followed.current = true;
                        setOpen(false);
                      }}
                      className="block rounded-md border border-border bg-surface p-3 hover:bg-surface-2"
                    >
                      <span className="label-caps block">{text.where(item)}</span>
                      <span className="block">
                        {line}
                        {count > 1 && (
                          <span className="ms-2 inline-block rounded-full bg-surface-2 px-2 text-[12px] whitespace-nowrap text-muted-foreground">
                            {t("times", { count })}
                          </span>
                        )}
                      </span>
                      <span className="sr-only">{t("goTo")}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}
