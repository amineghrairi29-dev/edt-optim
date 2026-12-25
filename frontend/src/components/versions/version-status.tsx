"use client";

import { useTranslations } from "next-intl";

import type { VersionStatus } from "@/api/client";
import { cn } from "@/lib/utils";

/** Draft, published (filled, the one in force) or archived. */
export function VersionStatusPill({ status }: { status: VersionStatus }) {
  const t = useTranslations("versions.status");
  return (
    <span
      data-version-status={status}
      className={cn(
        "inline-flex h-7 items-center rounded-full px-3 text-[13px] font-semibold",
        status === "published" && "bg-primary text-primary-foreground",
        status === "draft" && "border border-dashed border-border text-foreground",
        status === "archived" && "bg-surface-2 text-muted-foreground",
      )}
    >
      {t(status)}
    </span>
  );
}
