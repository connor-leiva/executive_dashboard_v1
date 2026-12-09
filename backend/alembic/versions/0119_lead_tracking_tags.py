"""Which of the workspace's Follow Up Boss tracking tags a lead carries.

The lending board reports Sympli introductions and ZHL the way the team tracks them, with a Follow
Up Boss tag on the person (docs/specs/axcion_fub_tags_spec.md). The tag names are the workspace's
own setting (`Integration.config["tracking_tags"]`); a lead stores only which of them it carries.

  lead   `tracking_tags`     the KEYS of the configured tags the person carries ("zhl",
                             "sympli_intro"), NULL when none. Never the person's tag list: a tag is
                             free text and can hold a note.
         `tracking_tags_at`  when the person was last read with tracking on, so "not read yet" and
                             "read, no tag" are told apart.

No index: the reports reach a lead through `transaction.lead_id`, its primary key.
ADDITIVE AND GUARDED, for the same reason as every migration since 0001 builds from the models.

Revision ID: 0119_lead_tracking_tags
Revises: 0118_forum_event_scope
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.dbtypes import JSONType

revision: str = "0119_lead_tracking_tags"
down_revision: Union[str, None] = "0118_forum_event_scope"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LEAD_COLUMNS = (("tracking_tags", lambda: JSONType), ("tracking_tags_at", lambda: sa.DateTime(timezone=True)))


def _columns(bind, table: str) -> set:
    insp = sa.inspect(bind)
    return {c["name"] for c in insp.get_columns(table)} if table in insp.get_table_names() else set()


def upgrade() -> None:
    bind = op.get_bind()
    if "lead" not in sa.inspect(bind).get_table_names():
        return
    cols = _columns(bind, "lead")
    for name, typ in LEAD_COLUMNS:
        if name not in cols:
            op.add_column("lead", sa.Column(name, typ(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if "lead" not in sa.inspect(bind).get_table_names():
        return
    cols = _columns(bind, "lead")
    with op.batch_alter_table("lead") as b:
        for name, _typ in LEAD_COLUMNS:
            if name in cols:
                b.drop_column(name)
