import { cookies } from "next/headers";
import { getRequestConfig } from "next-intl/server";

import fr from "../../messages/fr.json";
import { defaultLocale, intlLocaleOf, isLocale, LOCALE_COOKIE } from "./config";
import { mergeMessages, type Messages } from "./merge";

// No locale in the URL: the choice lives in a cookie (admin application, no SEO).
export default getRequestConfig(async () => {
  const stored = (await cookies()).get(LOCALE_COOKIE)?.value;
  const locale = isLocale(stored) ? stored : defaultLocale;
  if (locale === "fr") return { locale, messages: fr };
  const own = (await import(`../../messages/${locale}.json`)).default as Messages;
  return { locale: intlLocaleOf(locale), messages: mergeMessages(fr, own) };
});
