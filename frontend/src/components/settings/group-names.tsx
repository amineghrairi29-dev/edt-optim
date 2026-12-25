"use client";

import { CircleAlert, Check, History } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, type ReactNode } from "react";

import type { NamingChoices, NamingReport, Schemas } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Option = Schemas["SectionOptionRead"];
type Proposal = Schemas["SectionProposalRead"];
type Alias = { spelling: string; group_id: string };
/** A side of a section proposal: one of its options, or none of them (all refused). */
export type SectionPick = Option | "none" | null;

const sameGroups = (a: readonly string[], b: readonly string[]) =>
  a.length === b.length && [...a].sort().join("\n") === [...b].sort().join("\n");
const sameAlias = (a: Alias, b: Alias) => a.spelling === b.spelling && a.group_id === b.group_id;

export function proposalCount(report: NamingReport | undefined): number {
  return (report?.same_group?.length ?? 0) + (report?.sections?.length ?? 0);
}

export function options(p: Proposal): Option[] {
  return [...(p.by_lectures ? [p.by_lectures] : []), ...p.by_names];
}

/** Choices in one order, to compare a draft with what the preview applied. */
function canonical(c: NamingChoices): string {
  const alias = (a: Alias) => `${a.spelling}\u0000${a.group_id}`;
  const groups = (g: readonly string[]) => [...g].sort().join("\u0000");
  return JSON.stringify([
    (c.aliases ?? []).map(alias).sort(),
    (c.refused_aliases ?? []).map(alias).sort(),
    (c.sections ?? []).map((s) => `${s.name}\u0001${groups(s.groups)}\u0001${s.reason}`).sort(),
    (c.refused_sections ?? []).map(groups).sort(),
  ]);
}

export function sameChoices(a: NamingChoices, b: NamingChoices): boolean {
  return canonical(a) === canonical(b);
}

export function aliasDecision(c: NamingChoices, alias: Alias): "accept" | "refuse" | null {
  if ((c.aliases ?? []).some((a) => sameAlias(a, alias))) return "accept";
  if ((c.refused_aliases ?? []).some((a) => sameAlias(a, alias))) return "refuse";
  return null;
}

export function decideAlias(
  c: NamingChoices,
  alias: Alias,
  decision: "accept" | "refuse" | null,
): NamingChoices {
  const aliases = (c.aliases ?? []).filter((a) => !sameAlias(a, alias));
  const refused = (c.refused_aliases ?? []).filter((a) => !sameAlias(a, alias));
  if (decision === "accept") aliases.push(alias);
  if (decision === "refuse") refused.push(alias);
  return { ...c, aliases, refused_aliases: refused };
}

/** The chosen side of a proposal, and the section name given to it. */
export function sectionPick(c: NamingChoices, p: Proposal): { pick: SectionPick; name: string } {
  for (const option of options(p)) {
    const chosen = (c.sections ?? []).find((s) => sameGroups(s.groups, option.groups));
    if (chosen) return { pick: option, name: chosen.name };
  }
  const refused = c.refused_sections ?? [];
  const all = options(p).every((o) => refused.some((r) => sameGroups(r, o.groups)));
  return { pick: all ? "none" : null, name: "" };
}

export function decideSection(
  c: NamingChoices,
  p: Proposal,
  pick: SectionPick,
  name?: string,
): NamingChoices {
  const mine = (groups: readonly string[]) => options(p).some((o) => sameGroups(o.groups, groups));
  const sections = (c.sections ?? []).filter((s) => !mine(s.groups));
  const refused = (c.refused_sections ?? []).filter((g) => !mine(g));
  if (pick === "none") refused.push(...options(p).map((o) => o.groups));
  else if (pick)
    sections.push({ name: name ?? pick.name, groups: pick.groups, reason: pick.reason });
  return { ...c, sections, refused_sections: refused };
}

/** Every sure spelling not decided yet, accepted. */
export function confirmSure(c: NamingChoices, report: NamingReport): NamingChoices {
  let next = c;
  for (const group of report.same_group ?? [])
    for (const a of group.aliases) {
      const alias = { spelling: a.spelling, group_id: group.group_id };
      if (a.confidence === "sure" && aliasDecision(next, alias) === null)
        next = decideAlias(next, alias, "accept");
    }
  return next;
}

/**
 * Proposals on the group names of the workbook: spellings of the same group and sections.
 * Nothing is applied until the user decides and applies (a new preview with the choices).
 */
export function GroupNames({
  report,
  value,
  onChange,
  onApply,
  busy,
}: {
  report: NamingReport;
  value: NamingChoices;
  onChange: (value: NamingChoices) => void;
  onApply: () => void;
  busy: boolean;
}) {
  const t = useTranslations("excel.naming");
  const id = useId();
  const sameGroup = report.same_group ?? [];
  const sections = report.sections ?? [];
  const dirty = !sameChoices(value, report.applied ?? {});
  const unnamed = (value.sections ?? []).some((s) => !s.name.trim());
  const sure = sameGroup.flatMap((g) =>
    g.aliases.filter(
      (a) =>
        a.confidence === "sure" &&
        aliasDecision(value, { spelling: a.spelling, group_id: g.group_id }) === null,
    ),
  ).length;

  return (
    <section
      aria-labelledby={`${id}-title`}
      className="flex flex-col gap-4 rounded-md border border-border p-3"
    >
      <div>
        <h4 id={`${id}-title`} className="text-[16px] font-bold">
          {t("title")}
        </h4>
        <p className="text-[13px] text-muted-foreground">{t("intro")}</p>
      </div>

      {sameGroup.length > 0 && (
        <div className="flex flex-col gap-3">
          <h5 className="font-semibold">{t("sameGroupTitle")}</h5>
          {sameGroup.flatMap((group) =>
            group.aliases.map((a) => {
              const alias = { spelling: a.spelling, group_id: group.group_id };
              const decision = aliasDecision(value, alias);
              const name = `${id}-alias-${group.group_id}-${a.spelling}`;
              return (
                <fieldset key={name} className="flex flex-col gap-2 rounded-md bg-background p-3">
                  <legend className="sr-only">{t("aliasLegend", { spelling: a.spelling })}</legend>
                  <p className="flex flex-wrap items-center gap-2">
                    <span>
                      {t.rich("alias", {
                        spelling: a.spelling,
                        group: `${group.group_name} (${group.group_id})`,
                        n: isolate,
                      })}
                    </span>
                    <Badge>{t(a.confidence)}</Badge>
                    {a.known && <Known label={t("known")} />}
                  </p>
                  <p className="text-[12px] text-muted-foreground">
                    {t(a.in_groups_sheet ? "inGroupsSheet" : "reference")}
                  </p>
                  <div className="flex flex-wrap gap-4">
                    {(["accept", "refuse"] as const).map((choice) => (
                      <Radio
                        key={choice}
                        name={name}
                        label={t(choice === "accept" ? "confirm" : "refuse")}
                        checked={decision === choice}
                        disabled={busy}
                        onChange={() => onChange(decideAlias(value, alias, choice))}
                      />
                    ))}
                  </div>
                </fieldset>
              );
            }),
          )}
        </div>
      )}

      {sections.length > 0 && (
        <div className="flex flex-col gap-3">
          <h5 className="font-semibold">{t("sectionsTitle")}</h5>
          {sections.map((proposal, index) => {
            const { pick, name } = sectionPick(value, proposal);
            const radio = `${id}-section-${index}`;
            return (
              <fieldset key={radio} className="flex flex-col gap-2 rounded-md bg-background p-3">
                <legend className="sr-only">{t("sectionLegend", { index: index + 1 })}</legend>
                {proposal.known && (
                  <p>
                    <Known label={t("known")} />
                  </p>
                )}
                {proposal.conflict && (
                  <p className="flex items-center gap-2 text-[13px] font-semibold">
                    <CircleAlert className="size-4 text-danger" aria-hidden="true" />
                    {t("conflict")}
                  </p>
                )}
                {options(proposal).map((option) => (
                  <Radio
                    key={option.groups.join(",")}
                    name={radio}
                    label={t.rich("option", {
                      name: option.name,
                      groups: option.groups.join(", "),
                      n: isolate,
                    })}
                    hint={
                      option.reason === "shared_lectures"
                        ? t("reason.shared_lectures", { count: option.shared })
                        : t("reason.same_track")
                    }
                    checked={
                      pick !== null && pick !== "none" && sameGroups(pick.groups, option.groups)
                    }
                    disabled={busy}
                    onChange={() => onChange(decideSection(value, proposal, option))}
                  />
                ))}
                <Radio
                  name={radio}
                  label={t("noSection")}
                  checked={pick === "none"}
                  disabled={busy}
                  onChange={() => onChange(decideSection(value, proposal, "none"))}
                />
                {pick !== null && pick !== "none" && (
                  <div className="flex flex-col gap-1 sm:max-w-sm">
                    <Label htmlFor={`${radio}-name`}>{t("sectionName")}</Label>
                    <Input
                      id={`${radio}-name`}
                      value={name}
                      maxLength={200}
                      disabled={busy}
                      onChange={(event) =>
                        onChange(decideSection(value, proposal, pick, event.target.value))
                      }
                    />
                  </div>
                )}
              </fieldset>
            );
          })}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        {sure > 0 && (
          <Button
            type="button"
            variant="outline"
            disabled={busy}
            onClick={() => onChange(confirmSure(value, report))}
          >
            <Check aria-hidden="true" />
            {t("confirmSure", { count: sure })}
          </Button>
        )}
        <Button type="button" disabled={!dirty || unnamed || busy} onClick={onApply}>
          {t("apply")}
        </Button>
        {dirty && <p className="text-[13px] text-muted-foreground">{t("pending")}</p>}
      </div>
    </section>
  );
}

/** A name inside a sentence: isolated, so Latin names stay whole in an Arabic one. */
export function isolate(chunks: ReactNode) {
  return <bdi>{chunks}</bdi>;
}

function Badge({ children }: { children: ReactNode }) {
  return (
    <span className="rounded-sm border border-border px-1.5 py-0.5 text-[12px]">{children}</span>
  );
}

function Known({ label }: { label: string }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-sm bg-select/15 px-1.5 py-0.5 text-[12px]">
      <History className="size-3" aria-hidden="true" />
      {label}
    </span>
  );
}

function Radio({
  name,
  label,
  hint,
  checked,
  disabled,
  onChange,
}: {
  name: string;
  label: ReactNode;
  hint?: string;
  checked: boolean;
  disabled: boolean;
  onChange: () => void;
}) {
  return (
    <label className="flex items-start gap-2 text-[14px]">
      <input
        type="radio"
        name={name}
        checked={checked}
        disabled={disabled}
        onChange={onChange}
        className="mt-1 size-4 accent-primary"
      />
      <span className="flex flex-col">
        <span>{label}</span>
        {hint && <span className="text-[12px] text-muted-foreground">{hint}</span>}
      </span>
    </label>
  );
}
