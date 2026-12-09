"""Forum event: the ad-spend tiles' settings.

Additive only. One new nullable column; nothing is dropped, renamed, updated or deleted, and
no existing row is touched (a NULL block means the tiles stay hidden, exactly as before).

  forum_event  ads_settings  brand group, ads start date, membership assumptions (JSON)

Revision ID: 0119_forum_event_ads
Revises: 0118_forum_event_scope
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.dbtypes import JSONType

revision: str = "0119_forum_event_ads"
down_revision: Union[str, None] = "0118_forum_event_scope"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = [("ads_settings", lambda: JSONType)]


def _columns(bind, table: str) -> set:
    return {c["name"] for c in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    if "forum_event" not in set(sa.inspect(bind).get_table_names()):
        return
    have = _columns(bind, "forum_event")
    for name, kind in COLUMNS:
        if name not in have:
            op.add_column("forum_event", sa.Column(name, kind(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if "forum_event" not in set(sa.inspect(bind).get_table_names()):
        return
    have = _columns(bind, "forum_event")
    with op.batch_alter_table("forum_event") as batch:
        for name, _ in COLUMNS:
            if name in have:
                batch.drop_column(name)
