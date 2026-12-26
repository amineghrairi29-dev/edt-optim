"use client";

import { Pencil, Plus } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import type { Term, Version } from "@/api/client";
import { useCanEdit, useTerms, useVersions } from "@/api/queries";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { perWeek } from "@/lib/rhythm";
import { routes } from "@/lib/routes";

import { CreateDraftDialog } from "./create-draft-dialog";
import { TermDialog } from "./term-dialog";
import { VersionStatusPill } from "./version-status";

/**
 * The versions of a timetable, by term (`?term=`, else the latest). Admins create terms
 * and drafts (`?fromRun=` opens the draft dialog on that solve); readers see the published
 * and archived versions only (the API filters them).
 */
export function VersionsScreen({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("versions");
  const canEdit = useCanEdit(e);
  const terms = useTerms(e);
  const list = useVersions(e);
  const search = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  // The solve « Créer une version » came from, kept: creating a first term rewrites the URL.
  const [fromRun] = useState(() => search.get("fromRun"));
  const [creating, setCreating] = useState(fromRun !== null);
  const [newTerm, setNewTerm] = useState(false);
  const [editTerm, setEditTerm] = useState(false);

  const termId = search.get("term") ?? terms.data?.[0]?.id ?? null;
  const choose = (id: string) => {
    const params = new URLSearchParams(search);
    params.set("term", id);
    params.delete("fromRun");
    router.replace(`${pathname}?${params.toString()}`, { scroll: false });
  };

  const failed = terms.error ?? list.error;
  const shown = (list.data ?? []).filter((v) => v.term_id === termId);

  return (
    <section aria-labelledby="page-title" className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex max-w-2xl flex-col gap-2">
          <h1 id="page-title" className="text-[28px] font-bold">
            {t("title")}
          </h1>
          <p className="text-muted-foreground">{t("intro")}</p>
        </div>
        {canEdit && terms.data && (
          <Button onClick={() => setCreating(true)} disabled={terms.data.length === 0}>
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
      ) : !terms.data || !list.data ? (
        <LoadingState label={t("loading")} />
      ) : (
        <>
          <TermBar
            terms={terms.data}
            termId={termId}
            onChoose={choose}
            onNew={canEdit ? () => setNewTerm(true) : undefined}
            onEdit={canEdit && termId ? () => setEditTerm(true) : undefined}
          />
          {terms.data.length === 0 ? (
            <EmptyState message={t("term.none")} />
          ) : shown.length === 0 ? (
            <EmptyState message={t(canEdit ? "list.empty" : "list.emptyReader")} />
          ) : (
            <ol className="flex flex-col gap-3" aria-label={t("title")}>
              {shown.map((version) => (
                <VersionRow key={version.id} establishmentId={e} version={version} />
              ))}
            </ol>
          )}
        </>
      )}

      {canEdit && (
        <>
          <TermDialog
            establishmentId={e}
            open={newTerm}
            onOpenChange={setNewTerm}
            onSaved={(term) => choose(term.id)}
          />
          <TermDialog
            establishmentId={e}
            term={terms.data?.find((x) => x.id === termId)}
            open={editTerm}
            onOpenChange={setEditTerm}
          />
          {terms.data && termId && (
            <CreateDraftDialog
              establishmentId={e}
              open={creating}
              onOpenChange={setCreating}
              terms={terms.data}
              termId={termId}
              runId={fromRun}
              onCreated={(version) => router.push(routes.version(e, version.id))}
            />
          )}
        </>
      )}
    </section>
  );
}

export function TermBar({
  terms,
  termId,
  onChoose,
  onNew,
  onEdit,
}: {
  terms: readonly Term[];
  termId: string | null;
  onChoose: (id: string) => void;
  onNew?: () => void;
  onEdit?: () => void;
}) {
  const t = useTranslations("versions.term");
  const format = useFormatter();
  const term = terms.find((x) => x.id === termId);
  const date = (iso: string) =>
    format.dateTime(new Date(`${iso}T12:00:00`), {
      day: "numeric",
      month: "short",
      year: "numeric",
    });
  return (
    <div className="flex flex-wrap items-center gap-3">
      {terms.length > 0 && (
        <>
          <span className="label-caps" id="term-label">
            {t("label")}
          </span>
          <Select value={termId ?? undefined} onValueChange={onChoose}>
            <SelectTrigger aria-labelledby="term-label" className="min-w-56">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {terms.map((term) => (
                <SelectItem key={term.id} value={term.id}>
                  {term.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </>
      )}
      {term?.starts_on && term.ends_on && (
        <span className="text-[13px] text-muted-foreground" data-term-dates>
          {t("dates", { start: date(term.starts_on), end: date(term.ends_on) })}
        </span>
      )}
      {onEdit && term && (
        <Button variant="outline" size="sm" onClick={onEdit}>
          <Pencil aria-hidden="true" />
          {t("edit")}
        </Button>
      )}
      {onNew && (
        <Button variant="outline" size="sm" onClick={onNew}>
          <Plus aria-hidden="true" />
          {t("new")}
        </Button>
      )}
    </div>
  );
}

function VersionRow({ establishmentId, version }: { establishmentId: string; version: Version }) {
  const t = useTranslations("versions");
  const format = useFormatter();
  const date = (value: string) =>
    format.dateTime(new Date(value), { dateStyle: "medium", timeStyle: "short" });
  return (
    <li
      data-version={version.number}
      className="flex flex-wrap items-center justify-between gap-4 rounded-xl bg-surface p-5"
    >
      <div className="flex flex-wrap items-center gap-4">
        <span className="font-heading text-[24px] font-bold tabular-nums">
          {t("number", { n: version.number })}
        </span>
        <VersionStatusPill status={version.status} />
        <div className="flex flex-col text-[13px] text-muted-foreground">
          <span>
            {t("list.created", {
              name: version.created_by ?? "—",
              date: date(version.created_at),
            })}
          </span>
          {version.published_at && (
            <span>
              {t("list.published", {
                name: version.published_by ?? "—",
                date: date(version.published_at),
              })}
            </span>
          )}
          {version.note && <span className="text-foreground">{version.note}</span>}
        </div>
      </div>
      <div className="flex items-center gap-5">
        <span className="flex flex-col items-end text-[13px] text-muted-foreground">
          <span className="font-semibold text-foreground tabular-nums">
            {t("list.score", { score: perWeek(version.score_total, version.weeks) })}
          </span>
          {version.status === "draft" && <span>{t("list.edits", { n: version.revision })}</span>}
        </span>
        <Button asChild variant="outline" size="sm">
          <Link href={routes.version(establishmentId, version.id)}>
            {t("list.open", { n: version.number })}
          </Link>
        </Button>
      </div>
    </li>
  );
}
