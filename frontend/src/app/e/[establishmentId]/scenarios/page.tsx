import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { ScenariosScreen } from "@/components/scenarios/scenarios-screen";
import { LoadingState } from "@/components/states";

export async function generateMetadata() {
  return { title: (await getTranslations("scenarios"))("title") };
}

export default async function Page({ params }: { params: Promise<{ establishmentId: string }> }) {
  const { establishmentId } = await params;
  return (
    <Suspense fallback={<LoadingState />}>
      <ScenariosScreen establishmentId={establishmentId} />
    </Suspense>
  );
}
