import re

from pydantic_settings import BaseSettings, SettingsConfigDict


def _normalize_async(url: str) -> str:
    """Coerce a plain Postgres URL to the asyncpg driver for the async engine.

    Railway's Postgres plugin exposes DATABASE_URL as `postgresql://...`, which
    SQLAlchemy's async engine rejects ("asyncio extension requires an async
    driver"). SQLite / already-qualified URLs pass through unchanged.
    """
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+asyncpg://" + url[len("postgresql://"):]
    return url


def _normalize_sync(url: str) -> str:
    """Coerce the same URL to a sync driver (psycopg) for Alembic."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url.replace("+asyncpg", "+psycopg").replace("+aiosqlite", "")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Default to a local SQLite file so the app runs with zero infra in dev.
    # In prod set DATABASE_URL to postgresql+asyncpg://...
    DATABASE_URL: str = "sqlite+aiosqlite:///./command_center.db"
    APP_SECRET: str = "dev-insecure-secret-change-me-please-0123456789abcdef"
    # A valid dev Fernet key (32 url-safe base64 bytes). Override in prod.
    FERNET_KEY: str = "ioZZk-alzy9XSx8YtiFHOJyUldLmcz4SkPKrWwIR4xE="
    ENV: str = "development"
    # Interactive API docs (/docs, /redoc) and the schema behind them (/openapi.json). Unset = on
    # for local development and OFF wherever the app is deployed (the same rule as
    # startup_checks.is_deployed). Set true/false to force either way.
    API_DOCS_ENABLED: bool | None = None
    # 5173 = vite dev, 4173 = vite preview. The preview serves the PRODUCTION build, which is
    # where UI work actually gets verified, so leaving it out meant every such check died on a
    # CORS preflight before showing anything.
    ALLOWED_ORIGINS: str = ("http://localhost:5173,http://127.0.0.1:5173,"
                            "http://localhost:5174,http://127.0.0.1:5174,"
                            "http://localhost:5175,http://127.0.0.1:5175,"
                            "http://localhost:4173,http://127.0.0.1:4173,"
                            "http://localhost:4174,http://127.0.0.1:4174,"
                            "http://localhost:4175,http://127.0.0.1:4175")

    # QuickBooks
    QBO_CLIENT_ID: str = ""
    QBO_CLIENT_SECRET: str = ""
    QBO_ENV: str = "production"
    QBO_REDIRECT_URI: str = "http://localhost:8000/api/v1/integrations/qbo/callback"
    # Where a human lands when NO WORKSPACE is known -- not where workspaces live. Exactly two
    # readers: a Google sign-in that fails before its state names a tenant (auth.google_callback)
    # and tenant_app_url's last resort for a tenant with no domain row. Every link that belongs
    # to a workspace, the QuickBooks return included, is built from that workspace's own domain.
    # In production it belongs on the app.PLATFORM_DOMAIN workspace finder.
    APP_PUBLIC_URL: str = "http://localhost:5173"
    # Base for QuickBooks Online transaction deep links (Books "open in QuickBooks").
    # Opens in the user's active QBO company; the route is derived from the txn type.
    QBO_APP_BASE: str = "https://app.qbo.intuit.com/app"

    # Google sign-in: ONE Google app, Axcion's, which every workspace signs in through -- see
    # services/google_auth for why it is not a per-workspace client. Platform configuration like
    # the Anthropic key, set on the API service; unset means no Google button anywhere. The
    # callback is infrastructure (one API host, one path) and must be registered verbatim under the
    # app's Authorised redirect URIs in Google Cloud.
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/google/callback"

    # Sisu (real estate production — team-wide clients feed, Basic auth).
    # The CREDENTIALS are per tenant, on the integration row — never here: a process-wide
    # username/token meant every tenant synced the first tenant's team. What remains is the
    # non-secret default API base (a tenant's integration config can override it).
    SISU_BASE_URL: str = "https://api.sisu.co/api"
    SISU_EXTERNAL_SERVICE: str = "fub"
    # Deep-link template for a Sisu transaction (audit drawer). {id} = client_id.
    # CONFIRM against the live Sisu app URL and adjust if needed.
    SISU_TXN_URL: str = "https://app.sisu.co/transactions/{id}"
    # A source is "stale" if not synced within this many minutes (freshness tint).
    STALE_AFTER_MINUTES: int = 180
    SISU_MAX_PAGES: int = 0            # 0 = pull all pages; >0 caps for faster syncs
    # "Current" window for pending pipeline + active listings. Sisu holds ~20yrs
    # of history; a deal under contract or a listing older than this is stale
    # data, not live pipeline. Tune against Sisu's own current counts.
    SISU_CURRENT_WINDOW_DAYS: int = 180
    # Follow Up Boss (lead-source layer — Basic auth: key as username). Key is per tenant,
    # on the integration row, for the same reason as Sisu above.
    FUB_API_BASE: str = "https://api.followupboss.com/v1"
    # How often Needs You Today is refreshed from FUB between full syncs: new leads, contacts and
    # open tasks only (services/fub_sync.quick_refresh). Tuning, not configuration.
    FUB_FOLLOWUPS_INTERVAL_MINUTES: int = 5
    # How much of the whole CRM one full sync backfills, in pages of 100 people. The walk resumes
    # where it stopped, so a large account fills in over a few runs instead of holding one open.
    # Measured on the first live account: 1,300 pages in 252 s, so 300 is about a minute a run and
    # its 130,000 people are walked in five.
    FUB_BACKFILL_PAGES_PER_RUN: int = 300
    # Lead-source reporting (docs/specs/ulrg-reporting-dashboard-port.md, phase 2). Activity is read
    # per person, and only for people inside an active lead-source group -- never the whole CRM, and
    # never on the quick tick. Four FUB calls a person, so 120 people is about 480 requests, inside a
    # full sync's budget at FUB's 125 per 10 seconds. A backlog drains over a few runs.
    FUB_ACTIVITY_PEOPLE_PER_RUN: int = 120
    # The scoped lead-source ingestion (services/fub_sync._lead_sources): pages of 100 people a run,
    # across every variant of every active group. A source with a few thousand people since its
    # program start is a few dozen pages, so its first backfill finishes in one run; the budget only
    # spreads a long history over several.
    FUB_LEAD_SOURCE_PAGES_PER_RUN: int = 100
    # Sisu, for the same people: contact lookups (/v1/contact/external) and the commission lines of
    # their closed deals (commission-info + edit-client), each bounded per run.
    SISU_CONTACT_LOOKUPS_PER_RUN: int = 150
    SISU_COMMISSION_READS_PER_RUN: int = 150

    # Sunburst, Sisu's coaching product. Facts about Sisu, the same for every workspace, so they are
    # platform settings rather than anything a customer configures. The HOST is swappable because
    # Sisu ships to next.sisu.co first -- on a different database -- and only then to app.sisu.co.
    SUNBURST_HOST: str = "https://app.sisu.co"
    # Sisu's link that carries a question (/app/sb/ask?input=...&autosend=...&view=...). Live on
    # app.sisu.co since 2026-09-17, so it is on by default. The switch stays because a host without
    # it must not be sent prompts it cannot read: turn it off if SUNBURST_HOST points somewhere that
    # does not have the link, or if Sisu ever takes it back.
    SUNBURST_ASK_LINKS: bool = True

    # worker
    SYNC_INTERVAL_MINUTES: int = 30
    # Hard cap on ONE tenant's sync inside the sync tick. A tenant whose sync hangs — an external
    # API call with no timeout, say — must not block the tick: the tick has max_instances=1, so a
    # hung run never finishes and every later 30-min sync is skipped forever (prod incident 2026-10-10:
    # the Sisu scorecard froze for ~2.5 days this way). asyncio.wait_for turns a hang into a caught
    # TimeoutError, the tenant is skipped, and the tick still completes.
    # It must sit ABOVE the slowest tenant's LEGITIMATE sync, or it cancels real work. It was 600s,
    # and Spring B's full sync is ~12-13 min (15 integrations, run serially; Stripe legacy alone is up
    # to ~220s): its LAST integration — the Forum's own GHL sync — started ~533s in and was cancelled
    # ~67s later on 4 of 6 cycles, starving the Forum tab. 25 min keeps ~2x headroom, stays under the
    # 30-min interval, and still turns an infinite hang into a skipped tenant.
    SYNC_TENANT_TIMEOUT_SECONDS: int = 1500
    # SkySlope (read-only transaction source). The Client ID and Secret identify THIS APPLICATION to
    # SkySlope and are shared by every workspace; each workspace brings its own Access Key. UNSET
    # MEANS THE SOURCE DOES NOT EXIST HERE: the card is hidden and connecting is refused. That is on
    # purpose, because the licence names one application and the card names a vendor -- deploying
    # this code must offer nothing to anybody until those credentials are deliberately set.
    SKYSLOPE_CLIENT_ID: str = ""
    SKYSLOPE_CLIENT_SECRET: str = ""
    # Production. Staging and the integration environment are api-staging / api-integ on the same
    # domain, and which one holds a test account is SkySlope's answer to give.
    SKYSLOPE_BASE_URL: str = "https://api.skyslope.com"
    # §3(n) of SkySlope's API terms bars processes that run while nobody is logged in, so polling is
    # off until SkySlope approves it in writing. Off means "only when a signed-in admin asks", and
    # the gate is services/sync_policy.py rather than the job alone: `tick` calls run_all, which
    # used to sync every connected source whatever any flag said. See SKYSLOPE-SPEC.md §5.
    SKYSLOPE_SCHEDULED_SYNC: bool = False
    SKYSLOPE_SYNC_INTERVAL_MINUTES: int = 30

    # Run the background scheduler (syncs + the AI Employees dispatch/execute jobs) INSIDE the
    # API process instead of a separate `python -m app.worker` service. For single-service
    # deployments that don't run a dedicated worker. Keep the API to ONE process when on
    # (the run picker also uses SELECT … FOR UPDATE SKIP LOCKED on Postgres as a backstop).
    RUN_WORKER_IN_API: bool = False

    # GHL location timezone — GHL stores UTC but records/displays the location's local
    # date, so GHL transaction dates (createdAt/fulfilledAt) resolve here.
    BILLING_TIMEZONE: str = "America/Denver"
    # How often the recruiting rules re-evaluate. Five minutes because the queue is what a
    # person is looking at: a reply that lands at 9:05 should clear its item before they
    # next glance at the list, not at the next half-hourly sync.
    RECRUITING_QUEUE_INTERVAL_MINUTES: int = 5
    # Gate 1 of 4 (§5.2). OFF, and an unset env var means this default IS the live configuration
    # -- so the deployment ships unable to send until somebody decides otherwise, in writing, in
    # Railway. The other three gates are per workspace, per seat, and not-frozen.
    RECRUITING_WRITEBACK_ENABLED: bool = False
    # How often the outbox retries what it queued. One minute because the thing waiting is a
    # person who pressed Send and was told "queued, will retry".
    RECRUITING_OUTBOX_INTERVAL_MINUTES: int = 1
    # The conversations poll. Five minutes is §5.6's costing: about 1 + N(changed) + 3 requests
    # per run, comfortably inside HighLevel's 100-per-10-seconds.
    RECRUITING_ACTIVITY_INTERVAL_MINUTES: int = 5
    # Legacy Stripe ACCOUNT timezone — Stripe renders charge dates in the account's tz
    # (Connor's is UTC), so legacy-Stripe `created` resolves here. Matching each source
    # to its own system's tz makes the dashboard agree with both AND lines the two copies
    # of a charge onto the same day so the dedupe collapses them.
    STRIPE_TIMEZONE: str = "UTC"

    # Dashboard assistant (Claude). Set ANTHROPIC_API_KEY to enable the "Ask" panel;
    # the key stays server-side and is never sent to the browser. Model + budget are
    # overridable without a code change.
    ANTHROPIC_API_KEY: str = ""
    ASSISTANT_MODEL: str = "claude-sonnet-5"
    ASSISTANT_MAX_TOKENS: int = 2048

    # Books scan — Pass 3 (Claude categorization of the ambiguous remainder). Reuses
    # ANTHROPIC_API_KEY but is OFF by default: flip BOOKS_SCAN_CLAUDE_ENABLED on only after
    # watching a week of live batches in the logs (SPEC Part 10 Step 4). BOOKS_SCAN_MODEL
    # falls back to ASSISTANT_MODEL when blank. Claude NEVER posts to QuickBooks.
    BOOKS_SCAN_CLAUDE_ENABLED: bool = False
    BOOKS_SCAN_MODEL: str = ""
    BOOKS_SCAN_BATCH: int = 20
    BOOKS_SCAN_MAX_TOKENS: int = 4096
    BOOKS_CONF_THRESHOLD: float = 0.9
    BOOKS_WRITEBACK_ENABLED: bool = False

    # Payables · payment runs (SPEC-payables §4.3, §4.4).
    # How long a line is held after its vendor's banking changed. The window is the control:
    # vendor-impersonation fraud works by changing the account and invoicing immediately, so a
    # payment that waits a day is a payment somebody had a chance to notice.
    PAYABLES_BANK_COOLDOWN_HOURS: int = 24
    # Whether the person who approved a bill may also release the run that pays it.
    # DEFAULT FALSE ON PURPOSE. An unset env var IS live configuration, so the default is what
    # every future workspace gets silently — and the safe posture is the one that requires two
    # people. Connor approves and releases both, so this workspace sets it true in Railway; when
    # it is on, every self-release is audited by name rather than passing quietly.
    PAYABLES_ALLOW_SELF_RELEASE: bool = False

    # Axcion Binder — document-driven entity-compliance engine (SPEC-binder-module Part 15).
    # Extraction reuses ANTHROPIC_API_KEY; BINDER_EXTRACT_MODEL falls back to ASSISTANT_MODEL
    # when blank. The extraction pipeline only ever proposes obligations — a human confirms
    # each before it is tracked. RULE_STALE_MONTHS drives the admin "stale rules" view (BOI's
    # 2024-2025 turbulence is why rules carry last_verified). Storage/email/ingest are later
    # steps; the keys are declared now so the module's config surface is stable.
    BINDER_EXTRACT_MODEL: str = ""            # default: falls back to ASSISTANT_MODEL
    BINDER_INGEST_EMAIL_DOMAIN: str = ""      # for binder@{slug}.axcion.io (Part 3)
    BINDER_STORAGE_BUCKET: str = ""           # filesystem base (dev) / Railway volume path (Part 2)
    BINDER_REMINDER_DIGEST: str = "daily"     # daily | weekly (Part 9)
    BINDER_RULE_STALE_MONTHS: int = 12
    # Cloudflare R2 (S3-compatible) object storage for binder documents. When all four are set,
    # blobs live in R2 (durable, shared across the api + worker, survives redeploys) instead of
    # the local filesystem. Unset -> filesystem fallback (local dev + tests).
    R2_ACCOUNT_ID: str = ""
    R2_BUCKET: str = ""
    R2_ACCESS_KEY_ID: str = ""
    R2_SECRET_ACCESS_KEY: str = ""
    # Lesson videos. A dedicated S3-compatible bucket (a Railway bucket, or any other) wins when
    # all four VIDEO_S3_* values are set, so a classroom of multi-gigabyte files does not have to
    # share the binder's bucket. Otherwise videos use the R2 settings above — the object storage
    # the app already runs on. With neither, uploads land on the local filesystem, which is the
    # dev and test path and is not durable across a deploy.
    VIDEO_S3_ENDPOINT: str = ""
    VIDEO_S3_BUCKET: str = ""
    VIDEO_S3_ACCESS_KEY_ID: str = ""
    VIDEO_S3_SECRET_ACCESS_KEY: str = ""
    VIDEO_S3_REGION: str = "auto"
    # path | virtual. Railway's `bucket credentials` reports which one that bucket uses.
    VIDEO_S3_URL_STYLE: str = "path"
    VIDEO_STORAGE_DIR: str = ""              # filesystem base when no bucket is configured
    VIDEO_MAX_BYTES: int = 2_147_483_648     # 2 GiB. A single direct-to-bucket upload stays under
                                             # S3's 5 GiB PUT limit; larger files use multipart.
    VIDEO_PART_BYTES: int = 16_777_216       # multipart part size. Above this, uploads are resumable.
    VIDEO_URL_TTL_SECONDS: int = 14_400      # signed playback URL lifetime (4 hours)
    # Shared secret the inbound-email webhook must present (X-Ingest-Secret). Empty = the
    # forwarding-address channel is DISABLED (the endpoint 404s). The email provider's
    # inbound-parse routing to the webhook is external infra to configure separately.
    BINDER_INGEST_SECRET: str = ""
    # The same idea for Payables, and deliberately a SEPARATE secret rather than a reuse of the
    # one above. They are different channels carrying different things to different audiences: a
    # supplier invoice forwarded by whoever happens to bill you, and the legal record of the
    # entities. Sharing a secret means rotating one forces the other, and a leak of either opens
    # both. Empty = the payables forwarding address is DISABLED (the endpoint 404s).
    PAYABLES_INGEST_SECRET: str = ""
    # The mail domain the forwarding address is BUILT from, for display: the address a workspace
    # forwards to is {local}@{slug}.{this}. Empty falls back to PLATFORM_DOMAIN, which is what it
    # would have been hardwired to anyway. It is separate because receiving mail needs MX records
    # and an inbound-parse route at a provider, and that is rarely the same host the app is
    # served from -- showing somebody an address on a domain with no MX is showing them an
    # address that silently swallows every invoice they forward to it.
    PAYABLES_INGEST_DOMAIN: str = ""

    # AI Employees — agentic employees (v1 archetype: Social Media Manager). OFF by default:
    # AI_EMPLOYEES_ENABLED guards the routers, the two worker jobs, and the rail item.
    # Writeback (measure→GHL) needs BOTH AI_EMPLOYEES_WRITEBACK_ENABLED and the per-employee
    # writeback_enabled flag (the Books pattern) — v1 ships approve+export, so the GHL write
    # path stays off. AI_EMPLOYEES_MODEL falls back to ASSISTANT_MODEL when blank. The monthly
    # per-tenant token budget (in+out) hard-stops scheduled runs (→ skipped_budget); 0 = unlimited.
    AI_EMPLOYEES_ENABLED: bool = False
    AI_EMPLOYEES_WRITEBACK_ENABLED: bool = False
    AI_EMPLOYEES_MODEL: str = ""
    AI_EMPLOYEES_MAX_TOKENS: int = 4096
    AI_EMPLOYEES_TOKEN_BUDGET: int = 2_000_000

    # ── Recall.ai call recording. Empty API key = the whole feature is inert, which is the
    # right default: no key, no bots, no spend, no consent exposure.
    RECALL_API_KEY: str = ""
    RECALL_REGION: str = "us-west-2"
    # Attendees SEE the bot's name - it is the first disclosure surface, so it has to say that the
    # call is being recorded. {team} is the workspace's name (or tenant.config.recall_team_name).
    # A configured name that does not mention recording gets "Recording - " put in front of it
    # (recall.bot_display_name), so an older value set on Railway cannot hide the disclosure.
    RECALL_BOT_NAME: str = "Recording - {team} Notetaker"
    # Posted to the meeting chat by the bot the moment it joins (Recall's chat.on_bot_join).
    # {team} as above; {contact} is RECALL_OBJECTION_CONTACT, or "the host" when that is empty.
    RECALL_JOIN_MESSAGE: str = (
        "Notice: this call is being recorded and transcribed by {team}'s notetaker (Recall.ai) "
        "so the team can review it. If you do not consent to being recorded, say so now or reply "
        "in this chat, and the host will remove the notetaker. To have a recording or transcript "
        "deleted afterwards, contact {contact}.")
    RECALL_OBJECTION_CONTACT: str = ""         # e.g. an email address; empty = "the host"
    RECALL_LEAD_MINUTES: int = 5              # how early the bot joins
    RECALL_TICK_MINUTES: int = 5              # scheduler cadence; also sets the lookahead window
    RECALL_WEBHOOK_SECRET: str = ""           # shared secret on the status-change callback
    RECALL_URL_OVERRIDES: str = ""            # "vanity.com/zoom=https://real,..." for redirect links
    RECALL_ADOPT_LOOKBACK_DAYS: int = 14      # link bots created outside the app to PAST calls too
    RECALL_ADOPT_LOOKAHEAD_DAYS: int = 30     # ...and to calls further out than the scheduling window
    # Transcripts are STORED (Connor, 2026-08-19) so the corpus can be searched and analysed.
    # Retention is a deliberate policy, not an oversight - one year, enforced by a purge job.
    RECALL_TRANSCRIPT_RETAIN_DAYS: int = 365
    RECALL_TRANSCRIPT_BATCH: int = 25         # per tick, so a backlog never stalls the worker
    # Chapters (topic segmentation for the review player). Reuses ANTHROPIC_API_KEY and is a
    # no-op without it. Haiku by default: chaptering is a well-bounded task and this runs once
    # per call, so the cheaper model is the right one — set to "" to fall back to
    # ASSISTANT_MODEL, or name any model to override.
    RECALL_CHAPTER_MODEL: str = "claude-haiku-4-5-20251001"
    RECALL_CHAPTER_BATCH: int = 15            # per tick; one model call each

    # ── Email (Resend). Empty key = no send, and every endpoint still returns its link, so
    # onboarding degrades to today's copy-paste flow rather than breaking. Must be set on BOTH
    # the api and worker services — the worker is what sends Binder digests, so a key on api
    # alone leaves those silently logging.
    RESEND_API_KEY: str = ""
    # Must be an address on a domain VERIFIED IN RESEND. A domain that merely exists at the
    # registrar is not verified, and the send fails 403 "not authorized for this domain" —
    # which reads as a key problem and is not one.
    MAIL_FROM: str = "Axcion <hello@mail.axcion.io>"
    # A sending subdomain does not RECEIVE mail, and a password reset deliberately sets no
    # reply-to (a reply about your own password should not go to whichever admin clicked the
    # button). Without this, those replies bounce off a mailbox that was never created. An
    # invite still overrides it with the inviter's own address.
    MAIL_REPLY_TO: str = ""

    # The platform's own domain. Tenants live at {slug}.PLATFORM_DOMAIN unless they bring a
    # custom domain (a `domain` row). Drives tenant-host resolution, the CORS origin regex,
    # and the invite links provisioning hands out — so it is set in ONE place, not three.
    #
    # A DEFAULT HERE IS LIVE CONFIGURATION, not a fallback, whenever the variable is unset —
    # which it was for the whole life of acumyn.io. `origin_regex` is built from this, so
    # renaming it ahead of the hosts CORS-refuses every workspace's browser from its own API.
    # Tenant resolution would survive on the `domain` rows; CORS does not. It is set explicitly
    # on the api service now, at the Phase 9 cutover, and this default follows it.
    # test_tenancy.py ties this to the Caddy host defaults and to AXCION_SITE.
    PLATFORM_DOMAIN: str = "axcion.io"
    # What the PLATFORM calls itself, in the API title and as the default product name for a
    # tenant that has not set its own. Not a customer's name.
    PRODUCT_NAME: str = "Command Center"

    DEV_TENANT_SLUG: str = "springb"
    # When a request Host matches no `domain` row, resolve to DEV_TENANT_SLUG. Safe only
    # while there is exactly ONE tenant — with two, an unrecognized host would silently
    # serve the wrong customer's data. resolve_tenant enforces that: the fallback refuses
    # the moment a second tenant exists, whatever this flag says.
    SINGLE_TENANT_FALLBACK: bool = True

    # Seed representative ULRG operational data (fake transactions/agents/leads) in app.seed.
    # OFF by default: set SEED_SAMPLE_OPS=true for a local demo. Never honoured on a deployment
    # (see seed_sample_ops), so fake agents and leads cannot land next to a live Sisu sync.
    SEED_SAMPLE_OPS: bool = False

    # Zoom Server-to-Server OAuth for session attendance. The app is "Axcion Attendance Sync".
    # Empty in dev; production sets these on the API service.
    ZOOM_ACCOUNT_ID: str = ""
    ZOOM_CLIENT_ID: str = ""
    ZOOM_CLIENT_SECRET: str = ""

    # ── Meta Ads (SPEC-ads-module.md Part 6.7). Reporting only - the System User token lives
    # Fernet-encrypted on the Integration row, never here and never in a browser.
    #
    # The version is pinned in ONE place. Expired Marketing API versions do not error: Meta
    # silently executes the call as a later version, so the failure mode is a number that changed
    # rather than an exception anybody notices. Graph and Marketing run separate clocks for the
    # same version number - v24.0 dies on the Marketing clock 2026-10-06 and lives on the Graph
    # clock to 2028.
    META_GRAPH_VERSION: str = "v26.0"
    ADS_REFRESH_DAYS: int = 7          # rolling restatement window; Meta revises recent days
    # Ads get their OWN cadence, slower than SYNC_INTERVAL_MINUTES. Ad-level insights cost one
    # page per hundred rows and the row count is ads x days - measured at 471 ads over a 7-day
    # window, that is ~33 requests a run before anything else. On Meta's development access tier
    # (~100 calls/hour) a half-hourly sync cannot fit and never completes. Spend the budget on
    # one sync that finishes rather than four that die partway.
    # How far back the FIRST sync reaches. Routine syncs restate ADS_REFRESH_DAYS; an account
    # that has never synced has nothing to restate and everything to establish. Measured on the
    # live account, 7 days showed $112 of spend and 30 showed $39,031 - starting from today would
    # have produced a tab that looked like the ads had done nothing.
    ADS_BACKFILL_DAYS: int = 90
    ADS_SYNC_INTERVAL_MINUTES: int = 180
    # A hard ceiling on requests per sync. _paginate restarts its walk from page one whenever
    # Meta refuses a page size (its cursors encode the size they were minted with), so a cascade
    # of halvings re-fetches every prior page: 5 pages becomes 10 becomes 19. Against a ~100
    # call/hour tier that can consume the whole allowance inside one run and leave nothing for
    # the next. Stopping at a known number beats discovering the number from a throttle.
    ADS_MAX_CALLS_PER_SYNC: int = 60
    ADS_BACKFILL_MONTHS: int = 13      # matches Meta's unique-metric retention
    ADS_MAX_CREATIVE_HOPS: int = 40
    # How long creative detail (headline, body, thumbnail, url_tags) may go unrefreshed. One
    # request per ad, so this number is the difference between a few dozen calls a week and a
    # few thousand. Ads change rarely; the quota they share does not.
    ADS_CREATIVE_TTL_DAYS: int = 7
    # The ads THE TAB SHOWS need a much shorter cycle than the ones behind it. Meta thumbnail URLs
    # are signed and short-lived (SPEC 3.9), so a week-old URL renders as a broken image - which
    # reads as a fault in this dashboard rather than an expiry upstream. The tab shows the ads
    # with the most spend in the window on screen, so the ads with the most RECENT spend get
    # refreshed daily and everything else keeps the long TTL.
    # Phase 5's R2 cache retires this whole problem; until then it is the cheapest fix that works.
    ADS_CREATIVE_HOT_COUNT: int = 40        # >= the creatives limit AdsView asks for (a test reads it)
    ADS_CREATIVE_HOT_TTL_HOURS: int = 20    # under a day, so every day's first sync re-signs them
    ADS_CREATIVE_RECENT_DAYS: int = 30      # "recent" for that ranking: covers month to date
    ADS_BUC_BACKOFF_PCT: int = 70
    # Funnel and attribution.
    #
    # 90 is the spec's default and it is currently UNVALIDATED for any live tenant: Phase 0 could
    # not measure the real lag because no registration carried a date. Re-measure with ads_probe
    # once dated registrations have accumulated; if the p90 exceeds this, either the window widens
    # or genuine closes go uncredited, and that is a decision rather than a default.
    ADS_ATTRIBUTION_WINDOW_DAYS: int = 90
    ADS_COHORT_MIN_MATURITY: float = 0.5   # below this a cohort renders "too early to read"
    ADS_CURVE_MIN_COHORTS: int = 6         # fewer complete cohorts -> no curve, no projection

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def origin_regex(self) -> str:
        """Every https origin under the platform domain, at any subdomain depth.

        This is what makes provisioning zero-ops: a tenant at {slug}.PLATFORM_DOMAIN passes
        CORS the moment it exists, with no env edit and no redeploy. Anchored at both ends
        and with a literal-dot suffix so `notaxcion.io` and `axcion.io.evil.com` do not
        match. Tenants on their own custom domain are still added to ALLOWED_ORIGINS.
        """
        platform = r"https://([A-Za-z0-9-]+\.)*" + re.escape(self.PLATFORM_DOMAIN)
        if self._deployed:
            return platform
        # DEV ONLY, and gated rather than appended unconditionally. The intranet sends
        # `X-Tenant-Host: window.location.hostname` with no override, so the only way to browse a
        # real tenant locally is at `<slug>.localhost:<port>` -- which is why the vite configs
        # already allow `.localhost` hosts. Without this the browser gets through the host check
        # and then dies on a CORS preflight, so the connected states could not be seen at all
        # locally, only the demo fallback.
        #
        # `localhost` must be the LAST label: `([A-Za-z0-9-]+\.)*localhost` requires a dot after
        # every preceding segment and Starlette fullmatches, so `http://localhost.evil.com` and
        # `http://notlocalhost:4173` are both refused. There is a test enumerating those.
        return platform + r"|http://([A-Za-z0-9-]+\.)*localhost(:\d{1,5})?"

    @property
    def _deployed(self) -> bool:
        """Mirrors startup_checks.is_deployed(). Inlined because that module imports `settings`
        from here, and the rule is short enough that duplicating it beats a circular import."""
        return (not self.is_sqlite) or self.ENV.strip().lower() in {"production", "prod", "staging"}

    @property
    def seed_sample_ops(self) -> bool:
        """SEED_SAMPLE_OPS, but never where the app is deployed."""
        return bool(self.SEED_SAMPLE_OPS) and not self._deployed

    @property
    def api_docs_enabled(self) -> bool:
        if self.API_DOCS_ENABLED is not None:
            return self.API_DOCS_ENABLED
        return not self._deployed

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def async_database_url(self) -> str:
        return _normalize_async(self.DATABASE_URL)

    @property
    def sync_database_url(self) -> str:
        return _normalize_sync(self.DATABASE_URL)


settings = Settings()
