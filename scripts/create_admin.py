"""Run from CYVORA: python -m scripts.create_admin --email admin@your-domain.com"""
import argparse
import getpass

from sqlalchemy.exc import IntegrityError
from app.database import initialize_database
from app.security import create_account


def main():
    parser = argparse.ArgumentParser(description="Create a local CYVORA administrator.")
    parser.add_argument("--email", required=True, help="Administrator email address")
    parser.add_argument("--name", default="CYVORA Administrator", help="Display name")
    args = parser.parse_args()
    password = getpass.getpass("Password (12–128 characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        parser.exit(1, "Passwords do not match. Administrator not created.\n")
    try:
        initialize_database()
        create_account(args.email, args.name, password, "admin")
    except ValueError as exc:
        parser.exit(1, f"Administrator not created: {exc}\n")
    except IntegrityError:
        parser.exit(1, "That email is already registered. No role has been changed.\n")
    print("Administrator created. Sign in at /admin/login.")


if __name__ == "__main__":
    main()
