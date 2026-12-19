"""Account administration from the command line (python -m app.cli ...).

The first account is created here: there is no public sign-up. Only this command line
grants or removes the superadmin right (creating establishments).

    python -m app.cli create-user --email admin@centre.tn --name "Admin" --superadmin
    python -m app.cli create-establishment --name "Centre Les Berges" --admin admin@centre.tn
    python -m app.cli add-member --email x@centre.tn --establishment <id> --role reader
    python -m app.cli set-superadmin --email admin@centre.tn [--revoke]
    python -m app.cli reset-password --email admin@centre.tn
    python -m app.cli purge-sessions

Passwords are asked twice without echo, or read from standard input with
``--password-stdin`` (scripts, end-to-end tests). Never as an argument: it would stay in
the shell history and in the process list.
"""

import argparse
import getpass
import sys
import uuid
from collections.abc import Callable, Sequence

from sqlalchemy.orm import Session

from app.auth.passwords import hash_password, password_problem
from app.auth.sessions import (
    close_user_sessions,
    normalise_email,
    now,
    purge_expired,
    user_by_email,
)
from app.db import models as db
from app.db.session import get_engine


class CliError(Exception):
    pass


def _password(args: argparse.Namespace, email: str) -> str:
    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Again: ") != password:
            raise CliError("the two passwords differ")
    problem = password_problem(password, email)
    if problem is not None:
        raise CliError(f"password refused: {problem} (10 to 128 characters, not the email)")
    return password


def _user(session: Session, email: str) -> db.User:
    user = user_by_email(session, email)
    if user is None:
        raise CliError(f"no account for {normalise_email(email)}")
    return user


def create_user(session: Session, args: argparse.Namespace) -> str:
    email = normalise_email(args.email)
    if "@" not in email:
        raise CliError("not an email address")
    if user_by_email(session, email) is not None:
        raise CliError(f"an account already uses {email}")
    user = db.User(
        email=email,
        name=args.name.strip(),
        password_hash=hash_password(_password(args, email)),
        is_superadmin=args.superadmin,
    )
    session.add(user)
    session.commit()
    return f"created {email}" + (" (superadmin)" if args.superadmin else "")


def set_superadmin(session: Session, args: argparse.Namespace) -> str:
    user = _user(session, args.email)
    user.is_superadmin = not args.revoke
    session.commit()
    return f"{user.email}: superadmin {'removed' if args.revoke else 'granted'}"


def reset_password(session: Session, args: argparse.Namespace) -> str:
    user = _user(session, args.email)
    user.password_hash = hash_password(_password(args, user.email))
    user.password_changed_at = now()
    close_user_sessions(session, user.id)
    session.commit()
    return f"{user.email}: password changed, every session signed out"


def create_establishment(session: Session, args: argparse.Namespace) -> str:
    admin = _user(session, args.admin)
    establishment = db.Establishment(name=args.name.strip(), weights={})
    session.add(establishment)
    session.flush()
    session.add(
        db.Membership(user_id=admin.id, establishment_id=establishment.id, role=db.Role.ADMIN)
    )
    session.commit()
    return str(establishment.id)


def add_member(session: Session, args: argparse.Namespace) -> str:
    user = _user(session, args.email)
    establishment_id = uuid.UUID(args.establishment)
    if session.get(db.Establishment, establishment_id) is None:
        raise CliError(f"no establishment {establishment_id}")
    membership = session.get(db.Membership, (user.id, establishment_id))
    role = db.Role(args.role)
    if membership is None:
        session.add(db.Membership(user_id=user.id, establishment_id=establishment_id, role=role))
    else:
        membership.role = role
    session.commit()
    return f"{user.email}: {role.value} of {establishment_id}"


def purge_sessions(session: Session, args: argparse.Namespace) -> str:
    count = purge_expired(session)
    session.commit()
    return f"{count} expired session(s) deleted"


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="python -m app.cli", description=(__doc__ or "").splitlines()[0]
    )
    commands = root.add_subparsers(dest="command", required=True)

    def command(
        name: str, run: Callable[[Session, argparse.Namespace], str], summary: str
    ) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=summary)
        sub.set_defaults(run=run)
        return sub

    sub = command("create-user", create_user, "create an account")
    sub.add_argument("--email", required=True)
    sub.add_argument("--name", required=True)
    sub.add_argument("--superadmin", action="store_true", help="may create establishments")
    sub.add_argument("--password-stdin", action="store_true")

    sub = command("set-superadmin", set_superadmin, "grant (or --revoke) the superadmin right")
    sub.add_argument("--email", required=True)
    sub.add_argument("--revoke", action="store_true")

    sub = command("reset-password", reset_password, "set a new password, sign out everywhere")
    sub.add_argument("--email", required=True)
    sub.add_argument("--password-stdin", action="store_true")

    sub = command("create-establishment", create_establishment, "create an establishment")
    sub.add_argument("--name", required=True)
    sub.add_argument("--admin", required=True, help="email of its first admin")

    sub = command("add-member", add_member, "add a user to an establishment (or change role)")
    sub.add_argument("--email", required=True)
    sub.add_argument("--establishment", required=True)
    sub.add_argument("--role", choices=[r.value for r in db.Role], default=db.Role.READER.value)

    command("purge-sessions", purge_sessions, "delete expired sessions")
    return root


def main(argv: Sequence[str] | None = None, session: Session | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if session is not None:
            print(args.run(session, args))
        else:
            with Session(get_engine()) as own:
                print(args.run(own, args))
    except CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
