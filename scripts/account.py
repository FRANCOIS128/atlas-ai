"""Provision a local account from the operator's terminal."""

import argparse
from getpass import getpass

from atlas.auth import provision
from atlas.config import Settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("username")
    parser.add_argument("--personal-owner", action="store_true")
    args = parser.parse_args()
    password = getpass("New password (12 to 256 characters): ")
    if password != getpass("Repeat password: "):
        parser.error("Passwords do not match.")
    try:
        provision(Settings(), args.username, password, personal_owner=args.personal_owner)
    except ValueError as exc:
        parser.error(str(exc))
    print("Local account provisioned.")


if __name__ == "__main__":
    main()
