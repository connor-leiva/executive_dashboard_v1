"""Migration 0110 — nullable video columns on intranet_lesson.

Upgrade only adds columns, and it can run twice. The single head of the graph is this revision.
"""
import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory

from app.models import IntranetLesson

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "alembic/versions/0110_lesson_video.py"


def _module():
    spec = importlib.util.spec_from_file_location("mig0110", MIGRATION)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(conn, fn):
    with Operations.context(MigrationContext.configure(conn)):
        fn()


def test_it_is_the_single_head_and_only_adds_columns():
    mod = _module()
    assert mod.down_revision == "0109_lead_source_ingest"
    assert mod.revision == "0110_lesson_video"
    names = [name for name, _typ in mod.COLUMNS]
    assert names == ["video_storage_key", "video_filename", "video_content_type", "video_byte_size"]
    for name in names:
        column = IntranetLesson.__table__.c[name]
        assert column.nullable
    # Still a single head. 0111_portal_revamp now follows this one (test_portal_revamp_phase4).
    heads = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_heads()
    assert len(heads) == 1


def test_upgrade_is_additive_and_repeatable(tmp_path):
    eng = sa.create_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    with eng.begin() as conn:
        conn.execute(sa.text("CREATE TABLE intranet_lesson (id CHAR(36) PRIMARY KEY, title TEXT)"))
    mod = _module()
    with eng.begin() as conn:
        _run(conn, mod.upgrade)
        _run(conn, mod.upgrade)
        cols = {c["name"] for c in sa.inspect(conn).get_columns("intranet_lesson")}
        assert {"video_storage_key", "video_filename", "video_content_type", "video_byte_size"} <= cols
        # The column that was already there is still there.
        assert "title" in cols
        _run(conn, mod.downgrade)
        _run(conn, mod.downgrade)
        cols = {c["name"] for c in sa.inspect(conn).get_columns("intranet_lesson")}
        assert "title" in cols
        assert not {"video_storage_key", "video_byte_size"} & cols
        _run(conn, mod.upgrade)
        cols = {c["name"] for c in sa.inspect(conn).get_columns("intranet_lesson")}
        assert "video_storage_key" in cols
