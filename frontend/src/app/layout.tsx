import type { Metadata } from "next";
import { Inter, Reem_Kufi } from "next/font/google";
import localFont from "next/font/local";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { Providers } from "@/components/providers";
import { directionOf, localeOf } from "@/i18n/config";

import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const reemKufi = Reem_Kufi({
  subsets: ["latin"],
  weight: ["500", "700"],
  variable: "--font-reem-kufi",
  display: "swap",
});
/*
 * Arabic: Cairo (text) and Kufam (headings), the fonts of the PDF exports (docs/design.md).
 * Arabic-only files and unicode-range: Latin letters, digits and spaces keep Inter and
 * Reem Kufi, whatever the order of the font stack. Font loader options must be literals.
 */
const cairo = localFont({
  src: "../fonts/Cairo-Arabic.woff2",
  weight: "200 1000",
  variable: "--font-cairo",
  display: "swap",
  declarations: [
    {
      prop: "unicode-range",
      value: "U+0600-06FF, U+0750-077F, U+0870-08FF, U+FB50-FDFF, U+FE70-FEFF, U+200C-200F",
    },
  ],
});
const kufam = localFont({
  src: "../fonts/Kufam-Arabic.woff2",
  weight: "400 900",
  variable: "--font-kufam",
  display: "swap",
  declarations: [
    {
      prop: "unicode-range",
      value: "U+0600-06FF, U+0750-077F, U+0870-08FF, U+FB50-FDFF, U+FE70-FEFF, U+200C-200F",
    },
  ],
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
      className={`${inter.variable} ${reemKufi.variable} ${cairo.variable} ${kufam.variable}`}
    >
      <body>
        <NextIntlClientProvider>
          <Providers dir={dir}>{children}</Providers>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
