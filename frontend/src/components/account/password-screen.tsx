"use client";

import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, KeyRound } from "lucide-react";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import type { ApiProblem, ErrorItem } from "@/api/client";
import { auth } from "@/api/endpoints";
import { PasswordField } from "@/components/auth/password-field";
import { LocaleSwitcher } from "@/components/locale-switcher";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { UserMenu } from "@/components/user-menu";
import { routes } from "@/lib/routes";
import { useErrorText } from "@/lib/use-error-text";

const onField = (item: ErrorItem | undefined, field: string) =>
  item?.loc?.includes(field) ? item : undefined;

/** Change my password: the current one, then the new one twice. Other sessions end. */
export function PasswordScreen() {
  const t = useTranslations("account");
  const ta = useTranslations("auth");
  const te = useTranslations("errors");
  const text = useErrorText();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [mismatch, setMismatch] = useState(false);

  const change = useMutation<unknown, ApiProblem>({
    mutationFn: () => auth.changePassword({ current_password: current, new_password: next }),
    onSuccess: () => {
      setCurrent("");
      setNext("");
      setConfirm("");
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    change.reset();
    const differ = next !== confirm;
    setMismatch(differ);
    if (!differ) change.mutate();
  };

  const item = change.error?.problem.errors[0];
  const currentError = onField(item, "current_password");
  const newError = onField(item, "new_password");
  const other = change.error && !currentError && !newError;

  return (
    <main id="main" className="mx-auto flex min-h-dvh max-w-xl flex-col gap-10 p-8">
      <header className="flex items-center justify-between gap-4">
        <Link
          href={routes.home()}
          className="flex items-center gap-2 rounded-md text-[13px] text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <ArrowLeft className="size-4 rtl:rotate-180" aria-hidden />
          <Logo size={28} />
          {t("back")}
        </Link>
        <div className="flex items-center gap-3">
          <LocaleSwitcher />
          <UserMenu />
        </div>
      </header>

      <section aria-labelledby="password-title" className="flex flex-col gap-6">
        <div className="flex flex-col gap-2">
          <h1 id="password-title" className="text-[28px] font-bold">
            {t("title")}
          </h1>
          <p className="text-muted-foreground">{t("intro")}</p>
        </div>

        {change.isSuccess && (
          <p role="status" className="rounded-md border border-success/60 bg-success/15 p-3">
            {t("done")}
          </p>
        )}
        {other && (
          <p role="alert" className="rounded-md border border-danger/60 bg-danger/15 p-3">
            {item ? text.message(item) : te("generic")}
          </p>
        )}

        <form onSubmit={submit} className="flex flex-col gap-4">
          <PasswordField
            label={t("current")}
            autoComplete="current-password"
            required
            maxLength={128}
            value={current}
            onChange={(event) => setCurrent(event.target.value)}
            error={currentError ? text.message(currentError) : undefined}
          />
          <PasswordField
            label={t("new")}
            hint={ta("passwordHint")}
            autoComplete="new-password"
            required
            minLength={10}
            maxLength={128}
            value={next}
            onChange={(event) => setNext(event.target.value)}
            error={newError ? text.message(newError) : undefined}
          />
          <PasswordField
            label={ta("confirm")}
            autoComplete="new-password"
            required
            maxLength={128}
            value={confirm}
            onChange={(event) => setConfirm(event.target.value)}
            error={mismatch ? ta("mismatch") : undefined}
          />
          <Button type="submit" size="lg" disabled={change.isPending} className="self-start">
            <KeyRound aria-hidden="true" />
            {change.isPending ? t("pending") : t("submit")}
          </Button>
        </form>
      </section>
    </main>
  );
}
