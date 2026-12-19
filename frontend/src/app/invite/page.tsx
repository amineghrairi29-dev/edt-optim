import { getTranslations } from "next-intl/server";

import { LinkScreen } from "@/components/auth/link-screen";

export async function generateMetadata() {
  return {
    title: (await getTranslations("auth"))("inviteTitle"),
    // The link's token is in the fragment; send no Referer anyway.
    referrer: "no-referrer" as const,
  };
}

export default function Page() {
  return <LinkScreen kind="invite" />;
}
