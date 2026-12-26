"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Download, Upload } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { toast } from "sonner";

import type { ApiProblem, ErrorItem, SessionRoomKinds, Weights } from "@/api/client";
import { establishments, instance, settings } from "@/api/endpoints";
import {
  keys,
  useEstablishment,
  useGrid,
  useRole,
  useInvalidateEstablishment,
  useSemester,
  useSessionRoomKinds,
  useWeights,
} from "@/api/queries";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DEFAULT_RHYTHMS } from "@/lib/rhythm";
import { useErrorText } from "@/lib/use-error-text";

import { BrandingPanel } from "./branding-panel";
import { ExcelImport } from "./excel-import";
import { GroupAliasesPanel } from "./group-aliases-panel";
import { NlpPanel } from "./nlp-panel";
import { PublicLinkPanel } from "./public-link-panel";
import { GridEditor } from "./grid-editor";
import { ReplaceDialog, useInstanceImport } from "./instance-import";
import { SemesterForm } from "./semester-form";

function Panel({ children }: { children: ReactNode }) {
  return <section className="rounded-xl border border-border bg-surface p-6">{children}</section>;
}

export function SettingsScreen({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("settings");
  const role = useRole(e);
  if (role === null) return <LoadingState />;
  if (role !== "admin") return <EmptyState message={t("adminOnly")} />;
  return <AdminSettings establishmentId={e} />;
}

function AdminSettings({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("settings");
  const grid = useGrid(e);
  const weights = useWeights(e);
  const sessionKinds = useSessionRoomKinds(e);
  const semester = useSemester(e);

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <h1 id="page-title" className="text-[28px] font-bold">
        {t("title")}
      </h1>
      <Panel>
        <EstablishmentForm establishmentId={e} />
      </Panel>
      <Panel>
        <PublicLinkPanel establishmentId={e} />
      </Panel>
      <Panel>
        <BrandingPanel establishmentId={e} />
      </Panel>
      <Panel>
        <NlpPanel establishmentId={e} />
      </Panel>
      <Panel>
        {grid.isPending ? (
          <LoadingState />
        ) : grid.isError ? (
          <ErrorState error={grid.error} onRetry={() => void grid.refetch()} />
        ) : (
          // Remount after an import or a save, so the form shows the stored grid.
          <GridEditor key={JSON.stringify(grid.data)} establishmentId={e} grid={grid.data} />
        )}
      </Panel>
      <Panel>
        {weights.isPending ? (
          <LoadingState />
        ) : weights.isError ? (
          <ErrorState error={weights.error} onRetry={() => void weights.refetch()} />
        ) : (
          <WeightsForm
            key={JSON.stringify(weights.data)}
            establishmentId={e}
            weights={weights.data}
          />
        )}
      </Panel>
      <Panel>
        {sessionKinds.isPending ? (
          <LoadingState />
        ) : sessionKinds.isError ? (
          <ErrorState error={sessionKinds.error} onRetry={() => void sessionKinds.refetch()} />
        ) : (
          <SessionKindsForm
            key={JSON.stringify(sessionKinds.data)}
            establishmentId={e}
            kinds={sessionKinds.data}
          />
        )}
      </Panel>
      <Panel>
        {semester.isPending ? (
          <LoadingState />
        ) : semester.isError ? (
          <ErrorState error={semester.error} onRetry={() => void semester.refetch()} />
        ) : (
          <SemesterForm
            key={JSON.stringify(semester.data)}
            establishmentId={e}
            semester={semester.data}
            defaults={DEFAULT_RHYTHMS}
          />
        )}
      </Panel>
      <Panel>
        <ExcelImport establishmentId={e} />
      </Panel>
      <Panel>
        <GroupAliasesPanel establishmentId={e} />
      </Panel>
      <Panel>
        <Exchange establishmentId={e} />
      </Panel>
    </div>
  );
}

function EstablishmentForm({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("settings");
  const th = useTranslations("home");
  const tc = useTranslations("common");
  const text = useErrorText();
  const id = useId();
  const client = useQueryClient();
  const establishment = useEstablishment(e);
  const [name, setName] = useState<string | null>(null);
  const save = useMutation<unknown, ApiProblem, string>({
    mutationFn: (value) => establishments.update(e, { name: value }),
    onSuccess: async () => {
      toast.success(tc("saved"));
      setName(null);
      await client.invalidateQueries({ queryKey: keys.establishments });
      await client.invalidateQueries({ queryKey: keys.establishment(e) });
    },
  });
  const error = save.error?.problem.errors[0];
  const value = name ?? establishment.data?.name ?? "";

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(value);
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <h2 className="text-[20px] font-bold">{t("establishment")}</h2>
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex min-w-64 flex-1 flex-col gap-1.5">
          <Label htmlFor={id}>{th("name")}</Label>
          <Input
            id={id}
            value={value}
            onChange={(ev) => setName(ev.target.value)}
            required
            maxLength={200}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? `${id}-error` : undefined}
          />
          {error && (
            <p id={`${id}-error`} className="text-[13px] text-danger">
              {text.message(error)}
            </p>
          )}
        </div>
        <Button type="submit" disabled={save.isPending}>
          {tc("save")}
        </Button>
      </div>
    </form>
  );
}

const WEIGHT_KEYS = [
  "group_gap",
  "teacher_gap",
  "teacher_day",
  "teacher_avoid",
  "lesson_spread",
  "late_slot",
  "saturday",
] as const;

const SESSION_KINDS = ["C", "TD", "TP", "CI"] as const;

/** Default room kind of each session kind (used when neither the lesson nor its subject
 * names one). */
function SessionKindsForm({
  establishmentId: e,
  kinds,
}: {
  establishmentId: string;
  kinds: SessionRoomKinds;
}) {
  const t = useTranslations("settings");
  const tk = useTranslations("sessionKinds");
  const tc = useTranslations("common");
  const text = useErrorText();
  const formId = useId();
  const invalidate = useInvalidateEstablishment(e);
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(SESSION_KINDS.map((k) => [k, kinds[k] ?? ""])),
  );
  const save = useMutation<SessionRoomKinds, ApiProblem, SessionRoomKinds>({
    mutationFn: (body) => settings.putSessionRoomKinds(e, body),
    onSuccess: async () => {
      toast.success(tc("saved"));
      await invalidate();
    },
  });
  const errorsOf = (key: string) =>
    (save.error?.problem.errors ?? []).filter((item) => item.loc?.includes(key));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(
      Object.fromEntries(SESSION_KINDS.map((k) => [k, values[k]!.trim()])) as SessionRoomKinds,
    );
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div>
        <h2 className="text-[20px] font-bold">{t("sessionKinds")}</h2>
        <p className="text-[13px] text-muted-foreground">{t("sessionKindsIntro")}</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {SESSION_KINDS.map((key) => {
          const id = `${formId}-${key}`;
          const errors = errorsOf(key);
          return (
            <div
              key={key}
              className="flex items-center justify-between gap-3 rounded-md bg-background p-3"
            >
              <Label htmlFor={id} className="flex-1">
                {tk(key)}
              </Label>
              <div className="flex flex-col items-end gap-1">
                <Input
                  id={id}
                  required
                  pattern="[a-z0-9_]+"
                  maxLength={64}
                  value={values[key]}
                  onChange={(ev) => setValues((v) => ({ ...v, [key]: ev.target.value }))}
                  className="w-40"
                  dir="ltr"
                  aria-invalid={errors.length ? true : undefined}
                  aria-describedby={errors.length ? `${id}-error` : undefined}
                />
                {errors.length > 0 && (
                  <p id={`${id}-error`} className="text-[13px] text-danger">
                    {text.message(errors[0]!)}
                  </p>
                )}
              </div>
            </div>
          );
        })}
      </div>
      <Button type="submit" disabled={save.isPending} className="self-start">
        {tc("save")}
      </Button>
    </form>
  );
}

function WeightsForm({
  establishmentId: e,
  weights,
}: {
  establishmentId: string;
  weights: Weights;
}) {
  const t = useTranslations("settings");
  const tc = useTranslations("common");
  const text = useErrorText();
  const formId = useId();
  const invalidate = useInvalidateEstablishment(e);
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(WEIGHT_KEYS.map((k) => [k, String(weights[k] ?? 0)])),
  );
  const save = useMutation<Weights, ApiProblem, Weights>({
    mutationFn: (body) => settings.putWeights(e, body),
    onSuccess: async () => {
      toast.success(tc("saved"));
      await invalidate();
    },
  });
  const errorsOf = (key: string) =>
    (save.error?.problem.errors ?? []).filter((item) => item.loc?.includes(key));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(Object.fromEntries(WEIGHT_KEYS.map((k) => [k, Number(values[k])])) as Weights);
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div>
        <h2 className="text-[20px] font-bold">{t("weights")}</h2>
        <p className="text-[13px] text-muted-foreground">{t("weightsIntro")}</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {WEIGHT_KEYS.map((key) => {
          const id = `${formId}-${key}`;
          const errors = errorsOf(key);
          return (
            <div
              key={key}
              className="flex items-center justify-between gap-3 rounded-md bg-background p-3"
            >
              <Label htmlFor={id} className="flex-1">
                {t(key)}
              </Label>
              <div className="flex flex-col items-end gap-1">
                <Input
                  id={id}
                  type="number"
                  min={0}
                  step={1}
                  required
                  value={values[key]}
                  onChange={(ev) => setValues((v) => ({ ...v, [key]: ev.target.value }))}
                  className="w-24 text-end"
                  aria-invalid={errors.length ? true : undefined}
                  aria-describedby={errors.length ? `${id}-error` : undefined}
                />
                {errors.length > 0 && (
                  <p id={`${id}-error`} className="text-[13px] text-danger">
                    {text.message(errors[0]!)}
                  </p>
                )}
              </div>
            </div>
          );
        })}
      </div>
      <Button type="submit" disabled={save.isPending} className="self-start">
        {tc("save")}
      </Button>
    </form>
  );
}

function Exchange({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("settings");
  const tc = useTranslations("common");
  const te = useTranslations("errors");
  const text = useErrorText();
  const fileId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [problems, setProblems] = useState<{ title: string; items: ErrorItem[] } | null>(null);
  const [reading, setReading] = useState(false);
  const clearFile = () => {
    if (input.current) input.current.value = "";
  };
  const {
    send,
    busy: writing,
    dialog,
  } = useInstanceImport(e, {
    onDone: () => {
      setProblems(null);
      clearFile();
    },
    onError: (problem) =>
      setProblems({
        title: problem.problem?.detail ?? te("generic"),
        items: problem.problem?.errors ?? [],
      }),
  });
  const busy = reading || writing;

  const importFile = async (file: File) => {
    setReading(true);
    setProblems(null);
    try {
      let doc: unknown;
      try {
        doc = JSON.parse(await file.text());
      } catch {
        setProblems({ title: t("importNotJson"), items: [] });
        return;
      }
      if (typeof doc !== "object" || doc === null || Array.isArray(doc)) {
        setProblems({ title: t("importInvalid"), items: [] });
        return;
      }
      // Check the whole document first: nothing is written if it is not a valid Instance.
      const report = await instance.validate(e, doc as Record<string, unknown>);
      if (!report.valid) {
        setProblems({ title: t("importInvalid"), items: report.errors ?? [] });
        return;
      }
      await send(doc as Record<string, unknown>, false);
    } catch (error) {
      setProblems({ title: (error as ApiProblem).problem?.detail ?? te("generic"), items: [] });
    } finally {
      setReading(false);
    }
  };

  const exportFile = async () => {
    const data = await instance.export(e);
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = `${e}.json`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 className="text-[20px] font-bold">{t("exchange")}</h2>
        <p className="text-[13px] text-muted-foreground">{t("exchangeIntro")}</p>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={fileId}>{t("importFile")}</Label>
          <Input
            ref={input}
            id={fileId}
            type="file"
            accept="application/json,.json"
            disabled={busy}
            onChange={(ev) => {
              const file = ev.target.files?.[0];
              if (file) void importFile(file);
            }}
            className="h-auto py-2"
          />
        </div>
        <Button type="button" variant="outline" onClick={() => void exportFile()}>
          <Download aria-hidden="true" />
          {t("export")}
        </Button>
      </div>
      <p className="sr-only" aria-live="polite">
        {busy ? tc("loading") : ""}
      </p>
      {problems && (
        <div
          role="alert"
          className="flex flex-col gap-2 rounded-md border border-danger bg-danger/15 p-3"
        >
          <p className="flex items-center gap-2 font-semibold">
            <Upload className="size-4" aria-hidden="true" />
            {problems.title}
          </p>
          {problems.items.length > 0 && (
            <ul className="flex flex-col gap-1 text-[13px]">
              {problems.items.map((item, i) => {
                const field = text.field(item);
                const message = field
                  ? te("fieldMessage", { field, message: text.message(item) })
                  : text.message(item);
                return (
                  <li key={i}>
                    <span className="label-caps me-2">{text.where(item)}</span>
                    {message}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}

      <ReplaceDialog
        open={dialog.open}
        onCancel={() => {
          dialog.onCancel();
          clearFile();
        }}
        onConfirm={dialog.onConfirm}
      />
    </div>
  );
}
