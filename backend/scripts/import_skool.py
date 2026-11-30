"""Import a Skool classroom into one Axcion workspace's training library.

Dry-run is the default. Nothing is written unless ``--apply`` is present. The script talks to
whatever ``DATABASE_URL`` points at — read the host it prints before you apply.

From the repo root::

    python -m backend.scripts.import_skool \\
        --workspace utah-life \\
        --inventory /path/classroom.md \\
        --text-dir /path/text

    python -m backend.scripts.import_skool \\
        --workspace utah-life \\
        --inventory /path/classroom.md \\
        --text-dir /path/text \\
        --manifest-out ./skool-video-manifest.json \\
        --apply

    python -m backend.scripts.import_skool \\
        --workspace utah-life \\
        --attach-videos /path/videos \\
        --manifest ./skool-video-manifest.json \\
        --apply

Re-running ``--apply`` updates the same courses, sections and lessons (matched on title) and
does not create duplicates. It never deletes a row. Empty lessons titled "New page" stay
unpublished. Native Skool videos are left without a file; the manifest lists each lesson id
and a filename. ``--attach-videos`` copies files whose name is that filename, or
``{lesson_id}.mp4``, into Axcion storage.

Do not point this at a database you have not identified. It does not run seed_intranet.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
if "DATABASE_URL" not in os.environ and Path.cwd() != BACKEND_ROOT:
    os.chdir(BACKEND_ROOT)

from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import Tenant
from app.services import object_store
from app.services.skool_import import (
    apply_plan,
    attach_videos,
    build_plan,
    clear_unpersisted_ids,
    existing_lesson_ids,
    manifest_rows,
    read_manifest,
    write_manifest,
)


def _database_host() -> str:
    raw = settings.async_database_url or settings.DATABASE_URL or ""
    if raw.startswith("sqlite"):
        return raw
    parsed = urlparse(raw.replace("+asyncpg", "").replace("+psycopg", ""))
    host = parsed.hostname or "unknown-host"
    name = (parsed.path or "").lstrip("/") or "unknown-db"
    return f"{host}/{name}"


def _print_plan(plan, stats, *, applied: bool) -> None:
    lessons = plan.lessons()
    native = [lesson for lesson in lessons if lesson.needs_video]
    embeds = [lesson for lesson in lessons if lesson.source_ref]
    drafts = [lesson for lesson in lessons if not lesson.publish]
    print(f"Courses: {len(plan.courses)}")
    print(f"Lessons: {len(lessons)}  (native video slots {len(native)}, "
          f"embeds {len(embeds)}, unpublished placeholders {len(drafts)})")
    if applied and stats is not None:
        print(f"Wrote: courses +{stats.courses_created} ~{stats.courses_updated} "
              f"skipped {stats.courses_skipped}; "
              f"sections +{stats.sections_created}; "
              f"lessons +{stats.lessons_created} ~{stats.lessons_updated}")
        print(f"Video slots still empty: {stats.videos_needed}")
    for warning in plan.warnings:
        print(f"warning: {warning}")


async def _tenant(session, slug: str) -> Tenant:
    row = (await session.execute(select(Tenant).where(Tenant.slug == slug))).scalars().first()
    if row is None:
        raise SystemExit(f"No workspace with slug {slug!r}. This script does not create workspaces.")
    return row


async def _run(args) -> None:
    print(f"Database: {_database_host()}")
    print(f"Workspace: {args.workspace}")
    print(f"Storage: {object_store.backend_name()}")
    print("Mode: " + ("APPLY" if args.apply else "dry-run"))

    async with SessionLocal() as session:
        tenant = await _tenant(session, args.workspace)
        print(f"Tenant: {tenant.name} ({tenant.id})")

        if args.inventory:
            text_dir = Path(args.text_dir) if args.text_dir else None
            markdown = Path(args.inventory).read_text(encoding="utf-8")
            before = await existing_lesson_ids(session, tenant.id)
            plan = build_plan(markdown, text_dir, tenant.id)
            stats = await apply_plan(session, tenant.id, plan)
            if args.apply:
                await session.commit()
            else:
                clear_unpersisted_ids(plan, before)
                await session.rollback()
            rows = manifest_rows(plan)
            _print_plan(plan, stats if args.apply else None, applied=args.apply)
            if not args.apply:
                print("Dry-run only. Re-run with --apply to write these rows.")
            if args.manifest_out or args.apply:
                target = Path(args.manifest_out or "skool-video-manifest.json")
                # A dry run still writes a manifest when asked, with ids only for lessons
                # that already existed. --apply always writes one, next to the cwd by default.
                if args.apply or args.manifest_out:
                    write_manifest(target, args.workspace, rows)
                    print(f"Manifest: {target} and {target.with_suffix('.csv')} "
                          f"({len(rows)} videos to attach)")

        if args.attach_videos:
            manifest_path = Path(args.manifest or args.manifest_out or "skool-video-manifest.json")
            if not manifest_path.is_file():
                raise SystemExit(f"No manifest at {manifest_path}. Import with --apply first.")
            rows = read_manifest(manifest_path)
            directory = Path(args.attach_videos)
            if not directory.is_dir():
                raise SystemExit(f"Not a directory: {directory}")
            if not args.apply:
                from app.services.skool_import import match_video_file
                matched = sum(1 for row in rows if match_video_file(directory, row))
                print(f"Would attach {matched} of {len(rows)} manifest rows from {directory}.")
                print("Dry-run only. Re-run with --apply to copy the files into storage.")
                return
            stats = await attach_videos(
                session, tenant.id, directory, rows, replace=args.replace_videos)
            await session.commit()
            print(f"Attached {stats.videos_attached}, already present or skipped "
                  f"{stats.videos_skipped}, still missing a file {stats.videos_needed}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", required=True,
                        help="Tenant slug. utah-life is the Utah Life workspace.")
    parser.add_argument("--inventory", help="Path to classroom.md")
    parser.add_argument("--text-dir", help="Directory of per-course lesson text markdown")
    parser.add_argument("--manifest-out", help="Where to write the video manifest JSON "
                        "(a CSV with the same stem is written beside it)")
    parser.add_argument("--manifest", help="Manifest to read for --attach-videos")
    parser.add_argument("--attach-videos", help="Directory of video files to attach")
    parser.add_argument("--replace-videos", action="store_true",
                        help="Replace a lesson that already has an uploaded file")
    parser.add_argument("--apply", action="store_true",
                        help="Write. Without this flag the command only reports what it would do.")
    args = parser.parse_args()
    if not args.inventory and not args.attach_videos:
        parser.error("Pass --inventory, --attach-videos, or both.")
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
