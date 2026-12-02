"""Clear fabricated Who's Who lines on Utah Life.

The featured card's quote and three leadership-card lines were typed in from the
intranet mockup. They are filler, not something the person wrote. This sets those
columns to NULL where the stored text is one of the strings below, on the Utah
Life tenant only. The row stays. A different quote, a headline, a bio, a phone,
an office and every other tenant are left as they are. Running it again changes
nothing, because the match is gone.

Not cleared, and still on the profile until someone edits it in the console:

- Spring Bengtzen, headline: "Associate Broker · Utah Life Real Estate Group"
  (the mockup's subtitle, and also a plausible real title).
- Spring Bengtzen, bio: "Spring leads the Utah Life Real Estate Group and has
  built the team into one of the largest in the state. She works most closely
  with agents on growth planning, listing strategy and the conversations that
  decide whether a deal happens." then "Reach out through your team leader
  first — they see your numbers weekly and can usually unlock it faster."
- Spring Bengtzen, bring: "A goal you want to raise, and what it would take.",
  "A listing appointment you lost, while it is still fresh.", "A client
  situation you have never seen before.", "The part of the business you want
  to grow into next."
- Spring Bengtzen, owns: "Growth Planning · Quarterly", "All-team Meeting ·
  Thursdays".
- Office "1173 Shepard Creek Pkwy, Farmington" is a real address and stays.
- The mockup's sample stats (612 units, $268M) are not stored. The live stat
  is the team's own size.

Downgrade does not put the filler back.

Revision ID: 0115_clear_who_quotes
Revises: 0114_home_onboarding
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0115_clear_who_quotes"
down_revision: Union[str, None] = "0114_home_onboarding"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UTAH_LIFE_TENANT_ID = "db508d6d-dcc5-4a28-8dab-7822e2547d31"

# The italic line on Spring Bengtzen's featured card.
QUOTE = (
    "Confidence and certainty in real estate. Let us handle the transaction, "
    "you just live life."
)
# The one line under the name on a leadership card.
HELP_LINES = (
    "Pipeline, conversion and the deal you think is dead.",
    "Contracts, compliance, closings and getting paid.",
    "Onboarding, coaching and your next skill.",
)


def _tables(bind) -> set:
    return set(sa.inspect(bind).get_table_names())


def _columns(bind, table: str) -> set:
    return {c["name"] for c in sa.inspect(bind).get_columns(table)}


def _utah_life_id(bind):
    if "tenant" not in _tables(bind):
        return None
    rows = bind.execute(sa.text("SELECT id FROM tenant")).fetchall()
    for (raw,) in rows:
        if str(raw).lower() == UTAH_LIFE_TENANT_ID:
            return raw
    return None


def clear_fabricated(bind) -> int:
    """NULL the known lines. Returns how many fields changed. Deletes nothing."""
    if "intranet_member" not in _tables(bind):
        return 0
    columns = _columns(bind, "intranet_member")
    tenant_id = _utah_life_id(bind)
    if tenant_id is None:
        return 0
    cleared = 0
    if "quote" in columns:
        result = bind.execute(sa.text(
            "UPDATE intranet_member SET quote = NULL "
            "WHERE tenant_id = :tid AND quote IS NOT NULL AND trim(quote) = :val"
        ), {"tid": tenant_id, "val": QUOTE})
        cleared += result.rowcount or 0
    if "help_line" in columns:
        for line in HELP_LINES:
            result = bind.execute(sa.text(
                "UPDATE intranet_member SET help_line = NULL "
                "WHERE tenant_id = :tid AND help_line IS NOT NULL AND trim(help_line) = :val"
            ), {"tid": tenant_id, "val": line})
            cleared += result.rowcount or 0
    return cleared


def upgrade() -> None:
    clear_fabricated(op.get_bind())


def downgrade() -> None:
    # The lines were filler. Putting them back would restore it.
    return
