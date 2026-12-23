import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { EntityScreen } from "@/components/entity/entity-screen";
import { LoadingState } from "@/components/states";

export async function generateMetadata() {
  return { title: (await getTranslations("nav"))("subgroups") };
}

export default async function Page({ params }: { params: Promise<{ establishmentId: string }> }) {
  const { establishmentId } = await params;
  return (
    <Suspense fallback={<LoadingState />}>
      <EntityScreen establishmentId={establishmentId} kind="subgroups" />
    </Suspense>
  );
}
