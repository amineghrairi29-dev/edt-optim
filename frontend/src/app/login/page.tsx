import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { LoginScreen } from "@/components/auth/login-screen";

export async function generateMetadata() {
  return { title: (await getTranslations("auth"))("loginTitle") };
}

export default function Page() {
  // useSearchParams (?next=) needs a Suspense boundary.
  return (
    <Suspense>
      <LoginScreen />
    </Suspense>
  );
}
