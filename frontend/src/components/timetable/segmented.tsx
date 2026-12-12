"use client";

import { useId } from "react";

import { cn } from "@/lib/utils";

/**
 * A small set of exclusive choices shown side by side: real radio buttons (one tab stop,
 * arrow keys, inverted in RTL by the browser) styled as a segmented pill.
 */
export function Segmented<T extends string>({
  legend,
  value,
  options,
  onChange,
  disabled,
  className,
}: {
  legend: string;
  value: T;
  options: readonly { value: T; label: string; hint?: string }[];
  onChange: (value: T) => void;
  disabled?: boolean;
  className?: string;
}) {
  const name = useId();
  return (
    <fieldset className={cn("flex flex-col gap-1.5", className)} disabled={disabled}>
      <legend className="label-caps mb-1.5">{legend}</legend>
      <div className="inline-flex w-fit rounded-md border border-border bg-background p-0.5">
        {options.map((option) => (
          <label
            key={option.value}
            className={cn(
              "flex cursor-pointer items-center gap-1.5 rounded-[4px] px-3 py-1.5 text-[13px] font-semibold text-muted-foreground transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ring",
              option.value === value
                ? "bg-surface-2 text-foreground"
                : "hover:text-foreground has-[:disabled]:cursor-not-allowed",
            )}
          >
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={option.value === value}
              onChange={() => onChange(option.value)}
              className="sr-only"
            />
            {option.label}
            {option.hint && <span className="font-normal opacity-75">{option.hint}</span>}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
