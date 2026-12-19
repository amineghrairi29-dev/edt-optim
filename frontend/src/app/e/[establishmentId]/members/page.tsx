import { getTranslations } from "next-intl/server";

import { MembersScreen } from "@/components/members/members-screen";

export async function generateMetadata() {
  return { title: (await getTranslations("nav"))("members") };
}

export default async function Page({ params }: { params: Promise<{ establishmentId: string }> }) {
  const { establishmentId } = await params;
  return <MembersScreen establishmentId={establishmentId} />;
}
