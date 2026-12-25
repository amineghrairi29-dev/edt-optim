"use client";

import { Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { toast } from "sonner";

import type { ApiProblem, GroupAlias } from "@/api/client";
import { useForgetGroupAlias, useGroupAliases } from "@/api/queries";
import { ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useErrorText } from "@/lib/use-error-text";

/**
 * Group-name decisions remembered from the Excel imports. Forgetting one makes the next
 * import propose it again.
 */
export function GroupAliasesPanel({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("settings.groupAliases");
  const rows = useGroupAliases(e);
  const forget = useForgetGroupAlias(e);
  const text = useErrorText();

  const detail = (row: GroupAlias) => {
    if (row.kind === "alias")
      return t("aliasDetail", { alias: row.alias_key ?? "", group: row.group_key ?? "" });
    const groups = (row.group_keys ?? []).join(", ");
    return row.section_name ? t("sectionDetail", { name: row.section_name, groups }) : groups;
  };

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 className="text-[20px] font-bold">{t("title")}</h2>
        <p className="text-[13px] text-muted-foreground">{t("intro")}</p>
      </div>
      {rows.isPending ? (
        <LoadingState />
      ) : rows.isError ? (
        <ErrorState error={rows.error} onRetry={() => void rows.refetch()} />
      ) : rows.data.length === 0 ? (
        <p className="text-[13px] text-muted-foreground">{t("empty")}</p>
      ) : (
        <Table className="text-[13px]">
          <TableHeader>
            <TableRow>
              <TableHead>{t("kind")}</TableHead>
              <TableHead>{t("decision")}</TableHead>
              <TableHead>{t("detail")}</TableHead>
              <TableHead>
                <span className="sr-only">{t("actions")}</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.data.map((row) => (
              <TableRow key={row.id}>
                <TableCell>{t(row.kind)}</TableCell>
                <TableCell>{t(row.decision)}</TableCell>
                <TableCell className="whitespace-normal">{detail(row)}</TableCell>
                <TableCell className="text-end">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={forget.isPending}
                    aria-label={t("forgetLabel", { detail: detail(row) })}
                    onClick={() =>
                      forget.mutate(row.id, {
                        onSuccess: () => toast.success(t("forgotten")),
                        onError: (problem: ApiProblem) => {
                          const [item] = problem.problem.errors;
                          toast.error(item ? text.message(item) : problem.problem.detail);
                        },
                      })
                    }
                  >
                    <Trash2 aria-hidden="true" />
                    {t("forget")}
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
