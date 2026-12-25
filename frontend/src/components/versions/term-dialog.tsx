"use client";

import { X } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { ApiProblem, type Term } from "@/api/client";
import { useCreateTerm, useUpdateTerm } from "@/api/queries";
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
import { addWeek } from "@/lib/term-weeks";
import { useErrorText } from "@/lib/use-error-text";

/**
 * A term: its label (in the user's language), its first and last days and its holiday
 * weeks (they do not count in the A/B cycle). New, or an existing one (`term`).
 */
export function TermDialog({
  establishmentId,
  term,
  open,
  onOpenChange,
  onSaved,
}: {
  establishmentId: string;
  term?: Term;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved?: (term: Term) => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        {open && (
          <TermForm
            establishmentId={establishmentId}
            term={term}
            onClose={() => onOpenChange(false)}
            onSaved={onSaved}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}

function TermForm({
  establishmentId,
  term,
  onClose,
  onSaved,
}: {
  establishmentId: string;
  term?: Term;
  onClose: () => void;
  onSaved?: (term: Term) => void;
}) {
  const t = useTranslations("versions.term");
  const tc = useTranslations("common");
  const format = useFormatter();
  const { message } = useErrorText();
  const create = useCreateTerm(establishmentId);
  const update = useUpdateTerm(establishmentId);
  const saving = term ? update : create;
  const [label, setLabel] = useState(term?.label ?? "");
  const [startsOn, setStartsOn] = useState(term?.starts_on ?? "");
  const [endsOn, setEndsOn] = useState(term?.ends_on ?? "");
  const [holidays, setHolidays] = useState<string[]>(term?.holiday_weeks ?? []);
  const [holiday, setHoliday] = useState("");
  const ids = { label: useId(), start: useId(), end: useId(), holiday: useId() };
  const error = saving.error;
  const items = error instanceof ApiProblem ? error.problem.errors : [];
  const weekLabel = (iso: string) =>
    format.dateTime(new Date(`${iso}T12:00:00`), {
      day: "numeric",
      month: "long",
      year: "numeric",
    });

  const done = (saved: Term) => {
    onClose();
    if (term) toast.success(t("saved"));
    onSaved?.(saved);
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const body = {
      label,
      starts_on: startsOn || null,
      ends_on: endsOn || null,
      holiday_weeks: holidays,
    };
    if (term) update.mutate({ id: term.id, body }, { onSuccess: done });
    else create.mutate(body, { onSuccess: done });
  };

  const add = () => {
    if (!holiday) return;
    setHolidays((weeks) => addWeek(weeks, holiday));
    setHoliday("");
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>{term ? t("editTitle", { label: term.label }) : t("new")}</DialogTitle>
        <DialogDescription className="sr-only">{term ? t("edit") : t("new")}</DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-2">
        <Label htmlFor={ids.label}>{t("labelField")}</Label>
        <Input
          id={ids.label}
          value={label}
          placeholder={t("placeholder")}
          onChange={(event) => setLabel(event.target.value)}
          required
          maxLength={200}
        />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex flex-col gap-2">
          <Label htmlFor={ids.start}>{t("startsOn")}</Label>
          <Input
            id={ids.start}
            type="date"
            value={startsOn}
            onChange={(event) => setStartsOn(event.target.value)}
          />
        </div>
        <div className="flex flex-col gap-2">
          <Label htmlFor={ids.end}>{t("endsOn")}</Label>
          <Input
            id={ids.end}
            type="date"
            value={endsOn}
            min={startsOn || undefined}
            onChange={(event) => setEndsOn(event.target.value)}
          />
        </div>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t("holidays")}</legend>
        <p className="text-[13px] text-muted-foreground">{t("holidaysHint")}</p>
        <div className="flex gap-2">
          <Input
            id={ids.holiday}
            type="date"
            aria-label={t("holidays")}
            value={holiday}
            min={startsOn || undefined}
            max={endsOn || undefined}
            onChange={(event) => setHoliday(event.target.value)}
          />
          <Button type="button" variant="outline" onClick={add} disabled={!holiday}>
            {t("addHoliday")}
          </Button>
        </div>
        {holidays.length === 0 ? (
          <p className="text-[13px] text-muted-foreground">{t("noHoliday")}</p>
        ) : (
          <ul className="flex flex-wrap gap-2" aria-label={t("holidays")}>
            {holidays.map((monday) => (
              <li
                key={monday}
                data-holiday={monday}
                className="flex items-center gap-1 rounded-full bg-surface-2 py-1 ps-3 pe-1 text-[13px]"
              >
                {t("holidayWeek", { date: weekLabel(monday) })}
                <button
                  type="button"
                  aria-label={t("removeHoliday", { date: weekLabel(monday) })}
                  onClick={() => setHolidays((weeks) => weeks.filter((w) => w !== monday))}
                  className="rounded-full p-1 hover:bg-surface"
                >
                  <X className="size-3.5" aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </fieldset>
      {error && (
        <div role="alert" className="text-[13px] text-danger">
          {items.length > 0
            ? items.map((item, i) => <p key={i}>{message(item)}</p>)
            : error.message}
        </div>
      )}
      <DialogFooter>
        <Button type="button" variant="ghost" onClick={onClose}>
          {tc("cancel")}
        </Button>
        <Button type="submit" disabled={saving.isPending || label.trim() === ""}>
          {term ? t("save") : t("create")}
        </Button>
      </DialogFooter>
    </form>
  );
}
