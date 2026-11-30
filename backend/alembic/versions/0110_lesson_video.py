"""A lesson can hold a video file in Axcion's own storage.

Nullable columns on intranet_lesson. Nothing existing is rewritten, no constraint is narrowed,
and a lesson that still embeds Loom, YouTube, Vimeo or a PDF is unchanged. `video_storage_key`
is the object key; the other three are what the console shows and what the player sends as
Content-Type. The key itself is never part of a member payload.

Upgrade only adds columns. It is guarded so a partial apply can be re-run.

Revision ID: 0110_lesson_video
Revises: 0109_lead_source_ingest
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0110_lesson_video"
down_revision: Union[str, None] = "0109_lead_source_ingest"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "intranet_lesson"
COLUMNS = (
    ("video_storage_key", sa.Text()),
    ("video_filename", sa.Text()),
    ("video_content_type", sa.Text()),
    ("video_byte_size", sa.BigInteger()),
)


def _columns(bind) -> set:
    insp = sa.inspect(bind)
    if TABLE not in insp.get_table_names():
        return set()
    return {c["name"] for c in insp.get_columns(TABLE)}


def upgrade() -> None:
    bind = op.get_bind()
    if TABLE not in sa.inspect(bind).get_table_names():
        return
    have = _columns(bind)
    for name, typ in COLUMNS:
        if name not in have:
            op.add_column(TABLE, sa.Column(name, typ, nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if TABLE not in sa.inspect(bind).get_table_names():
        return
    have = _columns(bind)
    with op.batch_alter_table(TABLE) as batch:
        for name, _typ in reversed(COLUMNS):
            if name in have:
                batch.drop_column(name)
