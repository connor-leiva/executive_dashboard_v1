"""Migration 0119 -- the two lead columns the Follow Up Boss tracking tags are stored in.

It chains onto 0118_forum_event_scope, leaves a single head, the added columns match the models, and
it runs twice each way.
"""
import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory

from app.models import Lead

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "alembic/versions/0119_lead_tracking_tags.py"


def _module():
    spec = importlib.util.spec_from_file_location("mig0119", MIGRATION)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(conn, fn):
    with Operations.context(MigrationContext.configure(conn)):
        fn()


def test_it_chains_onto_forum_event_scope_and_leaves_one_head():
    mod = _module()
    assert mod.down_revision == "0118_forum_event_scope" and len(mod.revision) <= 30
    heads = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_heads()
    assert heads == [mod.revision]


def test_it_matches_the_models_and_round_trips(tmp_path):
    eng = sa.create_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    with eng.begin() as conn:
        conn.execute(sa.text("CREATE TABLE lead (id CHAR(36) PRIMARY KEY, tenant_id CHAR(36), "
                             "external_id VARCHAR(64))"))
        conn.execute(sa.text("INSERT INTO lead (id, tenant_id, external_id) VALUES ('1', 't', '10')"))
    mod = _module()
    added = {name for name, _ in mod.LEAD_COLUMNS}
    assert added == {"tracking_tags", "tracking_tags_at"}
    with eng.begin() as conn:
        _run(conn, mod.upgrade)
        _run(conn, mod.upgrade)
        cols = {c["name"]: c for c in sa.inspect(conn).get_columns("lead")}
        for name in added:
            model = Lead.__table__.c[name]
            assert name in cols and cols[name]["nullable"] and model.nullable
        assert isinstance(cols["tracking_tags"]["type"], sa.JSON)
        assert isinstance(cols["tracking_tags_at"]["type"], sa.DateTime)
        assert Lead.__table__.c["tracking_tags_at"].type.timezone is True
        assert not {i["name"] for i in sa.inspect(conn).get_indexes("lead")}, "no index"
        # Additive: the row that was there is still there, untouched.
        assert conn.execute(sa.text("SELECT external_id, tracking_tags FROM lead")).all() == [("10", None)]

        _run(conn, mod.downgrade)
        _run(conn, mod.downgrade)
        assert not added & {c["name"] for c in sa.inspect(conn).get_columns("lead")}
        assert conn.execute(sa.text("SELECT external_id FROM lead")).all() == [("10",)]


def test_it_skips_a_database_without_the_table(tmp_path):
    eng = sa.create_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    mod = _module()
    with eng.begin() as conn:
        _run(conn, mod.upgrade)
        _run(conn, mod.downgrade)
        assert "lead" not in sa.inspect(conn).get_table_names()
