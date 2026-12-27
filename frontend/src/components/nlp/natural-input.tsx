"use client";

import { Check, PencilLine, Sparkles, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";
import { toast } from "sonner";

import type {
  Day,
  DaySlot,
  NlpDecision,
  NlpQuestion,
  ScenarioChange,
  TimeGrid,
} from "@/api/client";
import { useInterpret, useInterpretation, useNlpDecisions } from "@/api/queries";
import { hhmm, SlotGrid, type SlotState } from "@/components/slot-grid";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { directionOf, localeOf } from "@/i18n/config";
import { useErrorText } from "@/lib/use-error-text";
import { cn } from "@/lib/utils";

const ALL_DAYS: Day[] = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"];
const WHOLE = "whole";

/** What the card needs to show changes by name, with the exact periods. */
export interface NlpContext {
  grid: TimeGrid;
  teacherName: (id: string) => string;
  roomName: (id: string) => string;
  rooms: readonly { id: string; name?: string | null }[];
}

type Target = "scenario" | "unavailability";

/** Expand whole days: a slot per period, as the grid shows them. */
export function periodsOf(slots: readonly DaySlot[], grid: TimeGrid) {
  return slots.flatMap((s) =>
    s.period === null || s.period === undefined
      ? grid.periods.map((_, period) => ({ day: s.day, period }))
      : [{ day: s.day, period: s.period }],
  );
}

/** A change in words with the exact times: "lundi 08:30–10:00, 10:15–11:45". */
export function useNlpChangeText(context: NlpContext) {
  const t = useTranslations("nlp");
  const kinds = useTranslations("scenarios.kinds");
  const days = useTranslations("days");
  const weights = useTranslations("settings");
  // In Arabic, a Latin name and "13:00–14:30" are isolated, or the bidi order scrambles them.
  const rtl = directionOf(localeOf(useLocale())) === "rtl";
  const name = (s: string) => (rtl ? `\u2068${s}\u2069` : s);
  const ltr = (s: string) => (rtl ? `\u2066${s}\u2069` : s);
  const time = (period: number) => {
    const p = context.grid.periods[period];
    return ltr(p ? t("time", { start: hhmm(p.start), end: hhmm(p.end) }) : String(period + 1));
  };
  const slots = (list: readonly DaySlot[]) => {
    const byDay = new Map<Day, (number | null)[]>();
    for (const s of list) byDay.set(s.day, [...(byDay.get(s.day) ?? []), s.period ?? null]);
    return [...byDay.entries()]
      .map(([day, periods]) =>
        periods.includes(null)
          ? kinds("wholeDay", { day: days(day) })
          : t("dayTimes", {
              day: days(day),
              times: [...(periods as number[])]
                .sort((a, b) => a - b)
                .map(time)
                .join(t("timeSeparator")),
            }),
      )
      .join(t("daySeparator"));
  };
  return (change: ScenarioChange): string => {
    switch (change.type) {
      case "teacher_unavailable":
      case "teacher_avoid":
        return kinds(change.type, {
          id: name(context.teacherName(change.teacher_id)),
          slots: slots(change.slots),
        });
      case "close_slot":
      case "open_slot":
        return kinds(change.type, { slot: slots([change.slot]) });
      case "remove_room":
        return kinds("remove_room", { id: name(context.roomName(change.room_id)) });
      case "set_weight":
        return kinds("set_weight", { criterion: weights(change.criterion), value: change.value });
      default:
        return change.label ?? change.type;
    }
  };
}

/**
 * A constraint typed in one sentence (French, Arabic, darija), read by the server: the rules
 * at once, a language model in a job. What it understood comes back as changes to confirm
 * one by one (accept, correct, refuse) and questions; nothing is saved before "Enregistrer".
 */
export function NaturalInput({
  establishmentId: e,
  target,
  termId,
  scenarioId,
  context,
  onApply,
  onOpenForm,
}: {
  establishmentId: string;
  target: Target;
  termId?: string;
  scenarioId?: string;
  context: NlpContext;
  /** Saves the accepted changes (the scenario's PATCH, the teachers' PATCH...). */
  onApply: (changes: ScenarioChange[]) => Promise<unknown>;
  /** Opens the page's form (a teacher's, when the sentence named one): what a sentence
   * cannot say yet, such as a precise date, is entered there as the typical week. */
  onOpenForm?: (teacherId: string | undefined) => void;
}) {
  const t = useTranslations("nlp");
  const id = useId();
  const { message } = useErrorText();
  const [sentence, setSentence] = useState("");
  const [current, setCurrent] = useState<string | null>(null);
  const interpret = useInterpret(e);
  const interpretation = useInterpretation(e, current);
  const data = interpretation.data;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const text = sentence.trim();
    if (!text) return;
    interpret.mutate(
      { sentence: text, target, term_id: termId ?? null, scenario_id: scenarioId ?? null },
      { onSuccess: (read) => setCurrent(read.id) },
    );
  };
  const reset = () => {
    setSentence("");
    setCurrent(null);
  };
  const item = interpret.error?.problem.errors[0];

  return (
    <section
      aria-labelledby={`${id}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-4"
    >
      <h3 id={`${id}-title`} className="flex items-center gap-2 font-semibold">
        <Sparkles aria-hidden="true" className="size-4" />
        {t("title")}
      </h3>
      <form onSubmit={submit} className="flex flex-col gap-2">
        <Label htmlFor={`${id}-sentence`}>{t("label")}</Label>
        <Textarea
          id={`${id}-sentence`}
          dir="auto"
          rows={2}
          maxLength={500}
          value={sentence}
          placeholder={t(target === "scenario" ? "placeholderScenario" : "placeholderTeachers")}
          aria-describedby={`${id}-hint`}
          onChange={(event) => setSentence(event.target.value)}
        />
        <p id={`${id}-hint`} className="text-[13px] text-muted-foreground">
          {t("hint")}
        </p>
        <div>
          <Button type="submit" disabled={!sentence.trim() || interpret.isPending}>
            {t("read")}
          </Button>
        </div>
      </form>
      {interpret.error && (
        <p role="alert" className="text-[13px] text-danger">
          {item ? message(item) : interpret.error.problem.detail}
        </p>
      )}
      <div role="status" aria-live="polite">
        {data && (data.status === "queued" || data.status === "running") && (
          <p className="text-[13px] text-muted-foreground">{t("reading")}</p>
        )}
        {data?.status === "failed" && data.error && (
          <p className="text-[13px]">{t(`errors.${data.error}`)}</p>
        )}
      </div>
      {data?.status === "succeeded" && data.result && (
        <ConfirmationCard
          key={data.id}
          establishmentId={e}
          interpretationId={data.id}
          provider={data.provider}
          changes={data.result.changes}
          questions={data.result.questions}
          context={context}
          target={target}
          onApply={onApply}
          onOpenForm={onOpenForm}
          onDone={reset}
        />
      )}
    </section>
  );
}

function ConfirmationCard({
  establishmentId: e,
  interpretationId,
  provider,
  changes,
  questions,
  context,
  target,
  onApply,
  onOpenForm,
  onDone,
}: {
  establishmentId: string;
  interpretationId: string;
  provider: string | null;
  changes: ScenarioChange[];
  questions: NlpQuestion[];
  context: NlpContext;
  target: Target;
  onApply: (changes: ScenarioChange[]) => Promise<unknown>;
  onOpenForm?: (teacherId: string | undefined) => void;
  onDone: () => void;
}) {
  const t = useTranslations("nlp");
  const id = useId();
  const text = useNlpChangeText(context);
  const decide = useNlpDecisions(e);
  const [decisions, setDecisions] = useState<(NlpDecision | null)[]>(() => changes.map(() => null));
  const [edited, setEdited] = useState<ScenarioChange[]>(changes);
  const [correcting, setCorrecting] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const set = (index: number, decision: NlpDecision) =>
    setDecisions((current) => current.map((d, i) => (i === index ? decision : d)));
  const kept = edited.filter((_, i) => decisions[i] === "accepted" || decisions[i] === "corrected");
  const left = decisions.filter((d) => d === null).length;

  const apply = async () => {
    setSaving(true);
    try {
      if (kept.length > 0) await onApply(kept);
      if (changes.length > 0) {
        await decide.mutateAsync({
          id: interpretationId,
          decisions: decisions.map((d) => d ?? "refused"),
        });
      }
      toast.success(t("applied", { count: kept.length }));
      onDone();
    } finally {
      setSaving(false);
    }
  };

  const question = (q: NlpQuestion) =>
    t(`questions.${q.code}`, {
      about: q.about ?? "",
      candidates: (q.candidates ?? [])
        .map((c) => (c.kind === "teacher" ? context.teacherName(c.id) : context.roomName(c.id)))
        .join(", "),
    });

  return (
    <div
      role="region"
      aria-labelledby={`${id}-title`}
      className="flex flex-col gap-3 rounded-md bg-surface p-3"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h4 id={`${id}-title`} className="font-semibold">
          {t("understood")}
        </h4>
        {provider && (
          <span className="text-[12px] text-muted-foreground">
            {t(`by.${provider as "rules"}`)}
          </span>
        )}
      </div>
      {questions.length > 0 && (
        <ul className="flex list-disc flex-col gap-1 ps-5 text-[13px]">
          {questions.map((q, i) => {
            const teacher = q.candidates?.find((c) => c.kind === "teacher")?.id;
            // The teachers' page opens a teacher's form: one must be named.
            const form =
              q.code === "one_off_date" && onOpenForm && (target === "scenario" || teacher);
            return (
              <li key={i}>
                <bdi>{question(q)}</bdi>
                {form && (
                  <Button
                    variant="link"
                    size="sm"
                    className="h-auto px-1 py-0"
                    onClick={() => onOpenForm(teacher)}
                  >
                    {t("openForm")}
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {edited.length > 0 && (
        <ol className="flex flex-col gap-2" aria-label={t("understood")}>
          {edited.map((change, index) => {
            const decision = decisions[index];
            const words = text(change);
            return (
              <li
                key={index}
                data-decision={decision ?? "none"}
                className={cn(
                  "flex flex-col gap-2 rounded-md border border-border bg-background p-2",
                  decision === "refused" && "opacity-60",
                )}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex flex-col">
                    <bdi className={cn(decision === "refused" && "line-through")}>{words}</bdi>
                    {decision && (
                      <span className="text-[12px] text-muted-foreground">{t(decision)}</span>
                    )}
                  </span>
                  <span className="flex flex-wrap gap-1">
                    <Button
                      size="sm"
                      variant={decision === "accepted" ? "default" : "outline"}
                      aria-pressed={decision === "accepted"}
                      aria-label={t("decisionOf", { decision: t("accept"), change: words })}
                      onClick={() => {
                        setEdited((list) => list.map((c, i) => (i === index ? changes[i]! : c)));
                        set(index, "accepted");
                      }}
                    >
                      <Check aria-hidden="true" />
                      {t("accept")}
                    </Button>
                    <Button
                      size="sm"
                      variant={decision === "corrected" ? "default" : "outline"}
                      aria-pressed={decision === "corrected"}
                      aria-label={t("decisionOf", { decision: t("correct"), change: words })}
                      onClick={() => setCorrecting(index)}
                    >
                      <PencilLine aria-hidden="true" />
                      {t("correct")}
                    </Button>
                    <Button
                      size="sm"
                      variant={decision === "refused" ? "default" : "outline"}
                      aria-pressed={decision === "refused"}
                      aria-label={t("decisionOf", { decision: t("refuse"), change: words })}
                      onClick={() => set(index, "refused")}
                    >
                      <X aria-hidden="true" />
                      {t("refuse")}
                    </Button>
                  </span>
                </div>
                {correcting === index && (
                  <Correction
                    change={change}
                    context={context}
                    target={target}
                    onCancel={() => setCorrecting(null)}
                    onSave={(next) => {
                      setEdited((list) => list.map((c, i) => (i === index ? next : c)));
                      set(index, "corrected");
                      setCorrecting(null);
                    }}
                  />
                )}
              </li>
            );
          })}
        </ol>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={() => void apply()} disabled={left > 0 || saving || correcting !== null}>
          {changes.length === 0 ? t("clear") : t("apply", { count: kept.length })}
        </Button>
        {left > 0 && (
          <span className="text-[13px] text-muted-foreground">
            {t("pendingDecisions", { count: left })}
          </span>
        )}
      </div>
    </div>
  );
}

/** The change edited before it is kept: slots on the grid, a day and period, a room... */
function Correction({
  change,
  context,
  target,
  onSave,
  onCancel,
}: {
  change: ScenarioChange;
  context: NlpContext;
  target: Target;
  onSave: (change: ScenarioChange) => void;
  onCancel: () => void;
}) {
  const t = useTranslations("nlp");
  const form = useTranslations("scenarios.form");
  const days = useTranslations("days");
  const id = useId();
  const [next, setNext] = useState<ScenarioChange>(change);
  void target;

  const footer = (valid: boolean) => (
    <div className="flex gap-2">
      <Button size="sm" disabled={!valid} onClick={() => onSave(next)}>
        {t("saveCorrection")}
      </Button>
      <Button size="sm" variant="ghost" onClick={onCancel}>
        {t("cancelCorrection")}
      </Button>
    </div>
  );
  const choice = (
    name: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    options: { value: string; label: string }[],
  ) => (
    <div className="flex flex-col gap-1.5">
      <Label id={`${id}-${name}`}>{label}</Label>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger aria-labelledby={`${id}-${name}`} className="min-w-40">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {options.map((o) => (
            <SelectItem key={o.value} value={o.value}>
              {o.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );

  switch (next.type) {
    case "teacher_unavailable":
    case "teacher_avoid": {
      const state: SlotState = next.type === "teacher_avoid" ? "avoid" : "unavailable";
      const value = { [state]: periodsOf(next.slots, context.grid) };
      return (
        <div className="flex flex-col gap-2">
          <p id={`${id}-slots`} className="text-[13px] font-medium">
            {t("correctSlots", { name: context.teacherName(next.teacher_id) })}
          </p>
          <SlotGrid
            grid={context.grid}
            states={[state]}
            value={value}
            labelledBy={`${id}-slots`}
            onChange={(v) => setNext({ ...next, slots: v[state] ?? [] })}
          />
          {footer(next.slots.length > 0)}
        </div>
      );
    }
    case "close_slot":
    case "open_slot": {
      const dayOptions = next.type === "open_slot" ? ALL_DAYS : context.grid.days;
      const period = next.slot.period ?? null;
      return (
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap gap-3">
            {choice(
              "day",
              form("day"),
              next.slot.day,
              (day) => setNext({ ...next, slot: { ...next.slot, day: day as Day } }),
              dayOptions.map((d) => ({ value: d, label: days(d) })),
            )}
            {choice(
              "period",
              form("period"),
              period === null ? WHOLE : String(period),
              (p) =>
                setNext({
                  ...next,
                  slot: { ...next.slot, period: p === WHOLE ? null : Number(p) },
                }),
              [
                { value: WHOLE, label: form("wholeDay") },
                ...context.grid.periods.map((p, i) => ({
                  value: String(i),
                  label: t("time", { start: hhmm(p.start), end: hhmm(p.end) }),
                })),
              ],
            )}
          </div>
          {footer(true)}
        </div>
      );
    }
    case "remove_room":
      return (
        <div className="flex flex-col gap-2">
          {choice(
            "room",
            form("room"),
            next.room_id,
            (room_id) => setNext({ ...next, room_id }),
            context.rooms.map((r) => ({ value: r.id, label: r.name || r.id })),
          )}
          {footer(true)}
        </div>
      );
    case "set_weight": {
      const valid = Number.isInteger(next.value) && next.value >= 0 && next.value <= 1000;
      return (
        <div className="flex flex-col gap-2">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={`${id}-value`}>{form("value")}</Label>
            <Input
              id={`${id}-value`}
              inputMode="numeric"
              value={String(next.value)}
              onChange={(event) =>
                setNext({
                  ...next,
                  value: /^\d+$/.test(event.target.value) ? Number(event.target.value) : -1,
                })
              }
            />
          </div>
          {footer(valid)}
        </div>
      );
    }
    default:
      return footer(true);
  }
}
