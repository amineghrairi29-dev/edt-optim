"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useState, type FormEvent } from "react";

import type { ApiProblem, LinkInfo, Me } from "@/api/client";
import { auth } from "@/api/endpoints";
import { keys } from "@/api/queries";
import { LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { routes } from "@/lib/routes";
import { useErrorText } from "@/lib/use-error-text";

import { AuthLayout } from "./auth-layout";
import { PasswordField } from "./password-field";

/**
 * The token of a link is in the fragment (`/invite#token`): a fragment is never sent to a
 * server, so it stays out of logs and Referer headers. It is then removed from the address
 * bar (history, screenshots).
 */
function useFragmentToken(): string | null | undefined {
  const [token, setToken] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    const value = window.location.hash.slice(1);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read once from the URL
    setToken(value || null);
    if (value) {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
  }, []);
  return token;
}

export function LinkScreen({ kind }: { kind: "invite" | "reset" }) {
  const t = useTranslations("auth");
  const text = useErrorText();
  const token = useFragmentToken();
  const info = useQuery<LinkInfo, ApiProblem>({
    queryKey: ["link", token],
    queryFn: () => auth.inspectLink(token ?? ""),
    enabled: Boolean(token),
    retry: false,
    staleTime: Infinity,
  });
  const title = kind === "invite" ? t("inviteTitle") : t("resetTitle");

  let body;
  if (token === undefined || (token && info.isPending)) {
    body = <LoadingState label={t("linkChecking")} />;
  } else if (token === null) {
    body = <Notice>{t("linkMissing")}</Notice>;
  } else if (info.isError) {
    const item = info.error.problem.errors[0];
    body = <Notice>{item ? text.message(item) : info.error.problem.detail}</Notice>;
  } else if (info.data) {
    body = <LinkForm token={token} info={info.data} />;
  }

  return <AuthLayout title={title}>{body}</AuthLayout>;
}

function Notice({ children }: { children: React.ReactNode }) {
  const t = useTranslations("auth");
  return (
    <div className="flex flex-col gap-4">
      <p role="alert" className="rounded-md border border-border bg-surface p-4">
        {children}
      </p>
      <Link href="/login" className="text-[13px] text-primary underline-offset-4 hover:underline">
        {t("backToLogin")}
      </Link>
    </div>
  );
}

function LinkForm({ token, info }: { token: string; info: LinkInfo }) {
  const t = useTranslations("auth");
  const tr = useTranslations("roles");
  const text = useErrorText();
  const router = useRouter();
  const client = useQueryClient();
  const nameId = useId();
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [mismatch, setMismatch] = useState(false);

  const reset = info.kind === "password_reset";
  const newAccount = !reset && !info.account_exists;
  const accept = useMutation<Me, ApiProblem>({
    mutationFn: () =>
      auth.acceptLink({
        token,
        name: newAccount ? name : null,
        password: reset || newAccount ? password : null,
      }),
    onSuccess: (me) => {
      client.clear();
      client.setQueryData(keys.me, me);
      const joined = me.memberships.find((m) => m.establishment_name === info.establishment_name);
      router.replace(joined && !reset ? routes.establishment(joined.establishment_id) : "/");
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if ((reset || newAccount) && password !== confirm) {
      setMismatch(true);
      return;
    }
    setMismatch(false);
    accept.mutate();
  };

  const errors = accept.error?.problem.errors ?? [];
  const passwordError = errors.find((e) => e.code.startsWith("password_"));
  const other = errors.find((e) => e !== passwordError);
  const role = info.role ? tr(info.role) : "";

  // An existing account joins once signed in as itself.
  if (!reset && info.account_exists && info.signed_in_email !== info.email) {
    const next = encodeURIComponent(`/invite#${token}`);
    return (
      <div className="flex flex-col gap-4">
        <p>{t("inviteIntro", { establishment: info.establishment_name, role })}</p>
        <p role="status" className="rounded-md border border-border bg-surface p-4">
          {info.signed_in_email
            ? t("inviteWrongAccount", { current: info.signed_in_email, email: info.email })
            : t("inviteSignIn", { email: info.email })}
        </p>
        {!info.signed_in_email && (
          <Button asChild size="lg">
            <Link href={`/login?next=${next}`}>{t("goSignIn")}</Link>
          </Button>
        )}
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <p>
        {reset
          ? t("resetIntro", { email: info.email })
          : t("inviteIntro", { establishment: info.establishment_name, role })}
      </p>
      {newAccount && (
        <p className="text-muted-foreground">{t("inviteCreate", { email: info.email })}</p>
      )}
      {(other || (accept.error && errors.length === 0)) && (
        <p role="alert" className="rounded-md border border-danger/60 bg-danger/15 p-3 text-[13px]">
          {other ? text.message(other) : accept.error?.problem.detail}
        </p>
      )}
      {newAccount && (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={nameId}>{t("name")}</Label>
          <Input
            id={nameId}
            autoComplete="name"
            required
            maxLength={200}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </div>
      )}
      {(reset || newAccount) && (
        <>
          {/* Lets a password manager file the new password under the right account. */}
          <input type="email" autoComplete="username" value={info.email} readOnly hidden />
          <PasswordField
            label={t("password")}
            hint={t("passwordHint")}
            error={passwordError ? text.message(passwordError) : undefined}
            autoComplete="new-password"
            required
            minLength={10}
            maxLength={128}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          <PasswordField
            label={t("confirm")}
            error={mismatch ? t("mismatch") : undefined}
            autoComplete="new-password"
            required
            maxLength={128}
            value={confirm}
            onChange={(event) => setConfirm(event.target.value)}
          />
        </>
      )}
      <Button type="submit" size="lg" disabled={accept.isPending}>
        {reset
          ? t("resetSubmit")
          : newAccount
            ? t("inviteCreateSubmit")
            : t("inviteJoin", { establishment: info.establishment_name })}
      </Button>
    </form>
  );
}
