"""COMPLIANCE GUARD (docs/specs/axcion_fub_tags_spec.md §2 rule 3).

Sympli is an affiliated lender (RESPA). Which Follow Up Boss leads carry the ZHL or Sympli intro tag,
and the three rows built on it, are for reporting only. They must never reach lead routing or
priority, follow-ups and Needs You Today, contests or leaderboards (the Referral Flywheel's included),
or anything that touches pay, commissions or allocations.

This is an ALLOW-LIST: every file that names the tag data or the new rows is listed below with why it
may. A new file that names them fails the build until someone adds it here on purpose, and the
modules the rule protects are checked by name so an edit to this list can't wave them through.
"""
import ast
import re
from pathlib import Path

from app.services import sympli_tracking as K

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT.parent / "frontend" / "src"
TOKENS = re.compile(r"tracking_tags|tracking-tags|sympli_tracking|TRACKING_KEYS|"
                    r"sympli_intro_rate|sympli_attach_team_leads|zhl_tag_rate")

ALLOWED = {
    # backend
    "app/models.py": "the two lead columns",
    "app/config.py": "the tag pass's page budget",
    "app/integrations/fub.py": "the mapper asks for tags and keeps only the configured keys",
    "app/services/tracking_tags.py": "the settings, the matcher and the read status",
    "app/services/fub_sync.py": "the tag pass that reads them",
    "app/services/sympli_tracking.py": "the three reporting rows and loan destinations",
    "app/services/scorecard_sympli.py": "registers the rows and puts their drills behind AGENT_LEVEL_KEYS",
    "app/routers/integrations.py": "the owner/admin Settings route",
    "app/routers/ulrg.py": "the leadership-only drill and the office-level loan-destination counts",
    "app/data/sympli_scorecard_seed.json": "the rows on the lending board, goal 0",
    # frontend
    "src/settings/LeadSourceSettings.jsx": "the Tracking tags settings card",
}

# What the rule protects, by name. None of these may ever be allowed.
FORBIDDEN = re.compile(r"follow_ups|needs_you|routing|assign|priorit|contest|leaderboard|flywheel|"
                       r"commission|alloc|payable|payroll|pay_|comp\b|metrics\.py$|scorecard_routing", re.I)


def _files():
    for base, rel in ((ROOT / "app", "app"), (FRONTEND, "src")):
        for p in base.rglob("*"):
            if p.suffix in (".py", ".json", ".js", ".jsx", ".ts", ".tsx") and "__pycache__" not in p.parts \
                    and "node_modules" not in p.parts:
                yield f"{rel}/{p.relative_to(base).as_posix()}", p


def test_only_the_allowed_files_name_the_tag_data_or_the_new_rows():
    naming = {rel for rel, p in _files() if TOKENS.search(p.read_text(encoding="utf-8", errors="ignore"))}
    assert naming - set(ALLOWED) == set(), f"not on the allow-list: {sorted(naming - set(ALLOWED))}"
    assert naming, "the scan found nothing: the paths have moved"


def test_the_allow_list_never_names_a_protected_module():
    assert not [rel for rel in ALLOWED if FORBIDDEN.search(rel)]


def test_the_protected_modules_do_not_import_the_tag_code():
    """By import, too: a module could reach the data under an alias the text scan wouldn't see."""
    protected = [p for rel, p in _files() if p.suffix == ".py" and FORBIDDEN.search(rel)]
    assert any(p.name == "follow_ups.py" for p in protected) and any(p.name == "scorecard_routing.py" for p in protected)
    assert any(p.name == "commissions.py" for p in protected) and any(p.name == "metrics.py" for p in protected)
    for p in protected:
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.ImportFrom):
                names = [node.module or ""] + [a.name for a in node.names]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            bad = [n for n in names if re.search(r"tracking_tags|sympli_tracking|scorecard_sympli", n)]
            assert not bad, f"{p.relative_to(ROOT.parent)} imports {bad}"


def test_no_routing_spec_or_contest_can_be_wired_to_the_new_rows():
    from app.services import scorecard_routing
    assert not set(K.KEYS) & set(getattr(scorecard_routing, "RESOLVER_SPECS", {}) or {})


def test_the_lost_to_fix_is_the_only_lender_change_to_the_flywheel():
    """metrics.py builds the Flywheel and its "Who refers, who doesn't" leaderboard. It may read Sisu's
    placeholder-lender check for the lost-to labels and nothing else from this work."""
    src = (ROOT / "app/services/metrics.py").read_text(encoding="utf-8")
    assert not TOKENS.search(src)
    uses = re.findall(r"sisu_mod\.(\w+)", src)
    assert set(uses) == {"is_unknown_lender"}
