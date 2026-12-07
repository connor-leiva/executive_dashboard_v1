"""Forum event: which tag set each stored row was synced under, paid seats, and sync status.

Additive only. New nullable columns; nothing is dropped, renamed or deleted.

  forum_event        scope_changed_at   when the guest / member / declined tags last changed
                     last_synced_at     when the GoHighLevel sync last finished for this event
                     last_sync_error    the last sync failure, shown on the tab
                     paid_tags          tags that make a guest a paid seat (empty = derived)
                     goal_basis         "paid" or "guests": what the seat goal counts
  forum_event_guest  tags               the contact's tags at the last sync
                     scope_sig          the tag set the row was synced under
  forum_event_weekly scope_sig, paid    the same, for momentum

One backfill, into a new column only: scope_changed_at = updated_at. An event whose tags were
edited after its rows were last synced (the Q4 event re-pointed at Dallas) then hides those rows
until the next sync replaces them, instead of showing last quarter's people under this
quarter's name. The rows themselves are kept.

Revision ID: 0118_forum_event_scope
Revises: 0117_ai_skill
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.dbtypes import JSONType

revision: str = "0118_forum_event_scope"
down_revision: Union[str, None] = "0117_ai_skill"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ADD = {
    "forum_event": [
        ("scope_changed_at", lambda: sa.DateTime(timezone=True)),
        ("last_synced_at", lambda: sa.DateTime(timezone=True)),
        ("last_sync_error", lambda: sa.Text()),
        ("paid_tags", lambda: JSONType),
        ("goal_basis", lambda: sa.String(16)),
    ],
    "forum_event_guest": [
        ("tags", lambda: JSONType),
        ("scope_sig", lambda: sa.String(32)),
    ],
    "forum_event_weekly": [
        ("scope_sig", lambda: sa.String(32)),
        ("paid", lambda: sa.Integer()),
    ],
}


def _tables(bind) -> set:
    return set(sa.inspect(bind).get_table_names())


def _columns(bind, table: str) -> set:
    return {c["name"] for c in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    for table, cols in _ADD.items():
        if table not in tables:
            continue
        have = _columns(bind, table)
        for name, kind in cols:
            if name not in have:
                op.add_column(table, sa.Column(name, kind(), nullable=True))
    if "forum_event" in tables:
        op.execute(sa.text(
            "UPDATE forum_event SET scope_changed_at = updated_at WHERE scope_changed_at IS NULL"))


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    for table, cols in _ADD.items():
        if table not in tables:
            continue
        have = _columns(bind, table)
        with op.batch_alter_table(table) as batch:
            for name, _ in cols:
                if name in have:
                    batch.drop_column(name)
