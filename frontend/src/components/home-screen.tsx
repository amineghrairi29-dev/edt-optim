"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Plus } from "lucide-react";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";

import type { ApiProblem, Establishment } from "@/api/client";
import { establishments } from "@/api/endpoints";
import { keys, useEstablishments, useMe } from "@/api/queries";
import { LocaleSwitcher } from "@/components/locale-switcher";
import { Logo } from "@/components/logo";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { UserMenu } from "@/components/user-menu";
import { routes } from "@/lib/routes";
import { useErrorText } from "@/lib/use-error-text";

export function HomeScreen() {
  const t = useTranslations("home");
  const ta = useTranslations("app");
  const text = useErrorText();
  const router = useRouter();
  const client = useQueryClient();
  const list = useEstablishments();
  const me = useMe();
  const superadmin = me.data?.is_superadmin === true;
  const [name, setName] = useState("");
  const nameId = useId();

  const create = useMutation<Establishment, ApiProblem, string>({
    mutationFn: (value) => establishments.create({ name: value }),
    onSuccess: async (created) => {
      await client.invalidateQueries({ queryKey: keys.establishments });
      router.push(routes.settings(created.id));
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate(name);
  };

  const error = create.error?.problem.errors[0];

  return (
    <main id="main" className="mx-auto flex min-h-dvh max-w-3xl flex-col gap-10 p-8">
      <header className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Logo size={36} />
          <div>
            <p className="font-heading text-[28px] leading-tight font-bold">{ta("name")}</p>
            <p className="text-[13px] text-muted-foreground">{ta("tagline")}</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <LocaleSwitcher />
          <UserMenu />
        </div>
      </header>

      <section aria-labelledby="home-title" className="flex flex-col gap-4">
        <h1 id="home-title" className="text-[28px] font-bold">
          {t("title")}
        </h1>
        <p className="text-muted-foreground">{t("intro")}</p>
        {list.isPending ? (
          <LoadingState />
        ) : list.isError ? (
          <ErrorState error={list.error} onRetry={() => void list.refetch()} />
        ) : list.data.length === 0 ? (
          <EmptyState message={superadmin ? t("empty") : t("emptyMember")} />
        ) : (
          <ul className="flex flex-col gap-2">
            {list.data.map((item) => (
              <li key={item.id}>
                <Link
                  href={
                    item.role === "admin"
                      ? routes.entities(item.id, "teachers")
                      : routes.establishment(item.id)
                  }
                  className="flex items-center justify-between rounded-xl border border-border bg-surface p-4 hover:bg-surface-2"
                >
                  <span className="font-heading text-[16px] font-medium">{item.name}</span>
                  <span className="flex items-center gap-1 text-[13px] text-muted-foreground">
                    {t("open")}
                    <ArrowRight className="size-4 rtl:rotate-180" aria-hidden="true" />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      {superadmin && (
        <section
          aria-labelledby="create-title"
          className="flex flex-col gap-4 rounded-xl border border-border bg-surface p-6"
        >
          <h2 id="create-title" className="text-[20px] font-bold">
            {t("createTitle")}
          </h2>
          <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
            <div className="flex min-w-64 flex-1 flex-col gap-1.5">
              <Label htmlFor={nameId}>{t("name")}</Label>
              <Input
                id={nameId}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={t("namePlaceholder")}
                required
                maxLength={200}
                aria-invalid={error ? true : undefined}
                aria-describedby={error ? `${nameId}-error` : undefined}
              />
              {error && (
                <p id={`${nameId}-error`} className="text-[13px] text-danger">
                  {text.message(error)}
                </p>
              )}
            </div>
            <Button type="submit" disabled={create.isPending}>
              <Plus aria-hidden="true" />
              {t("createTitle")}
            </Button>
          </form>
        </section>
      )}
    </main>
  );
}
