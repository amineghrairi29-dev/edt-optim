import type { Metadata } from "next";
import type { ReactNode } from "react";

import type { Schemas } from "@/api/client";
import { BrandStyle } from "@/components/brand-style";
import { serverGet } from "@/lib/server-api";

/** Public pages: out of search engines, no Referer (the token is in the URL), day theme. */
export const metadata: Metadata = {
  robots: { index: false, follow: false, nocache: true },
  referrer: "no-referrer",
};

export default async function PublicLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;
  // In the first HTML: a student who scans a QR code never sees the default colours flash.
  const branding = await serverGet<Schemas["PublicBranding"]>(
    `/public/${encodeURIComponent(token)}/branding`,
  );
  const charter =
    branding?.custom === true
      ? { day: branding.day, fontText: branding.font_text, fontHeading: branding.font_heading }
      : null;
  return (
    <div data-theme="day" className="min-h-dvh bg-background text-foreground">
      <BrandStyle charter={charter} />
      {children}
    </div>
  );
}
