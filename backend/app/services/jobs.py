"""The scheduler's jobs as the operator console describes them, and the heartbeat each one writes.

Without a heartbeat the System view's only evidence that the worker runs would be the newest sync
run, and that cannot tell a stopped scheduler from a fleet with nothing connected. Each scheduled job
is wrapped in `heartbeat()` when it is registered (worker.build_scheduler), which records when it
last started, last finished cleanly and last failed. Calling a job directly, as the tests do, writes
nothing.
"""
from __future__ import annotations

import datetime as dt
import functools
import time

from sqlalchemy.exc import IntegrityError

from ..config import settings
from ..db import SessionLocal
from ..models import JobHeartbeat

DAY = 24 * 60


def catalog() -> list[dict]:
    """Every job build_scheduler registers: what it does, how often, and whether this environment
    runs it at all."""
    recall = bool(settings.RECALL_API_KEY)
    ai = bool(settings.AI_EMPLOYEES_ENABLED)
    return [
        {"job": "tick", "what": "Syncs every connected source", "every_minutes": settings.SYNC_INTERVAL_MINUTES, "enabled": True},
        {"job": "fub_followups_tick", "what": "Refreshes follow-ups from Follow Up Boss", "every_minutes": settings.FUB_FOLLOWUPS_INTERVAL_MINUTES, "enabled": True},
        {"job": "skyslope_tick", "what": "Pulls listings and sales for workspaces with SkySlope connected",
         "every_minutes": settings.SKYSLOPE_SYNC_INTERVAL_MINUTES, "enabled": bool(settings.SKYSLOPE_SCHEDULED_SYNC)},
        {"job": "recruiting_queue_tick", "what": "Rebuilds the recruiting Do-next queue",
         "every_minutes": settings.RECRUITING_QUEUE_INTERVAL_MINUTES, "enabled": True},
        # `enabled` means "this job runs", not "sending is on". The tick runs either way: with
        # write-back off there is nothing queued to retry, and the retention purge still has a
        # year of dry-run request bodies to age out. Tying it to the write-back flag showed the
        # operator console a job as disabled while it ran every minute.
        {"job": "recruiting_activity_tick",
         "what": "Reads replies, calls and appointment statuses back from GHL",
         "every_minutes": settings.RECRUITING_ACTIVITY_INTERVAL_MINUTES, "enabled": True},
        {"job": "recruiting_outbox_tick",
         "what": "Retries queued recruiting writes and purges old request bodies",
         "every_minutes": settings.RECRUITING_OUTBOX_INTERVAL_MINUTES, "enabled": True},
        {"job": "payables_match_tick",
         "what": "Matches paid bills to the bank transactions that settled them",
         "every_minutes": 30, "enabled": True},
        {"job": "roster_tick", "what": "Refreshes Sisu agent offices", "every_minutes": DAY, "enabled": True},
        {"job": "scorecard_tick", "what": "Resolves scorecard metrics", "every_minutes": settings.SYNC_INTERVAL_MINUTES, "enabled": True},
        {"job": "ads_funnel_tick", "what": "Attributes registrations to ads", "every_minutes": DAY, "enabled": True},
        {"job": "ads_autopilot_tick", "what": "Applies ad Kill and Scale where autopilot is on", "every_minutes": DAY, "enabled": True},
        {"job": "ads_digest_tick", "what": "Writes the morning ads digest and emails it", "every_minutes": DAY, "enabled": True},
        {"job": "ads_readout_tick", "what": "Writes the Forum weekly ads read-out and emails it, only where switched on",
         "every_minutes": 7 * DAY, "enabled": True},
        {"job": "zoom_attendance_tick", "what": "Syncs Zoom session attendance",
         "every_minutes": DAY, "enabled": bool(settings.ZOOM_ACCOUNT_ID and settings.ZOOM_CLIENT_ID and settings.ZOOM_CLIENT_SECRET)},
        {"job": "marketing_delivery_tick", "what": "Delivers marketing requests", "every_minutes": 1, "enabled": True},
        {"job": "lead_source_digest_tick", "what": "Sends the weekly lead-source coaching digests", "every_minutes": 5, "enabled": True},
        {"job": "recall_tick", "what": "Books call-recording bots", "every_minutes": settings.RECALL_TICK_MINUTES, "enabled": recall},
        {"job": "transcript_tick", "what": "Stores call transcripts and purges expired ones", "every_minutes": 15, "enabled": recall},
        {"job": "ai_dispatch", "what": "Queues AI employee runs", "every_minutes": 1, "enabled": ai},
        {"job": "ai_execute", "what": "Runs queued AI employee work", "every_minutes": 0.25, "enabled": ai},
        {"job": "platform_audit_prune", "what": "Deletes operator audit entries past retention", "every_minutes": 30 * DAY, "enabled": True},
        {"job": "platform_billing_reconcile", "what": "Corrects the Stripe mirror from Stripe", "every_minutes": 60, "enabled": True},
        {"job": "expire_support_access", "what": "Disables support accounts past their end", "every_minutes": 5, "enabled": True},
    ]


def _aware(d: dt.datetime | None) -> dt.datetime | None:
    if d is None:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def state_of(entry: dict, row: JobHeartbeat | None, now: dt.datetime) -> str:
    """ok | late | check | never | idle, for one job.

    `idle` is a job this environment does not run, or a daily-or-slower job that has not come due
    since heartbeats began. `never` is a frequent job that should have reported and has not. `check`
    is a job whose latest run failed. `late` is one that has not started within twice its cadence.
    """
    if not entry["enabled"]:
        return "idle"
    if row is None or row.last_started_at is None:
        return "idle" if entry["every_minutes"] >= DAY else "never"
    failed, ok = _aware(row.last_failed_at), _aware(row.last_ok_at)
    if failed and (ok is None or failed > ok):
        return "check"
    if now - _aware(row.last_started_at) > dt.timedelta(minutes=2 * max(entry["every_minutes"], 1)):
        return "late"
    return "ok"


async def _beat(job: str, **fields) -> None:
    """Upsert one job's heartbeat. Never raises: a heartbeat that could not be written must not
    stop the job it describes."""
    try:
        async with SessionLocal() as s:
            row = await s.get(JobHeartbeat, job)
            if row is None:
                row = JobHeartbeat(job=job)
                s.add(row)
            for key, value in fields.items():
                setattr(row, key, value)
            try:
                await s.commit()
            except IntegrityError:                 # another process inserted the row first
                await s.rollback()
    except Exception as e:  # noqa: BLE001
        print(f"[heartbeat] {job}: {type(e).__name__}: {e}", flush=True)


def heartbeat(fn, name: str | None = None):
    job = name or fn.__name__

    @functools.wraps(fn)
    async def run(*args, **kwargs):
        started = time.monotonic()
        await _beat(job, last_started_at=dt.datetime.now(dt.timezone.utc))
        try:
            result = await fn(*args, **kwargs)
        except Exception as e:
            await _beat(job, last_failed_at=dt.datetime.now(dt.timezone.utc),
                        last_error=f"{type(e).__name__}: {e}"[:1000],
                        last_seconds=round(time.monotonic() - started, 1))
            raise
        await _beat(job, last_ok_at=dt.datetime.now(dt.timezone.utc),
                    last_seconds=round(time.monotonic() - started, 1))
        return result
    return run
