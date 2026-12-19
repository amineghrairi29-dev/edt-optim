"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { LogIn } from "lucide-react";
import { useTranslations } from "next-intl";
import { useRouter, useSearchParams } from "next/navigation";
import { useId, useState, type FormEvent } from "react";

import { safeNext, type ApiProblem, type Me } from "@/api/client";
import { auth } from "@/api/endpoints";
import { keys } from "@/api/queries";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useErrorText } from "@/lib/use-error-text";

import { AuthLayout } from "./auth-layout";
import { PasswordField } from "./password-field";

export function LoginScreen() {
  const t = useTranslations("auth");
  const te = useTranslations("errors");
  const text = useErrorText();
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));
  const client = useQueryClient();
  const emailId = useId();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const login = useMutation<Me, ApiProblem>({
    mutationFn: () => auth.login({ email, password }),
    onSuccess: (me) => {
      // Another account may have used this tab: nothing of it may stay in the cache.
      client.clear();
      client.setQueryData(keys.me, me);
      router.replace(next);
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    login.mutate();
  };

  const error = login.error?.problem.errors[0];
  const message = error ? text.message(error) : login.error ? te("generic") : null;

  return (
    <AuthLayout title={t("loginTitle")}>
      <p className="text-muted-foreground">{t("loginIntro")}</p>
      <form onSubmit={submit} className="flex flex-col gap-4">
        {message && (
          <p
            role="alert"
            className="rounded-md border border-danger/60 bg-danger/15 p-3 text-[13px]"
          >
            {message}
          </p>
        )}
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={emailId}>{t("email")}</Label>
          <Input
            id={emailId}
            type="email"
            autoComplete="username"
            required
            maxLength={254}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </div>
        <PasswordField
          label={t("password")}
          autoComplete="current-password"
          required
          maxLength={128}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Button type="submit" size="lg" disabled={login.isPending}>
          <LogIn aria-hidden="true" className="rtl:rotate-180" />
          {login.isPending ? t("pending") : t("submit")}
        </Button>
      </form>
      <p className="text-[13px] text-muted-foreground">{t("noAccount")}</p>
    </AuthLayout>
  );
}
