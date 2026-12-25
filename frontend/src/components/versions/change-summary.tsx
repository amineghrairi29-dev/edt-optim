"use client";

import { useTranslations } from "next-intl";

import type { Change } from "@/api/client";
import { countLabels, type ChangeLabel } from "@/lib/versions";

const ORDER: readonly ChangeLabel[] = ["moved", "room", "teacher", "added", "removed"];

/** How many sessions were moved, changed room or teacher, added, removed. */
export function ChangeSummary({ changes }: { changes: readonly Change[] }) {
  const t = useTranslations("versions");
  const counts = countLabels(changes);
  return (
    <dl className="flex flex-wrap gap-3" aria-label={t("diff.count", { n: changes.length })}>
      {ORDER.filter((label) => counts[label] > 0).map((label) => (
        <div
          key={label}
          data-count={label}
          className="flex items-baseline gap-2 rounded-md bg-surface-2 px-3 py-2"
        >
          <dd className="font-heading text-[22px] leading-none font-bold tabular-nums">
            {counts[label]}
          </dd>
          <dt className="text-[13px] text-muted-foreground">{t(`kinds.${label}`)}</dt>
        </div>
      ))}
    </dl>
  );
}
