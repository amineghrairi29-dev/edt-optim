import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { PublicScreen } from "@/components/public/public-screen";

export async function generateMetadata() {
  return { title: (await getTranslations("public"))("title") };
}

export default async function Page({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return (
    <Suspense>
      <PublicScreen token={token} />
    </Suspense>
  );
}
