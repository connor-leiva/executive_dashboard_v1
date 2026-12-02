"""Enable Utah Life auto-join once the Buyer Agent role can be read.

0112 ran and left auto-join off: it reported no safe Buyer Agent role. The role
lookup compared a uuid parameter without a cast, which can match nothing, and
it did not say which roles it did see. This reads the same tenant again with
the id cast to uuid (and, if that still sees nobody, by the id's text), logs
each role's key, name, leadership flag and console level, and then turns
auto-join on.

The role, in order: `buyer_agent`, then a role whose name is Buyer Agent, then
`listing_agent`, then the lowest-sort role that is not leadership, not a
console admin, and not JV Partner. `require_hd` stays false. The domain stays
`liveutah.com`, matched exactly.

If `auto_join` is already present, this changes nothing. No row is deleted.
No other tenant is written.

Revision ID: 0113_utah_life_auto_join_role
Revises: 0112_utah_life_auto_join
"""
import json
import re
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0113_utah_life_auto_join_role"
down_revision: Union[str, None] = "0112_utah_life_auto_join"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UTAH_LIFE_TENANT_ID = "db508d6d-dcc5-4a28-8dab-7822e2547d31"
JOIN_DOMAIN = "liveutah.com"


def _tables(bind) -> set:
    return set(sa.inspect(bind).get_table_names())


def _load(raw) -> dict:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode()
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw or "{}")
        except ValueError:
            return {}
        return dict(parsed) if isinstance(parsed, dict) else {}
    return {}


def _set_json(is_pg: bool) -> str:
    value = "CAST(:val AS jsonb)" if is_pg else ":val"
    return f"UPDATE intranet_integration SET config = {value} WHERE id = :id"


def _yes(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return str(value or "").strip().lower() in {"1", "t", "true", "yes"}


def _letters(value) -> str:
    return re.sub(r"[^a-z]", "", str(value or "").lower())


def _tenant_id(bind):
    rows = bind.execute(sa.text("SELECT id FROM tenant")).fetchall()
    for (raw,) in rows:
        if str(raw).lower() == UTAH_LIFE_TENANT_ID:
            return raw
    return None


def _id_sql(is_pg: bool, name: str) -> str:
    return f"CAST(:{name} AS uuid)" if is_pg else f":{name}"


def _roles(bind, tenant_id, is_pg: bool):
    sql = (
        "SELECT id, key, name, is_leadership, sort FROM intranet_role "
        f"WHERE tenant_id = {_id_sql(is_pg, 'tid')}"
    )
    rows = bind.execute(sa.text(sql), {"tid": str(tenant_id)}).fetchall()
    if rows or not is_pg:
        return rows
    # The cast matched nobody. Compare the text of the id, which is what a
    # uuid column stores however the driver handed the first parameter over.
    return bind.execute(sa.text(
        "SELECT id, key, name, is_leadership, sort FROM intranet_role "
        "WHERE lower(CAST(tenant_id AS text)) = :tid"
    ), {"tid": str(tenant_id).lower()}).fetchall()


def _console_level(bind, role_id, is_pg: bool):
    row = bind.execute(sa.text(
        "SELECT p.level FROM intranet_permission p "
        "JOIN intranet_capability c ON c.id = p.capability_id "
        f"WHERE p.role_id = {_id_sql(is_pg, 'role')} AND c.key = 'console_access'"
    ), {"role": str(role_id)}).first()
    if row is None and is_pg:
        row = bind.execute(sa.text(
            "SELECT p.level FROM intranet_permission p "
            "JOIN intranet_capability c ON c.id = p.capability_id "
            "WHERE lower(CAST(p.role_id AS text)) = :role AND c.key = 'console_access'"
        ), {"role": str(role_id).lower()}).first()
    return None if row is None else str(row[0])


def _safe(row, level) -> bool:
    if _yes(row[3]) or level == "Full":
        return False
    key = str(row[1] or "").strip().lower()
    name = _letters(row[2])
    if key == "jv_partner" or name == "jvpartner":
        return False
    return True


def _pick(rows, levels: dict):
    """Buyer Agent, then Listing Agent, then the least-privileged remaining agent role."""
    def sort_key(row):
        try:
            return int(row[4] or 0)
        except (TypeError, ValueError):
            return 0

    safe = [row for row in rows if _safe(row, levels.get(str(row[0])))]
    for row in safe:
        if str(row[1] or "").strip().lower() == "buyer_agent":
            return row, "buyer_agent"
    for row in safe:
        if _letters(row[2]) == "buyeragent":
            return row, "name"
    for row in safe:
        if str(row[1] or "").strip().lower() == "listing_agent":
            return row, "listing_agent"
    if not safe:
        return None, None
    return sorted(safe, key=sort_key)[0], "fallback"


def _google_row(bind, tenant_id, is_pg: bool):
    row = bind.execute(sa.text(
        "SELECT id, config FROM intranet_integration "
        f"WHERE tenant_id = {_id_sql(is_pg, 'tid')} AND provider_key = 'google_workspace'"
    ), {"tid": str(tenant_id)}).first()
    if row is None and is_pg:
        row = bind.execute(sa.text(
            "SELECT id, config FROM intranet_integration "
            "WHERE lower(CAST(tenant_id AS text)) = :tid AND provider_key = 'google_workspace'"
        ), {"tid": str(tenant_id).lower()}).first()
    return row


def _payload(role_id) -> dict:
    return {
        "enabled": True,
        "domains": [JOIN_DOMAIN],
        "role_id": str(role_id),
        "require_hd": False,
    }


def seed_utah_life(bind) -> str:
    tables = _tables(bind)
    needed = {"tenant", "intranet_role", "intranet_integration",
              "intranet_permission", "intranet_capability"}
    if not needed <= tables:
        return "skipped-no-tables"
    tenant_id = _tenant_id(bind)
    if tenant_id is None:
        return "skipped-no-tenant"
    is_pg = bind.dialect.name == "postgresql"
    rows = _roles(bind, tenant_id, is_pg)
    total = bind.execute(sa.text("SELECT count(*) FROM intranet_role")).scalar()
    levels = {str(row[0]): _console_level(bind, row[0], is_pg) for row in rows}
    print(f"[0113] roles for Utah Life: {len(rows)}; roles in table: {total}", flush=True)
    for row in rows:
        print(
            f"[0113] role key={row[1]!r} name={row[2]!r} leadership={row[3]!r} "
            f"sort={row[4]!r} console={levels.get(str(row[0]))!r}",
            flush=True,
        )
    chosen, how = _pick(rows, levels)
    if chosen is None:
        print("[0113] no safe agent role; auto-join left off", flush=True)
        return "skipped-no-role"

    row = _google_row(bind, tenant_id, is_pg)
    if row is not None and "auto_join" in _load(row[1]):
        print("[0113] auto_join already saved; left as it is", flush=True)
        return "skipped-already"

    payload = _payload(chosen[0])
    print(
        f"[0113] auto-join on for liveutah.com as {chosen[1]!r} ({chosen[2]!r}), via {how}",
        flush=True,
    )
    if row is None:
        new_id = _id_sql(is_pg, "id")
        config = "CAST(:val AS jsonb)" if is_pg else ":val"
        bind.execute(sa.text(
            "INSERT INTO intranet_integration "
            "(id, tenant_id, provider_key, display_name, role_label, status, config) "
            f"VALUES ({new_id}, {_id_sql(is_pg, 'tid')}, 'google_workspace', "
            f"'Google Workspace', 'Sign-in', 'Connected', {config})"
        ), {
            "id": str(uuid.uuid4()),
            "tid": str(tenant_id),
            "val": json.dumps({"auto_join": payload}),
        })
        return "inserted"
    cfg = _load(row[1])
    cfg["auto_join"] = payload
    bind.execute(sa.text(_set_json(is_pg)), {"val": json.dumps(cfg), "id": row[0]})
    return "updated"


def upgrade() -> None:
    print(f"[0113] {seed_utah_life(op.get_bind())}", flush=True)


def downgrade() -> None:
    """Leave the saved choice. 0112's downgrade already knows the seeded shape, and
    removing a choice an admin may have edited is not this migration's job."""
