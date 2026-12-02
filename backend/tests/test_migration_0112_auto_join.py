"""Migration 0112 — auto-join for Utah Life, and for nobody else.

The seed is a config key on one integration row. It has to be additive: a second
tenant is untouched, a config that already chose auto-join is not rewritten, and
a Buyer Agent role that has been made leadership or a console admin is not used.
"""
import json

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

MIGRATION = "alembic/versions/0112_utah_life_google_auto_join.py"
UTAH = "db508d6d-dcc5-4a28-8dab-7822e2547d31"
OTHER = "11111111-1111-1111-1111-111111111111"


def _module():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / MIGRATION
    spec = importlib.util.spec_from_file_location("mig0112", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _schema(conn):
    conn.execute(sa.text(
        "CREATE TABLE tenant (id TEXT PRIMARY KEY, slug TEXT)"))
    conn.execute(sa.text(
        "CREATE TABLE intranet_role ("
        "id TEXT PRIMARY KEY, tenant_id TEXT, key TEXT, name TEXT, is_leadership INTEGER)"))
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
    conn.execute(sa.text("INSERT INTO tenant VALUES (:i, :s)"), {"i": tid, "s": tid[:8]})


def _role(conn, rid, tid, key, name, leadership=0):
    conn.execute(sa.text(
        "INSERT INTO intranet_role VALUES (:i, :t, :k, :n, :l)"
    ), {"i": rid, "t": tid, "k": key, "n": name, "l": leadership})


def _cap(conn, cid, tid, key="console_access"):
    conn.execute(sa.text(
        "INSERT INTO intranet_capability VALUES (:i, :t, :k)"
    ), {"i": cid, "t": tid, "k": key})


def _perm(conn, pid, tid, cid, rid, level):
    conn.execute(sa.text(
        "INSERT INTO intranet_permission VALUES (:i, :t, :c, :r, :l)"
    ), {"i": pid, "t": tid, "c": cid, "r": rid, "l": level})


def _integration(conn, iid, tid, config):
    conn.execute(sa.text(
        "INSERT INTO intranet_integration VALUES "
        "(:i, :t, 'google_workspace', 'Google Workspace', 'Sign-in', 'Connected', :c)"
    ), {"i": iid, "t": tid, "c": json.dumps(config)})


def _config(conn, tid):
    raw = conn.execute(sa.text(
        "SELECT config FROM intranet_integration WHERE tenant_id = :t "
        "AND provider_key = 'google_workspace'"
    ), {"t": tid}).scalar()
    if raw is None:
        return None
    return json.loads(raw)


def test_the_json_update_binds_the_parameters_it_names():
    mod = _module()
    for is_pg, dialect in (
        (True, postgresql.dialect(paramstyle="pyformat")),
        (False, sa.dialects.sqlite.dialect()),
    ):
        compiled = sa.text(mod._set_json(is_pg)).compile(dialect=dialect)
        assert sorted(compiled.params) == ["id", "val"], f"rendered as {compiled!s}"


def test_only_utah_life_gains_auto_join_and_a_second_run_does_not_rewrite_it():
    mod = _module()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _schema(conn)
        _tenant(conn, UTAH)
        _tenant(conn, OTHER)
        _role(conn, "role-buyer", UTAH, "buyer_agent", "Buyer Agent")
        _role(conn, "role-jv", UTAH, "jv_partner", "JV Partner")
        _role(conn, "role-other", OTHER, "buyer_agent", "Buyer Agent")
        _cap(conn, "cap-u", UTAH)
        _cap(conn, "cap-o", OTHER)
        _perm(conn, "perm-buyer", UTAH, "cap-u", "role-buyer", "None")
        _perm(conn, "perm-jv", UTAH, "cap-u", "role-jv", "None")
        _integration(conn, "int-u", UTAH, {"enabled": True, "allowed_domains": ["keep.example"]})
        _integration(conn, "int-o", OTHER, {"enabled": False, "allowed_domains": ["other.example"]})

        assert mod.seed_utah_life(conn) == "updated"
        saved = _config(conn, UTAH)
        assert saved["enabled"] is True
        assert saved["allowed_domains"] == ["keep.example"]
        assert saved["auto_join"] == {
            "enabled": True,
            "domains": ["liveutah.com"],
            "role_id": "role-buyer",
            "require_hd": False,
        }
        assert _config(conn, OTHER) == {"enabled": False, "allowed_domains": ["other.example"]}

        saved["auto_join"]["enabled"] = False
        conn.execute(sa.text("UPDATE intranet_integration SET config = :c WHERE id = 'int-u'"),
                     {"c": json.dumps(saved)})
        assert mod.seed_utah_life(conn) == "skipped-already"
        assert _config(conn, UTAH)["auto_join"]["enabled"] is False


def test_a_leadership_or_admin_buyer_agent_is_not_used_and_a_renamed_one_is():
    mod = _module()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _schema(conn)
        _tenant(conn, UTAH)
        _role(conn, "role-lead", UTAH, "buyer_agent", "Buyer Agent", leadership=1)
        _cap(conn, "cap-u", UTAH)
        _perm(conn, "perm", UTAH, "cap-u", "role-lead", "None")
        assert mod.seed_utah_life(conn) == "skipped-no-role"
        assert _config(conn, UTAH) is None

        _role(conn, "role-admin", UTAH, "agent", "Buyer Agent", leadership=0)
        _perm(conn, "perm-admin", UTAH, "cap-u", "role-admin", "Full")
        assert mod.seed_utah_life(conn) == "skipped-no-role"

        _role(conn, "role-named", UTAH, "agent_renamed", "Buyer Agent", leadership=0)
        _perm(conn, "perm-named", UTAH, "cap-u", "role-named", "None")
        assert mod.seed_utah_life(conn) == "inserted"
        assert _config(conn, UTAH)["auto_join"]["role_id"] == "role-named"


def test_downgrade_removes_the_seed_and_leaves_an_edit():
    mod = _module()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _schema(conn)
        _tenant(conn, UTAH)
        _role(conn, "role-buyer", UTAH, "buyer_agent", "Buyer Agent")
        _cap(conn, "cap-u", UTAH)
        _perm(conn, "perm", UTAH, "cap-u", "role-buyer", "None")
        assert mod.seed_utah_life(conn) == "inserted"
        assert mod.unseed_utah_life(conn) == "removed"
        assert "auto_join" not in _config(conn, UTAH)

        mod.seed_utah_life(conn)
        cfg = _config(conn, UTAH)
        cfg["auto_join"]["domains"] = ["example.com"]
        conn.execute(sa.text(
            "UPDATE intranet_integration SET config = :c WHERE tenant_id = :t"
        ), {"c": json.dumps(cfg), "t": UTAH})
        assert mod.unseed_utah_life(conn) == "skipped-edited"
        assert _config(conn, UTAH)["auto_join"]["domains"] == ["example.com"]
