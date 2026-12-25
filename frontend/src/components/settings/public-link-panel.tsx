"use client";

import { Copy, ExternalLink, FileText, LoaderCircle, RefreshCw, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useState } from "react";
import { toast } from "sonner";

import { ApiProblem } from "@/api/client";
import { exportJobs, publicLink } from "@/api/endpoints";
import {
  useEntities,
  usePublicLink,
  useRegeneratePublicLink,
  useRevokePublicLink,
} from "@/api/queries";
import { ErrorState, LoadingState } from "@/components/states";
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
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { download, waitForExport } from "@/lib/export-job";
import { useErrorText } from "@/lib/use-error-text";

/**
 * The establishment's public link (students, no account): create, copy, regenerate, revoke;
 * a QR code per group and the printable sheets (PDF, export worker).
 */
export function PublicLinkPanel({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("settings.publicLink");
  const link = usePublicLink(e);
  const regenerate = useRegeneratePublicLink(e);
  const revoke = useRevokePublicLink(e);
  const [confirm, setConfirm] = useState<"regenerate" | "revoke" | null>(null);
  const tc = useTranslations("common");
  const url = link.data?.url ?? "";

  const copy = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url);
      toast.success(t("copied"));
    } catch {
      // No clipboard: the link is selectable.
    }
  };

  return (
    <section aria-labelledby="public-link" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h2 id="public-link" className="text-[20px] font-bold">
          {t("title")}
        </h2>
        <p className="text-muted-foreground">{t("intro")}</p>
      </div>
      {link.isPending ? (
        <LoadingState />
      ) : link.isError ? (
        <ErrorState error={link.error} onRetry={() => void link.refetch()} />
      ) : link.data === null ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-muted-foreground">{t("none")}</p>
          <Button type="button" onClick={() => regenerate.mutate()} disabled={regenerate.isPending}>
            {t("create")}
          </Button>
        </div>
      ) : (
        <>
          <div className="flex flex-col gap-2">
            <p className="label-caps">{t("link")}</p>
            <p
              data-public-url
              dir="ltr"
              className="rounded-md bg-surface-2 px-3 py-2 font-mono text-[13px] break-all select-all"
            >
              {link.data.url}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => void copy(url)}>
                <Copy aria-hidden="true" />
                {t("copy")}
              </Button>
              <Button asChild variant="outline" size="sm">
                <a href={link.data.url} target="_blank" rel="noreferrer noopener">
                  <ExternalLink aria-hidden="true" />
                  {t("open")}
                </a>
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setConfirm("regenerate")}
              >
                <RefreshCw aria-hidden="true" />
                {t("regenerate")}
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setConfirm("revoke")}
              >
                <Trash2 aria-hidden="true" />
                {t("revoke")}
              </Button>
            </div>
          </div>
          <QrCodes establishmentId={e} />
        </>
      )}

      <AlertDialog open={confirm !== null} onOpenChange={(open) => !open && setConfirm(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {confirm === "revoke" ? t("revokeTitle") : t("regenerateTitle")}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {confirm === "revoke" ? t("revokeBody") : t("regenerateBody")}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{tc("cancel")}</AlertDialogCancel>
            <AlertDialogAction
              onClick={() =>
                confirm === "revoke"
                  ? revoke.mutate(undefined, { onSuccess: () => toast.success(t("revoked")) })
                  : regenerate.mutate(undefined, {
                      onSuccess: () => toast.success(t("regenerated")),
                    })
              }
            >
              {confirm === "revoke" ? t("revoke") : t("regenerate")}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}

function QrCodes({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("settings.publicLink");
  const tx = useTranslations("timetable.export");
  const { message } = useErrorText();
  const groups = useEntities(e, "groups");
  const [chosen, setChosen] = useState<string | null>(null);
  const [printing, setPrinting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const selectId = useId();
  const group = groups.data?.find((g) => g.id === chosen) ?? groups.data?.[0];

  const print = async () => {
    setPrinting(true);
    setError(null);
    try {
      const first = await publicLink.printQrCodes(e);
      const outcome = await waitForExport(first, (id) => exportJobs.get(e, id));
      if (outcome.kind === "done")
        download(exportJobs.fileUrl(e, outcome.job.id), outcome.job.file_name);
      else setError(tx(outcome.kind));
    } catch (failure) {
      const item = failure instanceof ApiProblem ? failure.problem.errors[0] : undefined;
      setError(item ? message(item) : tx("failed"));
    } finally {
      setPrinting(false);
    }
  };

  return (
    <div className="flex flex-col gap-3 border-t border-border pt-4">
      <h3 className="text-[16px] font-bold">{t("qrTitle")}</h3>
      <div className="flex flex-wrap items-start gap-6">
        {group && (
          <div className="flex flex-col gap-2">
            <Label htmlFor={selectId}>{t("qrGroup")}</Label>
            <Select value={group.id} onValueChange={setChosen}>
              <SelectTrigger id={selectId} className="min-w-48">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {groups.data?.map((g) => (
                  <SelectItem key={g.id} value={g.id}>
                    {g.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {/* The API draws it (segno): the token never goes to a third party. */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={publicLink.qrUrl(e, group.id)}
              alt={t("qrAlt", { group: group.name })}
              width={176}
              height={176}
              className="rounded-md bg-white p-2"
            />
          </div>
        )}
        <div className="flex max-w-sm flex-col gap-2">
          <Button type="button" onClick={() => void print()} disabled={printing}>
            {printing ? (
              <LoaderCircle className="animate-spin" aria-hidden="true" />
            ) : (
              <FileText aria-hidden="true" />
            )}
            {printing ? t("printing") : t("print")}
          </Button>
          <p className="text-[13px] text-muted-foreground">{t("printHint")}</p>
          {error && (
            <p role="alert" className="text-[13px] text-destructive">
              {error}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
