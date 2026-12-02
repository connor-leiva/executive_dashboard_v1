"""Migration 0113 — turn Utah Life auto-join on, and record which role it used.

0112 left it off. This one still refuses leadership, console admins and JV Partner,
and it still will not overwrite an auto-join choice that is already saved.
"""
import json

import sqlalchemy as sa

MIGRATION = "alembic/versions/0113_utah_life_auto_join_role.py"
UTAH = "db508d6d-dcc5-4a28-8dab-7822e2547d31"
OTHER = "11111111-1111-1111-1111-111111111111"


def _module():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / MIGRATION
    spec = importlib.util.spec_from_file_location("mig0113", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _schema(conn):
    conn.execute(sa.text("CREATE TABLE tenant (id TEXT PRIMARY KEY)"))
    conn.execute(sa.text(
        "CREATE TABLE intranet_role ("
        "id TEXT PRIMARY KEY, tenant_id TEXT, key TEXT, name TEXT, "
        "is_leadership INTEGER, sort INTEGER)"))
    conn.execute(sa.text(
        "CREATE TABLE intranet_capability (id TEXT PRIMARY KEY, tenant_id TEXT, key TEXT)"))
    conn.execute(sa.text(
        "CREATE TABLE intranet_permission ("
        "id TEXT PRIMARY KEY, tenant_id TEXT, capability_id TEXT, role_id TEXT, level TEXT)"))
    conn.execute(sa.text(
        "CREATE TABLE intranet_integration ("
        "id TEXT PRIMARY KEY, tenant_id TEXT, provider_key TEXT, display_name TEXT, "
        "role_label TEXT, status TEXT, config TEXT)"))


def _tenant(conn, tid):
    conn.execute(sa.text("INSERT INTO tenant VALUES (:i)"), {"i": tid})


def _role(conn, rid, tid, key, name, leadership=0, sort=1):
    conn.execute(sa.text(
        "INSERT INTO intranet_role VALUES (:i, :t, :k, :n, :l, :s)"
    ), {"i": rid, "t": tid, "k": key, "n": name, "l": leadership, "s": sort})


def _cap(conn, cid, tid):
    conn.execute(sa.text(
        "INSERT INTO intranet_capability VALUES (:i, :t, 'console_access')"
    ), {"i": cid, "t": tid})


def _perm(conn, pid, tid, cid, rid, level):
    conn.execute(sa.text(
        "INSERT INTO intranet_permission VALUES (:i, :t, :c, :r, :l)"
    ), {"i": pid, "t": tid, "c": cid, "r": rid, "l": level})


def _config(conn, tid):
    raw = conn.execute(sa.text(
        "SELECT config FROM intranet_integration WHERE tenant_id = :t "
        "AND provider_key = 'google_workspace'"
    ), {"t": tid}).scalar()
    return None if raw is None else json.loads(raw)


def test_buyer_agent_is_used_and_a_saved_choice_is_not_rewritten():
    mod = _module()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _schema(conn)
        _tenant(conn, UTAH)
        _tenant(conn, OTHER)
        _role(conn, "buyer", UTAH, "buyer_agent", "Buyer Agent", sort=1)
        _role(conn, "lead", UTAH, "team_leader", "Team Leader", leadership=1, sort=4)
        _role(conn, "jv", UTAH, "jv_partner", "JV Partner", sort=5)
        _role(conn, "other-buyer", OTHER, "buyer_agent", "Buyer Agent")
        _cap(conn, "cap", UTAH)
        _perm(conn, "p-buyer", UTAH, "cap", "buyer", "None")
        _perm(conn, "p-lead", UTAH, "cap", "lead", "Full")
        _perm(conn, "p-jv", UTAH, "cap", "jv", "None")
        conn.execute(sa.text(
            "INSERT INTO intranet_integration VALUES "
            "('int-u', :t, 'google_workspace', 'Google Workspace', 'Sign-in', "
            "'Connected', :c)"
        ), {"t": UTAH, "c": json.dumps({"enabled": True, "allowed_domains": ["keep.example"]})})

        assert mod.seed_utah_life(conn) == "updated"
        saved = _config(conn, UTAH)
        assert saved["allowed_domains"] == ["keep.example"]
        assert saved["auto_join"]["role_id"] == "buyer"
        assert saved["auto_join"]["domains"] == ["liveutah.com"]
        assert saved["auto_join"]["require_hd"] is False
        assert saved["auto_join"]["enabled"] is True
        assert _config(conn, OTHER) is None

        saved["auto_join"]["enabled"] = False
        conn.execute(sa.text("UPDATE intranet_integration SET config = :c WHERE id = 'int-u'"),
                     {"c": json.dumps(saved)})
        assert mod.seed_utah_life(conn) == "skipped-already"
        assert _config(conn, UTAH)["auto_join"]["enabled"] is False


def test_an_unsafe_buyer_agent_falls_through_to_listing_agent():
    mod = _module()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _schema(conn)
        _tenant(conn, UTAH)
        _role(conn, "buyer", UTAH, "buyer_agent", "Buyer Agent", leadership=1, sort=1)
        _role(conn, "listing", UTAH, "listing_agent", "Listing Agent", sort=2)
        _role(conn, "jv", UTAH, "jv_partner", "JV Partner", sort=5)
        _cap(conn, "cap", UTAH)
        _perm(conn, "p1", UTAH, "cap", "buyer", "None")
        _perm(conn, "p2", UTAH, "cap", "listing", "None")
        assert mod.seed_utah_life(conn) == "inserted"
        assert _config(conn, UTAH)["auto_join"]["role_id"] == "listing"


def test_a_renamed_buyer_agent_is_still_the_one():
    mod = _module()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _schema(conn)
        _tenant(conn, UTAH)
        _role(conn, "named", UTAH, "agents", "Buyer Agent", sort=3)
        _role(conn, "member", UTAH, "member", "Member", sort=1)
        _cap(conn, "cap", UTAH)
        _perm(conn, "p", UTAH, "cap", "named", "None")
        assert mod.seed_utah_life(conn) == "inserted"
        assert _config(conn, UTAH)["auto_join"]["role_id"] == "named"


def test_only_leadership_and_jv_partner_leaves_auto_join_off():
    mod = _module()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _schema(conn)
        _tenant(conn, UTAH)
        _role(conn, "lead", UTAH, "team_leader", "Team Leader", leadership=1)
        _role(conn, "jv", UTAH, "jv_partner", "JV Partner", sort=5)
        _cap(conn, "cap", UTAH)
        _perm(conn, "p", UTAH, "cap", "jv", "None")
        assert mod.seed_utah_life(conn) == "skipped-no-role"
        assert _config(conn, UTAH) is None
