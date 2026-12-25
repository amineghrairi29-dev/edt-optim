import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { LoadingState } from "@/components/states";
import { VersionsScreen } from "@/components/versions/versions-screen";

export async function generateMetadata() {
  return { title: (await getTranslations("versions"))("title") };
}

export default async function Page({ params }: { params: Promise<{ establishmentId: string }> }) {
  const { establishmentId } = await params;
  return (
    <Suspense fallback={<LoadingState />}>
      <VersionsScreen establishmentId={establishmentId} />
    </Suspense>
  );
}
