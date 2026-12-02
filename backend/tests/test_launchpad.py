"""The sign-in tag on a launchpad card.

A label the workspace typed wins. With none, the auth type is enough for a short tag.
"""
from app.services.launchpad import sign_in_tag


def test_a_label_wins_and_a_blank_one_falls_back_to_the_auth_type():
    assert sign_in_tag("Link", "Google sign-in") == "Google sign-in"
    assert sign_in_tag("Link", "  eXp Okta  ") == "eXp Okta"
    assert sign_in_tag("Link", None) == "Own login"
    assert sign_in_tag("Link", "   ") == "Own login"
    assert sign_in_tag("SSO", None) == "SSO"
    assert sign_in_tag("Deeplink", None) == "SSO"
    assert sign_in_tag("Invite", None) == "Invite"
    assert sign_in_tag("Password", None) is None
