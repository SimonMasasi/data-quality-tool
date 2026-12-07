"""Admin commands, until the web portal exists (Phase 6).

uv run python -m server.cli create-institution "Acme Bank" --slug acme --grace-days 7
uv run python -m server.cli create-user --institution acme --email jane@acme.test --name "Jane Doe" --role admin
uv run python -m server.cli list-users --institution acme
uv run python -m server.cli revoke-device <device-id>
"""

import argparse
import asyncio
import getpass
import re
import sys
from uuid import UUID

from sqlmodel import col, func, select

from dq_contracts import Role
from server.core.database import get_engine, get_sessionmaker
from server.core.security import hash_password
from server.modules.devices.models import Device
from server.modules.institutions.models import Institution
from server.modules.users.models import User
from server.shared.time import utcnow


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


async def create_institution(args: argparse.Namespace) -> None:
    async with get_sessionmaker()() as session:
        inst = Institution(
            name=args.name,
            slug=args.slug or _slugify(args.name),
            offline_grace_days=args.grace_days,
            seat_limit=args.seat_limit,
        )
        session.add(inst)
        await session.commit()
        print(f"created institution {inst.slug} ({inst.id})")


async def create_user(args: argparse.Namespace) -> None:
    password = args.password or getpass.getpass("Password: ")
    if len(password) < 8:
        sys.exit("password must be at least 8 characters")
    async with get_sessionmaker()() as session:
        inst = (await session.exec(select(Institution).where(Institution.slug == args.institution))).first()
        if inst is None:
            sys.exit(f"no institution with slug {args.institution!r}")
        if inst.seat_limit is not None:
            active = (
                await session.exec(
                    select(func.count()).select_from(User).where(User.institution_id == inst.id, col(User.is_active))
                )
            ).one()
            if active >= inst.seat_limit:
                sys.exit(f"{inst.name} has used all {inst.seat_limit} seats")
        user = User(
            institution_id=inst.id,
            email=args.email.lower(),
            full_name=args.name,
            password_hash=hash_password(password),
            role=Role(args.role),
            is_platform_admin=args.platform_admin,
        )
        session.add(user)
        await session.commit()
        print(f"created {Role(user.role).value} {user.email} in {inst.slug} ({user.id})")


async def list_users(args: argparse.Namespace) -> None:
    async with get_sessionmaker()() as session:
        query = select(User, Institution).join(Institution, col(Institution.id) == User.institution_id)
        if args.institution:
            query = query.where(Institution.slug == args.institution)
        for user, inst in (await session.exec(query.order_by(Institution.slug, User.email))).all():
            state = "active" if user.is_active else "disabled"
            print(f"{inst.slug:<20} {user.email:<35} {Role(user.role).value:<9} {state}")


async def revoke_device(args: argparse.Namespace) -> None:
    async with get_sessionmaker()() as session:
        device = await session.get(Device, UUID(args.device_id))
        if device is None:
            sys.exit("no such device")
        device.revoked_at = utcnow()
        await session.commit()
        print(f"revoked device {device.id} ({device.name})")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m server.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("create-institution")
    p.add_argument("name")
    p.add_argument("--slug")
    p.add_argument("--grace-days", type=int, default=7, help="days a device may work offline")
    p.add_argument("--seat-limit", type=int)
    p.set_defaults(func=create_institution)

    p = sub.add_parser("create-user")
    p.add_argument("--institution", required=True, help="institution slug")
    p.add_argument("--email", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--role", choices=[r.value for r in Role], default=Role.ANALYST.value)
    p.add_argument("--password", help="omit to be prompted")
    p.add_argument("--platform-admin", action="store_true")
    p.set_defaults(func=create_user)

    p = sub.add_parser("list-users")
    p.add_argument("--institution")
    p.set_defaults(func=list_users)

    p = sub.add_parser("revoke-device")
    p.add_argument("device_id")
    p.set_defaults(func=revoke_device)

    args = parser.parse_args()

    async def run() -> None:
        try:
            await args.func(args)
        finally:
            await get_engine().dispose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
