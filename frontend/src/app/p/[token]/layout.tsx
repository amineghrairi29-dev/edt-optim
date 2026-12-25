import type { Metadata } from "next";
import type { ReactNode } from "react";

/** Public pages: out of search engines, no Referer (the token is in the URL), day theme. */
export const metadata: Metadata = {
  robots: { index: false, follow: false, nocache: true },
  referrer: "no-referrer",
};

export default function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <div data-theme="day" className="min-h-dvh bg-background text-foreground">
      {children}
    </div>
  );
}
