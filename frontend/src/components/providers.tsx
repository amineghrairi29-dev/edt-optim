"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { Direction } from "radix-ui";
import { useState, type ReactNode } from "react";

import { Toaster } from "@/components/ui/sonner";

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
    },
  });
}

export function Providers({ dir, children }: { dir: "ltr" | "rtl"; children: ReactNode }) {
  const [client] = useState(makeQueryClient);
  return (
    <QueryClientProvider client={client}>
      <Direction.Provider dir={dir}>
        {/* prefers-reduced-motion: reduce -> no animation at all (docs/design.md). */}
        <MotionConfig reducedMotion="user">
          {children}
          <Toaster position={dir === "rtl" ? "bottom-left" : "bottom-right"} dir={dir} />
        </MotionConfig>
      </Direction.Provider>
    </QueryClientProvider>
  );
}
