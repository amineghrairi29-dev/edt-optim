import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { DashboardScreen } from "@/components/dashboard/dashboard-screen";
import { LoadingState } from "@/components/states";

export async function generateMetadata() {
  return { title: (await getTranslations("dashboard"))("title") };
}

export default async function Page({ params }: { params: Promise<{ establishmentId: string }> }) {
  const { establishmentId } = await params;
  return (
    <Suspense fallback={<LoadingState />}>
      <DashboardScreen establishmentId={establishmentId} />
    </Suspense>
  );
}
