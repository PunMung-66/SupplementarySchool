"""Admin CLI.  Usage (from backend/):
    python -m app.cli create-admin --username admin --name "ครูหมวย"
    python -m app.cli forgotten-checkouts
    python -m app.cli seed-demo --full     # demo data, only on an empty database
"""
import argparse
import getpass
import sys

from sqlmodel import Session

from .db import get_engine
from .repositories.attendance import AttendanceRepository
from .repositories.cards import CardRepository
from .repositories.courses import CourseRepository
from .repositories.enrollments import EnrollmentRepository
from .repositories.students import StudentRepository
from .repositories.users import UserRepository
from .services.attendance import AttendanceService
from .services.auth import AuthService
from .services.quota import QuotaService
from .timeutil import local_date, utcnow


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-admin", help="create (or reset password of) an admin user")
    c.add_argument("--username", required=True)
    c.add_argument("--name", default="Admin")
    c.add_argument("--password", help="omit to be prompted")
    sub.add_parser("forgotten-checkouts", help="list records flagged 'ลืมสแกนออก'")
    d = sub.add_parser("seed-demo", help="optional demo data: teachers หมวย, Ben, OTWO, โอม")
    d.add_argument("--full", action="store_true",
                   help="full demo (rooms, courses, classes, 20 students, check-ins and payments since Oct 2026); empty DB only")
    args = p.parse_args(argv)

    with Session(get_engine()) as s:
        if args.cmd == "create-admin":
            pw = args.password or getpass.getpass("Password: ")
            if len(pw) < 6:
                print("password must be at least 6 characters", file=sys.stderr)
                return 1
            AuthService(UserRepository(s)).ensure_admin(args.username, args.name, pw)
            print(f"admin '{args.username}' ready")
        elif args.cmd == "seed-demo" and args.full:
            from .demo import seed_full
            from .main import app
            print("database:", s.get_bind().url)
            seed_full(app, s.get_bind())
        elif args.cmd == "seed-demo":
            from .repositories.schedule import RoomRepository, TeacherRepository
            from .services.schedule import ResourceService
            for t in ResourceService(TeacherRepository(s), RoomRepository(s)).seed_demo_teachers(utcnow()):
                print("teacher", t.id, t.name)
        else:
            quota = QuotaService(EnrollmentRepository(s), CourseRepository(s), StudentRepository(s))
            svc = AttendanceService(AttendanceRepository(s), StudentRepository(s), CardRepository(s), quota)
            for r in svc.forgotten_checkouts(local_date(utcnow())):
                print(r.id, r.attend_date, "student", r.student_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
