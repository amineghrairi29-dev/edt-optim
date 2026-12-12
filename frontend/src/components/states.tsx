"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { ApiProblem } from "@/api/client";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/**
 * Empty slots of the Zellige grid: dashed 1 px `border` outlines. Used for loading and
 * empty states instead of a spinner.
 */
function DashedTiles({ count, className }: { count: number; className?: string }) {
  return (
    <div className={cn("grid grid-cols-4 gap-2", className)} aria-hidden="true">
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="h-10 rounded-md border border-dashed border-border" />
      ))}
    </div>
  );
}

export function LoadingState({ label }: { label?: string }) {
  const t = useTranslations("states");
  return (
    <div role="status" aria-live="polite" className="flex flex-col gap-3 py-2">
      <DashedTiles count={8} className="opacity-70" />
      <p className="text-[13px] text-muted-foreground">{label ?? t("loading")}</p>
    </div>
  );
}

export function EmptyState({ message, action }: { message: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-4 rounded-xl border border-dashed border-border p-6">
      <DashedTiles count={4} className="w-full max-w-sm" />
      <p className="text-muted-foreground">{message}</p>
      {action}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const t = useTranslations("states");
  const tc = useTranslations("common");
  const down = error instanceof ApiProblem && (error.status === 0 || error.status >= 500);
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-3 rounded-xl border border-danger bg-danger/15 p-4"
    >
      <p>{down ? t("apiDown") : t("error")}</p>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          {tc("retry")}
        </Button>
      )}
    </div>
  );
}
