"""Re-type existing lessons to `live` and `task` (spec 6.1). Dry run is the default.

Nothing is written unless ``--apply`` is present. The script talks to whatever ``DATABASE_URL``
points at, so read the host it prints before you apply. The dry run lists every lesson in the
workspace (course, section, title, current kind, proposed kind and the rule that matched) on the
terminal and in a CSV, and writes nothing.

From the repo root::

    python -m backend.scripts.retype_lessons --workspace utah-life

    python -m backend.scripts.retype_lessons --workspace utah-life --csv ./retype-utah-life.csv

    python -m backend.scripts.retype_lessons --workspace utah-life \\
        --actor owner@example.com --apply           # only after the CSV is signed off

``--apply`` stages each change: a published lesson's new kind waits for the console's next
Publish (Discard drops it); an unpublished lesson's is written directly. It never touches a
title, a body or a source, and running it twice changes nothing the second time. ``--actor`` is
the email of the roster member applying it, recorded on each pending change.

The rules are the table at the top of ``app/services/retype.py``.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import datetime as dt
import os
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
if "DATABASE_URL" not in os.environ and Path.cwd() != BACKEND_ROOT:
    os.chdir(BACKEND_ROOT)

from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal
from app.models import IntranetMember, Tenant
from app.services import retype


def _database_host() -> str:
    raw = settings.DATABASE_URL or ""
    if raw.startswith("sqlite"):
        return raw
    parsed = urlparse(raw.replace("+asyncpg", "").replace("+psycopg", ""))
    return f"{parsed.hostname or 'unknown-host'}/{(parsed.path or '/').lstrip('/')}"


def _cut(text: str, width: int) -> str:
    text = text or ""
    return text if len(text) <= width else text[: width - 1] + "…"


def _print_rows(rows) -> None:
    header = f"{'COURSE':<22} {'SECTION':<24} {'TITLE':<46} {'CURRENT':<9} {'PROPOSED':<9} RULE"
    print(header)
    print("-" * len(header))
    for r in rows:
        proposed = r.proposed_kind or ("(same)" if r.rule else "")
        print(f"{_cut(r.course, 22):<22} {_cut(r.section, 24):<24} {_cut(r.title, 46):<46} "
              f"{r.current_kind:<9} {proposed:<9} {r.rule or '-'}"
              + (f"   [{r.action}]" if r.action in ("change", "already") else ""))


async def _run(args) -> None:
    print(f"Database: {_database_host()}")
    print(f"Workspace: {args.workspace}")
    print("Mode: " + ("APPLY" if args.apply else "dry-run"))
    async with SessionLocal() as session:
        tenant = (await session.execute(select(Tenant).where(
            Tenant.slug == args.workspace))).scalars().first()
        if tenant is None:
            raise SystemExit(f"No workspace with slug {args.workspace!r}.")
        print(f"Tenant: {tenant.name} ({tenant.id})")
        rows = await retype.plan(session, tenant.id)
        _print_rows(rows)

        target = Path(args.csv or f"retype-{args.workspace}-"
                      f"{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}.csv")
        with target.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=retype.CSV_COLUMNS)
            writer.writeheader()
            writer.writerows(r.csv() for r in rows)
        counts = Counter(r.action for r in rows)
        print(f"\nLessons: {len(rows)}  would change: {counts['change']}  already re-typed: "
              f"{counts['already']}  matched but kept: {counts['unchanged']}  no rule: "
              f"{counts['no rule']}")
        print(f"CSV: {target.resolve()}")

        if not args.apply:
            print("Dry-run only. Nothing was written.")
            return
        if not args.actor:
            raise SystemExit("--apply needs --actor <email of the roster member applying it>.")
        actor = (await session.execute(select(IntranetMember).where(
            IntranetMember.tenant_id == tenant.id,
            func.lower(IntranetMember.email) == args.actor.strip().lower(),
            IntranetMember.status == "Active"))).scalars().first()
        if actor is None:
            raise SystemExit(f"No active roster member {args.actor!r} in this workspace.")
        written = await retype.apply(session, tenant.id, rows, actor)
        await session.commit()
        print(f"Staged {written} lessons. Published ones change for members with the next "
              "Publish in the console; Discard drops them.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", required=True, help="Tenant slug, e.g. utah-life.")
    parser.add_argument("--csv", help="Where to write the CSV (default: retype-<slug>-<UTC>.csv "
                                      "in the current directory).")
    parser.add_argument("--actor", help="With --apply: email of the roster member applying it.")
    parser.add_argument("--apply", action="store_true",
                        help="Write. Without this flag the command only reports what it would do.")
    asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    main()
