"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { LocaleSwitcher } from "@/components/locale-switcher";
import { Logo } from "@/components/logo";
import { tileStyle, type TileName } from "@/lib/tiles";

/*
 * A week of a timetable, already laid: five days, two blocks of two periods with the lunch
 * break between them. A null cell is a free period (dashed). Static on purpose: the
 * animations of the product show the solver at work, they never decorate (design.md §6).
 */
const C: TileName = "cobalt";
const S: TileName = "saffron";
const T: TileName = "terracotta";
const Q: TileName = "turquoise";
const K: TileName = "sky";
const M: TileName = "mauve";
const O: TileName = "olive";
const R: TileName = "rose";
const MORNING: (TileName | null)[][] = [
  [C, S, null, T, Q],
  [C, K, M, T, null],
];
const AFTERNOON: (TileName | null)[][] = [
  [O, null, R, Q, S],
  [O, M, R, null, K],
];

function Row({ cells }: { cells: (TileName | null)[] }) {
  return cells.map((tile, i) =>
    tile ? (
      <span
        key={i}
        className="relative aspect-square rounded-[6px]"
        style={{ background: tileStyle(tile).background }}
      >
        {/* The signature diamond, in a corner of some tiles (one motif per element). */}
        {i % 2 === 0 && (
          <span className="diamond absolute end-2 top-2 size-1.5 text-white/70" aria-hidden />
        )}
      </span>
    ) : (
      <span key={i} className="aspect-square rounded-[6px] border border-dashed border-border" />
    ),
  );
}

function Mosaic() {
  const t = useTranslations("auth");
  return (
    <div
      role="img"
      aria-label={t("mosaicLabel")}
      className="grid w-full max-w-md grid-cols-5 gap-2"
    >
      {MORNING.map((cells, i) => (
        <Row key={`m${i}`} cells={cells} />
      ))}
      {/* Lunch break band. */}
      <span className="col-span-5 flex h-7 items-center justify-center gap-3 rounded-[6px] bg-surface">
        <span className="diamond size-1.5 text-muted-foreground" aria-hidden />
      </span>
      {AFTERNOON.map((cells, i) => (
        <Row key={`a${i}`} cells={cells} />
      ))}
    </div>
  );
}

/** Pages open without a session (login, invitation, reset): mosaic on one side, form on the other. */
export function AuthLayout({ title, children }: { title: string; children: ReactNode }) {
  const ta = useTranslations("app");
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1.1fr_1fr]">
      <aside className="hidden flex-col justify-between gap-10 border-e border-border bg-surface/40 p-12 lg:flex">
        <div className="flex items-center gap-3">
          <Logo size={36} />
          <span className="font-heading text-[28px] font-bold">{ta("name")}</span>
        </div>
        <Mosaic />
        <p className="max-w-md font-heading text-[28px] leading-snug font-medium">
          {ta("tagline")}
        </p>
      </aside>
      <main id="main" className="flex flex-col p-8">
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 lg:invisible">
            <Logo size={28} />
            <span className="font-heading text-[20px] font-bold">{ta("name")}</span>
          </div>
          <LocaleSwitcher />
        </div>
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center gap-6 py-10">
          <h1 className="font-heading text-[40px] leading-tight font-bold">
            <span className="diamond me-3 size-2.5 align-middle text-primary" aria-hidden />
            {title}
          </h1>
          {children}
        </div>
      </main>
    </div>
  );
}
