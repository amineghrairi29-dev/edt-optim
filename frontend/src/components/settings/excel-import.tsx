"use client";

import { useMutation } from "@tanstack/react-query";
import { CircleCheck, Download, FileSpreadsheet, TriangleAlert, Upload } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCallback, useId, useRef, useState, type DragEvent } from "react";

import type {
  ApiProblem,
  ErrorItem,
  ExcelPreview,
  NamingChoices,
  Schemas,
  SheetIssue,
} from "@/api/client";
import { excel } from "@/api/endpoints";
import { Button, buttonVariants } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useErrorText } from "@/lib/use-error-text";
import { cn } from "@/lib/utils";

import { GroupNames, proposalCount, sameChoices } from "./group-names";
import { ReplaceDialog, useInstanceImport } from "./instance-import";

/** Same limit as the API, checked here too for an immediate answer. */
const MAX_BYTES = 5 * 1024 * 1024;
const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const COUNTS = [
  "days",
  "periods",
  "teachers",
  "rooms",
  "sections",
  "groups",
  "subgroups",
  "subjects",
  "lessons",
  "unavailable",
  "avoid",
] as const;

type Translate = ((key: string, values?: Record<string, string | number>) => string) & {
  has: (key: string) => boolean;
};
type Rejection = { title: string; items: ErrorItem[] };

/** Text of a workbook issue: Excel codes carry their value; model codes reuse `errors`. */
function useIssueText() {
  const t = useTranslations("excel") as unknown as Translate;
  const text = useErrorText();
  return useCallback(
    (item: SheetIssue | ErrorItem) => {
      const key = `codes.${item.code}`;
      const value = "value" in item ? (item.value ?? "") : "";
      if (t.has(key)) {
        const fixed = "fixed" in item ? (item.fixed ?? "") : "";
        const header = "header" in item ? (item.header ?? "") : "";
        return t(key, { value, fixed, header });
      }
      const message = text.message(item);
      return value ? t("valueShown", { message, value }) : message;
    },
    [t, text],
  );
}

export function ExcelImport({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("excel");
  const tc = useTranslations("common");
  const te = useTranslations("errors");
  const issueText = useIssueText();
  const inputId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [preview, setPreview] = useState<{ file: File; result: ExcelPreview } | null>(null);
  // The group-name decisions being made; applied by a new preview of the same file.
  const [draft, setDraft] = useState<NamingChoices>({});
  const [rejection, setRejection] = useState<Rejection | null>(null);

  const reset = () => {
    setPreview(null);
    if (input.current) input.current.value = "";
  };
  // A file the API refuses (413, 415, 422) or a failed write.
  const refused = (problem: ApiProblem): Rejection => ({
    title: t("rejected"),
    items: problem.problem?.errors ?? [],
  });
  const failed = (problem: ApiProblem): Rejection => ({
    title: problem.problem?.detail ?? te("generic"),
    items: problem.problem?.errors ?? [],
  });

  const read = useMutation<ExcelPreview, ApiProblem, { file: File; naming?: NamingChoices }>({
    mutationFn: ({ file, naming }) => excel.preview(e, file, naming),
    onSuccess: (result, { file }) => {
      setPreview({ file, result });
      setDraft(result.naming?.applied ?? {});
    },
    onError: (problem) => {
      reset();
      setRejection(refused(problem));
    },
  });
  const {
    send,
    busy: writing,
    dialog,
  } = useInstanceImport<Schemas["ExcelImport"]>(e, {
    onDone: reset,
    onError: (problem) => setRejection(failed(problem)),
    write: (body, replace) => excel.import(e, body, replace),
  });

  const choose = (file: File | undefined) => {
    if (!file) return;
    setPreview(null);
    setRejection(null);
    const code = !file.name.toLowerCase().endsWith(".xlsx")
      ? "excel_not_xlsx"
      : file.size > MAX_BYTES
        ? "excel_too_large"
        : null;
    if (code) {
      setRejection({ title: t("rejected"), items: [{ code, message: code }] });
      if (input.current) input.current.value = "";
      return;
    }
    read.mutate({ file });
  };

  const drop = (event: DragEvent) => {
    event.preventDefault();
    setDragging(false);
    choose(event.dataTransfer.files[0]);
  };

  const result = preview?.result;
  const errors = result?.errors ?? [];
  const warnings = result?.warnings ?? [];
  const busy = read.isPending || writing;
  const naming = result?.naming;
  const undecided = naming !== undefined && !sameChoices(draft, naming.applied ?? {});

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 className="text-[20px] font-bold">{t("title")}</h2>
        <p className="text-[13px] text-muted-foreground">{t("intro")}</p>
      </div>
      <div className="flex flex-wrap gap-3">
        <a href={excel.templateUrl} download className={buttonVariants({ variant: "outline" })}>
          <Download aria-hidden="true" />
          {t("template")}
        </a>
        <a href={excel.exportUrl(e)} download className={buttonVariants({ variant: "outline" })}>
          <Download aria-hidden="true" />
          {t("export")}
        </a>
      </div>

      {/* Dropping a file is a shortcut; the "choose" button is the accessible path. */}
      {/* eslint-disable-next-line jsx-a11y/no-static-element-interactions */}
      <div
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
        data-dragging={dragging || undefined}
        className={cn(
          "flex flex-col items-center gap-3 rounded-lg border-2 border-dashed p-6 text-center",
          dragging ? "border-select bg-select/10" : "border-border",
        )}
      >
        <FileSpreadsheet className="size-8 text-muted-foreground" aria-hidden="true" />
        <p className="font-semibold">{t("drop")}</p>
        <Label htmlFor={inputId} className="sr-only">
          {t("file")}
        </Label>
        <input
          ref={input}
          id={inputId}
          type="file"
          accept={`.xlsx,${XLSX}`}
          tabIndex={-1}
          className="sr-only"
          disabled={busy}
          onChange={(event) => choose(event.target.files?.[0])}
        />
        <Button
          type="button"
          variant="outline"
          disabled={busy}
          onClick={() => input.current?.click()}
        >
          <Upload aria-hidden="true" />
          {t("choose")}
        </Button>
        <p className="text-[13px] text-muted-foreground">{t("limits")}</p>
      </div>
      <p className="sr-only" aria-live="polite">
        {read.isPending ? t("reading") : writing ? tc("loading") : ""}
      </p>

      {rejection && (
        <div
          role="alert"
          className="flex flex-col gap-2 rounded-md border border-danger bg-danger/15 p-3"
        >
          <p className="font-semibold">{rejection.title}</p>
          {rejection.items.length > 0 && (
            <ul className="flex flex-col gap-1 text-[13px]">
              {rejection.items.map((item, i) => (
                <li key={i}>{issueText(item)}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {preview && result && (
        <section aria-labelledby={`${inputId}-preview`} className="flex flex-col gap-4">
          <h3 id={`${inputId}-preview`} className="text-[16px] font-bold">
            {t("previewTitle", { name: preview.file.name })}
          </h3>
          <dl className="grid grid-cols-[repeat(auto-fill,minmax(8.5rem,1fr))] gap-2">
            {COUNTS.map((key) => (
              <div key={key} className="flex flex-col gap-1 rounded-md bg-background p-3">
                <dt className="text-[12px] text-muted-foreground">{t(`counts.${key}`)}</dt>
                <dd className="font-heading text-[20px] font-bold">{result.counts[key] ?? 0}</dd>
              </div>
            ))}
          </dl>

          {naming && proposalCount(naming) > 0 && (
            <GroupNames
              report={naming}
              value={draft}
              onChange={setDraft}
              onApply={() => read.mutate({ file: preview.file, naming: draft })}
              busy={busy}
            />
          )}

          {errors.length === 0 ? (
            <p className="flex items-center gap-2 text-success" role="status">
              <CircleCheck className="size-4" aria-hidden="true" />
              {t("valid")}
            </p>
          ) : (
            <div
              role="alert"
              className="flex flex-col gap-2 rounded-md border border-danger bg-danger/15 p-3"
            >
              <p className="flex items-center gap-2 font-semibold">
                <TriangleAlert className="size-4 text-danger" aria-hidden="true" />
                {t("errorsTitle", { count: errors.length })}
              </p>
              <IssueTable issues={errors} text={issueText} />
            </div>
          )}

          {warnings.length > 0 && (
            <div className="flex flex-col gap-2 rounded-md border border-primary/60 bg-primary/10 p-3">
              <p className="font-semibold">{t("warningsTitle", { count: warnings.length })}</p>
              <IssueTable issues={warnings} text={issueText} />
            </div>
          )}

          <Button
            type="button"
            className="self-start"
            disabled={!result.valid || !result.instance || undecided || busy}
            onClick={() =>
              result.instance &&
              void send({ instance: result.instance, naming: naming?.applied ?? {} }, false)
            }
          >
            <Upload aria-hidden="true" />
            {t("import")}
          </Button>
        </section>
      )}

      <ReplaceDialog open={dialog.open} onCancel={dialog.onCancel} onConfirm={dialog.onConfirm} />
    </div>
  );
}

function IssueTable({
  issues,
  text,
}: {
  issues: SheetIssue[];
  text: (item: SheetIssue) => string;
}) {
  const t = useTranslations("excel");
  const column = (item: SheetIssue) =>
    item.column && item.header
      ? t("columnLabel", { column: item.column, header: item.header })
      : (item.column ?? item.header ?? t("none"));
  return (
    <div className="max-h-80 overflow-y-auto rounded-md bg-background">
      <Table className="text-[13px]">
        <TableHeader>
          <TableRow>
            <TableHead>{t("sheet")}</TableHead>
            <TableHead>{t("row")}</TableHead>
            <TableHead>{t("column")}</TableHead>
            <TableHead>{t("problem")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {issues.map((item, i) => (
            <TableRow key={i}>
              <TableCell className="whitespace-nowrap">{item.sheet}</TableCell>
              <TableCell className="tabular-nums">{item.row ?? t("none")}</TableCell>
              <TableCell className="whitespace-nowrap">{column(item)}</TableCell>
              <TableCell className="whitespace-normal">{text(item)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
