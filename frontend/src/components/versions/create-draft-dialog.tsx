"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useId, useState, type FormEvent } from "react";

import { ApiProblem, type Term, type VersionDetail } from "@/api/client";
import { useCreateVersion, useSolves } from "@/api/queries";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { perWeek } from "@/lib/rhythm";
import { hasTimetable } from "@/lib/runs";
import { useErrorText } from "@/lib/use-error-text";

/** A draft from a finished solve, in a term. */
export function CreateDraftDialog({
  establishmentId: e,
  open,
  onOpenChange,
  terms,
  termId,
  runId,
  onCreated,
}: {
  establishmentId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  terms: readonly Term[];
  termId: string;
  /** The solve to start from (`?fromRun=`), else the latest with a timetable. */
  runId: string | null;
  onCreated: (version: VersionDetail) => void;
}) {
  const t = useTranslations("versions");
  const tc = useTranslations("common");
  const format = useFormatter();
  const { message } = useErrorText();
  const runs = useSolves(e);
  // Read again on opening: a solve that ended in under a second may still be listed as
  // queued, without a timetable.
  const { refetch } = runs;
  useEffect(() => {
    if (open) void refetch();
  }, [open, refetch]);
  const create = useCreateVersion(e);
  const solved = (runs.data ?? []).filter(hasTimetable);
  const [run, setRun] = useState<string | null>(runId);
  const [term, setTerm] = useState(termId);
  const [note, setNote] = useState("");
  const ids = { run: useId(), term: useId(), note: useId() };
  const chosen = run ?? solved[0]?.id ?? null;
  const item = create.error instanceof ApiProblem ? create.error.problem.errors[0] : undefined;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!chosen) return;
    create.mutate(
      { run_id: chosen, term_id: term, note: note.trim() || null },
      {
        onSuccess: (version) => {
          onOpenChange(false);
          onCreated(version);
        },
      },
    );
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <form onSubmit={submit} className="flex flex-col gap-5">
          <DialogHeader>
            <DialogTitle>{t("create.title")}</DialogTitle>
            <DialogDescription>{t("create.description")}</DialogDescription>
          </DialogHeader>
          {solved.length === 0 ? (
            <p className="text-muted-foreground">{t("create.noRun")}</p>
          ) : (
            <>
              <div className="flex flex-col gap-2">
                <Label htmlFor={ids.term}>{t("term.label")}</Label>
                <Select value={term} onValueChange={setTerm}>
                  <SelectTrigger id={ids.term}>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {terms.map((x) => (
                      <SelectItem key={x.id} value={x.id}>
                        {x.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="flex flex-col gap-2">
                <Label htmlFor={ids.run}>{t("create.run")}</Label>
                <Select value={chosen ?? undefined} onValueChange={setRun}>
                  <SelectTrigger id={ids.run}>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {solved.map((r) => (
                      <SelectItem key={r.id} value={r.id}>
                        {t("create.runOption", {
                          date: format.dateTime(new Date(r.created_at), {
                            dateStyle: "medium",
                            timeStyle: "short",
                          }),
                          score:
                            r.objective_value === null || r.objective_value === undefined
                              ? "–"
                              : perWeek(r.objective_value, r.weeks),
                        })}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="flex flex-col gap-2">
                <Label htmlFor={ids.note}>{t("create.note")}</Label>
                <Input
                  id={ids.note}
                  value={note}
                  maxLength={2000}
                  onChange={(event) => setNote(event.target.value)}
                />
              </div>
            </>
          )}
          {create.error && (
            <p role="alert" className="text-[13px] text-danger">
              {item ? message(item) : create.error.message}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              {tc("cancel")}
            </Button>
            <Button type="submit" disabled={!chosen || create.isPending}>
              {t("create.submit")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
