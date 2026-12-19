"use client";

import { useMutation } from "@tanstack/react-query";
import { KeyRound, LogOut, UserRound } from "lucide-react";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { DropdownMenu } from "radix-ui";

import { auth } from "@/api/endpoints";
import { useMe, useRole } from "@/api/queries";
import { routes } from "@/lib/routes";

const ITEM =
  "flex h-9 cursor-pointer items-center gap-2 rounded-md px-3 outline-none data-highlighted:bg-surface-2";

/** Who is signed in (and their role here), and signing out. */
export function UserMenu({ establishmentId }: { establishmentId?: string }) {
  const t = useTranslations("userMenu");
  const tr = useTranslations("roles");
  const me = useMe();
  const role = useRole(establishmentId ?? "", establishmentId !== undefined);

  const logout = useMutation({
    mutationFn: auth.logout,
    onSettled: () => {
      // A full load: nothing of the account stays in memory (and no refetch races it).
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/login");
    },
  });

  if (!me.data) return null;
  const { name, email, is_superadmin: superadmin } = me.data;
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger
        aria-label={t("label", { name })}
        className="flex h-9 items-center gap-2 rounded-md border border-border px-2.5 text-[13px] hover:bg-surface-2 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      >
        <UserRound className="size-4" aria-hidden />
        <span className="max-w-40 truncate">{name}</span>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={6}
          className="z-50 min-w-60 rounded-lg border border-border bg-surface p-1 shadow-lg"
        >
          <div className="flex flex-col gap-0.5 px-3 py-2">
            <span className="font-semibold">{name}</span>
            <span className="text-[13px] text-muted-foreground">{email}</span>
            {role && (
              <span className="mt-1 text-[12px] tracking-[0.12em] text-muted-foreground uppercase">
                {t("role", { role: tr(role) })}
              </span>
            )}
            {superadmin && (
              <span className="text-[12px] text-muted-foreground">{t("superadmin")}</span>
            )}
          </div>
          <DropdownMenu.Separator className="my-1 h-px bg-border" />
          <DropdownMenu.Item asChild className={ITEM}>
            <Link href={routes.password()}>
              <KeyRound className="size-4" aria-hidden />
              {t("password")}
            </Link>
          </DropdownMenu.Item>
          <DropdownMenu.Item
            onSelect={() => logout.mutate()}
            disabled={logout.isPending}
            className={ITEM}
          >
            <LogOut className="size-4 rtl:rotate-180" aria-hidden />
            {t("logout")}
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
