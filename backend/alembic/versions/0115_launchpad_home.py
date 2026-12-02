"""Launchpad descriptions and Home leadership posts.

Adds, and does not rewrite existing tile rows except where noted:

intranet_launchpad_tile
  description     nullable text
  sign_in_label   nullable text. Blank means the card derives a tag from auth_type.

intranet_leadership_post
  A new table. Home's From Leadership card reads active, published rows. No sample
  posts are inserted.

Descriptions are filled in only for the Utah Life tenant (slug utah-life, or the
tenant id the earlier Utah Life migrations use), and only where description IS NULL
and the tile's name matches a row in the launchpad list, case-insensitively.
A name that does not match is left alone. A description an operator already saved
is left alone. No row is deleted. A second run updates nothing that the first run
filled, because those descriptions are no longer NULL.

Revision ID: 0115_launchpad_home
Revises: 0114_home_onboarding
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.dbtypes import GUID

revision: str = "0115_launchpad_home"
down_revision: Union[str, None] = "0114_home_onboarding"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# The production Utah Life tenant, the same id 0112 and 0113 write. Slug utah-life
# is the other way that tenant is named. Nothing else is updated.
UTAH_LIFE_TENANT_ID = "db508d6d-dcc5-4a28-8dab-7822e2547d31"
UTAH_LIFE_SLUG = "utah-life"

# Name, lower-cased, to the description column of launchpad-tiles.csv. Rows whose
# description column is empty are not listed, so they are never written.
TILE_DESCRIPTIONS = {
    "sunburst": "Your AI business partner. Weekly check-in and business plan.",
    "slack": "Team chat. #wins, #help, #listings and your pod channel.",
    "sisu": "Your numbers, goals and daily accountability.",
    "follow up boss": "Every lead, call and text in one inbox.",
    "brivity": "Listing marketing and seller reporting.",
    "utahrealestate.com (mls)": "Search, listing input and tax records.",
    "skyslope": "Broker compliance and file review.",
    "utah life drive": "Contracts, addenda and the vendor list.",
    "title & escrow portal": "Open orders, wire instructions, settlement statements.",
    "skool": "Onboarding community and weekly Q&A.",
    "my exp": "Commissions, cap status and revenue share.",
    "exp world & campus": "Live classes, workgroups and broker support.",
    "canva": "Brand templates, social kits and print pieces.",
    "bombbomb": "Video email and follow-up sequences.",
    "media request": "Book photo, video and drone for a listing.",
    "sympli mortgage": "Our lending JV. Pre-approvals, rate quotes, co-marketing.",
    "meraki title": "Our title JV. Open orders, CDs and settlement statements.",
    "sisu team admin": "Whole-team production, splits and goal setting.",
    "recruiting pipeline": "Candidates, interviews and offer status.",
    "brivity admin": "Site content, routing rules and lead sources.",
}

TILE_COLUMNS = ("description", "sign_in_label")


def _tables(bind) -> set:
    return set(sa.inspect(bind).get_table_names())


def _columns(bind, table: str) -> set:
    if table not in _tables(bind):
        return set()
    return {c["name"] for c in sa.inspect(bind).get_columns(table)}


def _utah_life_ids(bind) -> list:
    if "tenant" not in _tables(bind):
        return []
    found = []
    for raw_id, slug in bind.execute(sa.text("SELECT id, slug FROM tenant")).fetchall():
        slug_ok = str(slug or "").strip().lower() == UTAH_LIFE_SLUG
        id_ok = str(raw_id).lower() == UTAH_LIFE_TENANT_ID
        if slug_ok or id_ok:
            found.append(raw_id)
    return found


def _id_eq(is_pg: bool) -> str:
    return "CAST(:tenant_id AS uuid)" if is_pg else ":tenant_id"


def backfill_descriptions(bind) -> int:
    """Set description only where it is NULL, for Utah Life, by tile name.

    Returns how many rows changed. Safe to run twice: the second run sees no NULLs
    on the rows the first run filled.
    """
    if "intranet_launchpad_tile" not in _tables(bind):
        return 0
    if "description" not in _columns(bind, "intranet_launchpad_tile"):
        return 0
    is_pg = bind.dialect.name == "postgresql"
    sql = sa.text(
        "UPDATE intranet_launchpad_tile SET description = :description "
        "WHERE description IS NULL "
        f"AND tenant_id = {_id_eq(is_pg)} "
        "AND lower(name) = :name"
    )
    changed = 0
    for tenant_id in _utah_life_ids(bind):
        for name, description in TILE_DESCRIPTIONS.items():
            result = bind.execute(sql, {
                "description": description,
                "tenant_id": str(tenant_id),
                "name": name,
            })
            changed += int(result.rowcount or 0)
            if is_pg and int(result.rowcount or 0) == 0:
                # A uuid parameter that does not match the column's text still
                # leaves the row NULL, so the text of the id is compared too.
                # Still NULL-only, still this tenant, still this name.
                fallback = bind.execute(sa.text(
                    "UPDATE intranet_launchpad_tile SET description = :description "
                    "WHERE description IS NULL "
                    "AND lower(CAST(tenant_id AS text)) = :tenant_text "
                    "AND lower(name) = :name"
                ), {
                    "description": description,
                    "tenant_text": str(tenant_id).lower(),
                    "name": name,
                })
                changed += int(fallback.rowcount or 0)
    return changed


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if "intranet_launchpad_tile" in tables:
        have = _columns(bind, "intranet_launchpad_tile")
        for name in TILE_COLUMNS:
            if name not in have:
                op.add_column("intranet_launchpad_tile", sa.Column(name, sa.Text(), nullable=True))
    if "intranet_leadership_post" not in tables:
        op.create_table(
            "intranet_leadership_post",
            sa.Column("id", GUID(), primary_key=True),
            sa.Column("tenant_id", GUID(), sa.ForeignKey("tenant.id", ondelete="CASCADE"),
                      nullable=False),
            sa.Column("title", sa.Text(), nullable=False),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("author", sa.Text(), nullable=False),
            sa.Column("posted_on", sa.Date(), nullable=False),
            sa.Column("link_url", sa.Text(), nullable=True),
            sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("draft_dirty", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_intranet_leadership_post_tenant", "intranet_leadership_post",
                        ["tenant_id"])
    backfill_descriptions(bind)


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if "intranet_leadership_post" in tables:
        op.drop_index("ix_intranet_leadership_post_tenant", table_name="intranet_leadership_post")
        op.drop_table("intranet_leadership_post")
    if "intranet_launchpad_tile" in tables:
        have = _columns(bind, "intranet_launchpad_tile")
        for name in TILE_COLUMNS:
            if name in have:
                op.drop_column("intranet_launchpad_tile", name)
