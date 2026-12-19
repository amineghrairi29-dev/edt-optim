import { getTranslations } from "next-intl/server";

import { PasswordScreen } from "@/components/account/password-screen";

export async function generateMetadata() {
  return { title: (await getTranslations("account"))("title") };
}

export default function Page() {
  return <PasswordScreen />;
}
