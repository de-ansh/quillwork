"""Admin CLI for server operators (run inside the backend container)."""
import argparse
import asyncio
import getpass
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import SessionLocal
from app.core.security import encrypt
from app.models import User
from app.services import posts
from app.services.schedule import format_slot


async def set_gemini_key(
    key: str,
    *,
    email: str | None = None,
    user_id: int | None = None,
    session_factory: async_sessionmaker[AsyncSession] = SessionLocal,
) -> tuple[int, str]:
    """Encrypt and store a Gemini API key for one user. Returns (user_id, last4)."""
    cleaned = key.strip()
    if not 20 <= len(cleaned) <= 200:
        raise ValueError("Gemini API key must be 20 to 200 characters")
    if bool(email) == bool(user_id is not None):
        raise ValueError("Specify exactly one of email or user_id")

    async with session_factory() as db:
        if user_id is not None:
            user = await db.get(User, user_id)
        else:
            user = (await db.execute(select(User).where(User.email == email.strip().lower()))).scalar_one_or_none()
        if user is None:
            raise LookupError("User not found")
        user.gemini_key_enc = encrypt(cleaned)
        await db.commit()
        return user.id, cleaned[-4:]


async def check_scheduler(
    *,
    email: str | None = None,
    user_id: int | None = None,
    session_factory: async_sessionmaker[AsyncSession] = SessionLocal,
) -> list[dict]:
    """Diagnose scheduler readiness and next scheduled draft for one or all users."""
    if email and user_id is not None:
        raise ValueError("Specify at most one of email or user_id")

    async with session_factory() as db:
        if user_id is not None:
            user = await db.get(User, user_id)
            users = [user] if user else []
        elif email:
            user = (await db.execute(select(User).where(User.email == email.strip().lower()))).scalar_one_or_none()
            users = [user] if user else []
        else:
            users = list((await db.execute(select(User).order_by(User.id))).scalars())

        if (email or user_id is not None) and not users:
            raise LookupError("User not found")

        results = []
        for u in users:
            status = await posts.next_draft_status(db, u)
            results.append({"user_id": u.id, "email": u.email, "timezone": u.timezone, **status})
        return results


def _read_key(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().strip()
    return getpass.getpass("Gemini API key: ")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Quillwork operator CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    set_key = sub.add_parser("set-gemini-key", help="Assign an encrypted Gemini API key to a specific user")
    target = set_key.add_mutually_exclusive_group(required=True)
    target.add_argument("--email", help="User email address")
    target.add_argument("--user-id", type=int, help="Numeric user ID")
    set_key.add_argument("--stdin", action="store_true", help="Read the API key from standard input instead of a prompt")

    chk = sub.add_parser("check-scheduler", help="Inspect scheduler readiness and next post slot for users")
    chk_target = chk.add_mutually_exclusive_group(required=False)
    chk_target.add_argument("--email", help="User email address")
    chk_target.add_argument("--user-id", type=int, help="Numeric user ID")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "set-gemini-key":
        try:
            key = _read_key(args.stdin)
            uid, hint = asyncio.run(set_gemini_key(key, email=args.email, user_id=args.user_id))
        except (ValueError, LookupError) as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        print(f"Saved Gemini API key (...{hint}) for user_id={uid}")
        return 0

    if args.command == "check-scheduler":
        try:
            rows = asyncio.run(check_scheduler(email=args.email, user_id=args.user_id))
        except (ValueError, LookupError) as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        if not rows:
            print("No users found.")
            return 0
        for r in rows:
            slot_txt = format_slot(r["next_slot"], r["timezone"]) if r["next_slot"] else "none"
            draft_txt = format_slot(r["draft_at"], r["timezone"]) if r["draft_at"] else "none"
            state = "READY" if r["ready"] else f"BLOCKED ({'; '.join(r['blockers'])})"
            warn = f" | warnings: {'; '.join(r['warnings'])}" if r["warnings"] else ""
            print(
                f"user_id={r['user_id']} email={r['email'] or '-'} [{state}] "
                f"next_slot={slot_txt} ({r['timezone']}) draft_at={draft_txt} "
                f"source={r['source']} queued={r['queued_ideas']} preview={r['preview']!r}{warn}"
            )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
