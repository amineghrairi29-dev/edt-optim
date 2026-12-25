import localFont from "next/font/local";

/*
 * The fonts of the charter catalogue (backend app/branding/fonts.py), served locally: woff2
 * files reduced to one script each (backend app/export/fonts/README.md), the same as the PDFs.
 * Arabic files also carry a unicode-range: Latin letters, digits and spaces keep the Latin font,
 * whatever the order of the stack. Font loader options must be literals.
 *
 * Inter / Cairo (text) and Reem Kufi / Kufam (headings) are the Zellige defaults, preloaded.
 * The others are declared without preload: a browser downloads them only on a page whose
 * charter uses them (components/brand-style.tsx).
 */

export const inter = localFont({
  src: "../fonts/Inter-Latin.woff2",
  weight: "100 900",
  variable: "--font-inter",
  display: "swap",
});
export const reemKufi = localFont({
  src: "../fonts/ReemKufi-Latin.woff2",
  weight: "400 700",
  variable: "--font-reem-kufi",
  display: "swap",
});
export const cairo = localFont({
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
export const kufam = localFont({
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
export const poppins = localFont({
  src: [
    { path: "../fonts/Poppins-Latin-Regular.woff2", weight: "400" },
    { path: "../fonts/Poppins-Latin-SemiBold.woff2", weight: "600" },
    { path: "../fonts/Poppins-Latin-Bold.woff2", weight: "700" },
  ],
  variable: "--font-poppins",
  display: "swap",
  preload: false,
});
export const tajawal = localFont({
  src: [
    { path: "../fonts/Tajawal-Arabic-Regular.woff2", weight: "400" },
    { path: "../fonts/Tajawal-Arabic-Medium.woff2", weight: "500" },
    { path: "../fonts/Tajawal-Arabic-Bold.woff2", weight: "700" },
  ],
  variable: "--font-tajawal",
  display: "swap",
  preload: false,
  declarations: [
    {
      prop: "unicode-range",
      value: "U+0600-06FF, U+0750-077F, U+0870-08FF, U+FB50-FDFF, U+FE70-FEFF, U+200C-200F",
    },
  ],
});
export const montserrat = localFont({
  src: "../fonts/Montserrat-Latin.woff2",
  weight: "100 900",
  variable: "--font-montserrat",
  display: "swap",
  preload: false,
});
export const alexandria = localFont({
  src: "../fonts/Alexandria-Arabic.woff2",
  weight: "100 900",
  variable: "--font-alexandria",
  display: "swap",
  preload: false,
  declarations: [
    {
      prop: "unicode-range",
      value: "U+0600-06FF, U+0750-077F, U+0870-08FF, U+FB50-FDFF, U+FE70-FEFF, U+200C-200F",
    },
  ],
});

/** Every font variable, on <html>: a charter only switches which ones the stacks name. */
export const FONT_VARIABLES = [
  inter,
  reemKufi,
  cairo,
  kufam,
  poppins,
  tajawal,
  montserrat,
  alexandria,
]
  .map((font) => font.variable)
  .join(" ");
