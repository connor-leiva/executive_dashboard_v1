"""Forum weekly read-out: one stored copy per ad account and week.

Additive only. One new table; no existing table is altered, and no existing row is read,
updated or deleted. Nothing is written to it until the Monday job runs for an account whose
weekly_readout setting is switched on and names recipients (it is off by default).

  ad_readout  tenant_id, ad_account_id, week_start, body (JSON), emailed, created_at
              unique (ad_account_id, week_start)

The downgrade deliberately leaves the table and its rows in place: this migration never
removes data. Drop it by hand if it is ever unwanted.

Revision ID: 0120_ad_readout
Revises: 0119_forum_event_ads
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.dbtypes import GUID, JSONType

revision: str = "0120_ad_readout"
down_revision: Union[str, None] = "0119_forum_event_ads"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "ad_readout"


def upgrade() -> None:
    bind = op.get_bind()
    if TABLE in set(sa.inspect(bind).get_table_names()):
        return
    op.create_table(
        TABLE,
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("tenant_id", GUID(), sa.ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ad_account_id", GUID(), sa.ForeignKey("ad_account.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("body", JSONType, nullable=False),
        sa.Column("emailed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("ad_account_id", "week_start", name="uq_ad_readout_week"),
    )
    op.create_index("ix_ad_readout_tenant_id", TABLE, ["tenant_id"])
    op.create_index("ix_ad_readout_ad_account_id", TABLE, ["ad_account_id"])
    op.create_index("ix_ad_readout_week_start", TABLE, ["week_start"])


def downgrade() -> None:
    # Left in place on purpose (see the docstring): no data is removed by this migration.
    pass
