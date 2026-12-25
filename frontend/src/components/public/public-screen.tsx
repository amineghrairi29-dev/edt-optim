"use client";

import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ApiProblem, type PublicGroup, type PublicIndex } from "@/api/client";
import { usePublicIndex } from "@/api/queries";
import { LocaleSwitcher } from "@/components/locale-switcher";
import { Logo } from "@/components/logo";
import { LoadingState } from "@/components/states";
import { logoUrl } from "@/lib/branding";
import { type Choice, initialChoice, loadChoice, saveChoice } from "@/lib/public-choice";

import { PublicTimetable } from "./public-timetable";

/**
 * The public page of an establishment: no account, its token in the URL. The visitor picks
 * a group, then a subgroup if it has some; the choice is kept on the device. A QR code of
 * a group (`?g=`) opens on that group.
 */
export function PublicScreen({ token }: { token: string }) {
  const index = usePublicIndex(token);
  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-5xl flex-col gap-5 px-4 py-4 sm:px-6">
      <header className="flex items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          {index.data?.branding.logo ? (
            // eslint-disable-next-line @next/next/no-img-element -- a PNG of the API, sized by its own ratio
            <img
              src={logoUrl(
                `/public/${encodeURIComponent(token)}/logo`,
                index.data.branding.logo.sha256,
              )}
              width={index.data.branding.logo.width}
              height={index.data.branding.logo.height}
              alt=""
              className="h-8 w-auto max-w-20 shrink-0 object-contain"
            />
          ) : (
            <Logo size={30} />
          )}
          <div className="min-w-0">
            <p className="truncate font-heading text-[17px] font-bold">
              {index.data?.establishment}
            </p>
            {index.data && (
              <p className="truncate text-[14px] text-muted-foreground">{index.data.term.label}</p>
            )}
          </div>
        </div>
        <LocaleSwitcher />
      </header>
      <main className="flex flex-1 flex-col gap-5">
        {index.error ? (
          <Unavailable error={index.error} />
        ) : !index.data ? (
          <PublicLoading />
        ) : (
          <Chooser token={token} index={index.data} />
        )}
      </main>
    </div>
  );
}

function PublicLoading() {
  const t = useTranslations("public");
  return <LoadingState label={t("loading")} />;
}

export function Unavailable({ error }: { error: unknown }) {
  const t = useTranslations("public");
  const busy = error instanceof ApiProblem && error.status === 429;
  return (
    <div role="alert" className="flex flex-col gap-2 rounded-xl border border-border p-6">
      <p className="text-[18px] font-semibold">{busy ? t("tooMany") : t("unavailable")}</p>
      {!busy && <p className="text-muted-foreground">{t("unavailableHint")}</p>}
    </div>
  );
}

function Chooser({ token, index }: { token: string; index: PublicIndex }) {
  const search = useSearchParams();
  // undefined: nothing picked on this visit yet (start from the link or the device).
  const [picked, setPicked] = useState<Choice | null | undefined>(undefined);
  const [pending, setPending] = useState<PublicGroup | null>(null);
  const choice =
    picked !== undefined ? picked : initialChoice(index.groups, search.get("g"), loadChoice(token));

  const choose = (next: Choice | null) => {
    saveChoice(token, next);
    setPicked(next);
    setPending(null);
  };

  if (pending) {
    return <SubgroupPicker group={pending} onChoose={choose} onBack={() => setPending(null)} />;
  }
  if (choice === null) {
    return (
      <GroupPicker
        groups={index.groups}
        onChoose={(group) =>
          group.subgroups.length > 0
            ? setPending(group)
            : choose({ group: group.id, subgroup: null })
        }
      />
    );
  }
  return <PublicTimetable token={token} choice={choice} onChangeGroup={() => choose(null)} />;
}

const choiceButton =
  "flex min-h-14 w-full items-center rounded-lg border border-border bg-surface px-4 text-start text-[18px] font-semibold transition-colors hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

function GroupPicker({
  groups,
  onChoose,
}: {
  groups: readonly PublicGroup[];
  onChoose: (group: PublicGroup) => void;
}) {
  const t = useTranslations("public");
  return (
    <section aria-labelledby="choose-group" className="flex flex-col gap-3">
      <h1 id="choose-group" className="font-heading text-[26px] font-bold">
        {t("chooseGroup")}
      </h1>
      <ul className="grid gap-2 sm:grid-cols-2">
        {groups.map((group) => (
          <li key={group.id}>
            <button type="button" className={choiceButton} onClick={() => onChoose(group)}>
              {group.name}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function SubgroupPicker({
  group,
  onChoose,
  onBack,
}: {
  group: PublicGroup;
  onChoose: (choice: Choice) => void;
  onBack: () => void;
}) {
  const t = useTranslations("public");
  return (
    <section aria-labelledby="choose-subgroup" className="flex flex-col gap-3">
      <button
        type="button"
        onClick={onBack}
        className="w-fit text-[15px] text-muted-foreground underline underline-offset-4"
      >
        {t("back")}
      </button>
      <h1 id="choose-subgroup" className="font-heading text-[26px] font-bold">
        {t("chooseSubgroup")}
        <span className="block text-[17px] font-semibold text-muted-foreground">{group.name}</span>
      </h1>
      <ul className="grid gap-2 sm:grid-cols-2">
        {group.subgroups.map((sub) => (
          <li key={sub.id}>
            <button
              type="button"
              className={choiceButton}
              onClick={() => onChoose({ group: group.id, subgroup: sub.id })}
            >
              {sub.name}
            </button>
          </li>
        ))}
        <li>
          <button
            type="button"
            className={choiceButton}
            onClick={() => onChoose({ group: group.id, subgroup: null })}
          >
            {t("wholeGroup")}
          </button>
        </li>
      </ul>
    </section>
  );
}
