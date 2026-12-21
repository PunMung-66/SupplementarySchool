"""Admin CLI.  Usage (from backend/):
    python -m app.cli create-admin --username admin --name "ครูหมวย"
    python -m app.cli forgotten-checkouts
"""
import argparse
import getpass
import sys

from sqlmodel import Session, select

from .auth import hash_password
from .db import get_engine
from .models import Role, StaffUser
from .services.attendance import find_forgotten_checkouts
from .timeutil import local_date, utcnow


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-admin", help="create (or reset) an admin user")
    c.add_argument("--username", required=True)
    c.add_argument("--name", default="Admin")
    c.add_argument("--password", help="omit to be prompted")
    sub.add_parser("forgotten-checkouts", help="list records flagged 'ลืมสแกนออก'")
    args = p.parse_args(argv)

    with Session(get_engine()) as s:
        if args.cmd == "create-admin":
            pw = args.password or getpass.getpass("Password: ")
            if len(pw) < 6:
                print("password must be at least 6 characters", file=sys.stderr)
                return 1
            u = s.exec(select(StaffUser).where(StaffUser.username == args.username)).first()
            if u is None:
                u = StaffUser(username=args.username, display_name=args.name, role=Role.admin.value, password_hash="")
            u.password_hash = hash_password(pw)
            u.role = Role.admin.value
            u.is_active = True
            s.add(u)
            s.commit()
            print(f"admin '{args.username}' ready")
        elif args.cmd == "forgotten-checkouts":
            for r in find_forgotten_checkouts(s, local_date(utcnow())):
                print(r.id, r.attend_date, "student", r.student_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
