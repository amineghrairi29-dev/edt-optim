import type { ReactNode } from "react";

import type { Schemas } from "@/api/client";
import { AppShell } from "@/components/app-shell";
import { BrandStyle } from "@/components/brand-style";
import { logoUrl } from "@/lib/branding";
import { serverGet } from "@/lib/server-api";

export default async function EstablishmentLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ establishmentId: string }>;
}) {
  const { establishmentId } = await params;
  const id = encodeURIComponent(establishmentId);
  // Rendered by the server: no flash of the default colours (docs/decisions.md, charter).
  const branding = await serverGet<Schemas["BrandingRead"]>(`/establishments/${id}/branding`);
  const charter =
    branding?.custom === true
      ? {
          night: branding.palette.night,
          day: branding.palette.day,
          fontText: branding.font_text,
          fontHeading: branding.font_heading,
        }
      : null;
  const logo = branding?.logo
    ? {
        src: logoUrl(`/establishments/${id}/branding/logo`, branding.logo.sha256),
        width: branding.logo.width,
        height: branding.logo.height,
      }
    : null;
  return (
    <>
      <BrandStyle charter={charter} />
      <AppShell establishmentId={establishmentId} logo={logo}>
        {children}
      </AppShell>
    </>
  );
}
