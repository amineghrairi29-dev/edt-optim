import { getTranslations } from "next-intl/server";

import { EmptyState } from "@/components/states";

export async function generateMetadata() {
  return { title: (await getTranslations("timetable"))("title") };
}

/** The timetable itself arrives with step 7b (generation, SSE, display). */
export default async function TimetablePage() {
  const t = await getTranslations("timetable");
  return (
    <section aria-labelledby="page-title" className="flex flex-col gap-6">
      <h1 id="page-title" className="text-[28px] font-bold">
        {t("title")}
      </h1>
      <EmptyState message={t("comingSoon")} />
    </section>
  );
}
