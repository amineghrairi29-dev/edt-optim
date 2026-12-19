"use client";

import { useTranslations } from "next-intl";
import { toast } from "sonner";

import { useCanEdit, useSetSubjectColour } from "@/api/queries";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useErrorText } from "@/lib/use-error-text";
import { isTileName, TILE_NAMES, tileStyle, type TileName } from "@/lib/tiles";

function Dot({ tile }: { tile: TileName }) {
  return (
    <span
      aria-hidden="true"
      data-tile={tile}
      className="inline-block size-3 shrink-0 rounded-full"
      style={{ background: tileStyle(tile).background }}
    />
  );
}

/**
 * The colour of a subject, chosen among the ten of the palette. Each colour says which other
 * subjects already use it: sharing one is allowed, the name stays on every tile.
 */
export function SubjectColourPicker({
  establishmentId,
  subjectId,
  subjectName,
  colour,
  usedBy,
}: {
  establishmentId: string;
  subjectId: string;
  subjectName: string;
  colour: TileName;
  /** Names of the other current subjects, per colour. */
  usedBy: ReadonlyMap<TileName, readonly string[]>;
}) {
  const t = useTranslations("colours");
  const text = useErrorText();
  const save = useSetSubjectColour(establishmentId);
  const canEdit = useCanEdit(establishmentId);
  if (!canEdit) {
    return (
      <span className="flex items-center gap-2">
        <Dot tile={colour} />
        {t(colour)}
      </span>
    );
  }
  return (
    <Select
      value={colour}
      disabled={save.isPending}
      onValueChange={(value) => {
        if (!isTileName(value) || value === colour) return;
        save.mutate(
          { id: subjectId, colour: value },
          {
            onSuccess: () => toast.success(t("saved", { name: subjectName, colour: t(value) })),
            onError: (error) => {
              const [item] = error.problem.errors;
              toast.error(item ? text.message(item) : error.problem.detail);
            },
          },
        );
      }}
    >
      <SelectTrigger size="sm" aria-label={t("label", { name: subjectName })}>
        <SelectValue>
          <Dot tile={colour} />
          {t(colour)}
        </SelectValue>
      </SelectTrigger>
      <SelectContent>
        {TILE_NAMES.map((name) => {
          const others = usedBy.get(name) ?? [];
          return (
            <SelectItem key={name} value={name}>
              <Dot tile={name} />
              <span>{t(name)}</span>
              <span className="text-[12px] text-muted-foreground">
                {others.length ? t("usedBy", { names: others.join(", ") }) : t("free")}
              </span>
            </SelectItem>
          );
        })}
      </SelectContent>
    </Select>
  );
}
