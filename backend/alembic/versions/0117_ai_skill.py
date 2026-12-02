"""AI Studio: the skill zip, and which version each person last downloaded.

Adds two tables. A new skill upload inserts a row. Nothing here updates or deletes
an existing release, a download, or any other table.

Revision ID: 0117_ai_skill
Revises: 0116_clear_who_quotes
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.dbtypes import GUID

revision: str = "0117_ai_skill"
down_revision: Union[str, None] = "0116_clear_who_quotes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RELEASE = "intranet_ai_skill_release"
DOWNLOAD = "intranet_ai_skill_download"


def _tables() -> set:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    tables = _tables()
    if RELEASE not in tables:
        op.create_table(
            RELEASE,
            sa.Column("id", GUID(), primary_key=True),
            sa.Column("tenant_id", GUID(),
                      sa.ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False),
            sa.Column("version_label", sa.Text(), nullable=False),
            sa.Column("changelog", sa.Text(), nullable=True),
            sa.Column("storage_key", sa.Text(), nullable=False),
            sa.Column("filename", sa.Text(), nullable=False),
            sa.Column("content_type", sa.Text(), nullable=False),
            sa.Column("byte_size", sa.Integer(), nullable=False),
            sa.Column("uploaded_by_user_id", GUID(),
                      sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_intranet_ai_skill_release_tenant", RELEASE, ["tenant_id"])
        op.create_index("ix_intranet_ai_skill_release_tenant_created", RELEASE,
                        ["tenant_id", "created_at"])
    if DOWNLOAD not in tables:
        op.create_table(
            DOWNLOAD,
            sa.Column("id", GUID(), primary_key=True),
            sa.Column("tenant_id", GUID(),
                      sa.ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", GUID(),
                      sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False),
            sa.Column("release_id", GUID(),
                      sa.ForeignKey("intranet_ai_skill_release.id"), nullable=False),
            sa.Column("downloaded_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("tenant_id", "user_id", name="uq_intranet_ai_skill_download_user"),
        )
        op.create_index("ix_intranet_ai_skill_download_tenant", DOWNLOAD, ["tenant_id"])


def downgrade() -> None:
    tables = _tables()
    if DOWNLOAD in tables:
        op.drop_index("ix_intranet_ai_skill_download_tenant", table_name=DOWNLOAD)
        op.drop_table(DOWNLOAD)
    if RELEASE in tables:
        op.drop_index("ix_intranet_ai_skill_release_tenant_created", table_name=RELEASE)
        op.drop_index("ix_intranet_ai_skill_release_tenant", table_name=RELEASE)
        op.drop_table(RELEASE)
