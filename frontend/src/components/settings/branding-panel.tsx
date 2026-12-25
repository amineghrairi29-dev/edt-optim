"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ImageUp, RotateCcw, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { toast } from "sonner";

import type { ApiProblem, Schemas } from "@/api/client";
import { branding } from "@/api/endpoints";
import { keys, useBranding, useBrandingCatalogue } from "@/api/queries";
import { ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { FONT_STACKS, type FontKey, logoUrl, type ThemeTokens } from "@/lib/branding";
import { useErrorText } from "@/lib/use-error-text";

type BrandingRead = Schemas["BrandingRead"];
type BrandingInput = Schemas["BrandingInput"];
type Catalogue = Schemas["BrandingCatalogue"];
type Draft = {
  primary: string;
  secondary: string;
  accent: string;
  font_heading: FontKey;
  font_text: FontKey;
  preset: Schemas["PresetKey"] | null;
};

const ROLES = ["primary", "secondary", "accent"] as const;
const THEMES = ["night", "day", "print"] as const;
/** The page behind each theme's swatches (globals.css, app/export/templates). */
const BACKGROUND: Record<(typeof THEMES)[number], string> = {
  night: "#071A3D",
  day: "#FFF8EC",
  print: "#FFFFFF",
};
const HEX = /^#[0-9a-f]{6}$/i;

function draftOf(read: BrandingRead): Draft {
  // Without a charter, the colours served on the night theme (Zellige) are the start.
  return {
    primary: read.primary ?? read.palette.night.primary.color,
    secondary: read.secondary ?? read.palette.night.secondary.color,
    accent: read.accent ?? read.palette.night.accent.color,
    font_heading: read.font_heading,
    font_text: read.font_text,
    preset: read.preset,
  };
}

/**
 * The establishment's charter: three colour roles, the fonts of titles and text, a logo.
 * Colours too pale or too dark for a theme are corrected by the API (lightness only); the
 * preview shows what each theme will serve, and why.
 */
export function BrandingPanel({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("settings.branding");
  const read = useBranding(e);
  const catalogue = useBrandingCatalogue();
  return (
    <section aria-labelledby="branding" className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <h2 id="branding" className="text-[20px] font-bold">
          {t("title")}
        </h2>
        <p className="text-muted-foreground">{t("intro")}</p>
      </div>
      {read.isPending || catalogue.isPending ? (
        <LoadingState />
      ) : read.isError ? (
        <ErrorState error={read.error} onRetry={() => void read.refetch()} />
      ) : catalogue.isError ? (
        <ErrorState error={catalogue.error} onRetry={() => void catalogue.refetch()} />
      ) : (
        <>
          {/* Remount after a save or a reset: the form starts from what is stored. */}
          <CharterForm
            key={read.data.updated_at ?? "default"}
            establishmentId={e}
            read={read.data}
            catalogue={catalogue.data}
          />
          <LogoField establishmentId={e} logo={read.data.logo} />
        </>
      )}
    </section>
  );
}

function CharterForm({
  establishmentId: e,
  read,
  catalogue,
}: {
  establishmentId: string;
  read: BrandingRead;
  catalogue: Catalogue;
}) {
  const t = useTranslations("settings.branding");
  const tc = useTranslations("common");
  const text = useErrorText();
  const router = useRouter();
  const client = useQueryClient();
  const formId = useId();
  const [draft, setDraft] = useState<Draft>(() => draftOf(read));
  const valid = ROLES.every((role) => HEX.test(draft[role]));
  const body: BrandingInput = { ...draft };
  const debounced = useDebounced(body, 300);

  // The stored charter is already served with its palette: a preview only for a change.
  const [initial] = useState(() => JSON.stringify(draftOf(read)));
  const changed = JSON.stringify(debounced) !== initial;
  const preview = useQuery({
    queryKey: [...keys.branding(e), "preview", debounced],
    queryFn: () => branding.preview(e, debounced),
    enabled: changed && ROLES.every((role) => HEX.test(debounced[role])),
    placeholderData: (previous) => previous,
  });
  const palette = (changed && preview.data) || read.palette;

  const stored = async (next: BrandingRead | null) => {
    if (next) client.setQueryData(keys.branding(e), next);
    else await client.invalidateQueries({ queryKey: keys.branding(e) });
    // The charter is rendered by the server (layout): fetch it again.
    router.refresh();
  };
  const save = useMutation<BrandingRead, ApiProblem, BrandingInput>({
    mutationFn: (value) => branding.put(e, value),
    onSuccess: async (next) => {
      toast.success(tc("saved"));
      await stored(next);
    },
  });
  const reset = useMutation<unknown, ApiProblem, void>({
    mutationFn: () => branding.reset(e),
    onSuccess: async () => {
      toast.success(t("resetDone"));
      await stored(null);
    },
  });
  const error = save.error?.problem.errors[0] ?? reset.error?.problem.errors[0];

  const set = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, preset: null, ...patch }));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (valid) save.mutate(body);
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-5" aria-describedby={`${formId}-hint`}>
      <div className="flex flex-col gap-2">
        <p className="label-caps">{t("presets")}</p>
        <div className="flex flex-wrap gap-2">
          {catalogue.presets.map((preset) => (
            <Button
              key={preset.key}
              type="button"
              variant="outline"
              aria-pressed={draft.preset === preset.key}
              onClick={() =>
                setDraft({
                  primary: preset.primary,
                  secondary: preset.secondary,
                  accent: preset.accent,
                  font_heading: preset.font_heading,
                  font_text: preset.font_text,
                  preset: preset.key,
                })
              }
            >
              <span className="flex" aria-hidden="true">
                {[preset.primary, preset.secondary, preset.accent].map((color) => (
                  <span key={color} className="size-3 rounded-sm" style={{ background: color }} />
                ))}
              </span>
              {preset.label}
            </Button>
          ))}
          <Button
            type="button"
            variant="outline"
            disabled={!read.custom || reset.isPending}
            onClick={() => reset.mutate()}
          >
            <RotateCcw aria-hidden="true" />
            {t("reset")}
          </Button>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        {ROLES.map((role) => {
          const id = `${formId}-${role}`;
          return (
            <div key={role} className="flex flex-col gap-1.5">
              <Label htmlFor={id}>{t(role)}</Label>
              <div className="flex items-center gap-2">
                <input
                  type="color"
                  aria-label={t("pick", { role: t(role) })}
                  value={HEX.test(draft[role]) ? draft[role].toLowerCase() : "#000000"}
                  onChange={(ev) => set({ [role]: ev.target.value.toUpperCase() })}
                  className="h-9 w-11 shrink-0 cursor-pointer rounded-md border border-border bg-transparent"
                />
                <Input
                  id={id}
                  dir="ltr"
                  value={draft[role]}
                  maxLength={7}
                  onChange={(ev) => set({ [role]: ev.target.value.trim() })}
                  aria-invalid={HEX.test(draft[role]) ? undefined : true}
                  className="font-mono"
                />
              </div>
              <p className="text-[13px] text-muted-foreground">{t(`${role}Hint`)}</p>
            </div>
          );
        })}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        {(["font_heading", "font_text"] as const).map((field) => {
          const id = `${formId}-${field}`;
          return (
            <div key={field} className="flex flex-col gap-1.5">
              <Label htmlFor={id}>{t(field)}</Label>
              <Select value={draft[field]} onValueChange={(value) => set({ [field]: value })}>
                <SelectTrigger id={id}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {catalogue.fonts.map((font) => (
                    <SelectItem key={font.key} value={font.key}>
                      <span style={{ fontFamily: FONT_STACKS[font.key] }}>{font.label}</span>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          );
        })}
      </div>

      <Preview palette={palette} draft={draft} />
      <Adjustments adjustments={palette.adjustments} />

      <p id={`${formId}-hint`} className="text-[13px] text-muted-foreground">
        {t("hint")}
      </p>
      {error && (
        <p role="alert" className="text-[13px] text-danger">
          {text.message(error)}
        </p>
      )}
      <Button type="submit" disabled={!valid || save.isPending} className="self-start">
        {tc("save")}
      </Button>
    </form>
  );
}

function useDebounced<T>(value: T, delay: number): T {
  const json = JSON.stringify(value);
  const [current, setCurrent] = useState(json);
  useEffect(() => {
    const timer = setTimeout(() => setCurrent(json), delay);
    return () => clearTimeout(timer);
  }, [json, delay]);
  return JSON.parse(current) as T;
}

/** What each theme will serve: a button, a selected tab, a badge, on that theme's page. */
function Preview({ palette, draft }: { palette: Schemas["BrandingPalette"]; draft: Draft }) {
  const t = useTranslations("settings.branding");
  return (
    <div className="flex flex-col gap-2">
      <p className="label-caps">{t("preview")}</p>
      <div className="grid gap-3 sm:grid-cols-3">
        {THEMES.map((theme) => (
          <ThemeSample
            key={theme}
            label={t(`theme.${theme}`)}
            tokens={palette[theme]}
            background={BACKGROUND[theme]}
            dark={theme === "night"}
            draft={draft}
          />
        ))}
      </div>
    </div>
  );
}

function ThemeSample({
  label,
  tokens,
  background,
  dark,
  draft,
}: {
  label: string;
  tokens: ThemeTokens;
  background: string;
  dark: boolean;
  draft: Draft;
}) {
  const t = useTranslations("settings.branding");
  return (
    <figure
      data-theme-sample={label}
      className="flex flex-col gap-3 rounded-lg border border-border p-4"
      style={{ background, color: dark ? "#F4ECD8" : "#0A2A66" }}
    >
      <figcaption
        className="text-[15px] font-bold"
        style={{ fontFamily: FONT_STACKS[draft.font_heading] }}
      >
        {label}
      </figcaption>
      {/* One line per script: each reads in its own direction, in the text font. */}
      <div className="text-[13px]" style={{ fontFamily: FONT_STACKS[draft.font_text] }}>
        <p lang="fr" dir="ltr">
          {t("sampleLatin")}
        </p>
        <p lang="ar" dir="rtl">
          {t("sampleArabic")}
        </p>
      </div>
      <div className="flex flex-wrap gap-2 text-[13px] font-semibold">
        {ROLES.map((role) => (
          <span
            key={role}
            className="rounded-md px-2.5 py-1"
            style={{ background: tokens[role].color, color: tokens[role].ink }}
            title={tokens[role].color}
          >
            {t(`${role}Short`)}
          </span>
        ))}
      </div>
    </figure>
  );
}

function Adjustments({ adjustments }: { adjustments: Schemas["BrandingAdjustment"][] }) {
  const t = useTranslations("settings.branding");
  if (adjustments.length === 0) return null;
  return (
    <div className="flex flex-col gap-2 rounded-md bg-surface-2 p-3">
      <p className="text-[14px] font-semibold">{t("adjusted")}</p>
      <ul className="flex flex-col gap-1 text-[13px]">
        {adjustments.map((item) => (
          <li key={`${item.role}-${item.theme}`} className="flex flex-wrap items-center gap-2">
            <span>{t("where", { role: t(item.role), theme: t(`theme.${item.theme}`) })}</span>
            <span dir="ltr" className="flex items-center gap-1 font-mono">
              <Chip color={item.requested} />
              {item.requested}
              <span aria-hidden="true">{"→"}</span>
              <span className="sr-only">{t("becomes")}</span>
              <Chip color={item.applied} />
              {item.applied}
            </span>
            <span className="text-muted-foreground">
              {t("ratio", { ratio: item.ratio.toFixed(1) })}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Chip({ color }: { color: string }) {
  return (
    <span
      aria-hidden="true"
      className="inline-block size-3 rounded-sm border border-border"
      style={{ background: color }}
    />
  );
}

function LogoField({
  establishmentId: e,
  logo,
}: {
  establishmentId: string;
  logo: Schemas["LogoInfo"] | null;
}) {
  const t = useTranslations("settings.branding");
  const text = useErrorText();
  const router = useRouter();
  const client = useQueryClient();
  const fileId = useId();
  const input = useRef<HTMLInputElement>(null);
  const done = async (message: string) => {
    toast.success(message);
    if (input.current) input.current.value = "";
    await client.invalidateQueries({ queryKey: keys.branding(e) });
    router.refresh();
  };
  const upload = useMutation<unknown, ApiProblem, File>({
    mutationFn: (file) => branding.putLogo(e, file),
    onSuccess: () => done(t("logoSaved")),
  });
  const remove = useMutation<unknown, ApiProblem, void>({
    mutationFn: () => branding.deleteLogo(e),
    onSuccess: () => done(t("logoRemoved")),
  });
  const error = upload.error?.problem.errors[0] ?? remove.error?.problem.errors[0];

  return (
    <div className="flex flex-col gap-3 border-t border-border pt-4">
      <h3 className="text-[16px] font-bold">{t("logo")}</h3>
      <div className="flex flex-wrap items-end gap-4">
        {logo && (
          // eslint-disable-next-line @next/next/no-img-element -- a PNG of the API, sized by its own ratio
          <img
            src={logoUrl(branding.logoPath(e), logo.sha256)}
            width={logo.width}
            height={logo.height}
            alt={t("logoAlt")}
            className="h-16 w-auto max-w-48 rounded-md bg-surface-2 object-contain p-1"
          />
        )}
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={fileId}>
            <ImageUp className="size-4" aria-hidden="true" />
            {logo ? t("logoReplace") : t("logoUpload")}
          </Label>
          <Input
            ref={input}
            id={fileId}
            type="file"
            accept="image/png"
            disabled={upload.isPending}
            onChange={(ev) => {
              const file = ev.target.files?.[0];
              if (file) upload.mutate(file);
            }}
            className="h-auto py-2"
          />
        </div>
        {logo && (
          <Button
            type="button"
            variant="outline"
            disabled={remove.isPending}
            onClick={() => remove.mutate()}
          >
            <Trash2 aria-hidden="true" />
            {t("logoRemove")}
          </Button>
        )}
      </div>
      <p className="text-[13px] text-muted-foreground">{t("logoHint")}</p>
      {error && (
        <p role="alert" className="text-[13px] text-danger">
          {text.message(error)}
        </p>
      )}
    </div>
  );
}
