import type { ReactNode } from "react";

import { AppShell } from "@/components/app-shell";

export default async function EstablishmentLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ establishmentId: string }>;
}) {
  const { establishmentId } = await params;
  return <AppShell establishmentId={establishmentId}>{children}</AppShell>;
}
