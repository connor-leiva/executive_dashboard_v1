"""What a launchpad card says about how to sign in.

The auth type is one of four values the console already stores. That is enough for a short tag.
A workspace that needs a more specific line ("Google sign-in", "eXp Okta") writes `sign_in_label`,
and that wins. A blank label means "use the auth type", so clearing the field does not leave a
card with no tag and does not require a label on every tile.
"""
from __future__ import annotations

# Deeplink is the portal building a signed-in link (Sunburst). It reads as SSO on the card.
# Link is a tool with its own login page.
AUTH_SIGN_IN = {
    "SSO": "SSO",
    "Deeplink": "SSO",
    "Invite": "Invite",
    "Link": "Own login",
}


def sign_in_tag(auth_type: str | None, label: str | None) -> str | None:
    custom = (label or "").strip()
    if custom:
        return custom
    return AUTH_SIGN_IN.get(auth_type or "")
