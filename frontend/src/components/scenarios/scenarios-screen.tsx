"use client";

import { FilePlus2, Play, Plus, Trash2, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  useDeferredValue,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import {
  ApiProblem,
  type Scenario,
  type ScenarioChange,
  type ScenarioDetail,
  type Version,
} from "@/api/client";
import {
  scenarioComparisonQuery,
  scenarioQuery,
  scenariosQuery,
  termsQuery,
  useCanEdit,
  useCreateScenario,
  useCreateVersion,
  useDeleteScenario,
  useScenario,
  useScenarioComparison,
  useScenarios,
  useSolveDurations,
  useSolveScenario,
  useTerms,
  useUpdateScenario,
  useVersionInstance,
  useVersions,
  versionInstanceQuery,
} from "@/api/queries";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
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
import { TermBar } from "@/components/versions/versions-screen";
import { routes } from "@/lib/routes";
import { displayStatus } from "@/lib/runs";
import { namesOf } from "@/lib/timetable";
import { NaturalInput } from "@/components/nlp/natural-input";
import { useErrorText } from "@/lib/use-error-text";
import { cn } from "@/lib/utils";

import { ChangeForm } from "./change-form";
import { useChangeText } from "./change-text";
import { ComparisonTable } from "./comparison";
import { DiagnosisBox } from "./diagnosis-box";

const POLL_MS = 2000;

/** A solve still queued or running: the scenario and its comparison are polled. */
export function solving(scenario: Pick<Scenario, "latest_run"> | undefined) {
  const status = scenario?.latest_run?.job_status;
  return status === "queued" || status === "running";
}

/**
 * The what-if scenarios of a term (`?term=`, `?scenario=`): a frozen copy of a version with
 * named changes, solved against its control and compared. Admins create, change and solve;
 * readers read. A scenario with a timetable becomes a draft through the versions flow.
 */
export function ScenariosScreen({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("scenarios");
  const canEdit = useCanEdit(e);
  const terms = useTerms(e);
  const search = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  useReadAhead(e, search.get("term"), search.get("scenario"));
  const termId = search.get("term") ?? terms.data?.[0]?.id ?? null;
  const list = useScenarios(e, termId);
  const selected = search.get("scenario") ?? list.data?.[0]?.id ?? null;
  const [creating, setCreating] = useState(false);

  const go = (patch: Record<string, string | null>) => {
    const params = new URLSearchParams(search);
    for (const [key, value] of Object.entries(patch)) {
      if (value === null) params.delete(key);
      else params.set(key, value);
    }
    router.replace(`${pathname}?${params.toString()}`, { scroll: false });
  };
  const failed = terms.error ?? list.error;

  return (
    <section aria-labelledby="page-title" className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex max-w-2xl flex-col gap-2">
          <h1 id="page-title" className="text-[28px] font-bold">
            {t("title")}
          </h1>
          <p className="text-muted-foreground">{t("intro")}</p>
        </div>
        {canEdit && termId && (
          <Button onClick={() => setCreating(true)}>
            <Plus aria-hidden="true" />
            {t("create.button")}
          </Button>
        )}
      </div>

      {failed ? (
        <ErrorState
          error={failed}
          onRetry={() => void Promise.all([terms.refetch(), list.refetch()])}
        />
      ) : !terms.data ? (
        <LoadingState label={t("loading")} />
      ) : terms.data.length === 0 || !termId ? (
        <EmptyState message={t("noTerm")} />
      ) : (
        <>
          <TermBar
            terms={terms.data}
            termId={termId}
            onChoose={(id) => go({ term: id, scenario: null })}
          />
          {!list.data ? (
            <LoadingState label={t("loading")} />
          ) : list.data.length === 0 ? (
            <EmptyState message={t(canEdit ? "none" : "noneReader")} />
          ) : (
            <div className="grid gap-6 lg:grid-cols-[16rem_minmax(0,1fr)]">
              <nav aria-label={t("list")}>
                <ul className="flex flex-col gap-1">
                  {list.data.map((s) => (
                    <li key={s.id}>
                      <button
                        type="button"
                        aria-current={s.id === selected ? "true" : undefined}
                        onClick={() => go({ scenario: s.id })}
                        className={cn(
                          "flex w-full flex-col items-start rounded-md px-3 py-2 text-start transition-colors",
                          s.id === selected
                            ? "bg-surface-2 font-semibold"
                            : "text-muted-foreground hover:bg-surface-2 hover:text-foreground",
                        )}
                      >
                        <bdi>{s.name}</bdi>
                        <span className="text-[12px] font-normal text-muted-foreground">
                          {t("changes", { count: s.change_count })}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </nav>
              {selected && (
                <ScenarioPanel
                  key={selected}
                  establishmentId={e}
                  termId={termId}
                  id={selected}
                  baseVersionId={list.data.find((s) => s.id === selected)?.base_version_id ?? null}
                  canEdit={canEdit}
                  onDeleted={() => go({ scenario: null })}
                />
              )}
            </div>
          )}
        </>
      )}

      {canEdit && termId && (
        <CreateScenarioDialog
          establishmentId={e}
          termId={termId}
          open={creating}
          onOpenChange={setCreating}
          onCreated={(s) => go({ scenario: s.id })}
        />
      )}
    </section>
  );
}

/**
 * The page's reads, each sent as soon as the one before answers: through the hooks alone,
 * each would wait for the render of the step before (the term bar, the list), and those
 * renders cost more than the answers. The hooks then find the answers in the cache.
 */
function useReadAhead(e: string, term: string | null, scenario: string | null) {
  const client = useQueryClient();
  useEffect(() => {
    let live = true;
    const read = async () => {
      const termId = term ?? (await client.ensureQueryData(termsQuery(e)))[0]?.id;
      if (!live || !termId) return;
      const list = await client.ensureQueryData(scenariosQuery(e, termId));
      const chosen = scenario ? list.find((s) => s.id === scenario) : list[0];
      if (!live || !chosen) return;
      void client.ensureQueryData(scenarioQuery(e, termId, chosen.id));
      void client.ensureQueryData(scenarioComparisonQuery(e, termId, chosen.id));
      if (chosen.base_version_id) {
        void client.ensureQueryData(versionInstanceQuery(e, chosen.base_version_id));
      }
    };
    read().catch(() => undefined); // a failed read: the hook of that step shows it
    return () => {
      live = false;
    };
  }, [client, e, term, scenario]);
}

function ScenarioPanel({
  establishmentId: e,
  termId,
  id,
  baseVersionId,
  canEdit,
  onDeleted,
}: {
  establishmentId: string;
  termId: string;
  id: string;
  /** From the list: the base is read with the scenario, not after it. */
  baseVersionId: string | null;
  canEdit: boolean;
  onDeleted: () => void;
}) {
  const t = useTranslations("scenarios");
  const router = useRouter();
  const scenario = useScenario(e, termId, id);
  const running = solving(scenario.data);
  const comparison = useScenarioComparison(e, termId, id);
  const base = useVersionInstance(e, scenario.data?.base_version_id ?? baseVersionId);
  const formRef = useRef<HTMLDivElement>(null);
  const update = useUpdateScenario(e, termId, id);
  const remove = useDeleteScenario(e, termId);
  const draft = useCreateVersion(e);
  // Names from the frozen base: the admin reads names, codes are only for an online LLM.
  const names = useMemo(() => (base.data ? namesOf(base.data) : undefined), [base.data]);
  const changeText = useChangeText(names);
  const { message } = useErrorText();

  // While a solve runs, read the scenario and its comparison again until it ends; once more
  // when it ends (not on the first render: the comparison is being read then).
  const { refetch: refetchScenario } = scenario;
  const { refetch: refetchComparison } = comparison;
  const wasRunning = useRef(running);
  useEffect(() => {
    if (!running) {
      if (wasRunning.current) void refetchComparison();
      wasRunning.current = false;
      return;
    }
    wasRunning.current = true;
    const timer = setInterval(() => {
      void refetchScenario();
      void refetchComparison();
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [running, refetchScenario, refetchComparison]);

  // The forms come in a second render, just after the changes and the result: their
  // selects are the costliest part of the panel, and nothing waits for them to be read.
  const controls = useDeferredValue(true, false);

  const failed = scenario.error ?? base.error;
  if (failed) {
    return (
      <ErrorState
        error={failed}
        onRetry={() => void Promise.all([scenario.refetch(), base.refetch()])}
      />
    );
  }
  // The base's names first: changes and causes never show codes, even for a moment.
  if (!scenario.data || !names) return <LoadingState label={t("loading")} />;
  const s = scenario.data;
  const changes = s.changes;
  const save = (next: ScenarioChange[]) => update.mutate({ changes: next });
  const valid = s.issues.length === 0 && s.errors.length === 0;
  const result = comparison.data;
  const canDraft =
    canEdit && result?.ready && result.feasible && !result.stale && result.scenario_run_id;

  const createDraft = () =>
    result?.scenario_run_id &&
    draft.mutate(
      { run_id: result.scenario_run_id, term_id: termId, note: s.name },
      { onSuccess: (version) => router.push(routes.version(e, version.id)) },
    );

  return (
    <article aria-labelledby="scenario-title" className="flex flex-col gap-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 id="scenario-title" className="text-[22px] font-semibold">
            <bdi>{s.name}</bdi>
          </h2>
          <p className="text-[13px] text-muted-foreground">
            {t("base", { n: s.base_version_number })}
          </p>
        </div>
        {canEdit && (
          <Button
            variant="ghost"
            size="sm"
            disabled={running || remove.isPending}
            onClick={() =>
              remove.mutate(s.id, {
                onSuccess: () => {
                  toast.success(t("deleted"));
                  onDeleted();
                },
              })
            }
          >
            <Trash2 aria-hidden="true" />
            {t("delete")}
          </Button>
        )}
      </header>

      <section aria-labelledby="changes-title" className="flex flex-col gap-3">
        <h3 id="changes-title" className="font-semibold">
          {t("changesTitle")}
        </h3>
        {changes.length === 0 ? (
          <p className="text-[13px] text-muted-foreground">{t("noChange")}</p>
        ) : (
          <ol className="flex flex-col gap-2" aria-label={t("changesTitle")}>
            {changes.map((change, index) => {
              const issue = s.issues.find((i) => i.index === index);
              return (
                <li
                  key={index}
                  data-change={change.type}
                  className={cn(
                    "flex flex-wrap items-center justify-between gap-2 rounded-md bg-surface px-3 py-2",
                    issue && "ring-1 ring-danger",
                  )}
                >
                  <span className="flex flex-col">
                    <bdi>{changeText(change)}</bdi>
                    {issue && (
                      <span className="text-[12px] text-danger">
                        {message({ code: issue.code, message: issue.message })}
                      </span>
                    )}
                  </span>
                  {canEdit && (
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t("removeChange", { change: changeText(change) })}
                      disabled={update.isPending}
                      onClick={() => save(changes.filter((_, i) => i !== index))}
                    >
                      <X aria-hidden="true" />
                    </Button>
                  )}
                </li>
              );
            })}
          </ol>
        )}
        {s.errors.length > 0 && (
          <div role="alert" className="rounded-md border border-danger/60 bg-danger/15 p-3">
            <p className="font-semibold">{t("invalid")}</p>
            <ul className="list-disc ps-5 text-[13px]">
              {s.errors.map((error, i) => (
                <li key={i}>{message(error)}</li>
              ))}
            </ul>
          </div>
        )}
        {controls && canEdit && base.data && (
          <NaturalInput
            establishmentId={e}
            target="scenario"
            termId={termId}
            scenarioId={s.id}
            context={{
              grid: base.data.grid,
              teacherName: names.teacher,
              roomName: names.room,
              rooms: base.data.rooms,
            }}
            onApply={(accepted) => update.mutateAsync({ changes: [...changes, ...accepted] })}
            onOpenForm={() => {
              const form = formRef.current;
              form?.scrollIntoView({ block: "nearest" });
              form?.querySelector<HTMLElement>("button, input")?.focus();
            }}
          />
        )}
        {controls && canEdit && (
          <div ref={formRef}>
            <ChangeForm
              base={base.data}
              pending={update.isPending}
              onAdd={(change) => save([...changes, change])}
            />
          </div>
        )}
      </section>

      <section aria-labelledby="result-title" className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h3 id="result-title" className="font-semibold">
            {t("resultTitle")}
          </h3>
          {controls && canEdit && (
            <SolveControls
              establishmentId={e}
              termId={termId}
              scenario={s}
              disabled={!valid || running}
            />
          )}
        </div>
        <RunState scenario={s} />
        {result?.stale && (
          <p role="status" className="rounded-md border border-border bg-surface-2 p-3 text-[13px]">
            {t("stale")}
          </p>
        )}
        {result?.ready ? (
          <ComparisonTable comparison={result} />
        ) : result?.feasible === false && result.diagnosis ? (
          <DiagnosisBox
            diagnosis={result.diagnosis}
            names={names}
            changeText={(index) => {
              // Positions in the changes as solved: the current ones only while not stale.
              const change = result.stale ? undefined : changes[index];
              return change ? changeText(change) : t("changeN", { n: index + 1 });
            }}
          />
        ) : null}
        {canDraft && (
          <div className="flex flex-wrap items-center gap-3">
            <Button onClick={createDraft} disabled={draft.isPending}>
              <FilePlus2 aria-hidden="true" />
              {t("draft.button")}
            </Button>
            <span className="text-[13px] text-muted-foreground">{t("draft.hint")}</span>
          </div>
        )}
      </section>
    </article>
  );
}

function RunState({ scenario }: { scenario: ScenarioDetail }) {
  const t = useTranslations("scenarios.run");
  const run = scenario.latest_run;
  if (!run) return <p className="text-[13px] text-muted-foreground">{t("never")}</p>;
  return (
    <p role="status" aria-live="polite" className="text-[13px] text-muted-foreground">
      {t(displayStatus(run))}
    </p>
  );
}

function SolveControls({
  establishmentId: e,
  termId,
  scenario,
  disabled,
}: {
  establishmentId: string;
  termId: string;
  scenario: ScenarioDetail;
  disabled: boolean;
}) {
  const t = useTranslations("scenarios.run");
  const durations = useSolveDurations(e);
  const solve = useSolveScenario(e, termId, scenario.id);
  const { message } = useErrorText();
  const [chosen, setChosen] = useState<number | null>(null);
  const limit = chosen ?? durations.data?.default ?? 60;
  const id = useId();
  const item = solve.error instanceof ApiProblem ? solve.error.problem.errors[0] : undefined;

  return (
    <div className="flex flex-col items-end gap-1">
      <div className="flex flex-wrap items-end gap-2">
        <div className="flex flex-col gap-1.5">
          <Label id={`${id}-duration`}>{t("duration")}</Label>
          <Select value={String(limit)} onValueChange={(value) => setChosen(Number(value))}>
            <SelectTrigger aria-labelledby={`${id}-duration`} className="min-w-32">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {(durations.data?.durations ?? [limit]).map((d) => (
                <SelectItem key={d} value={String(d)}>
                  {t("seconds", { n: d })}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <Button
          onClick={() =>
            solve.mutate(
              { time_limit_s: limit, seed: 0, mode: "auto" },
              {
                onSuccess: (sent) =>
                  toast.success(t(sent.control_reused ? "sentReused" : "sentWithControl")),
              },
            )
          }
          disabled={disabled || solve.isPending}
        >
          <Play aria-hidden="true" />
          {t("button")}
        </Button>
      </div>
      {solve.error && (
        <p role="alert" className="text-[13px] text-danger">
          {item ? message(item) : solve.error.message}
        </p>
      )}
    </div>
  );
}

function CreateScenarioDialog({
  establishmentId: e,
  termId,
  open,
  onOpenChange,
  onCreated,
}: {
  establishmentId: string;
  termId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (scenario: ScenarioDetail) => void;
}) {
  useVersions(e); // read early: the versions are there when the dialog opens
  // Closed, the dialog renders nothing: its form lives only while it is open.
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <CreateScenarioForm
          establishmentId={e}
          termId={termId}
          onClose={() => onOpenChange(false)}
          onCreated={onCreated}
        />
      </DialogContent>
    </Dialog>
  );
}

function CreateScenarioForm({
  establishmentId: e,
  termId,
  onClose,
  onCreated,
}: {
  establishmentId: string;
  termId: string;
  onClose: () => void;
  onCreated: (scenario: ScenarioDetail) => void;
}) {
  const t = useTranslations("scenarios.create");
  const tc = useTranslations("common");
  const versions = useVersions(e);
  const create = useCreateScenario(e, termId);
  const { message } = useErrorText();
  const [name, setName] = useState("");
  const [base, setBase] = useState<string | null>(null);
  const id = useId();
  const mine = (versions.data ?? []).filter(
    (v: Version) => v.term_id === termId && v.status !== "archived",
  );
  const published = mine.find((v) => v.status === "published");
  const chosen = base ?? published?.id ?? mine[0]?.id ?? null;
  const item = create.error instanceof ApiProblem ? create.error.problem.errors[0] : undefined;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim() || !chosen) return;
    create.mutate(
      { name: name.trim(), base_version_id: chosen, changes: [] },
      {
        onSuccess: (scenario) => {
          onClose();
          onCreated(scenario);
        },
      },
    );
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{t("title")}</DialogTitle>
        <DialogDescription>{t("description")}</DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${id}-name`}>{t("name")}</Label>
        <Input
          id={`${id}-name`}
          value={name}
          onChange={(event) => setName(event.target.value)}
          maxLength={200}
          required
        />
      </div>
      {mine.length === 0 ? (
        <p className="text-[13px] text-muted-foreground">{t("noVersion")}</p>
      ) : (
        <div className="flex flex-col gap-1.5">
          <Label id={`${id}-base`}>{t("base")}</Label>
          <Select value={chosen ?? undefined} onValueChange={setBase}>
            <SelectTrigger aria-labelledby={`${id}-base`}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {mine.map((v) => (
                <SelectItem key={v.id} value={v.id}>
                  {t(v.status === "published" ? "published" : "draft", { n: v.number })}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      )}
      {create.error && (
        <p role="alert" className="text-[13px] text-danger">
          {item ? message(item) : create.error.message}
        </p>
      )}
      <DialogFooter>
        <Button type="button" variant="ghost" onClick={onClose}>
          {tc("cancel")}
        </Button>
        <Button type="submit" disabled={!name.trim() || !chosen || create.isPending}>
          {t("submit")}
        </Button>
      </DialogFooter>
    </form>
  );
}
