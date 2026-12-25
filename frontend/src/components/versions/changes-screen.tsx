"use client";

import { ArrowLeft } from "lucide-react";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";

import { useVersion, useVersionDiff, useVersionInstance, useVersions } from "@/api/queries";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Segmented } from "@/components/timetable/segmented";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { routes } from "@/lib/routes";
import { namesOf } from "@/lib/timetable";

import { ChangeSummary } from "./change-summary";
import { ChangesByAudience, type ChangesMode } from "./changes-list";
import { VersionStatusPill } from "./version-status";

const ALL = "__all__";

/**
 * What changes in a version: against the term's published version (a draft), or against
 * the publication before it (a published or archived version). By group or by teacher,
 * all of them or one.
 */
export function ChangesScreen({
  establishmentId: e,
  versionId,
}: {
  establishmentId: string;
  versionId: string;
}) {
  const t = useTranslations("versions");
  const version = useVersion(e, versionId);
  const instance = useVersionInstance(e, versionId);
  const diff = useVersionDiff(e, versionId);
  const list = useVersions(e);
  const previous = useVersionInstance(e, diff.data?.against_id ?? null);
  const [mode, setMode] = useState<ChangesMode>("group");
  const [only, setOnly] = useState<string>(ALL);
  const failed = version.error ?? instance.error ?? diff.error;
  const against = list.data?.find((v) => v.id === diff.data?.against_id);

  return (
    <section aria-labelledby="page-title" className="flex flex-col gap-6">
      <Link
        href={routes.version(e, versionId)}
        className="flex w-fit items-center gap-2 text-[13px] text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4 rtl:rotate-180" aria-hidden="true" />
        {version.data ? t("number", { n: version.data.number }) : t("title")}
      </Link>
      {failed ? (
        <ErrorState
          error={failed}
          onRetry={() => void Promise.all([version.refetch(), instance.refetch(), diff.refetch()])}
        />
      ) : !version.data || !instance.data || !diff.data ? (
        <LoadingState label={t("loading")} />
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <h1 id="page-title" className="text-[28px] font-bold">
              {t("diff.title", { n: version.data.number })}
            </h1>
            <VersionStatusPill status={version.data.status} />
            {against && (
              <span className="text-muted-foreground">
                {t("diff.against", { n: against.number })}
              </span>
            )}
          </div>
          {diff.data.against_id === null ? (
            <EmptyState message={t("diff.nothing")} />
          ) : diff.data.changes.length === 0 ? (
            <EmptyState message={t("diff.none")} />
          ) : !previous.data ? (
            <LoadingState label={t("loading")} />
          ) : (
            <>
              <ChangeSummary changes={diff.data.changes} />
              <div className="flex flex-wrap items-end gap-6">
                <Segmented
                  legend={t("diff.count", { n: diff.data.changes.length })}
                  value={mode}
                  onChange={(next) => {
                    setMode(next);
                    setOnly(ALL);
                  }}
                  options={[
                    { value: "group", label: t("diff.byGroup") },
                    { value: "teacher", label: t("diff.byTeacher") },
                  ]}
                />
                <Select value={only} onValueChange={setOnly}>
                  <SelectTrigger
                    className="min-w-56"
                    aria-label={t(mode === "group" ? "diff.byGroup" : "diff.byTeacher")}
                  >
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value={ALL}>{t("diff.all")}</SelectItem>
                    {(mode === "group" ? instance.data.groups : instance.data.teachers).map((x) => (
                      <SelectItem key={x.id} value={x.id}>
                        {mode === "group"
                          ? namesOf(instance.data).group(x.id)
                          : namesOf(instance.data).teacher(x.id)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <ChangesByAudience
                changes={diff.data.changes}
                instance={instance.data}
                previous={previous.data}
                mode={mode}
                only={only === ALL ? null : only}
              />
            </>
          )}
        </>
      )}
    </section>
  );
}
