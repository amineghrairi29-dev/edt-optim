"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import { ApiProblem, type Instance, type Version, type VersionDetail } from "@/api/client";
import { usePublishVersion, useVersionDiff, useVersionInstance } from "@/api/queries";
import { ErrorState, LoadingState } from "@/components/states";
import { Segmented } from "@/components/timetable/segmented";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useErrorText } from "@/lib/use-error-text";

import { ChangeSummary } from "./change-summary";
import { ChangesByAudience, type ChangesMode } from "./changes-list";

/**
 * Publish a draft: first what changes from the published version, by group or by teacher.
 * If another version was published meanwhile, the changes are computed again and the user
 * confirms once more.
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
  const [mode, setMode] = useState<ChangesMode>("group");
  const [stale, setStale] = useState(false);
  const diff = useVersionDiff(e, version.id, "published", open);
  const previous = useVersionInstance(e, published?.id ?? null);
  const publish = usePublishVersion(e);
  const item = publish.error instanceof ApiProblem ? publish.error.problem.errors[0] : undefined;
  const ready = diff.data && (!published || previous.data);

  const confirm = () =>
    publish.mutate(
      { id: version.id, expected: published?.id ?? null },
      {
        onSuccess: () => {
          toast.success(t("publish.done", { n: version.number }));
          onOpenChange(false);
        },
        onError: (error) => {
          if (error.problem.errors[0]?.code === "published_changed") {
            setStale(true);
            void diff.refetch();
          }
        },
      },
    );

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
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
        {publish.error && !stale && (
          <p role="alert" className="text-[13px] text-danger">
            {item ? message(item) : publish.error.message}
          </p>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            {tc("cancel")}
          </Button>
          <Button onClick={confirm} disabled={!ready || publish.isPending}>
            {t("publish.confirm", { n: version.number })}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
