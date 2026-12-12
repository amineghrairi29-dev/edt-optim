import { getTranslations } from "next-intl/server";

import { SettingsScreen } from "@/components/settings/settings-screen";

export async function generateMetadata() {
  return { title: (await getTranslations("nav"))("settings") };
}

export default async function Page({ params }: { params: Promise<{ establishmentId: string }> }) {
  const { establishmentId } = await params;
  return <SettingsScreen establishmentId={establishmentId} />;
}
