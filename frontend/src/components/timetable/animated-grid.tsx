"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useState, type ComponentProps, type CSSProperties, type ReactNode } from "react";

import { staggerMs, viewTransition, type KeyedPlacement } from "@/lib/match-sessions";

import { TimetableGrid } from "./timetable-grid";

/** docs/design.md, section 6. */
const FLIP = { duration: 0.5, ease: [0.34, 1.4, 0.64, 1] as const }; // ease-out, slight rebound
const SLIDE = { duration: 0.7, ease: [0.22, 1, 0.36, 1] as const };
const FADE = { duration: 0.2, ease: "easeOut" as const };

type Props = Omit<ComponentProps<typeof TimetableGrid>, "renderTile" | "wrapTiles" | "tiles"> & {
  tiles: readonly KeyedPlacement[];
};

/**
 * The grid of one view, animated from the real events only:
 * - a tile entering the view (first solution, rooms assigned, room changed) turns over as it
 *   lands, in order of arrival;
 * - a tile on another slot slides there, outlined in white while it moves;
 * - a tile leaving the view fades out.
 * Mounted once per view: switching views shows the new one without replaying arrivals. With
 * prefers-reduced-motion, tiles are simply placed.
 */
export function AnimatedGrid({ tiles, ...props }: Props) {
  const reduce = useReducedMotion() ?? false;
  const [seen, setSeen] = useState({
    tiles,
    delays: new Map<string, number>(),
    moved: new Set<string>(),
  });

  let current = seen;
  if (seen.tiles !== tiles) {
    // A new solution (derived state): what entered, in which order, and what moved.
    const step = viewTransition(seen.tiles, tiles);
    const gap = staggerMs(step.entered.length);
    current = {
      tiles,
      delays: new Map(step.entered.map((key, rank) => [key, (rank * gap) / 1000])),
      moved: new Set(step.moved),
    };
    setSeen(current);
  }

  return (
    <TimetableGrid
      {...props}
      tiles={tiles}
      wrapTiles={(children) => <AnimatePresence initial={false}>{children}</AnimatePresence>}
      renderTile={(tile, content, style) => (
        <AnimatedTile
          key={tile.key}
          tileKey={tile.key}
          style={style}
          delay={current.delays.get(tile.key) ?? 0}
          entering={current.delays.has(tile.key)}
          moved={current.moved.has(tile.key)}
          reduce={reduce}
        >
          {content}
        </AnimatedTile>
      )}
    />
  );
}

function AnimatedTile({
  tileKey,
  style,
  delay,
  entering,
  moved,
  reduce,
  children,
}: {
  tileKey: string;
  style: CSSProperties;
  delay: number;
  entering: boolean;
  moved: boolean;
  reduce: boolean;
  children: ReactNode;
}) {
  const [moving, setMoving] = useState(false);
  return (
    <motion.li
      data-key={tileKey}
      data-entering={entering || undefined}
      data-delay-ms={entering ? Math.round(delay * 1000) : undefined}
      data-moved={moved || undefined}
      data-moving={moving || undefined}
      className="relative list-none rounded-md data-moving:z-20 data-moving:outline-[3px] data-moving:outline-white data-moving:outline-solid"
      style={{ ...style, transformPerspective: 800 }}
      layout={reduce ? false : "position"}
      initial={reduce ? false : { rotateX: -85, opacity: 0 }}
      animate={{ rotateX: 0, opacity: 1 }}
      exit={reduce ? { opacity: 0, transition: { duration: 0 } } : { opacity: 0, transition: FADE }}
      transition={{
        rotateX: { ...FLIP, delay },
        opacity: { duration: 0.15, delay },
        layout: SLIDE,
      }}
      onLayoutAnimationStart={() => setMoving(true)}
      onLayoutAnimationComplete={() => setMoving(false)}
    >
      {children}
    </motion.li>
  );
}
