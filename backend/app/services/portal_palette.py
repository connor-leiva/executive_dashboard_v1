"""The portal's four colours: which swatches exist, the product default, and what is served.

Shared by the console (which validates and stores a palette) and the portal payload (which
serves it), so the two cannot disagree about which keys are real.
"""
from __future__ import annotations

PALETTE_KEYS = {"ink", "brand", "accent", "canvas"}

# Swatches the product no longer has. Accepted and dropped rather than refused, so a console tab
# opened before the deploy, or a stored palette sent back as it was, still saves. `gold` was
# retired by the portal revamp (spec 4.1); migration 0111 strips it from stored rows.
RETIRED_PALETTE_KEYS = {"gold"}

# THE PRODUCT'S OWN PALETTE, Axcion evergreen: what a workspace with no saved colours wears, and
# the same values as the stylesheet and frontend/src/intranet/tokens.js NEUTRAL. Never a
# customer's colours. Those are tenant data, saved through the Brand tab (spec 4.3).
DEFAULT_PALETTE = {"ink": "#16201F", "brand": "#3F6B66", "accent": "#BDD5D0", "canvas": "#F5F6F3"}


def public_palette(stored: dict | None) -> dict:
    """A stored palette as the console and the portal see it: the four swatches, nothing retired."""
    return {k: v for k, v in (stored or {}).items() if k in PALETTE_KEYS}
