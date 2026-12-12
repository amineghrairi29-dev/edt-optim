"use client";

import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useTransition } from "react";

import { LOCALE_COOKIE, localeOf, locales, type Locale } from "@/i18n/config";
import { cn } from "@/lib/utils";

function storeLocale(locale: Locale) {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=31536000; samesite=lax`;
}

export function LocaleSwitcher() {
  const t = useTranslations("locale");
  const current = localeOf(useLocale());
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  const choose = (locale: Locale) => {
    storeLocale(locale);
    startTransition(() => router.refresh());
  };

  return (
    <div role="group" aria-label={t("label")} className="flex gap-1" aria-busy={pending}>
      {locales.map((locale) => (
        <button
          key={locale}
          type="button"
          lang={locale}
          aria-pressed={locale === current}
          onClick={() => choose(locale)}
          className={cn(
            "h-8 rounded-md border px-2.5 text-[13px] transition-colors",
            locale === current
              ? "border-primary text-foreground"
              : "border-border text-muted-foreground hover:bg-surface-2",
          )}
        >
          {t(locale)}
        </button>
      ))}
    </div>
  );
}
