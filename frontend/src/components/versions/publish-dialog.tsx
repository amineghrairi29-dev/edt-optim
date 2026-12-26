"use client";

import { useTranslations } from "next-intl";
import { useId, useMemo, useState } from "react";
import { toast } from "sonner";

import { ApiProblem, type Instance, type Version, type VersionDetail } from "@/api/client";
import { usePublishVersion, useVersionDiff, useVersionInstance } from "@/api/queries";
import { ErrorState, LoadingState } from "@/components/states";
import { Segmented } from "@/components/timetable/segmented";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useChangeText } from "@/components/scenarios/change-text";
import { namesOf } from "@/lib/timetable";
import { useErrorText } from "@/lib/use-error-text";

import { ChangeSummary } from "./change-summary";
import { ChangesByAudience, type ChangesMode } from "./changes-list";

/**
 * Publish a draft: first what changes from the published version, by group or by teacher.
 * If another version was published meanwhile, the changes are computed again and the user
 * confirms once more. A version made from a scenario that depends on changes absent from the
 * data (a room added in the scenario only) is published only after an explicit
 * confirmation, with those changes listed.
 */
export function PublishDialog({
  establishmentId: e,
  version,
  instance,
  published,
  open,
  onOpenChange,
}: {
  establishmentId: string;
  version: VersionDetail;
  instance: Instance;
  /** The term's published version as seen on screen. */
  published: Version | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const t = useTranslations("versions");
  const tc = useTranslations("common");
  const { message } = useErrorText();
  const changeText = useChangeText(useMemo(() => namesOf(instance), [instance]));
  const [mode, setMode] = useState<ChangesMode>("group");
  const [stale, setStale] = useState(false);
  const [pending, setPending] = useState<string[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const confirmId = useId();
  const diff = useVersionDiff(e, version.id, "published", open);
  const previous = useVersionInstance(e, published?.id ?? null);
  const publish = usePublishVersion(e);
  const item = publish.error instanceof ApiProblem ? publish.error.problem.errors[0] : undefined;
  const ready = diff.data && (!published || previous.data);

  const toggle = (next: boolean) => {
    if (!next) {
      // Asked again on the next opening: the data may have changed meanwhile.
      setPending([]);
      setConfirmed(false);
    }
    onOpenChange(next);
  };

  const confirm = () =>
    publish.mutate(
      { id: version.id, expected: published?.id ?? null, confirm: confirmed },
      {
        onSuccess: () => {
          toast.success(t("publish.done", { n: version.number }));
          toggle(false);
        },
        onError: (error) => {
          const items = error.problem.errors;
          if (items[0]?.code === "published_changed") {
            setStale(true);
            void diff.refetch();
          } else if (items.some((i) => i.code === "scenario_changes_pending")) {
            setPending(
              items
                .filter((i) => i.code === "scenario_changes_pending")
                .map((i) => {
                  // Named by index into the version's own changes: worded like the scenario page.
                  const change = version.scenario_changes?.[Number(i.id)];
                  return change ? changeText(change) : i.message;
                }),
            );
            setConfirmed(false);
          }
        },
      },
    );

  return (
    <Dialog open={open} onOpenChange={toggle}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("publish.title", { n: version.number })}</DialogTitle>
          <DialogDescription>{t("publish.description")}</DialogDescription>
        </DialogHeader>
        {diff.error ? (
          <ErrorState error={diff.error} onRetry={() => void diff.refetch()} />
        ) : !ready ? (
          <LoadingState />
        ) : (
          <div className="flex flex-col gap-4">
            {stale && (
              <p role="alert" className="rounded-md border border-danger/60 bg-danger/15 p-3">
                {t("publish.stale")}
              </p>
            )}
            {diff.data.against_id === null || !published ? (
              <p>{t("publish.first")}</p>
            ) : diff.data.changes.length === 0 ? (
              <p>{t("publish.none")}</p>
            ) : (
              <>
                <p>{t("publish.against", { n: published.number })}</p>
                <ChangeSummary changes={diff.data.changes} />
                <Segmented
                  legend={t("diff.count", { n: diff.data.changes.length })}
                  value={mode}
                  onChange={setMode}
                  options={[
                    { value: "group", label: t("diff.byGroup") },
                    { value: "teacher", label: t("diff.byTeacher") },
                  ]}
                />
                <ChangesByAudience
                  changes={diff.data.changes}
                  instance={instance}
                  previous={previous.data}
                  mode={mode}
                />
              </>
            )}
            {published && (
              <p className="text-[13px] text-muted-foreground">
                {t("publish.replaced", { n: published.number })}
              </p>
            )}
          </div>
        )}
        {version.from_scenario && pending.length === 0 && (
          <p className="text-[13px] text-muted-foreground">{t("publish.fromScenario")}</p>
        )}
        {pending.length > 0 && (
          <div
            role="alert"
            data-scenario-pending
            className="flex flex-col gap-3 rounded-md border border-danger/60 bg-danger/15 p-3"
          >
            <p className="font-semibold">{t("publish.pending.title")}</p>
            <ul className="list-disc ps-5">
              {pending.map((change) => (
                <li key={change}>
                  <bdi>{change}</bdi>
                </li>
              ))}
            </ul>
            <p className="text-[13px]">{t("publish.pending.why")}</p>
            <label htmlFor={confirmId} className="flex items-start gap-2">
              <Checkbox
                id={confirmId}
                checked={confirmed}
                onCheckedChange={(value) => setConfirmed(value === true)}
              />
              <span>{t("publish.pending.confirm")}</span>
            </label>
          </div>
        )}
        {publish.error && !stale && pending.length === 0 && (
          <p role="alert" className="text-[13px] text-danger">
            {item ? message(item) : publish.error.message}
          </p>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={() => toggle(false)}>
            {tc("cancel")}
          </Button>
          <Button
            onClick={confirm}
            disabled={!ready || publish.isPending || (pending.length > 0 && !confirmed)}
          >
            {pending.length > 0
              ? t("publish.pending.button", { n: version.number })
              : t("publish.confirm", { n: version.number })}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
