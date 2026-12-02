"""Migration 0115 — clear the mockup's Who's Who lines on Utah Life, and nowhere else.

The quote and the three leadership lines are nulled. The person row stays, and so
does every other field on it. The same quote on another tenant is left alone.
A second run finds nothing left to clear.
"""
import sqlalchemy as sa

MIGRATION = "alembic/versions/0115_clear_who_quotes.py"
UTAH = "db508d6d-dcc5-4a28-8dab-7822e2547d31"
OTHER = "11111111-1111-1111-1111-111111111111"
BIO = (
    "Spring leads the Utah Life Real Estate Group and has built the team into one of "
    "the largest in the state."
)
HEADLINE = "Associate Broker · Utah Life Real Estate Group"


def _module():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / MIGRATION
    spec = importlib.util.spec_from_file_location("mig0115", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _schema(conn):
    conn.execute(sa.text("CREATE TABLE tenant (id TEXT PRIMARY KEY)"))
    conn.execute(sa.text(
        "CREATE TABLE intranet_member ("
        "id TEXT PRIMARY KEY, tenant_id TEXT, full_name TEXT, "
        "quote TEXT, help_line TEXT, bio TEXT, headline TEXT)"
    ))


def _person(conn, pid, tid, name, *, quote=None, help_line=None, bio=None, headline=None):
    conn.execute(sa.text(
        "INSERT INTO intranet_member "
        "(id, tenant_id, full_name, quote, help_line, bio, headline) "
        "VALUES (:i, :t, :n, :q, :h, :b, :hl)"
    ), {"i": pid, "t": tid, "n": name, "q": quote, "h": help_line, "b": bio, "hl": headline})


def _field(conn, pid, column):
    return conn.execute(sa.text(
        f"SELECT {column} FROM intranet_member WHERE id = :i"
    ), {"i": pid}).scalar()


def test_only_the_known_lines_on_utah_life_are_cleared_and_the_row_stays():
    mod = _module()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _schema(conn)
        conn.execute(sa.text("INSERT INTO tenant VALUES (:i)"), {"i": UTAH})
        conn.execute(sa.text("INSERT INTO tenant VALUES (:i)"), {"i": OTHER})
        _person(conn, "spring", UTAH, "Spring Bengtzen", quote=mod.QUOTE,
                bio=BIO, headline=HEADLINE)
        _person(conn, "justin", UTAH, "Justin Nelson", help_line=mod.HELP_LINES[0])
        _person(conn, "jace", UTAH, "Jace Gillies", help_line=mod.HELP_LINES[1])
        _person(conn, "lauren", UTAH, "Lauren Griner", help_line=mod.HELP_LINES[2])
        _person(conn, "kept", UTAH, "Kaestle Muir", quote="A line he wrote himself.",
                help_line="Bring a listing.")
        _person(conn, "other", OTHER, "Someone Else", quote=mod.QUOTE,
                help_line=mod.HELP_LINES[0])

        assert mod.clear_fabricated(conn) == 4
        assert _field(conn, "spring", "quote") is None
        assert _field(conn, "spring", "bio") == BIO
        assert _field(conn, "spring", "headline") == HEADLINE
        assert _field(conn, "spring", "full_name") == "Spring Bengtzen"
        for pid in ("justin", "jace", "lauren"):
            assert _field(conn, pid, "help_line") is None
            assert _field(conn, pid, "full_name")
        assert _field(conn, "kept", "quote") == "A line he wrote himself."
        assert _field(conn, "kept", "help_line") == "Bring a listing."
        assert _field(conn, "other", "quote") == mod.QUOTE
        assert _field(conn, "other", "help_line") == mod.HELP_LINES[0]
        assert conn.execute(sa.text("SELECT count(*) FROM intranet_member")).scalar() == 6

        assert mod.clear_fabricated(conn) == 0
        assert _field(conn, "kept", "quote") == "A line he wrote himself."


def test_a_database_without_utah_life_is_left_alone():
    mod = _module()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _schema(conn)
        conn.execute(sa.text("INSERT INTO tenant VALUES (:i)"), {"i": OTHER})
        _person(conn, "other", OTHER, "Someone Else", quote=mod.QUOTE)
        assert mod.clear_fabricated(conn) == 0
        assert _field(conn, "other", "quote") == mod.QUOTE
