"use client";

import {
  BookOpen,
  Boxes,
  CalendarDays,
  DoorOpen,
  FlaskConical,
  GraduationCap,
  History,
  Layers,
  LayoutDashboard,
  Settings,
  Split,
  UserCog,
  Users,
  type LucideIcon,
} from "lucide-react";
import { motion } from "motion/react";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { useEstablishment } from "@/api/queries";
import { LocaleSwitcher } from "@/components/locale-switcher";
import { Logo } from "@/components/logo";
import { UserMenu } from "@/components/user-menu";
import { ValidatePanel } from "@/components/validate-panel";
import { routes } from "@/lib/routes";
import { cn } from "@/lib/utils";

type NavKey =
  | "timetable"
  | "dashboard"
  | "scenarios"
  | "versions"
  | "teachers"
  | "rooms"
  | "sections"
  | "groups"
  | "subgroups"
  | "subjects"
  | "lessons"
  | "settings"
  | "members";

const NAV: { key: NavKey; icon: LucideIcon; href: (e: string) => string; admin?: true }[] = [
  { key: "timetable", icon: CalendarDays, href: routes.establishment },
  { key: "dashboard", icon: LayoutDashboard, href: routes.dashboard },
  { key: "versions", icon: History, href: routes.versions },
  { key: "scenarios", icon: FlaskConical, href: routes.scenarios },
  { key: "teachers", icon: GraduationCap, href: (e) => routes.entities(e, "teachers") },
  { key: "rooms", icon: DoorOpen, href: (e) => routes.entities(e, "rooms") },
  { key: "sections", icon: Boxes, href: (e) => routes.entities(e, "sections") },
  { key: "groups", icon: Users, href: (e) => routes.entities(e, "groups") },
  { key: "subgroups", icon: Split, href: (e) => routes.entities(e, "subgroups") },
  { key: "subjects", icon: BookOpen, href: (e) => routes.entities(e, "subjects") },
  { key: "lessons", icon: Layers, href: (e) => routes.entities(e, "lessons") },
  { key: "settings", icon: Settings, href: routes.settings, admin: true },
  { key: "members", icon: UserCog, href: routes.members, admin: true },
];

/** An establishment's logo (its charter), given by the server layout. */
export type ShellLogo = { src: string; width: number; height: number };

export function AppShell({
  establishmentId: e,
  logo,
  children,
}: {
  establishmentId: string;
  logo?: ShellLogo | null;
  children: ReactNode;
}) {
  const t = useTranslations("nav");
  const ta = useTranslations("app");
  const pathname = usePathname();
  const establishment = useEstablishment(e);
  const admin = establishment.data?.role === "admin";

  return (
    <div className="flex min-h-dvh">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:absolute focus:start-2 focus:top-2"
      >
        {ta("skipToContent")}
      </a>
      <aside className="sticky top-0 flex h-dvh w-60 shrink-0 flex-col gap-6 border-e border-border bg-surface p-4">
        <Link href={routes.home()} className="flex items-center gap-3 rounded-md p-1">
          <Logo />
          <span className="font-heading text-[20px] font-bold">{ta("name")}</span>
        </Link>
        <nav aria-label={t("label")}>
          <ul className="flex flex-col gap-1">
            {NAV.filter((item) => admin || !item.admin).map(({ key, icon: Icon, href }) => {
              const target = href(e);
              const active =
                key === "timetable" ? pathname === target : pathname.startsWith(target);
              return (
                <li key={key}>
                  <Link
                    href={target}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "flex h-10 items-center gap-3 rounded-md px-3 transition-colors",
                      active
                        ? "bg-surface-2 font-semibold text-foreground"
                        : "text-muted-foreground hover:bg-surface-2 hover:text-foreground",
                    )}
                  >
                    {active ? (
                      <span className="diamond size-2 text-select" aria-hidden="true" />
                    ) : (
                      <span className="size-2" aria-hidden="true" />
                    )}
                    <Icon className="size-4" aria-hidden="true" />
                    {t(key)}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        <Link
          href={routes.home()}
          className="mt-auto rounded-md px-3 py-2 text-[13px] text-muted-foreground hover:text-foreground"
        >
          {t("switchEstablishment")}
        </Link>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between gap-4 border-b border-border px-8">
          <div className="flex min-w-0 items-center gap-3">
            {logo && (
              // eslint-disable-next-line @next/next/no-img-element -- a PNG of the API, sized by its own ratio
              <img
                src={logo.src}
                width={logo.width}
                height={logo.height}
                alt=""
                className="h-9 w-auto max-w-36 object-contain"
              />
            )}
            <p className="truncate font-heading text-[20px] font-medium">
              {establishment.data?.name ?? " "}
            </p>
          </div>
          <div className="flex items-center gap-3">
            {admin && <ValidatePanel establishmentId={e} />}
            <LocaleSwitcher />
            <UserMenu establishmentId={e} />
          </div>
        </header>
        {/* Navigation: fade + 8 px translation, 200 ms ease-out (none if reduced motion). */}
        <motion.main
          id="main"
          key={pathname}
          tabIndex={-1}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.2, ease: "easeOut" }}
          className="flex-1 p-8 outline-none"
        >
          {children}
        </motion.main>
      </div>
    </div>
  );
}
