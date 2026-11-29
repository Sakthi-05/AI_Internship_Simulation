"""Provision an administrator from a trusted operator shell."""

from argparse import ArgumentParser
from getpass import getpass

from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.core.passwords import hash_password
from app.models.user import User, new_student_id


def main():
    parser = ArgumentParser()
    parser.add_argument("email")
    parser.add_argument("name")
    args = parser.parse_args()
    email, name = args.email.strip().lower(), args.name.strip()
    if not email or len(email) > 255 or "@" not in email or not 1 <= len(name) <= 200:
        parser.error("Enter a valid email address and display name")
    password = getpass("New administrator password: ")
    if not 16 <= len(password.encode("utf-8")) <= 72:
        parser.error("Use a private password of 16–72 UTF-8 bytes")
    if password != getpass("Confirm password: "):
        parser.error("Passwords differ")
    try:
        with SessionLocal() as db, db.begin():
            db.add(User(email=email, full_name=name, password_hash=hash_password(password),
                        student_id=new_student_id(), role="administrator"))
    except IntegrityError:
        parser.error("An account already uses that email address")
    print("Administrator account provisioned")


if __name__ == "__main__":
    main()
