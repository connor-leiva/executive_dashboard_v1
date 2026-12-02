"""Migration 0115 fills launchpad descriptions for Utah Life only, and only where null.

A tile whose name is not in the list is left alone. A description already saved is not
rewritten. Another tenant is not written. A second run does not put the list back over
an edit. No row is deleted.
"""
import importlib.util
from pathlib import Path

import sqlalchemy as sa

MIGRATION = "alembic/versions/0115_launchpad_home.py"
UTAH = "db508d6d-dcc5-4a28-8dab-7822e2547d31"
OTHER = "11111111-1111-1111-1111-111111111111"


def _module():
    path = Path(__file__).resolve().parents[1] / MIGRATION
    spec = importlib.util.spec_from_file_location("mig0115", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _schema(conn):
    conn.execute(sa.text("CREATE TABLE tenant (id TEXT PRIMARY KEY, slug TEXT)"))
    conn.execute(sa.text(
        "CREATE TABLE intranet_launchpad_tile ("
        "id TEXT PRIMARY KEY, tenant_id TEXT, name TEXT, description TEXT)"
    ))


def _tile(conn, tid, name, description=None):
    conn.execute(sa.text(
        "INSERT INTO intranet_launchpad_tile (id, tenant_id, name, description) "
        "VALUES (:i, :t, :n, :d)"
    ), {"i": f"{tid[:8]}-{name}", "t": tid, "n": name, "d": description})


def _desc(conn, tid, name):
    return conn.execute(sa.text(
        "SELECT description FROM intranet_launchpad_tile "
        "WHERE tenant_id = :t AND name = :n"
    ), {"t": tid, "n": name}).scalar()


def test_descriptions_fill_nulls_for_utah_life_and_nobody_else():
    mod = _module()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _schema(conn)
        conn.execute(sa.text("INSERT INTO tenant VALUES (:i, :s)"),
                     {"i": UTAH, "s": "ulrg"})
        conn.execute(sa.text("INSERT INTO tenant VALUES (:i, :s)"),
                     {"i": OTHER, "s": "other"})
        conn.execute(sa.text("INSERT INTO tenant VALUES (:i, :s)"),
                     {"i": "22222222-2222-2222-2222-222222222222", "s": "utah-life"})
        _tile(conn, UTAH, "Sisu")
        _tile(conn, UTAH, "FOLLOW UP BOSS")
        _tile(conn, UTAH, "eXp Enterprise")
        _tile(conn, UTAH, "Slack", "Team chat, already written.")
        _tile(conn, OTHER, "Sisu")
        _tile(conn, "22222222-2222-2222-2222-222222222222", "Canva")

        assert mod.backfill_descriptions(conn) == 3
        assert _desc(conn, UTAH, "Sisu") == "Your numbers, goals and daily accountability."
        assert _desc(conn, UTAH, "FOLLOW UP BOSS").startswith("Every lead")
        assert _desc(conn, UTAH, "eXp Enterprise") is None
        assert _desc(conn, UTAH, "Slack") == "Team chat, already written."
        assert _desc(conn, OTHER, "Sisu") is None
        assert _desc(conn, "22222222-2222-2222-2222-222222222222", "Canva").startswith("Brand templates")

        conn.execute(sa.text(
            "UPDATE intranet_launchpad_tile SET description = :d "
            "WHERE tenant_id = :t AND name = 'Sisu'"
        ), {"d": "Edited in the console.", "t": UTAH})
        assert mod.backfill_descriptions(conn) == 0
        assert _desc(conn, UTAH, "Sisu") == "Edited in the console."
        assert conn.execute(sa.text("SELECT count(*) FROM intranet_launchpad_tile")).scalar() == 6
