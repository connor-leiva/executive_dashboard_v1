"""A workspace's portal appearance (spec 5.1 and 5.2): what it can set, and the one check of it.

ONE JSON COLUMN, `intranet_workspace.appearance`, edited from the console's Portal appearance
screen and read straight off the row by the portal. LIVE ON SAVE, like the palette: there is no
draft and no published snapshot, so what `clean()` accepts is what members see on their next load.

THE WORKSPACE ARRANGES, THE PRODUCT DEFINES. Menu ids and Home sections come from the code
registry below; a workspace can order, group, rename and hide them, and never adds an id that is
not here. The menu registry mirrors `NAV_GROUPS` in frontend/src/intranet/constants.js, and a
backend test reads that file so the two cannot drift.

MISSING MEANS THE PRODUCT DEFAULT. Every key is optional. `{}` is a workspace that has set nothing,
and the portal (frontend/src/intranet/appearance.js) fills each gap from the same defaults.

SUNBURST ON HOME IS OPT-IN. A Home section shows when it is in `home.order` and not in
`home.hidden`, and the product's default order leaves `sunburst` out. A workspace gets the band
only by switching it on from the Layout tab, which is data, never a tenant name in code.
"""
from __future__ import annotations

import hashlib
import uuid

FONTS = ("Inter", "DM Sans", "Instrument Sans", "Poppins", "Archivo")
LABEL_STYLES = ("mono-caps", "body-caps", "body")
CORNERS = ("square", "soft", "round")
BUTTONS = ("square", "rounded", "pill")

# The menu's registry, in the product's default order and grouping (spec 5.3). The first group has
# no heading.
DEFAULT_NAV_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("", ("home", "wtd", "follow-ups")),
    ("Learn", ("onboarding", "training", "sops")),
    ("Work", ("calendar", "tools", "numbers", "sunburst")),
    ("Team", ("directory", "brand", "marketing")),
)
NAV_IDS = tuple(i for _, items in DEFAULT_NAV_GROUPS for i in items)
NEVER_HIDDEN = {"home"}            # Home is never hideable from the menu (spec 5.2)

HOME_SECTIONS = ("continue", "first30", "numbers", "sunburst", "needs_you", "wtd", "quick_launch",
                  "leadership", "this_week")
DEFAULT_HOME_ORDER = ("continue", "first30", "numbers", "needs_you", "wtd", "quick_launch",
                      "leadership", "this_week")
OPT_IN_HOME = set(HOME_SECTIONS) - set(DEFAULT_HOME_ORDER)      # {"sunburst"}

RAIL_DEFAULTS = ("expanded", "collapsed")
LANDINGS = ("home", "training", "onboarding")

COVER_STYLES = ("title", "number", "plain")
CARD_FIELDS = ("summary", "meta", "required", "led_by")

# THE WORDING KEYS, a fixed set (spec 5.2): a label per menu page, the assistant's name and three
# page introductions. A label that is cleared falls back to the product's; an introduction that is
# cleared is kept as "" and hides the line, which is what the Wording tab says it does.
LABEL_KEYS = tuple(f"nav.{i}" for i in NAV_IDS) + ("assistant",)
INTRO_KEYS = ("intro.home", "intro.training", "intro.onboarding")
LABEL_MAX = 60
INTRO_MAX = 200
GROUP_LABEL_MAX = 60
CATEGORY_MAX = 80
MAX_CATEGORIES = 50

SECTIONS = ("type", "shape", "wording", "nav", "home", "defaults", "library")


class AppearanceError(ValueError):
    """A refused value, with the dotted path of the field it is about."""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


def _obj(value, field: str) -> dict:
    if not isinstance(value, dict):
        raise AppearanceError(field, "Expected an object.")
    return value


def _only(value: dict, allowed, field: str) -> None:
    extra = sorted(set(value) - set(allowed))
    if extra:
        raise AppearanceError(f"{field}.{extra[0]}", "Unknown setting.")


def _choice(value, options, field: str) -> str:
    if value not in options:
        raise AppearanceError(field, f"Expected one of: {', '.join(options)}.")
    return value


def _ids(value, registry, field: str) -> list[str]:
    if not isinstance(value, list):
        raise AppearanceError(field, "Expected a list.")
    out: list[str] = []
    for i, item in enumerate(value):
        if item not in registry:
            raise AppearanceError(f"{field}.{i}", f"Unknown item {item!r}.")
        if item in out:
            raise AppearanceError(f"{field}.{i}", f"{item!r} is listed twice.")
        out.append(item)
    return out


def _text(value, field: str, max_len: int) -> str:
    if not isinstance(value, str):
        raise AppearanceError(field, "Expected text.")
    text = " ".join(value.split())
    if len(text) > max_len:
        raise AppearanceError(field, f"Keep it to {max_len} characters ({len(text)} now).")
    return text


def _type(value) -> dict:
    value = _obj(value, "type")
    _only(value, ("heading", "body", "label"), "type")
    out = {}
    for key in ("heading", "body"):
        if value.get(key) is not None:
            out[key] = _choice(value[key], FONTS, f"type.{key}")
    if value.get("label") is not None:
        out["label"] = _choice(value["label"], LABEL_STYLES, "type.label")
    return out


def _shape(value) -> dict:
    value = _obj(value, "shape")
    _only(value, ("corners", "buttons"), "shape")
    out = {}
    if value.get("corners") is not None:
        out["corners"] = _choice(value["corners"], CORNERS, "shape.corners")
    if value.get("buttons") is not None:
        out["buttons"] = _choice(value["buttons"], BUTTONS, "shape.buttons")
    return out


def _wording(value) -> dict:
    value = _obj(value, "wording")
    _only(value, LABEL_KEYS + INTRO_KEYS, "wording")
    out = {}
    for key, raw in value.items():
        if raw is None:
            continue
        if key in INTRO_KEYS:
            out[key] = _text(raw, f"wording.{key}", INTRO_MAX)       # "" hides the line
        else:
            text = _text(raw, f"wording.{key}", LABEL_MAX)
            if text:                                                  # "" is the default
                out[key] = text
    return out


def _nav(value) -> dict:
    value = _obj(value, "nav")
    _only(value, ("groups", "hidden"), "nav")
    out: dict = {}
    if value.get("groups") is not None:
        groups = value["groups"]
        if not isinstance(groups, list):
            raise AppearanceError("nav.groups", "Expected a list.")
        placed: list[str] = []
        labels: list[str] = []
        clean_groups = []
        for g, group in enumerate(groups):
            field = f"nav.groups.{g}"
            group = _obj(group, field)
            _only(group, ("label", "items"), field)
            label = _text(group.get("label") or "", f"{field}.label", GROUP_LABEL_MAX)
            if label and label.lower() in labels:
                raise AppearanceError(f"{field}.label", f"Two groups are called {label!r}.")
            items = _ids(group.get("items") or [], NAV_IDS, f"{field}.items")
            for i, item in enumerate(items):
                if item in placed:
                    raise AppearanceError(f"{field}.items.{i}", f"{item!r} is in two groups.")
                placed.append(item)
            if not items:
                continue                                  # an empty group is simply not drawn
            if label:
                labels.append(label.lower())
            clean_groups.append({"label": label, "items": items})
        out["groups"] = clean_groups
    if value.get("hidden") is not None:
        hidden = _ids(value["hidden"], NAV_IDS, "nav.hidden")
        for i, item in enumerate(hidden):
            if item in NEVER_HIDDEN:
                raise AppearanceError(f"nav.hidden.{i}", "Home is always in the menu.")
        out["hidden"] = hidden
    return out


def _home(value) -> dict:
    value = _obj(value, "home")
    _only(value, ("order", "hidden"), "home")
    out = {}
    if value.get("order") is not None:
        out["order"] = _ids(value["order"], HOME_SECTIONS, "home.order")
    if value.get("hidden") is not None:
        out["hidden"] = _ids(value["hidden"], HOME_SECTIONS, "home.hidden")
    return out


def _days(value, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise AppearanceError(field, "Expected a whole number of days.")
    if isinstance(value, str) and not value.strip().isdigit():
        raise AppearanceError(field, "Expected a whole number of days.")
    days = int(value)
    if days < 0 or days > 365:
        raise AppearanceError(field, "Use 0 to 365 days. 0 turns the automatic new-agent home off.")
    return days


def _defaults(value) -> dict:
    value = _obj(value, "defaults")
    _only(value, ("rail", "landing", "onboarding_days"), "defaults")
    out = {}
    if value.get("rail") is not None:
        out["rail"] = _choice(value["rail"], RAIL_DEFAULTS, "defaults.rail")
    if value.get("landing") is not None:
        out["landing"] = _choice(value["landing"], LANDINGS, "defaults.landing")
    if value.get("onboarding_days") is not None:
        out["onboarding_days"] = _days(value["onboarding_days"], "defaults.onboarding_days")
    return out


def _library(value, course_ids) -> dict:
    value = _obj(value, "library")
    _only(value, ("featured_course_id", "category_order", "cover_style", "card_fields"), "library")
    out: dict = {}
    if "featured_course_id" in value:
        featured = value["featured_course_id"]
        if featured is None or featured == "":
            out["featured_course_id"] = None
        else:
            try:
                featured = str(uuid.UUID(str(featured)))
            except ValueError:
                raise AppearanceError("library.featured_course_id", "Expected a course id.") from None
            if featured not in course_ids:
                raise AppearanceError("library.featured_course_id",
                                      "That course is not in this workspace.")
            out["featured_course_id"] = featured
    if value.get("category_order") is not None:
        order = value["category_order"]
        if not isinstance(order, list):
            raise AppearanceError("library.category_order", "Expected a list.")
        if len(order) > MAX_CATEGORIES:
            raise AppearanceError("library.category_order", f"At most {MAX_CATEGORIES} categories.")
        names: list[str] = []
        for i, name in enumerate(order):
            name = _text(name, f"library.category_order.{i}", CATEGORY_MAX)
            if name and name not in names:
                names.append(name)
        out["category_order"] = names
    if value.get("cover_style") is not None:
        out["cover_style"] = _choice(value["cover_style"], COVER_STYLES, "library.cover_style")
    if value.get("card_fields") is not None:
        fields = _obj(value["card_fields"], "library.card_fields")
        _only(fields, CARD_FIELDS, "library.card_fields")
        clean_fields = {}
        for key, flag in fields.items():
            if not isinstance(flag, bool):
                raise AppearanceError(f"library.card_fields.{key}", "Expected true or false.")
            clean_fields[key] = flag
        out["card_fields"] = clean_fields
    return out


def clean(raw, *, stored: dict | None = None, course_ids=frozenset()) -> dict:
    """The appearance to store, from what the console sent and what is stored now.

    SECTION BY SECTION. A section that is sent replaces the stored one; a section that is left out
    keeps what is stored; a section sent as null goes back to the product default. So a caller that
    only means to change the Home sections cannot wipe the workspace's wording by accident.

    Raises AppearanceError(field, message) for anything the portal could not honour.
    `course_ids` holds this workspace's course ids as strings, for the featured course.
    """
    raw = _obj(raw, "appearance")
    _only(raw, SECTIONS, "appearance")
    out = {k: v for k, v in (stored or {}).items() if k in SECTIONS}
    for key, value in raw.items():
        if value is None:
            out.pop(key, None)
            continue
        if key == "type":
            section = _type(value)
        elif key == "shape":
            section = _shape(value)
        elif key == "wording":
            section = _wording(value)
        elif key == "nav":
            section = _nav(value)
        elif key == "home":
            section = _home(value)
        elif key == "defaults":
            section = _defaults(value)
        else:
            section = _library(value, {str(c) for c in course_ids})
        if section:
            out[key] = section
        else:
            out.pop(key, None)
    return out


def public(stored: dict | None) -> dict:
    """What the console and the portal are given: the stored sections, nothing unknown."""
    return {k: v for k, v in (stored or {}).items() if k in SECTIONS and isinstance(v, dict)}


def home_shows(stored: dict | None, key: str) -> bool:
    """Whether a Home section shows, by the rule the portal applies (spec 5.2)."""
    home = public(stored).get("home") or {}
    order = home.get("order")
    if order is None:
        listed = key in DEFAULT_HOME_ORDER
    else:
        # A section the product added after this workspace saved its order shows by default,
        # unless it is opt-in; an opt-in one shows only once it has been put in the order.
        listed = key in order or (key not in OPT_IN_HOME and key in DEFAULT_HOME_ORDER)
    return listed and key not in (home.get("hidden") or [])


def logo_url(slug: str | None, key: str | None, kind: str) -> str | None:
    """A public URL for one of a workspace's marks (`portal_light`, `portal_dark`, `portal_mark`),
    or None when it has not uploaded one. Shared by the portal payload and the console's preview.

    FINGERPRINTED, because the path is stable while the file behind it is not: the asset route
    answers with a year-long cache, so `?v=` changes with the stored key and a re-uploaded logo
    shows at once."""
    if not key or not slug:
        return None
    version = hashlib.sha256(key.encode()).hexdigest()[:12]
    return f"/public/brand/{slug}/{kind}?v={version}"
