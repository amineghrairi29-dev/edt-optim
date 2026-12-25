"use client";

import { FileSpreadsheet, FileText, LoaderCircle } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useId, useState } from "react";

import { ApiProblem, type ExportRequest } from "@/api/client";
import { exportJobs } from "@/api/endpoints";
import { Button } from "@/components/ui/button";
import { localeOf } from "@/i18n/config";
import { useErrorText } from "@/lib/use-error-text";
import { download, waitForExport } from "@/lib/export-job";
import type { View } from "@/lib/timetable";

type Scope = "view" | "all";
type Format = ExportRequest["format"];
type State =
  { phase: "idle" } | { phase: "running"; key: string } | { phase: "error"; message: string };

/**
 * Export buttons of the timetable: the group, teacher or room on screen, or all of them
 * (one page or sheet each). In the language of the interface. The file is printed by the
 * export worker; the browser polls the job, then downloads the file.
 */
export function ExportControls({
  establishmentId,
  runId,
  versionId,
  view,
}: {
  establishmentId: string;
  /** The solve exported, or the version (`versionId`). */
  runId?: string;
  versionId?: string;
  view: View;
}) {
  const t = useTranslations("timetable.export");
  const { message } = useErrorText();
  const locale = localeOf(useLocale());
  const titleId = useId();
  const [state, setState] = useState<State>({ phase: "idle" });
  const busy = state.phase === "running";

  const run = async (scope: Scope, format: Format) => {
    setState({ phase: "running", key: `${scope}:${format}` });
    try {
      const body: ExportRequest = {
        format,
        view: view.kind,
        ids: scope === "view" ? [view.id] : null,
        locale,
      };
      const first = versionId
        ? await exportJobs.startVersion(establishmentId, versionId, body)
        : await exportJobs.start(establishmentId, runId ?? "", body);
      const outcome = await waitForExport(first, (id) => exportJobs.get(establishmentId, id));
      if (outcome.kind === "done") {
        download(exportJobs.fileUrl(establishmentId, outcome.job.id), outcome.job.file_name);
        setState({ phase: "idle" });
      } else {
        setState({ phase: "error", message: t(outcome.kind) });
      }
    } catch (error) {
      const item = error instanceof ApiProblem ? error.problem.errors[0] : undefined;
      setState({ phase: "error", message: item ? message(item) : t("failed") });
    }
  };

  const button = (scope: Scope, format: Format) => {
    const key = `${scope}:${format}`;
    const pending = state.phase === "running" && state.key === key;
    const Icon = pending ? LoaderCircle : format === "pdf" ? FileText : FileSpreadsheet;
    const scopeLabel = scope === "view" ? t("view") : t(`all.${view.kind}`);
    return (
      <Button
        key={key}
        type="button"
        variant="outline"
        size="sm"
        disabled={busy}
        aria-label={t("button", { scope: scopeLabel, format: t(format) })}
        onClick={() => void run(scope, format)}
      >
        <Icon aria-hidden="true" className={pending ? "animate-spin" : undefined} />
        {t(format)}
      </Button>
    );
  };

  return (
    <div className="flex flex-col gap-2">
      <div
        role="group"
        aria-labelledby={titleId}
        className="flex flex-wrap items-center gap-x-4 gap-y-2"
      >
        <span id={titleId} className="label-caps">
          {t("title")}
        </span>
        {(["view", "all"] as const).map((scope) => (
          <div key={scope} className="flex items-center gap-2">
            <span className="text-[13px] text-muted-foreground">
              {scope === "view" ? t("view") : t(`all.${view.kind}`)}
            </span>
            {button(scope, "pdf")}
            {button(scope, "xlsx")}
          </div>
        ))}
      </div>
      {state.phase === "running" && (
        <p role="status" className="text-[13px] text-muted-foreground">
          {t("preparing")}
        </p>
      )}
      {state.phase === "error" && (
        <p role="alert" className="text-[13px] text-danger">
          {state.message}
        </p>
      )}
    </div>
  );
}
