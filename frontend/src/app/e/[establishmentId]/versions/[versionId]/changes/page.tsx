import { getTranslations } from "next-intl/server";

import { ChangesScreen } from "@/components/versions/changes-screen";

export async function generateMetadata() {
  return { title: (await getTranslations("versions"))("detail.changes") };
}

export default async function Page({
  params,
}: {
  params: Promise<{ establishmentId: string; versionId: string }>;
}) {
  const { establishmentId, versionId } = await params;
  return <ChangesScreen establishmentId={establishmentId} versionId={versionId} />;
}
