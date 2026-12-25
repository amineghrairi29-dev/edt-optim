"use client";

import { AlertTriangle, CircleCheck, CircleDashed, History, XCircle } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import type { DashboardScenario } from "@/api/client";
import { useDashboard, useTerms, useVersionInstance } from "@/api/queries";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { TermBar } from "@/components/versions/versions-screen";
import { routes } from "@/lib/routes";

import { RoomHeatmap } from "./room-heatmap";
import { TeacherLoads } from "./teacher-loads";

type Indicator =
  | "score"
  | "student_gaps"
  | "teacher_gaps"
  | "teacher_days"
  | "student_days"
  | "late"
  | "saturday"
  | "room_occupancy";

/** How each indicator is written (the same as the scenarios' comparison). */
const FORMATS: Record<Indicator, { digits: number; percent?: true }> = {
  score: { digits: 0 },
  student_gaps: { digits: 1 },
  teacher_gaps: { digits: 1 },
  teacher_days: { digits: 1 },
  student_days: { digits: 1 },
  late: { digits: 1 },
  saturday: { digits: 1 },
  room_occupancy: { digits: 0, percent: true },
};

/**
 * A term at a glance (`?term=`, else the latest): the indicators of its published version,
 * room use per slot, each teacher's week, and where its scenarios stand. Computed by the
 * API on read; readers see it too.
 */
export function DashboardScreen({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("dashboard");
  const terms = useTerms(e);
  const search = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const termId = search.get("term") ?? terms.data?.[0]?.id ?? null;
  const data = useDashboard(e, termId);
  const instance = useVersionInstance(e, data.data?.version?.id ?? null);

  const choose = (id: string) => {
    const params = new URLSearchParams(search);
    params.set("term", id);
    router.replace(`${pathname}?${params.toString()}`, { scroll: false });
  };
  const failed = terms.error ?? data.error;

  return (
    <section aria-labelledby="page-title" className="flex flex-col gap-6">
      <div className="flex max-w-2xl flex-col gap-2">
        <h1 id="page-title" className="text-[28px] font-bold">
          {t("title")}
        </h1>
        <p className="text-muted-foreground">{t("intro")}</p>
      </div>

      {failed ? (
        <ErrorState
          error={failed}
          onRetry={() => void Promise.all([terms.refetch(), data.refetch()])}
        />
      ) : !terms.data ? (
        <LoadingState label={t("loading")} />
      ) : terms.data.length === 0 ? (
        <EmptyState message={t("noTerm")} />
      ) : (
        <>
          <TermBar terms={terms.data} termId={termId} onChoose={choose} />
          {!data.data ? (
            <LoadingState label={t("loading")} />
          ) : (
            <>
              {data.data.version ? (
                <>
                  <p className="flex items-center gap-2 text-[13px] text-muted-foreground">
                    <History className="size-4" aria-hidden="true" />
                    <Link
                      href={routes.version(e, data.data.version.id)}
                      className="text-select underline-offset-4 hover:underline"
                    >
                      {t("published", { n: data.data.version.number })}
                    </Link>
                  </p>
                  <Indicators values={data.data.indicators} />
                  <div className="grid gap-6 xl:grid-cols-2">
                    <RoomHeatmap uses={data.data.room_use} grid={instance.data?.grid} />
                    <TeacherLoads loads={data.data.teacher_loads} />
                  </div>
                </>
              ) : (
                <EmptyState message={t("noVersion")} />
              )}
              <Scenarios scenarios={data.data.scenarios} />
            </>
          )}
        </>
      )}
    </section>
  );
}

function Indicators({ values }: { values: readonly { indicator: string; value: number }[] }) {
  const t = useTranslations("dashboard.indicators");
  const format = useFormatter();
  const write = (indicator: Indicator, value: number) => {
    const f = FORMATS[indicator];
    return format.number(value, {
      style: f.percent ? "percent" : "decimal",
      maximumFractionDigits: f.digits,
    });
  };
  return (
    <ul aria-label={t("label")} className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {values
        .filter((v): v is { indicator: Indicator; value: number } => v.indicator in FORMATS)
        .map((v) => (
          <li
            key={v.indicator}
            data-indicator={v.indicator}
            className="flex flex-col gap-1 rounded-xl bg-surface p-4"
          >
            <span className="text-[13px] text-muted-foreground">{t(v.indicator)}</span>
            <span className="font-heading text-[26px] font-semibold">
              {write(v.indicator, v.value)}
            </span>
          </li>
        ))}
    </ul>
  );
}

/** Where a scenario stands, never by colour alone: an icon and words. */
export function scenarioState(s: DashboardScenario) {
  if (s.stale) return "stale" as const;
  if (s.feasible === false) return "infeasible" as const;
  if (s.ready) return "ready" as const;
  return "waiting" as const;
}

const ICONS = {
  stale: AlertTriangle,
  infeasible: XCircle,
  ready: CircleCheck,
  waiting: CircleDashed,
};

function Scenarios({ scenarios }: { scenarios: readonly DashboardScenario[] }) {
  const t = useTranslations("dashboard.scenarios");
  return (
    <section aria-labelledby="scenarios-title" className="flex flex-col gap-3">
      <h2 id="scenarios-title" className="text-[18px] font-semibold">
        {t("title")}
      </h2>
      {scenarios.length === 0 ? (
        <p className="text-[13px] text-muted-foreground">{t("none")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {scenarios.map((s) => {
            const state = scenarioState(s);
            const Icon = ICONS[state];
            return (
              <li
                key={s.id}
                data-scenario={s.name}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-surface px-4 py-3"
              >
                <span className="flex flex-col">
                  <span className="font-semibold">
                    <bdi>{s.name}</bdi>
                  </span>
                  <span className="text-[12px] text-muted-foreground">
                    {t("changes", { count: s.change_count })}
                  </span>
                </span>
                <span className="flex items-center gap-2 text-[13px]">
                  <Icon className="size-4" aria-hidden="true" />
                  {state === "ready" ? t("ready", { better: s.better, worse: s.worse }) : t(state)}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
