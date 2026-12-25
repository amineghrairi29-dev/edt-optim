import { getTranslations } from "next-intl/server";

import { VersionScreen } from "@/components/versions/version-screen";

export async function generateMetadata() {
  return { title: (await getTranslations("versions"))("title") };
}

export default async function Page({
  params,
}: {
  params: Promise<{ establishmentId: string; versionId: string }>;
}) {
  const { establishmentId, versionId } = await params;
  return <VersionScreen establishmentId={establishmentId} versionId={versionId} />;
}
