"use client";

import { useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";

import { ApiProblem, type Term } from "@/api/client";
import { useCreateTerm } from "@/api/queries";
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
import { useErrorText } from "@/lib/use-error-text";

/** A new term: its label (in the user's language) and, optionally, its first day. */
export function NewTermDialog({
  establishmentId,
  open,
  onOpenChange,
  onCreated,
}: {
  establishmentId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (term: Term) => void;
}) {
  const t = useTranslations("versions.term");
  const tc = useTranslations("common");
  const { message } = useErrorText();
  const create = useCreateTerm(establishmentId);
  const [label, setLabel] = useState("");
  const [startsOn, setStartsOn] = useState("");
  const labelId = useId();
  const startId = useId();
  const item = create.error instanceof ApiProblem ? create.error.problem.errors[0] : undefined;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate(
      { label, starts_on: startsOn || null, holiday_weeks: [] },
      {
        onSuccess: (term) => {
          setLabel("");
          setStartsOn("");
          onOpenChange(false);
          onCreated(term);
        },
      },
    );
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <form onSubmit={submit} className="flex flex-col gap-5">
          <DialogHeader>
            <DialogTitle>{t("new")}</DialogTitle>
            <DialogDescription className="sr-only">{t("new")}</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-2">
            <Label htmlFor={labelId}>{t("labelField")}</Label>
            <Input
              id={labelId}
              value={label}
              placeholder={t("placeholder")}
              onChange={(event) => setLabel(event.target.value)}
              required
              maxLength={200}
            />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor={startId}>{t("startsOn")}</Label>
            <Input
              id={startId}
              type="date"
              value={startsOn}
              onChange={(event) => setStartsOn(event.target.value)}
            />
          </div>
          {create.error && (
            <p role="alert" className="text-[13px] text-danger">
              {item ? message(item) : create.error.message}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              {tc("cancel")}
            </Button>
            <Button type="submit" disabled={create.isPending || label.trim() === ""}>
              {t("create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
