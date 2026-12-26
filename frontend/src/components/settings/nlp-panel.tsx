"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";
import { toast } from "sonner";

import { useNlpSettings, useUpdateNlpSettings } from "@/api/queries";
import { ErrorState, LoadingState } from "@/components/states";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";

/**
 * Constraints typed in a sentence: which language models the server has, and whether the
 * online one may read this establishment's sentences (aliased and masked; off by default).
 */
export function NlpPanel({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("settings.nlp");
  const settings = useNlpSettings(e);
  const update = useUpdateNlpSettings(e);
  const id = useId();

  if (settings.isPending) return <LoadingState />;
  if (settings.isError)
    return <ErrorState error={settings.error} onRetry={() => void settings.refetch()} />;
  const s = settings.data;

  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col gap-3">
      <h2 id={`${id}-title`} className="text-[20px] font-semibold">
        {t("title")}
      </h2>
      <p className="text-[13px] text-muted-foreground">{t("intro")}</p>
      <ul className="flex flex-col gap-1 text-[13px]">
        <li>{s.local_model ? t("local", { model: s.local_model }) : t("noLocal")}</li>
        <li>{s.online_model ? t("online", { model: s.online_model }) : t("noOnline")}</li>
      </ul>
      <div className="flex items-start gap-2">
        <Checkbox
          id={`${id}-online`}
          checked={s.online_allowed}
          disabled={!s.online_model || update.isPending}
          aria-describedby={`${id}-hint`}
          onCheckedChange={(checked) =>
            update.mutate(
              { online_allowed: checked === true },
              { onSuccess: () => toast.success(t("saved")) },
            )
          }
        />
        <div className="flex flex-col gap-1">
          <Label htmlFor={`${id}-online`}>{t("allow")}</Label>
          <p id={`${id}-hint`} className="text-[13px] text-muted-foreground">
            {t("allowHint")}
          </p>
        </div>
      </div>
    </section>
  );
}
