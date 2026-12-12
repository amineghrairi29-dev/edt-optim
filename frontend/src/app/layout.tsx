import type { Metadata } from "next";
import { Inter, Noto_Kufi_Arabic, Reem_Kufi } from "next/font/google";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { Providers } from "@/components/providers";
import { directionOf, localeOf } from "@/i18n/config";

import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const reemKufi = Reem_Kufi({
  subsets: ["latin", "arabic"],
  weight: ["500", "700"],
  variable: "--font-reem-kufi",
  display: "swap",
});
const notoKufiArabic = Noto_Kufi_Arabic({
  subsets: ["arabic"],
  variable: "--font-noto-kufi-arabic",
  display: "swap",
});

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("app");
  return {
    title: { default: t("name"), template: `%s · ${t("name")}` },
    description: t("tagline"),
  };
}

export default async function RootLayout({ children }: { children: ReactNode }) {
  const locale = localeOf(await getLocale());
  const dir = directionOf(locale);
  return (
    <html
      lang={locale}
      dir={dir}
      className={`${inter.variable} ${reemKufi.variable} ${notoKufiArabic.variable}`}
    >
      <body>
        <NextIntlClientProvider>
          <Providers dir={dir}>{children}</Providers>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
