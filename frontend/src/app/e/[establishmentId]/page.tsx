import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { LoadingState } from "@/components/states";
import { TimetableScreen } from "@/components/timetable/timetable-screen";

export async function generateMetadata() {
  return { title: (await getTranslations("timetable"))("title") };
}

export default async function TimetablePage({
  params,
}: {
  params: Promise<{ establishmentId: string }>;
}) {
  const { establishmentId } = await params;
  return (
    <Suspense fallback={<LoadingState />}>
      <TimetableScreen establishmentId={establishmentId} />
    </Suspense>
  );
}
