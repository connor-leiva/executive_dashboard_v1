"""Recruiting texts: recorded consent, and where the recipient may be.

Three nullable columns on recruiting_candidate, written by the recruiting sync:

  sms_consent_at      when the sync first saw the contact carry the workspace's consent tag
                      (recruiting settings `sms_consent_tag`); NULL = no recorded consent, and a
                      text to that person is refused (services/recruiting_actions.check_compliance)
  sms_consent_source  what recorded it, e.g. "ghl_tag:sms-consent"
  sms_zones           the IANA time zones the recipient may be in, from their phone number and
                      address state (services/sms_compliance.contact_zones). NULL = unknown, which
                      is treated as every US zone.

ADDITIVE AND GUARDED: adds columns only, skips any that already exist, and changes no existing row.

Revision ID: 0118_recruiting_sms_consent
Revises: 0117_ai_skill
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.dbtypes import JSONType

revision: str = "0118_recruiting_sms_consent"
down_revision: Union[str, None] = "0117_ai_skill"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "recruiting_candidate"
COLUMNS = (
    ("sms_consent_at", sa.DateTime(timezone=True)),
    ("sms_consent_source", sa.String(120)),
    ("sms_zones", JSONType),
)


def _columns(bind) -> set:
    insp = sa.inspect(bind)
    return {c["name"] for c in insp.get_columns(TABLE)} if TABLE in insp.get_table_names() else set()


def upgrade() -> None:
    bind = op.get_bind()
    if TABLE not in sa.inspect(bind).get_table_names():
        return
    cols = _columns(bind)
    for name, typ in COLUMNS:
        if name not in cols:
            op.add_column(TABLE, sa.Column(name, typ, nullable=True))


def downgrade() -> None:
    cols = _columns(op.get_bind())
    for name, _ in reversed(COLUMNS):
        if name in cols:
            op.drop_column(TABLE, name)
