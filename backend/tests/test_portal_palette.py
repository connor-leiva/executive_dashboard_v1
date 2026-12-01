"""The portal's four colours (spec 4): gold retired, the product default neutral, and button text
on Brand checked on write.

Utah Life's colours are tenant data, saved through the console's Brand tab. Nothing here, and
nothing in the frontend's defaults, may carry them.
"""
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.routers.console import _contrast, _palette, on_brand
from app.services.portal_palette import (DEFAULT_PALETTE, PALETTE_KEYS, RETIRED_PALETTE_KEYS,
                                         public_palette)

UTAH_LIFE = {"ink": "#171E22", "brand": "#395262", "accent": "#AECBD4", "canvas": "#EAE7E6"}
FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"


def test_gold_is_retired_and_dropped_rather_than_refused():
    assert PALETTE_KEYS == {"ink", "brand", "accent", "canvas"}
    assert "gold" in RETIRED_PALETTE_KEYS
    assert _palette({"palette": {**UTAH_LIFE, "gold": "#C9A227"}}) == UTAH_LIFE
    with pytest.raises(HTTPException) as caught:
        _palette({"palette": {"shadow": "#000000"}})
    assert caught.value.status_code == 422


def test_a_stored_gold_is_never_served():
    assert public_palette({**UTAH_LIFE, "gold": "#C9A227"}) == UTAH_LIFE
    assert public_palette(None) == {} and public_palette({}) == {}


def test_button_text_on_brand_must_reach_four_and_a_half_to_one():
    """Utah Life's Brand reads white at 8.2:1, which is what the prototype's Brand tab shows."""
    text, ratio = on_brand("#395262", "#171E22")
    assert text == "#FFFFFF" and round(ratio, 1) == 8.2
    # A light Brand takes the ink instead of white, and is accepted.
    text, ratio = on_brand("#E0C36B", "#171E22")
    assert text == "#171E22" and ratio >= 4.5
    assert _palette({"palette": {"ink": "#171E22", "brand": "#E0C36B"}})["brand"] == "#E0C36B"
    # A mid grey reads neither way and is refused, with the reason.
    with pytest.raises(HTTPException) as caught:
        _palette({"palette": {"ink": "#171E22", "brand": "#777777"}})
    assert caught.value.status_code == 422
    assert "Button text cannot be read" in str(caught.value.detail)


def test_both_test_palettes_pass_every_write_check():
    """The two palettes the PR's screenshots use: Utah Life's, and a second, Sympli-like one."""
    second = {"ink": "#193056", "brand": "#193056", "accent": "#508DE2", "canvas": "#F4F6F9"}
    assert _palette({"palette": UTAH_LIFE}) == UTAH_LIFE
    assert _palette({"palette": second}) == second
    assert _contrast(UTAH_LIFE["ink"], UTAH_LIFE["canvas"]) >= 4.5


def test_the_product_default_is_neutral_everywhere():
    """Spec 4.3: no tenant's colours are compiled in. The default is Axcion evergreen, and the
    stylesheet, the portal's token module and the console's Brand tab all agree on it."""
    assert DEFAULT_PALETTE == {"ink": "#16201F", "brand": "#3F6B66", "accent": "#BDD5D0",
                               "canvas": "#F5F6F3"}
    tokens = (FRONTEND / "intranet" / "tokens.js").read_text(encoding="utf-8")
    constants = (FRONTEND / "console" / "constants.js").read_text(encoding="utf-8")
    # The console's own builder styling uses its own greys; only the DEFAULT palette is checked.
    start = constants.index("export const DEFAULT_BRAND_PALETTE")
    console = constants[start:constants.index("};", start)]
    swatches = constants[constants.index("export const BRAND_SWATCHES"):start]
    palette_js = (FRONTEND / "intranet" / "palette.js").read_text(encoding="utf-8")
    for value in DEFAULT_PALETTE.values():
        assert value in tokens and value in console
    for value in UTAH_LIFE.values():
        for name, text in (("tokens.js", tokens), ("console/constants.js", console),
                           ("palette.js", palette_js)):
            assert value.lower() not in text.lower(), f"Utah Life's {value} is compiled into {name}"
    assert "gold" not in console.lower() and "gold" not in swatches.lower()
