"use client";

import { useMutation } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { ApiProblem, type ErrorItem, type TimeGrid } from "@/api/client";
import { entityEndpoints, type EntityKind, type EntityRow } from "@/api/endpoints";
import {
  useCanEdit,
  useEntities,
  useGrid,
  useInvalidateEstablishment,
  useValidation,
} from "@/api/queries";
import { NaturalInput } from "@/components/nlp/natural-input";
import { withTeacherChanges } from "@/components/nlp/teacher-changes";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ENTITY_OF_KIND, routes } from "@/lib/routes";
import { useErrorText } from "@/lib/use-error-text";
import { cn } from "@/lib/utils";

import { useEntityConfig } from "./configs";
import { EntityForm, type FormValues } from "./entity-form";

type Editing = { mode: "create" } | { mode: "edit"; id: string } | null;

/** Generic screen of one entity: table, create / edit dialog, delete with confirmation. */
export function EntityScreen<K extends EntityKind>({
  establishmentId: e,
  kind,
}: {
  establishmentId: string;
  kind: K;
}) {
  const t = useTranslations(`entities.${kind}` as "entities.teachers");
  const te = useTranslations("entities");
  const tf = useTranslations("fields");
  const tc = useTranslations("common");
  const text = useErrorText();
  const config = useEntityConfig(e, kind);
  const rows = useEntities(e, kind);
  const grid = useGrid(e);
  const validation = useValidation(e);
  const canEdit = useCanEdit(e);
  const invalidate = useInvalidateEstablishment(e);
  const endpoints = entityEndpoints[kind];

  const [editing, setEditing] = useState<Editing>(null);
  const [formErrors, setFormErrors] = useState<{ items: ErrorItem[]; detail?: string }>({
    items: [],
  });
  const [deleting, setDeleting] = useState<string | null>(null);
  const [rowErrors, setRowErrors] = useState<Record<string, ErrorItem[]>>({});

  // Row named by ?highlight= (a link of the "Vérifier" panel): scrolled to and outlined.
  const highlight = useSearchParams().get("highlight");
  const rowRefs = useRef(new Map<string, HTMLTableRowElement>());
  useEffect(() => {
    if (!highlight || !rows.data) return;
    const row = rowRefs.current.get(highlight);
    row?.scrollIntoView({ block: "center" });
    row?.focus({ preventScroll: true });
  }, [highlight, rows.data]);

  const save = useMutation<unknown, ApiProblem, FormValues>({
    mutationFn: (values) => {
      const body = config.toBody(values);
      if (editing?.mode === "edit") {
        const { id: _id, ...changes } = body;
        void _id;
        return (endpoints.update as (e: string, id: string, b: unknown) => Promise<unknown>)(
          e,
          editing.id,
          changes,
        );
      }
      return (endpoints.create as (e: string, b: unknown) => Promise<unknown>)(e, body);
    },
    onSuccess: async () => {
      setEditing(null);
      toast.success(tc("saved"));
      await invalidate();
    },
    onError: (error) =>
      setFormErrors({ items: error.problem.errors, detail: error.problem.detail }),
  });

  const remove = useMutation<unknown, ApiProblem, string>({
    mutationFn: (id) => endpoints.remove(e, id),
    onSuccess: async (_, id) => {
      setRowErrors((current) =>
        Object.fromEntries(Object.entries(current).filter(([k]) => k !== id)),
      );
      toast.success(te("deleted"));
      await invalidate();
    },
    onError: (error, id) =>
      setRowErrors((current) => ({
        ...current,
        [id]: error.problem.errors.length
          ? error.problem.errors
          : [{ code: "error", message: error.problem.detail }],
      })),
    onSettled: () => setDeleting(null),
  });

  const open = (next: Editing) => {
    setFormErrors({ items: [] });
    setEditing(next);
  };

  // Errors of the last validation, per id of this entity.
  const entity = ENTITY_OF_KIND[kind];
  const validationErrors: Record<string, ErrorItem[]> = {};
  for (const item of validation.data?.errors ?? []) {
    if (item.entity === entity && item.id) (validationErrors[item.id] ??= []).push(item);
  }

  const editingRow =
    editing?.mode === "edit"
      ? (rows.data as EntityRow<K>[] | undefined)?.find((r) => r.id === editing.id)
      : undefined;

  return (
    <section aria-labelledby="page-title" className="flex flex-col gap-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 id="page-title" className="text-[28px] font-bold">
            {t("title")}
          </h1>
          {rows.data && (
            <p className="text-[13px] text-muted-foreground">
              {te("count", { count: rows.data.length })}
            </p>
          )}
        </div>
        {canEdit && (
          <Button onClick={() => open({ mode: "create" })}>
            <Plus aria-hidden="true" />
            {t("new")}
          </Button>
        )}
      </header>

      {kind === "teachers" && canEdit && grid.data && rows.data && (
        <TeacherSentence
          establishmentId={e}
          grid={grid.data}
          teachers={rows.data as EntityRow<"teachers">[]}
          onSaved={invalidate}
          onOpenForm={(id) => open({ mode: "edit", id })}
        />
      )}

      {rows.isPending ? (
        <LoadingState />
      ) : rows.isError ? (
        <ErrorState error={rows.error} onRetry={() => void rows.refetch()} />
      ) : rows.data.length === 0 ? (
        <EmptyState message={t("empty")} />
      ) : (
        <div className="overflow-hidden rounded-xl border border-border">
          <Table>
            <TableHeader>
              <TableRow className="bg-background hover:bg-background">
                {config.columns.map((column) => (
                  <TableHead key={column.header} className={cn(column.numeric && "text-end")}>
                    {tf(column.header)}
                  </TableHead>
                ))}
                {canEdit && (
                  <TableHead className="text-end">
                    <span className="sr-only">{tc("actions")}</span>
                  </TableHead>
                )}
              </TableRow>
            </TableHeader>
            <TableBody>
              {(rows.data as EntityRow<K>[]).map((row) => {
                const errors = [...(rowErrors[row.id] ?? []), ...(validationErrors[row.id] ?? [])];
                const highlighted = row.id === highlight;
                return (
                  <TableRow
                    key={row.id}
                    ref={(el) => {
                      if (el) rowRefs.current.set(row.id, el);
                      else rowRefs.current.delete(row.id);
                    }}
                    tabIndex={highlighted ? -1 : undefined}
                    data-row-id={row.id}
                    data-highlighted={highlighted || undefined}
                    data-invalid={errors.length > 0 || undefined}
                    className={cn(
                      errors.length > 0 && "bg-danger/15 hover:bg-danger/20",
                      highlighted && "outline-2 -outline-offset-2 outline-select",
                    )}
                  >
                    {config.columns.map((column, index) => (
                      <TableCell
                        key={column.header}
                        className={cn(
                          column.numeric && "text-end tabular-nums",
                          "whitespace-normal",
                        )}
                      >
                        {column.cell(row as never)}
                        {index === 0 && errors.length > 0 && (
                          <span className="sr-only">{te("inError")}</span>
                        )}
                        {index === 1 && errors.length > 0 && (
                          <ul className="mt-1 text-[13px] text-danger">
                            {errors.map((item, i) => (
                              <li key={i}>{text.message(item)}</li>
                            ))}
                          </ul>
                        )}
                      </TableCell>
                    ))}
                    {canEdit && (
                      <TableCell className="text-end">
                        <div className="flex justify-end gap-1">
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label={`${tc("edit")} ${row.id}`}
                            onClick={() => open({ mode: "edit", id: row.id })}
                          >
                            <Pencil aria-hidden="true" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            className="text-danger hover:text-danger"
                            aria-label={`${tc("delete")} ${row.id}`}
                            onClick={() => setDeleting(row.id)}
                          >
                            <Trash2 aria-hidden="true" />
                          </Button>
                        </div>
                      </TableCell>
                    )}
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>
      )}

      <Dialog open={editing !== null} onOpenChange={(isOpen) => !isOpen && setEditing(null)}>
        <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-xl">
          <DialogHeader>
            <DialogTitle>
              {editing?.mode === "edit" ? t("editTitle", { id: editing.id }) : t("new")}
            </DialogTitle>
            <DialogDescription className="sr-only">{t("title")}</DialogDescription>
          </DialogHeader>
          {editing && (editing.mode === "create" || editingRow) && (
            <EntityForm
              key={editing.mode === "edit" ? editing.id : "new"}
              mode={editing.mode}
              fields={config.fields}
              initial={editingRow ? config.toValues(editingRow as never) : config.defaults}
              grid={grid.data}
              settingsHref={routes.settings(e)}
              errors={formErrors.items}
              problemDetail={formErrors.detail}
              pending={save.isPending}
              onSubmit={(values) => save.mutate(values)}
              onCancel={() => setEditing(null)}
            />
          )}
        </DialogContent>
      </Dialog>

      <AlertDialog open={deleting !== null} onOpenChange={(isOpen) => !isOpen && setDeleting(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t("deleteConfirm", { id: deleting ?? "" })}</AlertDialogTitle>
            <AlertDialogDescription>{te("deleteHint")}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{tc("cancel")}</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={(event) => {
                event.preventDefault();
                if (deleting) remove.mutate(deleting);
              }}
              disabled={remove.isPending}
            >
              {tc("delete")}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}

/** A teacher's unavailability or wish typed in one sentence, confirmed, then saved. */
function TeacherSentence({
  establishmentId: e,
  grid,
  teachers,
  onSaved,
  onOpenForm,
}: {
  establishmentId: string;
  grid: TimeGrid;
  teachers: EntityRow<"teachers">[];
  onSaved: () => Promise<unknown>;
  /** The teacher's form, for what a sentence cannot say (a precise date). */
  onOpenForm: (id: string) => void;
}) {
  const names = new Map(teachers.map((t) => [t.id, t.name || t.id]));
  return (
    <NaturalInput
      establishmentId={e}
      target="unavailability"
      context={{
        grid,
        teacherName: (id) => names.get(id) ?? id,
        roomName: (id) => id,
        rooms: [],
      }}
      onApply={async (accepted) => {
        for (const { id, ...slots } of withTeacherChanges(teachers, accepted, grid)) {
          await entityEndpoints.teachers.update(e, id, slots);
        }
        await onSaved();
      }}
      onOpenForm={(id) => id && onOpenForm(id)}
    />
  );
}
