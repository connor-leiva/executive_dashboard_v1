"""Tool tiles get a vendor logo from the tool's NAME, or wear a line icon.

Nobody configures a logo: the console's Tool Launchpad collects a name and a URL, and a third
field for picking a logo out of a list only we can see is a field to get wrong. So the name has to
carry it, and the matching has to be conservative -- a wrong logo is worse than no logo, because
initials read as "we don't have one" and Canva's mark on an LMS reads as a fact.

The first version matched on substrings and gave "Canvas" Canva's logo. These are the cases that
came from fixing it, run against the real module rather than a copy of the rules.
"""
import json
import re
import subprocess
import shutil
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "frontend" / "src" / "intranet"
MODULE = SRC / "vendor-logos.js"

pytestmark = pytest.mark.skipif(
    not MODULE.exists() or shutil.which("node") is None,
    reason="frontend or node not present")


def _resolve(names: list[str], fn: str = "logoFor") -> dict:
    """Run the REAL matcher under node.

    The import lines are stripped and each logo replaced with its own filename, because Vite
    resolves `import x from "./a.png"` and node does not -- and reimplementing the rules in Python
    would be testing a copy, which is how a guard passes while the thing it guards is broken.
    """
    source = MODULE.read_text(encoding="utf-8")
    source = re.sub(r'^import\s+(\w+)\s+from\s+"([^"]+)";\s*$',
                    lambda m: f'const {m.group(1)} = "{Path(m.group(2)).name}";',
                    source, flags=re.M)
    # The word table lives in constants.js (pure data, no imports), so point node at the real file.
    source = re.sub(r'from\s+"\./constants\.js";',
                    lambda m: f'from "{(SRC / "constants.js").as_uri()}";', source)
    script = source + "\nconsole.log(JSON.stringify(" + json.dumps(names) \
        + f".map((n) => [n, {fn}(n)])));\n"
    out = subprocess.run(["node", "--input-type=module", "-e", script],
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return dict(json.loads(out.stdout))


def test_a_tool_named_exactly_for_its_product_gets_its_logo():
    got = _resolve(["Sisu", "Slack", "Brivity", "Canva", "Skool", "SkySlope"])
    assert got["Sisu"] == "sisu.svg"
    assert got["Slack"] == "slack.svg"
    assert got["Canva"] == "canva.png"
    assert got["SkySlope"] == "skyslope.svg"


def test_the_utah_life_launchpad_gets_the_logos_the_brief_names():
    """reference/launchpad-tiles.csv, by the names the tiles carry. One eXp logo for both eXp
    tiles, PLACE for both PLACE tiles, and the partners' own marks."""
    got = _resolve(["Follow Up Boss", "UtahRealEstate.com (MLS)", "My eXp", "eXp World & Campus",
                    "PLACE Academy", "Our PLACE", "Sympli Mortgage", "Meraki Title"])
    assert got["Follow Up Boss"] == "follow-up-boss.png"
    assert got["UtahRealEstate.com (MLS)"] == "utahrealestate.png"
    assert got["My eXp"] == got["eXp World & Campus"] == "exp-realty.png"
    assert got["PLACE Academy"] == got["Our PLACE"] == "place.png"
    assert got["Sympli Mortgage"] == "sympli-mortgage.png"
    assert got["Meraki Title"] == "meraki-title-mark.png"


def test_a_wordmark_is_marked_wide_and_a_square_mark_is_not():
    got = _resolve(["Sympli Mortgage", "Meraki Title", "Slack"], "logoInfo")
    assert got["Sympli Mortgage"]["wide"] is True
    assert got["Meraki Title"]["wide"] is False
    assert got["Slack"]["wide"] is False


def test_a_multi_word_product_matches_however_it_is_punctuated():
    """A workspace types "Follow Up Boss", "follow-up-boss" or "FollowUpBoss" and means one thing."""
    got = _resolve(["Follow Up Boss", "follow-up-boss", "FollowUpBoss", "Sky Slope"])
    assert set(got.values()) == {"follow-up-boss.png", "skyslope.svg"}


def test_a_qualified_name_still_matches_its_product():
    """Real launchpads say "Sisu Dashboard" and "Slack #help", not the bare product name."""
    got = _resolve(["Sisu Dashboard", "Slack #help", "Brivity CRM"])
    assert got["Sisu Dashboard"] == "sisu.svg"
    assert got["Slack #help"] == "slack.svg"
    assert got["Brivity CRM"] == "brivity.png"


def test_canvas_is_not_canva():
    """The bug that prompted word-boundary matching. Canvas is an LMS a training-heavy team
    plausibly links to, and substring matching put a design tool's mark on it."""
    got = _resolve(["Canvas", "Canvas LMS", "canvas"])
    assert set(got.values()) == {None}, got


def test_place_is_a_product_only_as_a_whole_name():
    """"PLACE" alone is the product. "Place An Order" is a sentence that starts with a word."""
    got = _resolve(["PLACE", "Place An Order", "Placester"])
    assert got["PLACE"] == "place.png"
    assert got["Place An Order"] is None and got["Placester"] is None


def test_the_longer_product_name_wins():
    """"Sympli Mortgage" must not be claimed by the bare "Sympli" in a way that loses its own
    entry -- which is why the list is sorted by length before matching."""
    got = _resolve(["eXp World Campus", "eXp Enterprise", "Sympli Mortgage", "Sympli"])
    assert got["eXp World Campus"] == "exp-realty.png"
    assert got["eXp Enterprise"] == "exp-realty.png"
    assert got["Sympli Mortgage"] == "sympli-mortgage.png"
    assert got["Sympli"] == "sympli-mortgage.png"


def test_an_unknown_tool_gets_no_logo_and_always_an_icon():
    """A dozen products out of everything a team might link to. A miss wears a line icon in the
    portal's own style: Sunburst, the calendar and the media request have their own, and a tool
    no rule knows gets the plain one. Never initials, never an empty box."""
    names = ["Zillow", "Dotloop", "", "   ", "Our Own Portal", "Sunburst", "Team Calendar",
             "Media Request"]
    assert set(_resolve(names).values()) == {None}
    icons = _resolve(names, "toolIcon")
    assert all(isinstance(path, str) and path.startswith("M") for path in icons.values()), icons
    assert len({icons["Sunburst"], icons["Team Calendar"], icons["Media Request"], icons["Zillow"]}) == 4


def test_every_bundled_logo_is_reachable_by_its_own_name():
    """Derived from the files on disk, not a list written beside them -- a logo added to the folder
    and forgotten in the map is a file that ships and never renders. meraki-title.png is the
    wordmark the Joint Ventures page imports by name; its tile wears the mark."""
    folder = SRC / "assets" / "logos"
    files = sorted(p.stem for p in list(folder.glob("*.png")) + list(folder.glob("*.svg")))
    names = [f.replace("-", " ") for f in files]
    got = _resolve(names)
    missing = [n for n in names if got[n] is None]
    assert not missing, f"bundled logo(s) no name resolves to: {missing}"
