"""Let verified @liveutah.com Google accounts join the Utah Life workspace.

Adds `auto_join` to that tenant's Google sign-in config and to no other tenant.
The key is added only when it is absent, so a console change is not overwritten if
this is applied again, and no other config key is touched. No row is deleted.

The role is Buyer Agent (`intranet_role.key` buyer_agent, or a role named
"Buyer Agent" when the key was renamed): an agent role, not leadership, and not
a console admin. JV Partner is not used. If that role is missing, or it is
leadership or a console admin, the tenant is left unchanged.

`require_hd` is false. Google's Workspace domain is not required; a verified
address at liveutah.com is enough, which is the same rule Amplified uses.
Subdomains are not listed, and the match is exact.

Upgrade only writes this one key on this one tenant. It is guarded so a partial
apply can be re-run.

Revision ID: 0112_utah_life_auto_join
Revises: 0111_portal_revamp
"""
import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0112_utah_life_auto_join"
down_revision: Union[str, None] = "0111_portal_revamp"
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
    """See 0046: `:param::jsonb` does not bind. CAST keeps the parameter delimited."""
    value = "CAST(:val AS jsonb)" if is_pg else ":val"
    return f"UPDATE intranet_integration SET config = {value} WHERE id = :id"


def _yes(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return str(value or "").strip().lower() in {"1", "t", "true", "yes"}


def _tenant_id(bind):
    rows = bind.execute(sa.text("SELECT id FROM tenant")).fetchall()
    for (raw,) in rows:
        if str(raw).lower() == UTAH_LIFE_TENANT_ID:
            return raw
    return None


def _console_full(bind, role_id) -> bool:
    row = bind.execute(sa.text(
        "SELECT p.level FROM intranet_permission p "
        "JOIN intranet_capability c ON c.id = p.capability_id "
        "WHERE p.role_id = :role AND c.key = 'console_access'"
    ), {"role": role_id}).first()
    return bool(row and str(row[0]) == "Full")


def _buyer_agent(bind, tenant_id):
    """Buyer Agent for this tenant, when it is safe to hand to someone who just walked in."""
    rows = bind.execute(sa.text(
        "SELECT id, key, name, is_leadership FROM intranet_role WHERE tenant_id = :tid"
    ), {"tid": tenant_id}).fetchall()

    def rank(row) -> tuple:
        key = str(row[1] or "")
        name = str(row[2] or "").strip().lower()
        if key == "buyer_agent":
            return (0, key)
        if name == "buyer agent":
            return (1, key)
        return (9, key)

    ranked = sorted(rows, key=rank)
    for row in ranked:
        if rank(row)[0] == 9:
            break
        if _yes(row[3]):
            continue
        if _console_full(bind, row[0]):
            continue
        return row
    return None


def _payload(role_id) -> dict:
    return {
        "enabled": True,
        "domains": [JOIN_DOMAIN],
        "role_id": str(role_id),
        "require_hd": False,
    }


def _google_row(bind, tenant_id):
    return bind.execute(sa.text(
        "SELECT id, config FROM intranet_integration "
        "WHERE tenant_id = :tid AND provider_key = 'google_workspace'"
    ), {"tid": tenant_id}).first()


def seed_utah_life(bind) -> str:
    """Add auto-join for Utah Life only. Returns a short status for the log and the tests."""
    tables = _tables(bind)
    needed = {"tenant", "intranet_role", "intranet_integration",
              "intranet_permission", "intranet_capability"}
    if not needed <= tables:
        return "skipped-no-tables"
    tenant_id = _tenant_id(bind)
    if tenant_id is None:
        return "skipped-no-tenant"
    role = _buyer_agent(bind, tenant_id)
    if role is None:
        print("[0112] Utah Life has no safe Buyer Agent role; auto-join left off", flush=True)
        return "skipped-no-role"

    is_pg = bind.dialect.name == "postgresql"
    payload = _payload(role[0])
    row = _google_row(bind, tenant_id)
    if row is None:
        # A bound string is text. Postgres will not assign text to uuid, so the id is cast.
        # SQLite stores the id as text, which is what that dialect's ids already are.
        new_id = "CAST(:id AS uuid)" if is_pg else ":id"
        config = "CAST(:val AS jsonb)" if is_pg else ":val"
        bind.execute(sa.text(
            "INSERT INTO intranet_integration "
            "(id, tenant_id, provider_key, display_name, role_label, status, config) "
            f"VALUES ({new_id}, :tid, 'google_workspace', 'Google Workspace', 'Sign-in', "
            f"'Connected', {config})"
        ), {"id": str(uuid.uuid4()), "tid": tenant_id, "val": json.dumps({"auto_join": payload})})
        print("[0112] Utah Life auto-join enabled for liveutah.com as Buyer Agent", flush=True)
        return "inserted"

    cfg = _load(row[1])
    if "auto_join" in cfg:
        print("[0112] Utah Life already has auto_join; left as saved", flush=True)
        return "skipped-already"
    cfg["auto_join"] = payload
    bind.execute(sa.text(_set_json(is_pg)), {"val": json.dumps(cfg), "id": row[0]})
    print("[0112] Utah Life auto-join enabled for liveutah.com as Buyer Agent", flush=True)
    return "updated"


def unseed_utah_life(bind) -> str:
    """Remove the seeded auto-join, and only when it is still the seed.

    A workspace that edited the domains, the role, or turned it off keeps what they saved.
    """
    tables = _tables(bind)
    if "intranet_integration" not in tables or "tenant" not in tables:
        return "skipped-no-tables"
    tenant_id = _tenant_id(bind)
    if tenant_id is None:
        return "skipped-no-tenant"
    row = _google_row(bind, tenant_id)
    if row is None:
        return "skipped-no-row"
    cfg = _load(row[1])
    join = cfg.get("auto_join")
    role = _buyer_agent(bind, tenant_id) if "intranet_role" in tables else None
    seeded = (
        isinstance(join, dict)
        and join.get("enabled") is True
        and join.get("domains") == [JOIN_DOMAIN]
        and join.get("require_hd") is False
        and role is not None
        and str(join.get("role_id")) == str(role[0])
    )
    if not seeded:
        print("[0112] Utah Life auto-join was edited; downgrade left it", flush=True)
        return "skipped-edited"
    cfg.pop("auto_join", None)
    is_pg = bind.dialect.name == "postgresql"
    bind.execute(sa.text(_set_json(is_pg)), {"val": json.dumps(cfg), "id": row[0]})
    print("[0112] Utah Life auto-join removed", flush=True)
    return "removed"


def upgrade() -> None:
    print(f"[0112] {seed_utah_life(op.get_bind())}", flush=True)


def downgrade() -> None:
    print(f"[0112] {unseed_utah_life(op.get_bind())}", flush=True)
