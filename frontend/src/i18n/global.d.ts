import type fr from "../../messages/fr.json";
import type { IntlLocale } from "./config";

declare module "next-intl" {
  interface AppConfig {
    Locale: IntlLocale;
    Messages: typeof fr;
  }
}
