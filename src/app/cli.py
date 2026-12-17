"""Operator commands:

    uv run python -m app.cli create-user <email> "<full name>" --role admin [--password-stdin]
    uv run python -m app.cli set-role <email> [<role>]   # no role: take access away
    uv run python -m app.cli set-password <email>

`create-user` and `set-password` ask for the password on the terminal so it never lands in shell history.
The account is marked verified: an admin vouches for the address."""

import argparse
import asyncio
import getpass
import sys

from dishka import AsyncContainer

from app.core.worker_container import with_container
from app.modules.users.schemas import UserCreate
from app.modules.users.service import UserService
from app.shared.permissions import Role

ROLE_CHOICES = [role.value for role in Role]


async def create_user(
    container: AsyncContainer, email: str, full_name: str, password: str, role: Role | None
) -> None:
    async with container() as request:
        users = await request.get(UserService)
        user = await users.create(UserCreate(email=email, full_name=full_name, password=password))
        await users.mark_verified(user)
        await users.set_role(user, role)
    print(f"Created {email} with role: {role or '(none)'}")


async def set_role(container: AsyncContainer, email: str, role: Role | None) -> None:
    async with container() as request:
        users = await request.get(UserService)
        user = await users.get_by_email(email)
        if user is None:
            raise SystemExit(f"No user with email {email}")
        await users.set_role(user, role)
    print(f"{email} now has role: {role or '(none)'}")


async def set_password(container: AsyncContainer, email: str, password: str) -> None:
    async with container() as request:
        users = await request.get(UserService)
        user = await users.get_by_email(email)
        if user is None:
            raise SystemExit(f"No user with email {email}")
        await users.set_password(user, password)
    print(f"Password changed for {email}; their sessions are signed out")


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)

    create_cmd = commands.add_parser("create-user", help="Create a verified account")
    create_cmd.add_argument("email")
    create_cmd.add_argument("full_name")
    create_cmd.add_argument("--role", choices=ROLE_CHOICES)
    create_cmd.add_argument(
        "--password-stdin",
        action="store_true",
        help="Read the password from standard input (scripts, browser tests) instead of the terminal",
    )

    role_cmd = commands.add_parser("set-role", help="Set or take away the role of a user")
    role_cmd.add_argument("email")
    role_cmd.add_argument("role", nargs="?", choices=ROLE_CHOICES)

    password_cmd = commands.add_parser(
        "set-password", help="Set a password when the set-password email cannot be used"
    )
    password_cmd.add_argument("email")

    args = parser.parse_args()
    if args.command == "create-user":
        password = (
            sys.stdin.readline().rstrip("\n")
            if args.password_stdin
            else getpass.getpass("Password (min 8 characters): ")
        )
        role = Role(args.role) if args.role else None
        asyncio.run(
            with_container(lambda c: create_user(c, args.email, args.full_name, password, role))
        )
    elif args.command == "set-role":
        role = Role(args.role) if args.role else None
        asyncio.run(with_container(lambda c: set_role(c, args.email, role)))
    elif args.command == "set-password":
        password = getpass.getpass("Password (min 8 characters): ")
        asyncio.run(with_container(lambda c: set_password(c, args.email, password)))


if __name__ == "__main__":
    main()
