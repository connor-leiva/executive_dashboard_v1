"""Per-member override for the new-agent home.

Adds intranet_member.home_onboarding: auto (the date window decides), show, or hide.
Existing rows take auto from the server default. Nothing else on the row is written,
and no row is deleted.

Revision ID: 0114_home_onboarding
Revises: 0113_utah_life_auto_join_role
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0114_home_onboarding"
down_revision: Union[str, None] = "0113_utah_life_auto_join_role"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(bind, table: str) -> set:
    insp = sa.inspect(bind)
    if table not in insp.get_table_names():
        return set()
    return {c["name"] for c in insp.get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    if "intranet_member" not in sa.inspect(bind).get_table_names():
        return
    if "home_onboarding" not in _columns(bind, "intranet_member"):
        op.add_column(
            "intranet_member",
            sa.Column("home_onboarding", sa.Text(), nullable=False, server_default="auto"),
        )
    # SQLite cannot add a check to an existing table. Tests build the schema from the model,
    # which declares the same check. Production is Postgres.
    if bind.dialect.name == "postgresql":
        checks = {c["name"] for c in sa.inspect(bind).get_check_constraints("intranet_member")}
        if "ck_intranet_member_home_onboarding" not in checks:
            op.create_check_constraint(
                "ck_intranet_member_home_onboarding",
                "intranet_member",
                "home_onboarding IN ('auto','show','hide')",
            )


def downgrade() -> None:
    bind = op.get_bind()
    if "home_onboarding" not in _columns(bind, "intranet_member"):
        return
    if bind.dialect.name == "postgresql":
        checks = {c["name"] for c in sa.inspect(bind).get_check_constraints("intranet_member")}
        if "ck_intranet_member_home_onboarding" in checks:
            op.drop_constraint("ck_intranet_member_home_onboarding", "intranet_member", type_="check")
    op.drop_column("intranet_member", "home_onboarding")
