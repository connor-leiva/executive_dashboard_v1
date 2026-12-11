"""Follow Up Boss tracking tags: the settings, the matcher, the tag pass and the Settings API.

docs/specs/axcion_fub_tags_spec.md. The tag names here are deliberately fake (`tag_a`, `tag_b`): real
names are a per-workspace setting nobody has confirmed yet, and none may appear in code, tests or seeds.
The privacy rule runs through all of it: a lead stores which configured KEYS it carries, never the
tag's text, and nothing the sync saves or logs holds the text either.
"""
import datetime as dt
import json
import logging
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from app.db import SessionLocal
from app.integrations import fub
from app.main import app
from app.models import AuditLog, Business, Domain, Integration, Lead, Tenant, User
from app.security import enc, hash_pw, make_token
from app.services import tracking_tags as tt
from app.services.sync import sync_fub
from tests.fub_fake import fake, person, user  # noqa: F401 -- `fake` is a fixture

A, B = "tag_a", "tag_b"           # stand-ins: never a real tag name
NOTE = "private: call after 5pm"   # FUB tags can carry notes like this one
TRANSPORT = ASGITransport(app=app)


@pytest.fixture(scope="module", autouse=True)
async def _schema():
    from app.seed import seed
    await seed()


def _cfg(enabled=True, zhl=A, intro=B, **extra) -> dict:
    return {"enabled": enabled, "tags": {"zhl": {"fub_tag": zhl}, "sympli_intro": {"fub_tag": intro}}, **extra}


def _ago(**kw) -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _workspace(tracking: dict | None = None, *, fub_connected=True) -> dict:
    async with SessionLocal() as s:
        t = Tenant(slug=f"tt-{uuid.uuid4().hex[:8]}", name="Tags", status="active", plan="portfolio")
        s.add(t)
        await s.flush()
        s.add(Domain(tenant_id=t.id, hostname=f"{t.slug}.localhost", is_primary=True))
        b = Business(tenant_id=t.id, key="re", name="Brokerage", tag="re", kind="real_estate", sort_order=0)
        s.add(b)
        await s.flush()
        integ_id = None
        if fub_connected:
            config = {}
            if tracking is not None:
                config["tracking_tags"] = tt.with_revisions({}, tt.validate(tracking))
            integ = Integration(tenant_id=t.id, provider="fub", business_id=b.id, status="connected",
                                access_token_enc=enc("fka_test"), config=config)
            s.add(integ)
            await s.flush()
            integ_id = integ.id
        await s.commit()
        return {"tenant_id": t.id, "business_id": b.id, "integration_id": integ_id, "host": f"{t.slug}.localhost"}


async def _sync(ws):
    async with SessionLocal() as s:
        await sync_fub(s, ws["tenant_id"], await s.get(Integration, ws["integration_id"]))


async def _integ(ws) -> Integration:
    async with SessionLocal() as s:
        return await s.get(Integration, ws["integration_id"])


async def _flags(ws) -> dict:
    async with SessionLocal() as s:
        rows = (await s.execute(select(Lead.external_id, Lead.tracking_tags).where(
            Lead.tenant_id == ws["tenant_id"]))).all()
    return {ext: tags for ext, tags in rows}


async def _edit_state(ws, **changes):
    """Move the saved tag-pass state, the way a day passing would."""
    async with SessionLocal() as s:
        integ = await s.get(Integration, ws["integration_id"])
        state = dict(integ.config["fub_state"])
        state[tt.STATE_KEY] = {**state.get(tt.STATE_KEY, {}), **changes}
        integ.config = {**integ.config, "fub_state": state}
        flag_modified(integ, "config")
        await s.commit()


def _quiet(i, tags=None):
    """Someone no quick pass reads: contacted, created and last active weeks ago."""
    return person(i, contacted=True, created=_ago(days=40), tags=tags)


# ── settings ─────────────────────────────────────────────────────────────────────────────────

def test_the_default_names_no_tag_and_is_off():
    d = tt.default_config()
    assert d["enabled"] is False and d["match"] == "case_insensitive_exact"
    assert {k: v["fub_tag"] for k, v in d["tags"].items()} == {"zhl": None, "sympli_intro": None}
    assert d["team_lead_sources"] is None and d["zillow_sources"] is None
    assert tt.active(d) == {} and tt.active(tt.config_of(None)) == {}


@pytest.mark.parametrize("body, field", [
    ({"tags": {"zhl": {"fub_tag": "x"}, "other": {"fub_tag": "y"}}}, None),     # keys are fixed
    ({"tags": {"zhl": {"fub_tag": "x" * 81}}}, "zhl"),                          # 1 to 80 characters
    ({"tags": {"zhl": {"fub_tag": [A, B]}}}, "zhl"),                            # one tag per key
    ({"tags": {"zhl": {"fub_tag": 7}}}, "zhl"),
    ({"tags": {"zhl": {"fub_tag": f"{A},{B}"}}}, "zhl"),                        # FUB would read two
    ({"tags": {"zhl": {"fub_tag": "a\nb"}}}, "zhl"),
    ({"tags": {"zhl": {"fub_tag": A}, "sympli_intro": {"fub_tag": f"  {A.upper()} "}}}, "sympli_intro"),
    ({"match": "contains"}, "match"),                                           # never a substring
    ({"surprise": True}, None),
    ({"team_lead_sources": "Zillow"}, "team_lead_sources"),
])
def test_a_bad_save_is_refused_with_the_field_it_is_about(body, field):
    with pytest.raises(tt.TagConfigError) as e:
        tt.validate(body)
    assert e.value.field == field


def test_a_good_save_is_trimmed_and_an_empty_tag_is_not_set():
    cfg = tt.validate(_cfg(zhl=f"  {A}  ", intro="   ", zillow_sources=[" Zillow Flex ", ""]))
    assert cfg["tags"]["zhl"]["fub_tag"] == A and cfg["tags"]["sympli_intro"]["fub_tag"] is None
    assert cfg["zillow_sources"] == ["Zillow Flex"] and tt.active(cfg) == {"zhl": A}


def test_a_changed_tag_moves_only_its_own_revision():
    old = tt.with_revisions({}, tt.validate(_cfg()))
    assert (old["tags"]["zhl"]["rev"], old["tags"]["sympli_intro"]["rev"]) == (1, 1), "set from nothing"
    renamed = tt.with_revisions(old, tt.validate(_cfg(zhl="tag_c")))
    assert (renamed["tags"]["zhl"]["rev"], renamed["tags"]["sympli_intro"]["rev"]) == (2, 1)
    same = tt.with_revisions(renamed, tt.validate(_cfg(zhl=" TAG_C ")))       # case and edges don't count
    assert same["tags"]["zhl"]["rev"] == 2
    off = tt.with_revisions(same, tt.validate(_cfg(enabled=False, zhl="tag_c")))
    assert tt.changed_keys(same, off) == {"zhl", "sympli_intro"}
    assert tt.fingerprint(A, 0) != tt.fingerprint(A, 1) and A not in tt.fingerprint(A, 0)


# ── the matcher in map_person ────────────────────────────────────────────────────────────────

def _mapped(tags_on_person, cfg=None, **kw):
    p = person(1, tags=tags_on_person)
    return fub.map_person(p, dt.timezone.utc, "https://acme.followupboss.com", **kw) if cfg is None \
        else fub.map_person(p, dt.timezone.utc, "https://acme.followupboss.com", tags=cfg)


def test_map_person_marks_the_configured_tags_and_nothing_else():
    cfg = tt.config_of(tt.validate(_cfg()))
    assert _mapped([A, "a personal note"], cfg)["tracking_tags"] == ["zhl"]
    assert _mapped(["something else"], cfg)["tracking_tags"] == []
    assert _mapped([f"  {A.upper()} ", B.title()], cfg)["tracking_tags"] == ["zhl", "sympli_intro"]
    assert _mapped([f"{A}x", f"x{B}"], cfg)["tracking_tags"] == [], "exact, never a substring"


def test_map_person_reads_nothing_for_an_unset_or_switched_off_tag():
    only_zhl = tt.config_of(tt.validate(_cfg(intro=None)))
    assert _mapped([A, B], only_zhl)["tracking_tags"] == ["zhl"], "an unset tag never matches"
    off = tt.config_of(tt.validate(_cfg(enabled=False)))
    assert _mapped([A, B], off)["tracking_tags"] is None
    assert _mapped([A, B])["tracking_tags"] is None, "existing callers pass no settings"


def test_the_raw_tag_list_is_never_part_of_the_row():
    secret = "client said divorce, call after 5"
    row = _mapped([A, secret], tt.config_of(tt.validate(_cfg())))
    flat = json.dumps(row, default=str)
    assert secret not in flat and A not in flat and "tags\":" not in flat.replace("tracking_tags", "")


# ── the tag pass against the fake ────────────────────────────────────────────────────────────

async def test_the_tag_pass_flags_people_and_keeps_only_counts(fake, caplog, monkeypatch):
    monkeypatch.setattr(fub, "PAGE", 2)                     # three pages for five tagged people
    fake.users = [user(1)]
    fake.people = ([_quiet(i, [A]) for i in range(10, 15)] + [_quiet(20, [B, NOTE]), _quiet(30, ["other"])])
    ws = await _workspace(_cfg())
    caplog.set_level(logging.INFO, logger="app")
    await _sync(ws)

    asked = [p for p in fake.calls_to("/people") if "tags" in p]
    assert {p["tags"] for p in asked} == {A, B} and all(p["includeTrash"] == "true" for p in asked)
    assert all("tags" in p["fields"].split(",") for p in asked)
    assert len([p for p in asked if p["tags"] == A]) == 3, "paged to the end"
    flags = await _flags(ws)
    assert all(flags[str(i)] == ["zhl"] for i in range(10, 15))
    assert flags["20"] == ["sympli_intro"] and flags["30"] is None

    integ = await _integ(ws)
    st = tt.state_of(integ)
    assert st["filter"] == "ok"
    status = tt.key_status(integ)
    assert status["zhl"] == {**status["zhl"], "status": "reading", "ready": True, "count": 5}
    assert status["sympli_intro"]["count"] == 1
    saved = json.dumps(integ.config["fub_state"])
    assert A not in saved and B not in saved and NOTE not in saved, "state holds keys and counts only"
    assert A not in caplog.text and B not in caplog.text and "fub tracking tags" in caplog.text


async def test_a_page_budget_resumes_from_a_bare_cursor(fake, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(fub, "PAGE", 2)
    monkeypatch.setattr(settings, "FUB_TRACKING_TAG_PAGES_PER_RUN", 1)
    fake.users = [user(1)]
    fake.people = [_quiet(i, [A]) for i in range(10, 15)]
    ws = await _workspace(_cfg(intro=None))
    await _sync(ws)
    ks = tt.state_of(await _integ(ws))["keys"]["zhl"]
    assert ks["walking"] and ks["next"] == "2" and not ks.get("complete_at")
    assert tt.key_status(await _integ(ws))["zhl"]["ready"] is False, "half-read is not ready"
    await _sync(ws)
    await _sync(ws)
    ks = tt.state_of(await _integ(ws))["keys"]["zhl"]
    assert ks["complete_at"] and ks["found"] == 5 and not ks["walking"]
    assert tt.key_status(await _integ(ws))["zhl"]["ready"] is True


async def test_a_next_link_to_another_host_is_not_followed(fake, monkeypatch):
    monkeypatch.setattr(fub, "PAGE", 2)
    fake.users = [user(1)]
    fake.people = [_quiet(i, [A]) for i in range(10, 15)]
    fake.next_link_host = "elsewhere.example"
    ws = await _workspace(_cfg(intro=None))
    await _sync(ws)
    assert "elsewhere.example" not in fake.hosts
    assert all(f == ["zhl"] for f in (await _flags(ws)).values())
    assert tt.state_of(await _integ(ws))["keys"]["zhl"]["found"] == 5


@pytest.mark.parametrize("switch, verdict", [("ignore_tags", "ignored"), ("refuse_tags", "refused"),
                                             ("omit_tags_field", "no_field")])
async def test_a_filter_fub_does_not_apply_falls_back_to_the_backfill(fake, switch, verdict):
    fake.users = [user(1)]
    fake.people = [_quiet(10, [A]), _quiet(11, ["other"])]
    setattr(fake, switch, True)
    ws = await _workspace(_cfg(intro=None))
    await _sync(ws)
    integ = await _integ(ws)
    assert tt.state_of(integ)["filter"] == verdict
    assert integ.config["fub_state"]["last_run"].get("tracking_tags_error") is None, "the sync carried on"
    flags = await _flags(ws)
    if verdict == "no_field":
        assert flags["10"] is None and tt.key_status(integ)["zhl"]["count"] == 0
    else:
        # The whole-CRM backfill read everyone's tags in the same run, so the key is usable.
        assert flags == {"10": ["zhl"], "11": None}
        assert tt.key_status(integ)["zhl"]["ready"] is True
    asks = len([p for p in fake.calls_to("/people") if "tags" in p])
    await _sync(ws)
    assert len([p for p in fake.calls_to("/people") if "tags" in p]) == asks, "not asked again inside the day"


async def test_a_removed_tag_clears_on_the_daily_re_read(fake):
    fake.users = [user(1)]
    # A hundred newer people, so neither is on the newest-first page every quick pass reads.
    newer = [person(1000 + i, created=_ago(days=10, minutes=i), contacted=True) for i in range(100)]
    fake.people = newer + [_quiet(10, [A]), _quiet(11, [A])]
    ws = await _workspace(_cfg(intro=None))
    await _sync(ws)
    assert (await _flags(ws))["10"] == ["zhl"]

    fake.people = newer + [_quiet(10, ["other"]), _quiet(11, [A])]
    await _sync(ws)
    assert (await _flags(ws))["10"] == ["zhl"], "inside the day the flag can be stale"

    await _edit_state(ws, reread_at=_ago(hours=25))
    await _sync(ws)
    rereads = [p for p in fake.calls_to("/people") if "id" in p]
    assert rereads and "10" in rereads[-1]["id"].split(",")
    flags = await _flags(ws)
    assert (flags["10"], flags["11"]) == (None, ["zhl"])
    assert tt.key_status(await _integ(ws))["zhl"]["count"] == 1


# ── the Settings API ─────────────────────────────────────────────────────────────────────────

async def _headers(ws, role) -> dict:
    async with SessionLocal() as s:
        u = User(tenant_id=ws["tenant_id"], email=f"{uuid.uuid4().hex[:6]}@x.test", name="x",
                 password_hash=hash_pw("password123"), role=role, status="active", token_version=0)
        s.add(u)
        await s.commit()
        return {"Authorization": f"Bearer {make_token(u.id, ws['tenant_id'], 0)}", "x-tenant-host": ws["host"]}


def _client():
    return AsyncClient(transport=TRANSPORT, base_url="http://testserver")


URL = "/api/v1/settings/integrations/fub/tracking-tags"


async def test_settings_are_leadership_only_and_start_empty():
    ws = await _workspace()
    member = await _headers(ws, "member")
    owner = await _headers(ws, "owner")
    async with _client() as c:
        assert (await c.get(URL, headers=member)).status_code == 403
        assert (await c.put(URL, json=_cfg(), headers=member)).status_code == 403
        r = await c.get(URL, headers=owner)
    assert r.status_code == 200
    d = r.json()
    assert d["enabled"] is False and d["connected"] is True
    assert [(t["key"], t["fub_tag"], t["status"]) for t in d["tags"]] == [("zhl", None, "not_set"),
                                                                           ("sympli_intro", None, "not_set")]


async def test_a_save_validates_clears_a_renamed_tag_and_audits_keys_only(fake):
    fake.users = [user(1)]
    fake.people = [_quiet(10, [A]), _quiet(11, [B])]
    ws = await _workspace(_cfg())
    await _sync(ws)
    assert await _flags(ws) == {"10": ["zhl"], "11": ["sympli_intro"]}
    h = await _headers(ws, "admin")
    async with _client() as c:
        r = await c.put(URL, json=_cfg(zhl=A, intro=A.upper()), headers=h)
        assert r.status_code == 422 and r.json()["detail"]["field"] == "sympli_intro"
        r = await c.put(URL, json={**_cfg(zhl="tag_c"), "team_lead_sources": ["Pond"]}, headers=h)
        assert r.status_code == 200
        d = {t["key"]: t for t in r.json()["tags"]}
        assert d["zhl"]["fub_tag"] == "tag_c" and d["zhl"]["ready"] is False and d["zhl"]["count"] is None
        assert d["sympli_intro"]["ready"] is True, "the unchanged tag keeps its people"
        r = await c.put(URL, json=_cfg(zhl="tag_c"), headers=h)          # the card sends no sources
        assert r.json()["team_lead_sources"] == ["Pond"], "a save from the card keeps the definition"
    assert await _flags(ws) == {"10": None, "11": ["sympli_intro"]}, "flags found under the old tag are gone"

    async with SessionLocal() as s:
        logs = (await s.execute(select(AuditLog).where(AuditLog.tenant_id == ws["tenant_id"],
                                                       AuditLog.action == "integration.tracking_tags_updated"))).scalars().all()
    assert logs and logs[0].category == "Integrations"
    assert logs[0].detail["changed"] == ["zhl"] and logs[0].detail["flags_cleared"] == 1
    assert all("tag_" not in json.dumps(l.detail) + (l.summary or "") for l in logs)

    fake.people = [_quiet(10, [A, "tag_c"]), _quiet(11, [B])]
    await _sync(ws)
    assert (await _flags(ws))["10"] == ["zhl"]
    assert tt.key_status(await _integ(ws))["zhl"]["ready"] is True


async def test_switching_off_forgets_every_flag():
    ws = await _workspace(_cfg())
    async with SessionLocal() as s:
        s.add(Lead(tenant_id=ws["tenant_id"], business_id=ws["business_id"], source="fub", external_id="9",
                   tracking_tags=["zhl", "sympli_intro"], tracking_tags_at=dt.datetime.now(dt.timezone.utc)))
        await s.commit()
    async with _client() as c:
        r = await c.put(URL, json=_cfg(enabled=False), headers=await _headers(ws, "owner"))
    assert r.status_code == 200 and {t["status"] for t in r.json()["tags"]} == {"off"}
    assert await _flags(ws) == {"9": None}


async def test_a_save_without_follow_up_boss_says_to_connect_it():
    ws = await _workspace(fub_connected=False)
    h = await _headers(ws, "owner")
    async with _client() as c:
        assert (await c.get(URL, headers=h)).json()["connected"] is False
        r = await c.put(URL, json=_cfg(), headers=h)
    assert r.status_code == 409 and "Connect Follow Up Boss" in r.json()["detail"]
