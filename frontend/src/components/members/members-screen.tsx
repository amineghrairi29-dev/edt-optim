"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Copy, KeyRound, Link2, Trash2, UserPlus, X } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";
import { toast } from "sonner";

import type { ApiProblem, LinkCreated, Member, Role } from "@/api/client";
import { members } from "@/api/endpoints";
import { keys, useInvitations, useMe, useMembers, useRole } from "@/api/queries";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useErrorText } from "@/lib/use-error-text";

const ROLES: Role[] = ["admin", "reader"];

/** Full URL of a single-use link: the token goes in the fragment (never sent to a server). */
export function linkUrl(link: LinkCreated, origin: string) {
  const page = link.kind === "invite" ? "/invite" : "/reset";
  return `${origin}${page}#${link.token}`;
}

export function MembersScreen({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("members");
  const ts = useTranslations("settings");
  const role = useRole(e);
  const [created, setCreated] = useState<{ link: LinkCreated; name: string } | null>(null);

  if (role === null) return <LoadingState />;
  if (role !== "admin") return <EmptyState message={ts("adminOnly")} />;

  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header>
        <h1 id="page-title" className="text-[28px] font-bold">
          {t("title")}
        </h1>
        <p className="text-muted-foreground">{t("intro")}</p>
      </header>
      {created && <CreatedLink {...created} onClose={() => setCreated(null)} />}
      <MemberTable establishmentId={e} onLink={(link, name) => setCreated({ link, name })} />
      <InviteForm establishmentId={e} onLink={(link) => setCreated({ link, name: link.email })} />
      <PendingInvitations establishmentId={e} />
    </div>
  );
}

function Panel({ title, id, children }: { title: string; id: string; children: React.ReactNode }) {
  return (
    <section
      aria-labelledby={id}
      className="flex flex-col gap-4 rounded-xl border border-border bg-surface p-6"
    >
      <h2 id={id} className="text-[20px] font-bold">
        {title}
      </h2>
      {children}
    </section>
  );
}

/** The link just made, shown this once, to copy and pass on. */
function CreatedLink({
  link,
  name,
  onClose,
}: {
  link: LinkCreated;
  name: string;
  onClose: () => void;
}) {
  const t = useTranslations("members");
  const tc = useTranslations("common");
  const format = useFormatter();
  const url = linkUrl(link, window.location.origin);
  const inputId = useId();
  const title = link.kind === "invite" ? t("linkTitle") : t("resetFor", { name });

  const copy = async () => {
    await navigator.clipboard.writeText(url);
    toast.success(t("copied"));
  };

  return (
    <section
      aria-labelledby={`${inputId}-title`}
      className="flex flex-col gap-3 rounded-xl border border-primary bg-surface p-6"
    >
      <div className="flex items-start justify-between gap-4">
        <h2 id={`${inputId}-title`} className="flex items-center gap-2 text-[20px] font-bold">
          <Link2 className="size-5 text-primary" aria-hidden />
          {title}
        </h2>
        <Button variant="ghost" size="icon-sm" aria-label={tc("close")} onClick={onClose}>
          <X aria-hidden />
        </Button>
      </div>
      <p className="text-[13px] text-muted-foreground">
        {t("linkHint", {
          email: link.email,
          expires: format.dateTime(new Date(link.expires_at), {
            dateStyle: "medium",
            timeStyle: "short",
          }),
        })}
      </p>
      <div className="flex gap-2">
        <Label htmlFor={inputId} className="sr-only">
          {t("linkTitle")}
        </Label>
        <Input
          id={inputId}
          readOnly
          dir="ltr"
          value={url}
          data-testid="created-link"
          onFocus={(event) => event.target.select()}
          className="font-mono text-[13px]"
        />
        <Button onClick={() => void copy()}>
          <Copy aria-hidden />
          {t("copy")}
        </Button>
      </div>
    </section>
  );
}

function MemberTable({
  establishmentId: e,
  onLink,
}: {
  establishmentId: string;
  onLink: (link: LinkCreated, name: string) => void;
}) {
  const t = useTranslations("members");
  const tr = useTranslations("roles");
  const tc = useTranslations("common");
  const text = useErrorText();
  const format = useFormatter();
  const client = useQueryClient();
  const list = useMembers(e);
  const me = useMe();
  const [removing, setRemoving] = useState<Member | null>(null);

  const fail = (error: ApiProblem) => {
    const [item] = error.problem.errors;
    toast.error(item ? text.message(item) : error.problem.detail);
  };
  const refresh = () => client.invalidateQueries({ queryKey: keys.establishment(e) });

  const setRole = useMutation<Member, ApiProblem, { member: Member; role: Role }>({
    mutationFn: ({ member, role }) => members.setRole(e, member.user_id, role),
    onSuccess: (member) => {
      toast.success(t("roleSaved", { name: member.name, role: tr(member.role) }));
      void refresh();
    },
    onError: fail,
  });
  const remove = useMutation<unknown, ApiProblem, Member>({
    mutationFn: (member) => members.remove(e, member.user_id),
    onSuccess: (_, member) => {
      toast.success(t("removed", { name: member.name }));
      void refresh();
    },
    onError: fail,
    onSettled: () => setRemoving(null),
  });
  const reset = useMutation<LinkCreated, ApiProblem, Member>({
    mutationFn: (member) => members.resetLink(e, member.user_id),
    onSuccess: (link, member) => onLink(link, member.name),
    onError: fail,
  });

  return (
    <Panel title={t("title")} id="members-title">
      {list.isPending ? (
        <LoadingState />
      ) : list.isError ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : (
        <Table aria-labelledby="members-title">
          <TableHeader>
            <TableRow>
              <TableHead>{t("name")}</TableHead>
              <TableHead>{t("email")}</TableHead>
              <TableHead>{t("role")}</TableHead>
              <TableHead>{t("since")}</TableHead>
              <TableHead className="text-end">
                <span className="sr-only">{tc("actions")}</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {list.data.map((member) => (
              <TableRow key={member.user_id} data-member={member.email}>
                <TableCell className="font-medium">
                  {member.name}
                  {member.user_id === me.data?.id && (
                    <span className="ms-2 text-[13px] text-muted-foreground">{t("you")}</span>
                  )}
                </TableCell>
                <TableCell dir="ltr" className="text-start">
                  {member.email}
                </TableCell>
                <TableCell>
                  <Select
                    value={member.role}
                    disabled={setRole.isPending}
                    onValueChange={(value) =>
                      value !== member.role && setRole.mutate({ member, role: value as Role })
                    }
                  >
                    <SelectTrigger
                      aria-label={t("changeRole", { name: member.name })}
                      className="w-40"
                    >
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {ROLES.map((role) => (
                        <SelectItem key={role} value={role}>
                          {tr(role)}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </TableCell>
                <TableCell className="tabular-nums">
                  {format.dateTime(new Date(member.since), { dateStyle: "short" })}
                </TableCell>
                <TableCell className="text-end">
                  <div className="flex justify-end gap-1">
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={t("resetFor", { name: member.name })}
                      title={t("reset")}
                      disabled={reset.isPending}
                      onClick={() => reset.mutate(member)}
                    >
                      <KeyRound aria-hidden />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      className="text-danger hover:text-danger"
                      aria-label={t("remove", { name: member.name })}
                      onClick={() => setRemoving(member)}
                    >
                      <Trash2 aria-hidden />
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <AlertDialog open={removing !== null} onOpenChange={(open) => !open && setRemoving(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {t("removeConfirm", { name: removing?.name ?? "" })}
            </AlertDialogTitle>
            <AlertDialogDescription>{t("removeHint")}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{tc("cancel")}</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={remove.isPending}
              onClick={(event) => {
                event.preventDefault();
                if (removing) remove.mutate(removing);
              }}
            >
              {tc("remove")}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </Panel>
  );
}

function InviteForm({
  establishmentId: e,
  onLink,
}: {
  establishmentId: string;
  onLink: (link: LinkCreated) => void;
}) {
  const t = useTranslations("members");
  const tr = useTranslations("roles");
  const text = useErrorText();
  const client = useQueryClient();
  const emailId = useId();
  const roleId = useId();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("reader");

  const invite = useMutation<LinkCreated, ApiProblem>({
    mutationFn: () => members.invite(e, { email, role }),
    onSuccess: (link) => {
      setEmail("");
      onLink(link);
      void client.invalidateQueries({ queryKey: keys.invitations(e) });
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    invite.mutate();
  };
  const error = invite.error?.problem.errors[0];

  return (
    <Panel title={t("inviteTitle")} id="invite-title">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <div className="flex min-w-64 flex-1 flex-col gap-1.5">
          <Label htmlFor={emailId}>{t("email")}</Label>
          <Input
            id={emailId}
            type="email"
            required
            maxLength={254}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? `${emailId}-error` : undefined}
          />
          {error && (
            <p id={`${emailId}-error`} className="text-[13px] text-danger">
              {text.message(error)}
            </p>
          )}
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={roleId}>{t("role")}</Label>
          <Select value={role} onValueChange={(value) => setRole(value as Role)}>
            <SelectTrigger id={roleId} className="h-10 w-44">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {ROLES.map((value) => (
                <SelectItem key={value} value={value}>
                  {tr(value)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <Button type="submit" disabled={invite.isPending}>
          <UserPlus aria-hidden />
          {t("inviteSubmit")}
        </Button>
      </form>
    </Panel>
  );
}

function PendingInvitations({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("members");
  const tr = useTranslations("roles");
  const tc = useTranslations("common");
  const format = useFormatter();
  const client = useQueryClient();
  const list = useInvitations(e);
  const revoke = useMutation<unknown, ApiProblem, string>({
    mutationFn: (id) => members.revoke(e, id),
    onSuccess: () => {
      toast.success(t("revoked"));
      void client.invalidateQueries({ queryKey: keys.invitations(e) });
    },
  });

  return (
    <Panel title={t("pendingTitle")} id="pending-title">
      {list.isPending ? (
        <LoadingState />
      ) : list.isError ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : list.data.length === 0 ? (
        <p className="text-muted-foreground">{t("pendingEmpty")}</p>
      ) : (
        <Table aria-labelledby="pending-title">
          <TableHeader>
            <TableRow>
              <TableHead>{t("email")}</TableHead>
              <TableHead>{t("role")}</TableHead>
              <TableHead>{t("expires")}</TableHead>
              <TableHead className="text-end">
                <span className="sr-only">{tc("actions")}</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {list.data.map((invitation) => (
              <TableRow key={invitation.id}>
                <TableCell dir="ltr" className="text-start">
                  {invitation.email}
                </TableCell>
                <TableCell>{tr(invitation.role)}</TableCell>
                <TableCell className="tabular-nums">
                  {format.dateTime(new Date(invitation.expires_at), {
                    dateStyle: "short",
                    timeStyle: "short",
                  })}
                </TableCell>
                <TableCell className="text-end">
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    className="text-danger hover:text-danger"
                    aria-label={t("revoke", { email: invitation.email })}
                    disabled={revoke.isPending}
                    onClick={() => revoke.mutate(invitation.id)}
                  >
                    <Trash2 aria-hidden />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </Panel>
  );
}
