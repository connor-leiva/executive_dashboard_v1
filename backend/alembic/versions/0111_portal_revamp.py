"""Portal and LMS revamp (docs/revamp/PORTAL-LMS-REVAMP-SPEC.md, section 6): the additive schema.

intranet_course
  summary, cover_storage_key, cover_content_type   nullable text
  led_by_member_id                                  nullable FK intranet_member, ON DELETE SET NULL
intranet_lesson
  meets       nullable text: one free-text line for when and where, `live` lessons only
  draft_kind  nullable text: a kind staged by scripts/retype_lessons.py, copied into `kind` by the
              next Publish and cleared by Discard. Members never see it.
  kind        the check gains 'live' and 'task'
intranet_workspace
  appearance  JSON, default {} (spec section 5)
  palette     the retired 'gold' key is removed from stored palettes (spec 4.1)

Everything is added, nothing is renamed, no existing value changes except the removal of `gold`
from a palette, which nothing reads after phase 2. Every step is guarded, so a partial apply can be
re-run. Back up the database before this runs: it runs on deploy (`alembic upgrade head` in the API
container's start command and Railway's pre-deploy command).

Revision ID: 0111_portal_revamp
Revises: 0110_lesson_video
"""
import json
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.dbtypes import GUID, JSONType

revision: str = "0111_portal_revamp"
down_revision: Union[str, None] = "0110_lesson_video"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LESSON_KINDS = ("video", "reading", "document", "live", "task")
OLD_LESSON_KINDS = ("video", "reading", "document")
COURSE_TEXT = ("summary", "cover_storage_key", "cover_content_type")
LESSON_TEXT = ("meets", "draft_kind")
RETIRED_SWATCHES = ("gold",)


def _tables(bind) -> set:
    return set(sa.inspect(bind).get_table_names())


def _columns(bind, table: str) -> set:
    return {c["name"] for c in sa.inspect(bind).get_columns(table)}


def _has_check(bind, table: str, name: str) -> bool:
    return any(c.get("name") == name for c in sa.inspect(bind).get_check_constraints(table))


def kind_check(kinds) -> str:
    return "kind IN (" + ", ".join(f"'{k}'" for k in kinds) + ")"


def strip_retired(palette):
    """A stored palette without its retired swatches, or None when there is nothing to remove."""
    if isinstance(palette, str):
        try:
            palette = json.loads(palette)
        except ValueError:
            return None
    if not isinstance(palette, dict) or not any(k in palette for k in RETIRED_SWATCHES):
        return None
    return {k: v for k, v in palette.items() if k not in RETIRED_SWATCHES}


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    is_pg = bind.dialect.name == "postgresql"

    if "intranet_course" in tables:
        have = _columns(bind, "intranet_course")
        for name in COURSE_TEXT:
            if name not in have:
                op.add_column("intranet_course", sa.Column(name, sa.Text(), nullable=True))
        if "led_by_member_id" not in have:
            # batch: SQLite can only add a foreign key by rebuilding the table; Postgres takes the
            # same statement as a plain ALTER.
            with op.batch_alter_table("intranet_course") as batch:
                batch.add_column(sa.Column("led_by_member_id", GUID(), nullable=True))
                batch.create_foreign_key("fk_intranet_course_led_by_member", "intranet_member",
                                         ["led_by_member_id"], ["id"], ondelete="SET NULL")

    if "intranet_lesson" in tables:
        have = _columns(bind, "intranet_lesson")
        for name in LESSON_TEXT:
            if name not in have:
                op.add_column("intranet_lesson", sa.Column(name, sa.Text(), nullable=True))
        # The kind check widens. Postgres only: SQLite databases are built from the models, which
        # already carry the new check, and SQLite cannot alter a check in place.
        if is_pg:
            if _has_check(bind, "intranet_lesson", "ck_intranet_lesson_kind"):
                op.drop_constraint("ck_intranet_lesson_kind", "intranet_lesson", type_="check")
            op.create_check_constraint("ck_intranet_lesson_kind", "intranet_lesson",
                                       kind_check(LESSON_KINDS))

    if "intranet_workspace" in tables:
        have = _columns(bind, "intranet_workspace")
        if "appearance" not in have:
            op.add_column("intranet_workspace", sa.Column(
                "appearance", JSONType, nullable=False, server_default=sa.text("'{}'")))
        # Gold, out of stored palettes. Row by row through the column's own type, so the same code
        # is correct whether the column is JSON or JSONB and binds every value.
        ws = sa.table("intranet_workspace", sa.column("id", GUID()), sa.column("palette", JSONType))
        for row_id, palette in bind.execute(sa.select(ws.c.id, ws.c.palette)).fetchall():
            cleaned = strip_retired(palette)
            if cleaned is not None:
                bind.execute(ws.update().where(ws.c.id == row_id).values(palette=cleaned))


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    is_pg = bind.dialect.name == "postgresql"

    if "intranet_lesson" in tables:
        if is_pg:
            used = bind.execute(sa.text(
                "SELECT count(*) FROM intranet_lesson WHERE kind IN ('live', 'task')")).scalar()
            if used:
                raise RuntimeError(
                    f"{used} lessons are live or task. Re-type them before downgrading; this "
                    "migration will not change a lesson's kind on its own.")
            if _has_check(bind, "intranet_lesson", "ck_intranet_lesson_kind"):
                op.drop_constraint("ck_intranet_lesson_kind", "intranet_lesson", type_="check")
            op.create_check_constraint("ck_intranet_lesson_kind", "intranet_lesson",
                                       kind_check(OLD_LESSON_KINDS))
        have = _columns(bind, "intranet_lesson")
        with op.batch_alter_table("intranet_lesson") as batch:
            for name in reversed(LESSON_TEXT):
                if name in have:
                    batch.drop_column(name)

    if "intranet_course" in tables:
        have = _columns(bind, "intranet_course")
        with op.batch_alter_table("intranet_course") as batch:
            if "led_by_member_id" in have:
                batch.drop_constraint("fk_intranet_course_led_by_member", type_="foreignkey")
                batch.drop_column("led_by_member_id")
            for name in reversed(COURSE_TEXT):
                if name in have:
                    batch.drop_column(name)

    if "intranet_workspace" in tables and "appearance" in _columns(bind, "intranet_workspace"):
        with op.batch_alter_table("intranet_workspace") as batch:
            batch.drop_column("appearance")
