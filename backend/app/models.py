from __future__ import annotations

import uuid
from datetime import datetime, date, timezone
from decimal import Decimal

from sqlalchemy import (
    String, Text, ForeignKey, Numeric, Integer, SmallInteger, BigInteger,
    Boolean, DateTime, Date, Float, CheckConstraint, UniqueConstraint, Index, func, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .dbtypes import GUID, JSONType


class Base(DeclarativeBase):
    pass


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


class Tenant(Base):
    __tablename__ = "tenant"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    # active | suspended. A column rather than config because login and every live session
    # read it on the hot path, and because "which tenants are suspended" is a question the
    # operator surface asks directly.
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    # team | business | portfolio — see app/plans.py, which owns every limit attached to them.
    # A column rather than config because gates read it on the hot path and the operator console
    # asks "who is on what" directly. Existing workspaces are backfilled to `portfolio` so nobody
    # loses a tab they were already using; plans.plan_of() also defaults generously for the same
    # reason, since guessing low costs a paying customer a feature and guessing high only costs
    # revenue nobody was collecting.
    plan: Mapped[str] = mapped_column(String(16), default="team", server_default="team")
    # Portfolio-scoped, non-secret config (e.g. Books intercompany elimination account
    # list `books_elim_accounts`). Portfolio-level because eliminations span businesses.
    config: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlatformUser(Base):
    """An operator of the PLATFORM, not a member of any tenant.

    Deliberately NOT a `User` with a flag, and deliberately NOT a member of a distinguished
    "platform tenant". Both of those were considered and rejected:

      A flag on User would recreate exactly what phases 1-3 removed — a session bound to one
      realm that can read another. Every route thereafter has to remember the exception, and
      one mis-set boolean is a total compromise.

      A platform TENANT row reuses more machinery but is counted by tenancy._fallback_tenant
      (a second tenant closes the single-tenant fallback, which would change host resolution
      for the live customer the moment the platform tenant is created) and is iterated by all
      five worker jobs.

    A separate table with a separate token shape cannot cross either way, structurally: a
    platform token carries `pu` and no `tid`, so deps.current_user's realm check rejects it;
    a tenant token carries no `pu`, so require_platform_admin rejects it. Both fail closed
    rather than relying on anyone remembering a rule.
    """
    __tablename__ = "platform_user"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlatformAudit(Base):
    """The operator's own trail: every change an Axcion operator makes, across every workspace.

    Written IN ADDITION to the workspace's own audit_log row, never instead of it, so a customer
    still sees what Axcion did to their workspace (services/operator_audit.record writes both).
    Append-only, and kept 400 days.

    It has to outlive what it describes. `tenant_id` is deliberately not a foreign key, so deleting
    a workspace cannot delete the record that it was deleted, and the slug is copied in for the same
    reason. `operator_id` is nullable and SET NULL, with the address copied in, so removing an
    operator keeps their history; the rows Stripe's webhooks write have no operator at all.
    """
    __tablename__ = "platform_audit"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("platform_user.id", ondelete="SET NULL"), nullable=True)
    operator_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    action: Mapped[str] = mapped_column(String(64))
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)   # NOT a foreign key
    tenant_slug: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detail: Mapped[dict] = mapped_column(JSONType, default=dict, server_default=text("'{}'"))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    # Stamped by Python as well as by the database: the Audit view pages on this column, and SQLite's
    # CURRENT_TIMESTAMP has one-second resolution, which ties every change made in the same second.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 default=lambda: datetime.now(timezone.utc),
                                                 server_default=func.now())

    __table_args__ = (
        Index("ix_platform_audit_created", "created_at"),
        Index("ix_platform_audit_tenant", "tenant_id", "created_at"),
    )


class JobHeartbeat(Base):
    """When each scheduled job last started, last finished cleanly and last failed.

    The operator console's evidence that the worker is alive (services/jobs.py). One row per job,
    overwritten on every run; a job's history lives in its own output, not here.
    """
    __tablename__ = "job_heartbeat"
    job: Mapped[str] = mapped_column(String(48), primary_key=True)
    last_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)


class PlatformBillingConfig(Base):
    """Axcion's own Stripe account: the one that charges workspaces, never a workspace's.

    One row, id 1. The keys are pasted into the operator console and stored encrypted with
    FERNET_KEY, like every workspace integration credential, rather than read from environment
    variables. Nothing returns them.
    """
    __tablename__ = "platform_billing_config"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    secret_key_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    webhook_secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    account_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    account_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    livemode: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PlatformSubscription(Base):
    """A workspace's subscription to Axcion, MIRRORED from Stripe (OPERATOR-CONSOLE-SPEC §4.3).

    Stripe is the source of truth for every Stripe field here; this row is corrected from Stripe by
    webhooks and the hourly reconciliation, and never edited by hand. `status` is Stripe's own
    vocabulary, verbatim, and money is cents. Only billing_contact_email and po_reference are
    Axcion's. A workspace with no row has no Stripe customer: it is not billed (C13).
    """
    __tablename__ = "platform_subscription"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), primary_key=True)
    stripe_customer_id: Mapped[str] = mapped_column(String(64), unique=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    stripe_price_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32))
    amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="usd", server_default="usd")
    interval: Mapped[str | None] = mapped_column(String(16), nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    trial_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    default_payment_method: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payment_method_exp: Mapped[str | None] = mapped_column(String(16), nullable=True)
    collected_cents: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    billing_contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    po_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the newest state applied to this row was true in Stripe: an event created before it
    # arrived late and describes older state, so it is ignored instead of written over newer.
    stripe_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PlatformInvoice(Base):
    """One of a workspace's invoices from Axcion, mirrored from Stripe. Cents."""
    __tablename__ = "platform_invoice"
    stripe_invoice_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32))
    amount_due_cents: Mapped[int] = mapped_column(Integer)
    amount_paid_cents: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    hosted_invoice_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_platform_invoice_created", "tenant_id", "created_at"),)


class PlatformStripeEvent(Base):
    """Every Stripe webhook event applied, by its id. Stripe retries deliveries, and a retried
    event must change nothing the first delivery did not."""
    __tablename__ = "platform_stripe_event"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    type: Mapped[str] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Domain(Base):
    __tablename__ = "domain"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    hostname: Mapped[str] = mapped_column(String(255), unique=True)   # e.g. app.axcion.io
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)


class User(Base):
    __tablename__ = "user"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)   # null while invited
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(32), default="owner")   # owner | admin | member
    # ── multi-user platform (accounts, roles, tab grants) ──
    status: Mapped[str] = mapped_column(String(16), default="active")       # active | invited | disabled
    tab_access: Mapped[list | None] = mapped_column(JSONType, nullable=True)  # member grants; NULL for owner/admin
    token_version: Mapped[int] = mapped_column(Integer, default=0)          # bump to revoke all outstanding tokens
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    action_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)     # sha256 of invite/reset token
    action_token_purpose: Mapped[str | None] = mapped_column(String(16), nullable=True)  # invite | reset
    action_token_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # An account added to the portal roster whose invite has NOT been sent yet (console People &
    # Roster: Add, then Send invite). Until then it is as if the account did not exist to its
    # owner: Google sign-in refuses it, "forgot password" sends nothing, and the workspace finder
    # does not list it -- any of those would tell them before an admin chose to. Every other
    # account is False, which is exactly how it behaved before this existed.
    invite_held: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # ── TOTP second factor (step-up for the Binder section) ──
    # The secret is Fernet-encrypted at rest, never stored or logged in plaintext. Enrollment is
    # only live once totp_confirmed_at is set (a started-but-unconfirmed secret can't unlock).
    totp_secret_enc: Mapped[str | None] = mapped_column(String(255), nullable=True)
    totp_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    totp_recovery: Mapped[list | None] = mapped_column(JSONType, nullable=True)   # sha256 of unused codes
    totp_last_used: Mapped[str | None] = mapped_column(String(12), nullable=True)  # replay guard: last code
    totp_failed: Mapped[int] = mapped_column(Integer, default=0)
    totp_locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set only on an Axcion operator's support account (OPERATOR-CONSOLE.md, C8). Such an account is
    # read-only and stops working at this moment: deps.current_user enforces both on every request,
    # and worker.expire_support_access disables it afterwards. Null for every ordinary account.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_user_tenant_email"),)


class IntranetUserState(Base):
    __tablename__ = "intranet_user_state"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), index=True)
    scope: Mapped[str] = mapped_column(String(32))
    state_key: Mapped[str] = mapped_column(String(64), default="global", server_default="global")
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    value: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "scope", "state_key",
                         name="uq_intranet_user_state"),
        Index("ix_intranet_state_tenant_scope_key", "tenant_id", "scope", "state_key"),
    )


class AuditLog(Base):
    """Every user-management + integration mutation, for the sell-to-teams trail."""
    __tablename__ = "audit_log"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    actor_type: Mapped[str] = mapped_column(String(16), default="user", server_default="user")
    actor_member_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_member.id"), nullable=True)
    actor_label: Mapped[str] = mapped_column(String(255), default="Unknown", server_default="Unknown")
    action: Mapped[str] = mapped_column(String(48))       # user.invited | user.role_changed | integration.connected …
    category: Mapped[str] = mapped_column(String(24), default="System", server_default="System")
    summary: Mapped[str] = mapped_column(String(500), default="", server_default="")
    target_type: Mapped[str | None] = mapped_column(String(24), nullable=True)   # user | integration | business
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSONType, nullable=True)          # {"from": "member", "to": "admin"}
    event_metadata: Mapped[dict] = mapped_column(
        "metadata", JSONType, default=dict, server_default=text("'{}'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IntranetWorkspace(Base):
    __tablename__ = "intranet_workspace"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    portal_name: Mapped[str] = mapped_column(Text)
    tagline: Mapped[str | None] = mapped_column(Text, nullable=True)
    subdomain: Mapped[str] = mapped_column(Text)
    custom_domain: Mapped[str | None] = mapped_column(Text, nullable=True)
    custom_domain_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    palette: Mapped[dict] = mapped_column(JSONType, default=dict, server_default=text("'{}'"))
    # How the portal looks beyond its colours (spec section 5): type, shape, wording, menu, Home
    # and library settings. Validated in PATCH /console/workspace; live on save, like the palette.
    appearance: Mapped[dict] = mapped_column(JSONType, default=dict, server_default=text("'{}'"))
    logo_light_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    logo_dark_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    logo_mark_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    timezone: Mapped[str] = mapped_column(Text, default="America/Denver", server_default="America/Denver")
    week_starts_on: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")
    default_calendar_view: Mapped[str] = mapped_column(Text, default="week", server_default="week")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_intranet_workspace_tenant"),)


class IntranetRole(Base):
    __tablename__ = "intranet_role"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    key: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    sort: Mapped[int] = mapped_column(SmallInteger)
    is_leadership: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="uq_intranet_role_tenant_key"),)


class IntranetCapability(Base):
    __tablename__ = "intranet_capability"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    key: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    sort: Mapped[int] = mapped_column(SmallInteger)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="uq_intranet_capability_tenant_key"),)


class IntranetPermission(Base):
    __tablename__ = "intranet_permission"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    capability_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_capability.id", ondelete="CASCADE"), nullable=False)
    role_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_role.id", ondelete="CASCADE"), nullable=False)
    level: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("level IN ('Full','View','Limited','None')", name="ck_intranet_permission_level"),
        UniqueConstraint("tenant_id", "capability_id", "role_id",
                         name="uq_intranet_permission_tenant_capability_role"),
    )


class IntranetMember(Base):
    __tablename__ = "intranet_member"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    full_name: Mapped[str] = mapped_column(Text)
    email: Mapped[str] = mapped_column(String(255))
    role_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("intranet_role.id"), nullable=False)
    market: Mapped[str | None] = mapped_column(Text, nullable=True)
    # ── profile ──────────────────────────────────────────────────────────────────────────
    # What a colleague needs to know to work with somebody: what they do, how to reach them,
    # and what they own. NOT publishable, deliberately -- the roster is operational fact, not
    # staged content, and a new hire's phone number should not wait for somebody to press
    # Publish before the team can call them.
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    owns: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The address this person is known by in Sisu / Follow Up Boss, when it is not their portal
    # one. NULL -- the normal case -- means "use `email`". See services/member_identity.
    agent_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Who they are in each CRM when an admin has said so: {"fub": "<FUB user id>", "sisu":
    # "<Sisu agent id>"}. Beats any email match. Picked from the CRM's own list in the console.
    agent_links: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    # ── Win the Day, for this person ─────────────────────────────────────────────────────
    # Day 1 of the new-agent on-ramp. NULL means not on it -- the team's targets apply. It does
    # not fall back to when they accepted the portal invite: every existing agent would be on
    # Week One the week the portal rolled out.
    started_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Targets somebody set for this person, {tally key: number}. Beat the on-ramp and the team's.
    wtd_goals: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    # ── Who's Who (WHOS-WHO-WIN-THE-DAY-SPEC.md; services/whos_who) ─────────────────────
    headline: Mapped[str | None] = mapped_column(Text, nullable=True)     # "Associate Broker · …"
    tag: Mapped[str | None] = mapped_column(Text, nullable=True)          # "Bilingual"
    help_line: Mapped[str | None] = mapped_column(Text, nullable=True)    # what to bring them
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    bring: Mapped[list | None] = mapped_column(JSONType, nullable=True)   # ["A goal you want to raise…"]
    office: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Kept on the roster. The profile headings no longer change with it.
    pronoun: Mapped[str] = mapped_column(Text, default="they", server_default="they")
    message_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The typed half of "She Owns" -- [{label, url?}]. The other half is the SOPs they own.
    owns_items: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    photo_focus: Mapped[str | None] = mapped_column(Text, nullable=True)  # "50% 12%"
    # auto (a leadership role -> Leadership, anyone else -> Agents) | leadership | agents | hidden.
    directory_placement: Mapped[str] = mapped_column(Text, default="auto", server_default="auto")
    # Home's onboarding blocks: auto (the workspace window decides), show, or hide.
    # See services/home_audience. Existing rows are auto; nothing else on the row changes.
    home_onboarding: Mapped[str] = mapped_column(Text, default="auto", server_default="auto")
    directory_order: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    auth_source: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    invited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("auth_source IN ('SSO','Guest','Manual')", name="ck_intranet_member_auth_source"),
        CheckConstraint("status IN ('Active','Invited','Removed')", name="ck_intranet_member_status"),
        CheckConstraint("pronoun IN ('she','he','they')", name="ck_intranet_member_pronoun"),
        CheckConstraint("directory_placement IN ('auto','leadership','agents','hidden')",
                        name="ck_intranet_member_placement"),
        CheckConstraint("home_onboarding IN ('auto','show','hide')",
                        name="ck_intranet_member_home_onboarding"),
        UniqueConstraint("tenant_id", "email", name="uq_intranet_member_tenant_email"),
    )


class IntranetDirectorySetting(Base):
    """The Who's Who page itself: who is featured, the intro, the three stats, and how many agents
    show before "Show all". Immediate, not publishable -- the page is a view of the roster, and the
    roster is not staged content (see IntranetMember's profile note)."""
    __tablename__ = "intranet_directory_setting"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    featured_member_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_member.id", ondelete="SET NULL"), nullable=True)
    featured_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    intro: Mapped[str | None] = mapped_column(Text, nullable=True)
    stats: Mapped[list] = mapped_column(JSONType, default=list, server_default=text("'[]'"))
    preview_count: Mapped[int] = mapped_column(SmallInteger, default=9, server_default="9")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_intranet_directory_setting_tenant"),)


class IntranetCourse(Base):
    __tablename__ = "intranet_course"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str] = mapped_column(Text)
    track_progress: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    required_for_onboarding: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    issues_certificate: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    sequential: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # How this course names its sections -- Day 1, Module 1, Part I. The label is generated from
    # this plus the section's sort, never stored, so switching schemes renames every section at
    # once. 'none' is the default and the state every existing course is in: no sections, flat
    # lesson list, exactly what the portal renders today.
    grouping_scheme: Mapped[str] = mapped_column(Text, default="none", server_default="none")
    # Gate a section on the one before it. Distinct from `sequential`, which gates a LESSON on the
    # lesson before it; a course can want either, both or neither.
    lock_sections: Mapped[bool] = mapped_column(Boolean, default=False,
                                                server_default=text("false"))
    sort: Mapped[int] = mapped_column(SmallInteger)
    # The revamp's course card and hero (spec section 6, migration 0111). One line for the card,
    # a cover image (an uploaded file; without one the portal generates a cover), and the person
    # who leads it. A lead who leaves the roster is set null, never left pointing at nobody.
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_content_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    led_by_member_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_member.id", ondelete="SET NULL",
                           name="fk_intranet_course_led_by_member"), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("state IN ('Draft','Live','Needs Review')", name="ck_intranet_course_state"),
        CheckConstraint(
            "grouping_scheme IN ('day','module','week','phase','part','custom','none')",
            name="ck_intranet_course_grouping_scheme"),
    )


class IntranetCourseSection(Base):
    """A chunk of a course: Day 2, Module 3, Part II.

    THE LABEL IS NOT STORED. `IntranetCourse.grouping_scheme` plus this row's `sort` generate it,
    so a course that switches from Day to Module renames every section at once and moves nothing.
    That is the whole reason the scheme lives on the course rather than here.

    RELEASE AND DUE ARE RULES, NOT DATES. `day_n` means "N days after this member enrolled", which
    is a different wall-clock date for every member, so a stored date would be one person's answer
    written down as everybody's. `fixed_date` is the one rule that really is a date and has its own
    column.
    """

    __tablename__ = "intranet_course_section"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_course.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    release_rule: Mapped[str] = mapped_column(Text, default="immediate",
                                              server_default="immediate")
    release_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    release_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_rule: Mapped[str] = mapped_column(Text, default="none", server_default="none")
    due_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    # tenant_id + published_at + draft_dirty is what _publishable_models() looks for, so a section
    # joins the draft/publish cycle by having these three columns and nothing else.
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("release_rule IN ('immediate','day_n','after_previous','fixed_date')",
                        name="ck_intranet_course_section_release_rule"),
        CheckConstraint("due_rule IN ('none','end_of_day_n','end_of_week_n','before_next_section')",
                        name="ck_intranet_course_section_due_rule"),
        Index("ix_intranet_course_section_course", "course_id", "sort"),
    )


class IntranetCourseEnrolment(Base):
    """When a member started a course. The clock `day_n` counts from.

    SERVER-OWNED, DELIBERATELY. Completion lives in `intranet_user_state`, which the browser
    writes -- fine for a checklist, because a training list is a prompt rather than a permission.
    An enrolment date is different: it decides what is LOCKED, so a member who could backdate
    their own would unlock the whole course at once.

    Written once, on first open, and never updated. A second row would restart the clock and put
    Day 1 after Day 4, which is what the unique constraint is for.
    """

    __tablename__ = "intranet_course_enrolment"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_course.id", ondelete="CASCADE"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("user_id", "course_id", name="uq_course_enrolment_user_course"),
    )


class IntranetCourseRole(Base):
    __tablename__ = "intranet_course_role"
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_course.id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_role.id", ondelete="CASCADE"), primary_key=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntranetLesson(Base):
    __tablename__ = "intranet_lesson"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_course.id", ondelete="CASCADE"), nullable=False)
    # NULL means "not in a section" -- every lesson that existed before sections did, and every
    # lesson of a course that never adopts them. SET NULL on delete, so removing a section can
    # never take a lesson's content with it.
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_course_section.id", ondelete="SET NULL"), nullable=True)
    # WHAT this lesson is, as against `source_type`, which is WHERE it lives. A reading lesson has
    # no host at all, and a PDF-hosted video and a downloadable document would be
    # indistinguishable if these were one column.
    kind: Mapped[str] = mapped_column(Text, default="video", server_default="video")
    title: Mapped[str] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(Text)
    source_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    # What this lesson is for, and when to watch it. The portal renders a checklist without it --
    # a row of titles tells somebody what exists, not why they should open it.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The byline. NOT source_label wearing a second hat: "Loom" answers where the file lives,
    # "Sharida Hansen" answers who to ask about the content, and only one of those is a person.
    taught_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # kind='reading' only. Sanitized HTML: services/lesson_richtext is the only thing allowed to
    # produce a value for this column, on write and again on read.
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    word_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Derived from the body on write, then author-overridable: the estimate is a reading pace, and
    # an author who knows their own audience beats a constant.
    read_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # A file in Axcion's own object storage. Set, this is what plays — ahead of source_ref — so a
    # lesson can keep its Loom link as a fallback note while members watch the uploaded file.
    # Nullable and unused by every lesson that still embeds a URL. The key is never sent to the
    # browser; playback is a short-lived signed URL or an authenticated stream.
    video_storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    video_filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    video_content_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    video_byte_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    required: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # `live` only: one free-text line for when and where ("Tuesdays and Thursdays, 9am, Zoom").
    meets: Mapped[str | None] = mapped_column(Text, nullable=True)
    # A kind STAGED by scripts/retype_lessons.py, waiting for Publish. A published lesson's
    # columns are what members see, so re-typing writes here instead of to `kind`; Publish copies
    # it across and Discard clears it. Never sent to the portal.
    draft_kind: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort: Mapped[int] = mapped_column(SmallInteger)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("source_type IN ('LOOM','SKOOL','HERE','PDF','EXP','PLACE')",
                        name="ck_intranet_lesson_source_type"),
        CheckConstraint("kind IN ('video','reading','document','live','task')",
                        name="ck_intranet_lesson_kind"),
        Index("ix_intranet_lesson_section", "section_id", "sort"),
    )


class IntranetPage(Base):
    """A page a workspace writes for itself.

    THE ALTERNATIVE WAS FOUR BESPOKE SCREENS. JV Partners, Listing Marketing, Sunburst Coaching
    and On The Phone are each one customer's content wearing a route of its own, and building
    them that way means building four more for the next customer. One authored page type serves
    all four and the fifth nobody has thought of yet.

    `key` is the URL segment and is the workspace's to choose, so it is unique per tenant rather
    than globally, and reserved against the built-in routes at the console so an authored page
    cannot shadow Training or SOPs.
    """
    __tablename__ = "intranet_page"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    key: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    subtitle: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Which rail group it joins. Free text rather than an enum: a workspace that invents its own
    # grouping gets one, and the portal renders any group it is handed.
    nav_group: Mapped[str] = mapped_column(Text, default="Workspace", server_default="Workspace")
    sort: Mapped[int] = mapped_column(SmallInteger, default=0, server_default=text("0"))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "key", name="uq_intranet_page_tenant_key"),
    )


class IntranetPageSection(Base):
    """One block of a page: a heading, some words, some links, maybe an image.

    ONE TABLE RATHER THAN A POLYMORPHIC BLOCK SYSTEM. Every one of the four screens this replaces
    is the same shape -- a heading, a paragraph, a list of links, sometimes a picture -- and a
    general block engine would be a great deal of machinery for content nobody has yet asked to
    nest. When something genuinely needs a new shape, it earns a column.
    """
    __tablename__ = "intranet_page_section"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    page_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_page.id", ondelete="CASCADE"), nullable=False, index=True)
    heading: Mapped[str | None] = mapped_column(Text, nullable=True)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    # [{"label": ..., "url": ...}]. Validated at the console, where the https rule already lives.
    links: Mapped[list] = mapped_column(JSONType, default=list, server_default=text("'[]'"))
    image_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort: Mapped[int] = mapped_column(SmallInteger, default=0, server_default=text("0"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntranetPageRole(Base):
    """Which roles see a page. No rows means everyone -- the same rule as tiles and courses."""
    __tablename__ = "intranet_page_role"
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    page_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_page.id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_role.id", ondelete="CASCADE"), primary_key=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IntranetLessonAttachment(Base):
    """A handout that belongs to a lesson: a one-pager, a packet, a template.

    ONE TABLE FOR FILES AND LINKS, with `kind` deciding which. A team's handouts are split between
    things they upload here and things that already live in a drive they keep, and to the person
    reading the lesson both are simply the attachments -- so splitting them into two tables would
    mean the portal merging two lists and keeping two sort orders agreeing, to preserve a
    distinction nobody reading cares about.

    `note` is the small grey text beside the name -- "2 pages", "Utah Life Drive". Free text on
    purpose: it is a hint to a human, and deriving it would mean counting PDF pages on upload to
    produce something a person can write better themselves.

    Publishable, and that is load-bearing rather than symmetry: the three columns are what
    `_publishable_models()` matches on, so a handout added to a draft lesson stays out of the live
    portal until somebody publishes. Without them it would go live the moment it was saved.
    """

    __tablename__ = "intranet_lesson_attachment"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    # CASCADE, unlike the member FKs elsewhere: a handout has no meaning without its lesson.
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_lesson.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text, default="file", server_default="file")
    storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Sniffed by the server, never the client's declared type -- see IntranetMarketingAttachment.
    content_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    byte_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        CheckConstraint("kind IN ('file','link')", name="ck_lesson_attachment_kind"),
        Index("ix_intranet_lesson_attachment_lesson", "lesson_id", "sort"),
    )


class IntranetSopCategory(Base):
    __tablename__ = "intranet_sop_category"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text)
    sort: Mapped[int] = mapped_column(SmallInteger)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_intranet_sop_category_tenant_name"),)


class IntranetSop(Base):
    __tablename__ = "intranet_sop"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text)
    category_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("intranet_sop_category.id"), nullable=False)
    owner_member_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_member.id"), nullable=True)
    state: Mapped[str] = mapped_column(Text)
    review_due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_sop_version.id", use_alter=True, name="fk_sop_current_version"), nullable=True)
    # ── the procedure itself (SOP-LIBRARY-SPEC.md; services/sop_library) ─────────────────
    # An SOP is a document, a written procedure, or both (D1). `body` is what the console
    # edits; `published_body` is what members read, so a procedure being rewritten is not in
    # force until somebody publishes it (D2) -- the rest of this table is live as it is saved,
    # as the whole console is.
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)      # the card's one line
    body: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    published_body: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    applies_to: Mapped[str | None] = mapped_column(Text, nullable=True)   # "Listing Agents"
    # Tool Launchpad tiles this procedure needs, as ids. Each viewer sees only the tiles their
    # role may see, so this is a reference rather than a copied link.
    tool_ids: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    # When somebody last checked the procedure is still true. `review_due_on` is the forward
    # date; this is the fact, and it is what members are shown as "last updated" alongside the
    # current version's date.
    last_reviewed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Required reading: a new version emails the team rather than resetting quietly (D7).
    required: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("state IN ('Draft','Live','Needs Review','Archived')", name="ck_intranet_sop_state"),
    )


class IntranetSopVersion(Base):
    __tablename__ = "intranet_sop_version"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    sop_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_sop.id", ondelete="CASCADE"), nullable=False)
    version_label: Mapped[str] = mapped_column(Text)
    # A REVISION, which may or may not have a file. It was always a file, because an SOP was
    # always a document; a written procedure revises too, and acknowledgements hang off the
    # version, so a body-only revision needs a row of its own to ask the team again.
    filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    byte_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_member.id"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("sop_id", "version_label", name="uq_intranet_sop_version_label"),)


class IntranetSopAcknowledgement(Base):
    __tablename__ = "intranet_sop_acknowledgement"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    sop_version_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_sop_version.id"), nullable=False)
    member_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("intranet_member.id"), nullable=False)
    acknowledged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        UniqueConstraint("sop_version_id", "member_id", name="uq_intranet_sop_ack_version_member"),
    )


class IntranetSopSuggestion(Base):
    """"Something out of date? Tell the owner." (SOP-LIBRARY-SPEC.md, D5)

    A member's note about one procedure, queued for the console under that procedure and emailed
    to whoever owns it. Deliberately NOT a comment thread: a procedure has one owner, and the way
    it changes is that they change it.
    """
    __tablename__ = "intranet_sop_suggestion"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    sop_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_sop.id", ondelete="CASCADE"), nullable=False)
    member_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_member.id", ondelete="SET NULL"), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="New", server_default="New")
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("status IN ('New','Read','Done')", name="ck_intranet_sop_suggestion_status"),
    )


class IntranetWtdList(Base):
    __tablename__ = "intranet_wtd_list"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    position: Mapped[int] = mapped_column(SmallInteger)
    name: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(Text, default="follow_up_boss", server_default="follow_up_boss")
    external_list_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    script_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    daily_target: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # ── its place in the playbook (services/wtd_playbook) ────────────────────────────────
    # Which heading it sits under and which block of the day works it -- both keys into the
    # playbook document, which is where those headings and blocks are written.
    group_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    block_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    cadence: Mapped[str | None] = mapped_column(Text, nullable=True)
    # clear | top_down | scan. The product's vocabulary rather than the workspace's: it decides
    # behaviour (only a Top Down list is timed), so it is not free text.
    kind: Mapped[str] = mapped_column(Text, default="clear", server_default="clear")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Ids of this workspace's IntranetWtdScript rows, in the order the chips show.
    script_ids: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "position", name="uq_intranet_wtd_tenant_position"),
        CheckConstraint("kind IN ('clear','top_down','scan')", name="ck_intranet_wtd_list_kind"),
    )


class IntranetWtdPlaybook(Base):
    """A workspace's Win the Day method, as one validated document (services/wtd_playbook).

    ONE ROW, NOT A DOZEN TABLES. The header, the blocks of the day, the call steps, the habits,
    the scoreboard and the on-ramp are short ordered lists of prose with no identity outside the
    page, written and read together. Lists and scripts are rows, because other things point at
    them: an agent's day records lists by id, and lists name their scripts.

    Publishable like every other content table -- having `published_at` and `draft_dirty` is what
    enrols it in the console's publish cycle."""
    __tablename__ = "intranet_wtd_playbook"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    content: Mapped[dict] = mapped_column(JSONType, default=dict, server_default=text("'{}'"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_intranet_wtd_playbook_tenant"),)


class IntranetWtdScript(Base):
    """One script in the workspace's library: a chip on the lists that use it, and a card on the
    Scripts tab when it belongs to a group. A script with no group is a chip only -- the mockup's
    'Sphere Model' and 'Lead Ponds' are links a list points at, not scripts to read."""
    __tablename__ = "intranet_wtd_script"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text)
    chip: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    group_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    position: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntranetLaunchpadTile(Base):
    __tablename__ = "intranet_launchpad_tile"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text)
    logo_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    tile_group: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    auth_type: Mapped[str] = mapped_column(Text)
    # One line under the name on the launchpad card. Null means the card has no description.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Overrides the tag derived from auth_type ("SSO", "Invite", "Own login"). Null uses that.
    sign_in_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort: Mapped[int] = mapped_column(SmallInteger)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("auth_type IN ('SSO','Deeplink','Invite','Link')",
                        name="ck_intranet_launchpad_auth_type"),
    )


class IntranetLeadershipPost(Base):
    """A note from leadership on Home.

    The card is hidden when no active, published post exists. There is no sample copy: an empty
    table is an empty Home. Inactive is how a post comes off Home; the row stays.
    """
    __tablename__ = "intranet_leadership_post"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(Text)
    posted_on: Mapped[date] = mapped_column(Date)
    link_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntranetLaunchpadTileRole(Base):
    __tablename__ = "intranet_launchpad_tile_role"
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    tile_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_launchpad_tile.id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_role.id", ondelete="CASCADE"), primary_key=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntranetCalendarCategory(Base):
    __tablename__ = "intranet_calendar_category"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text)
    color: Mapped[str] = mapped_column(Text)
    calendar_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort: Mapped[int] = mapped_column(SmallInteger)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntranetCalendarCategoryRole(Base):
    __tablename__ = "intranet_calendar_category_role"
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_calendar_category.id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_role.id", ondelete="CASCADE"), primary_key=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntranetIntegration(Base):
    __tablename__ = "intranet_integration"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_key: Mapped[str] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(Text)
    role_label: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text)
    base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    config: Mapped[dict] = mapped_column(JSONType, default=dict, server_default=text("'{}'"))
    credential_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("status IN ('Connected','Action Needed','Not Connected')",
                        name="ck_intranet_integration_status"),
        UniqueConstraint("tenant_id", "provider_key", name="uq_intranet_integration_tenant_provider"),
    )


class IntranetAiSource(Base):
    __tablename__ = "intranet_ai_source"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_kind: Mapped[str] = mapped_column(Text)
    min_role_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("intranet_role.id"), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    last_crawled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    indexed_item_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    sort: Mapped[int] = mapped_column(SmallInteger)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntranetAiSetting(Base):
    __tablename__ = "intranet_ai_setting"
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), primary_key=True)
    always_cite: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    refuse_without_source: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    offer_escalation: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    learn_from_corrections: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    escalation_channel: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntranetAiQuestion(Base):
    """One question somebody asked the assistant, with the answer it gave.

    Distinct from IntranetContentGap, which deduplicates and counts the questions that could NOT
    be answered -- that is the console's to-do list. This is the event log: every question,
    answered or not, with the citations as they stood at the time. Neither is derivable from the
    other, and the second signal matters as much as the first: "we have no document for this" and
    "forty people asked about commission splits and we answered from an SOP nobody has revised
    since March" are different problems.

    IT NAMES THE PERSON WHO ASKED. A workspace admin can read what an individual member asked,
    which is what makes a gap followable-up and also makes this staff data -- so the portal tells
    members their questions are recorded rather than leaving them to assume otherwise. The member
    FK is SET NULL rather than CASCADE, and asker_label is denormalised, so somebody leaving does
    not quietly rewrite the history into anonymity.

    NOT publishable. Questions are things that happened, not content staged for release.
    """

    __tablename__ = "intranet_ai_question"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    member_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_member.id", ondelete="SET NULL"), nullable=True)
    asker_label: Mapped[str] = mapped_column(Text)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    # False is the interesting value: it is what opens a content gap.
    answered: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    citations: Mapped[list] = mapped_column(JSONType, default=list, server_default=text("'[]'"))
    failure: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        Index("ix_intranet_ai_question_tenant_created", "tenant_id", "created_at"),
    )


class IntranetMarketingSetting(Base):
    """How a marketing request leaves the building, per tenant.

    A singleton keyed on tenant, the same shape as IntranetAiSetting, rather than more columns on
    IntranetWorkspace: the workspace row is the tenant's IDENTITY, and a delivery destination is
    not that. It also keeps Phase 10's request table free to reference this without dragging the
    workspace into it.

    THE DESTINATION IS NOT A CREDENTIAL. `destination` holds a channel name, an address or an
    https URL -- something a person types and can read back. Anything token-shaped belongs in
    IntranetIntegration, which already encrypts and masks; storing a Slack bot token here would
    put a secret in a row this API returns to the browser in full.

    `connected` is deliberately absent as a column. Whether the destination actually works is not
    a fact the config can assert about itself -- it is the result of the last delivery attempt, and
    inventing a boolean here would let the console claim a connection nobody has tested.
    """

    __tablename__ = "intranet_marketing_setting"
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # none | slack | email | webhook. "none" is a real answer and the default: a workspace that
    # has not chosen where requests go should say so, not pretend to have somewhere to send them.
    destination_type: Mapped[str] = mapped_column(Text, default="none", server_default="none")
    destination: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Which role picks the request up. Null means nobody is assigned yet, which the intranet says
    # out loud rather than routing into a void.
    default_role_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_role.id", ondelete="SET NULL"), nullable=True)
    # Field keys the submitter must fill. A list, because the set is the tenant's decision.
    required_fields: Mapped[list] = mapped_column(JSONType, default=list, server_default=text("'[]'"))
    notify: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Set by a real delivery attempt, never by saving the form. Null means never tested.
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_test_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntranetContentGap(Base):
    __tablename__ = "intranet_content_gap"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    question: Mapped[str] = mapped_column(Text)
    ask_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(Text)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_member_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_member.id"), nullable=True)
    first_asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("status IN ('Open','Assigned','Resolved','No Action')",
                        name="ck_intranet_content_gap_status"),
    )


class IntranetMarketingRequest(Base):
    """A request an agent submitted: listing photos, an event flyer, a video edit.

    WHY THIS EXISTS BEFORE DELIVERY DOES. The production destination is still an open decision, and
    the obvious reading is to wait. That gets it backwards: a request that is typed and then lost
    because nothing was listening is worse than no form at all, and it is the agent -- who did the
    work of writing it up -- who pays. So the record is the product and delivery is a later
    optimisation on top of it. `delivered_at` stays null until something actually delivers, which
    is exactly what it should say today.

    Requester is the intranet MEMBER rather than the user row: members are who the roster, the
    role audiences and the assignee picker are all expressed in, and a request outliving a user's
    login should still name a person.
    """

    __tablename__ = "intranet_marketing_request"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    requester_member_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_member.id", ondelete="SET NULL"), nullable=True)
    # Denormalised so a request still says who asked after a member is removed from the roster.
    requester_label: Mapped[str] = mapped_column(Text)

    title: Mapped[str] = mapped_column(Text)
    request_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    listing: Mapped[str | None] = mapped_column(Text, nullable=True)
    client: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    priority: Mapped[str] = mapped_column(Text, default="Normal", server_default="Normal")

    status: Mapped[str] = mapped_column(Text, default="New", server_default="New")
    assignee_member_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_member.id", ondelete="SET NULL"), nullable=True)

    # Delivery, recorded rather than assumed. These four columns are the whole state machine and
    # there is deliberately no status enum beside them, because an enum can disagree with the
    # facts it summarises:
    #     delivered_at set          -> delivered, and delivery_detail says where
    #     next_attempt_at set       -> queued, or waiting out a backoff
    #     both null, attempts > 0   -> tried until the backoff ran out, and gave up
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    delivery_next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("status IN ('New','In Progress','Blocked','Done','Cancelled')",
                        name="ck_intranet_marketing_request_status"),
        CheckConstraint("priority IN ('Low','Normal','High')",
                        name="ck_intranet_marketing_request_priority"),
        # The console queue reads by tenant, newest first; an agent reads their own the same way.
        Index("ix_intranet_marketing_request_tenant_created", "tenant_id", "created_at"),
        # The delivery tick asks "what is due?" across every tenant at once, so this one leads
        # with the due time instead of the tenant.
        Index("ix_intranet_marketing_request_due", "delivery_next_attempt_at"),
    )


class IntranetMarketingAttachment(Base):
    """A file that came in with a request.

    Bytes live in binder_storage; this row is the metadata and the tenant scope. `content_type` is
    what the SERVER sniffed from the first bytes, never what the client declared -- a browser will
    happily label an HTML file as an image, and that label is what a download would echo back.
    """

    __tablename__ = "intranet_marketing_attachment"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    # CASCADE here, unlike the member FKs: an attachment has no meaning without its request, and
    # orphaned bytes nobody can reach are worse than deleted ones.
    request_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_marketing_request.id", ondelete="CASCADE"),
        nullable=False, index=True)
    filename: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(Text)
    byte_size: Mapped[int] = mapped_column(Integer)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_member.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IntranetSetupTask(Base):
    __tablename__ = "intranet_setup_task"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    key: Mapped[str] = mapped_column(Text)
    label: Mapped[str] = mapped_column(Text)
    destination: Mapped[str] = mapped_column(Text)
    sort: Mapped[int] = mapped_column(SmallInteger)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("intranet_member.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="uq_intranet_setup_task_tenant_key"),)


class IntranetPublishBatch(Base):
    __tablename__ = "intranet_publish_batch"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_by: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("intranet_member.id"), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    snapshot: Mapped[dict] = mapped_column(JSONType, default=dict, server_default=text("'{}'"))
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rolled_back_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("intranet_member.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntranetPendingChange(Base):
    __tablename__ = "intranet_pending_change"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    change_kind: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_member_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("intranet_member.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    publish_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("intranet_publish_batch.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("change_kind IN ('created','updated','deleted')",
                        name="ck_intranet_pending_change_kind"),
        Index("ix_intranet_pending_change_unpublished", "tenant_id",
              sqlite_where=text("publish_batch_id IS NULL"),
              postgresql_where=text("publish_batch_id IS NULL")),
    )


class Business(Base):
    """The profit centers. Brand config is data so each tab can later adopt its own brand."""
    __tablename__ = "business"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(32))           # ulrg | springb | sympli
    name: Mapped[str] = mapped_column(String(120))
    tag: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(24), default="healthy")  # healthy|watch|opportunity
    # Financial-entity model + page routing (QBO entity routing). `kind` dispatches the
    # compute_financials shape so a non-real-estate entity never renders a Sisu-shaped P&L.
    # `display_tab` is the nav-tab key this entity's FINANCIAL area renders on — the
    # user-configurable routing target; NULL means "use this entity's own key". A business
    # is left out of portfolio/consolidation totals when include_in_portfolio is False
    # (e.g. the operational-only springb holder after the QBO account split).
    kind: Mapped[str] = mapped_column(String(24), default="real_estate")  # real_estate|commission_jv|membership|holding
    display_tab: Mapped[str | None] = mapped_column(String(32), nullable=True)
    include_in_portfolio: Mapped[bool] = mapped_column(Boolean, default=True)
    accent: Mapped[str] = mapped_column(String(9), default="#61835E")   # bright (borders/dots)
    ink: Mapped[str] = mapped_column(String(9), default="#4F6A4D")      # readable text accent
    is_jv: Mapped[bool] = mapped_column(Boolean, default=False)
    jv_share: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=Decimal("1.0"))  # 0.5 = 50%
    # Flag "watch" when the period margin falls below this (data-driven status).
    watch_margin_below: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    # Spring's avg JV revenue per funded loan (drives the flywheel gap, Part 4).
    per_loan_share: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # Attach-rate goal for the flywheel (percent; default 60).
    capture_target: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("60"))
    # Three-lens financials: monthly expense run-rate + commission fallback.
    expense_run_rate_mode: Mapped[str] = mapped_column(String(16), default="trailing_3mo")  # trailing_3mo|last_month|manual
    expense_run_rate_manual: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    default_agent_split: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)  # e.g. 0.60 fallback
    # Sympli JV economics (reverse-engineered from the QBO P&L, tunable in Settings):
    # the loan-officer split (cost of sale) and the operating-cost ratio, both as a
    # fraction of commission revenue. Drive the calculated Live/Projection lenses.
    lo_comp_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)   # 0.55 = 55%
    opex_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)      # 0.29 = 29%
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # Non-secret per-business config: sparkline trend, manual ops tiles, manual
    # funnel, and scorecard contributions (used until a live source connects).
    config: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    # Binder tie only (SPEC-binder-module Part 1/6): the legal entity this operating
    # business is, used for the tax-lifecycle tie (federal/state_tax obligations read
    # this Business's Books close). Nullable; nothing else about Business changes.
    legal_entity_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("legal_entity.id"), nullable=True)
    # Books / chart-of-accounts standard (SPEC-chart-of-accounts). `archetype` decides which
    # leaf accounts this entity activates from the standard chart, which validations run, and
    # which dashboard blocks render — a property entity has no cost of sale, so it should not
    # show a gross-margin tile at all. `gross_profit_label` keeps the vocabulary native to the
    # business while the structure stays identical: a brokerage says Company Dollar.
    archetype: Mapped[str] = mapped_column(String(16), default="transactional")
    # transactional | program | event | property | holding | dormant
    gross_profit_label: Mapped[str] = mapped_column(String(40), default="Gross Profit")
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="uq_business_tenant_key"),)


class Integration(Base):
    """One row per connected source. For QBO, one row per entity (per realmId)."""
    __tablename__ = "integration"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(24))     # fub | sisu | qbo | arive
    business_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("business.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="disconnected")  # connected|disconnected|error
    realm_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # QBO company id
    access_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    refresh_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    config: Mapped[dict | None] = mapped_column(JSONType, nullable=True)  # non-secret per-provider config
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class Agent(Base):
    __tablename__ = "agent"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("business.id"), nullable=True)
    source: Mapped[str] = mapped_column(String(24))          # sisu | fub
    external_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Sisu group memberships (office/pod/tier group_ids), refreshed by the roster sync — the live
    # source for per-team scorecard attribution (Sisu's client feed carries no sub-team). NULL = not
    # yet fetched (≠ "no groups").
    sisu_group_ids: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    # The roster's own dates, from Sisu's team list (get-team-agents), for the L10 recruiting rows.
    # start_date = Sisu `start_dt` (joined). ended_date = the day the agent left the team: the date
    # Sisu last updated the record when the roster sync first sees them gone (Sisu keeps no leave
    # date of its own). NULL ended_date on an inactive agent = left before tracking began, unknown.
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    ended_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "source", "external_id", name="uq_agent_src_ext"),)


class Transaction(Base):
    """Real estate deals from Sisu. Drives units, volume, GCI, pipeline, funnel."""
    __tablename__ = "transaction"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"))
    source: Mapped[str] = mapped_column(String(24), default="sisu")
    external_id: Mapped[str] = mapped_column(String(64))
    side: Mapped[str | None] = mapped_column(String(8), nullable=True)   # buy | sell
    status: Mapped[str] = mapped_column(String(16))     # active | pending | closed | dead
    gci: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    agent_commission: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)  # cost of sale
    sale_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    buyer_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    buyer_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Attachment-flywheel join keys (Sisu vendor pick + extra borrower contacts).
    mortgage_vid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title_vid: Mapped[int | None] = mapped_column(Integer, nullable=True)   # Sisu title_company_vid → Meraki attach
    buyer_email2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    buyer_phone: Mapped[str | None] = mapped_column(String(16), nullable=True)
    agent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent.id"), nullable=True)
    contract_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    close_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expected_close_date: Mapped[date | None] = mapped_column(Date, nullable=True)  # pending → projection
    # Sisu funnel/leading-indicator dates + raw stage code.
    appt_set_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    appt_met_date: Mapped[date | None] = mapped_column(Date, nullable=True)   # Sisu appt_dt — appointment held/met
    signed_date: Mapped[date | None] = mapped_column(Date, nullable=True)     # Sisu signed_dt — buyer/listing agreement signed
    lead_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    listing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    sisu_status_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    lead_type: Mapped[str | None] = mapped_column(String(80), nullable=True)   # Sisu lead_type — the deal's lead source
    # ── lead-source reporting: the commission lines and the lead join (spec §4.3, §7, phase 2) ──
    # TWO COMPANY DOLLARS. `agent_commission` above is GCI − team_income, which is what the P&L
    # lenses read and keep reading. `company_dollar` here is the lead-source report's formula:
    #   GCI + trans fee − EXP risk (team) − EXP risk (agent) − agent payment
    # They are different numbers, labelled differently on screen, and never added together.
    trans_fee: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    adjusted_gci: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    team_income: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    agent_payment: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    exp_risk_team: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    exp_risk_agent: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    exp_risk_source: Mapped[str | None] = mapped_column(String(8), nullable=True)   # api | default
    referral_fee_out: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    company_dollar: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # Sisu `closed_volume_amt`, else `trans_amt` -- the report's volume. `sale_price` above prefers
    # them the other way round, and the cards that read it keep doing so.
    closed_volume: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # Sisu set `lost_reason_id` or `archive_ts`. `status` also calls a deal dead on status code LOSTT
    # alone; the cohort report's classifier does not, so it needs the two signals on their own.
    lost_signal: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    commission_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The Follow Up Boss lead this deal came from, when the report could tell (Sisu contact id or
    # email). Nullable on purpose: most of the brokerage's deals are not from a tracked source.
    lead_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("lead.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "source", "external_id", name="uq_txn_src_ext"),
        Index("ix_txn_business_status", "tenant_id", "business_id", "status"),
        Index("ix_txn_lead", "tenant_id", "lead_id"),
        Index("ix_txn_buyer_email", "tenant_id", "business_id", "buyer_email"),
    )


class Lead(Base):
    """FUB people: the top of the dashboard's funnel, and who the portal's Needs You Today lists.

    A NAME AND ONE EMAIL. No phone, no address. The original rule here was a name and nothing
    else -- a follow-up row opens the person in Follow Up Boss, where the call is made and logged,
    so none of it was needed, and a copy of every lead's contact details is not something to hold
    without a reason.

    THE REASON ARRIVED. Attribution needs a join key. "Which Realtor.com leads financed with
    Sympli" is three systems deep -- FUB knows the lead source, Sisu knows the transaction, Arive
    knows the loan -- and the only identifier all three carry for the same human being is an email
    address. Matching on names was tried and is not merely weaker but wrong: this app's own
    `transaction.buyer_name` turned out to hold the OTHER side of the deal, so name matching was
    pairing sellers with buyers and nobody noticed.

    So: the primary email, and still nothing else. Not the secondary addresses FUB holds, not the
    phone, not the address. One field, because one field is what the join needs.
    """
    __tablename__ = "lead"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"))
    source: Mapped[str] = mapped_column(String(24), default="fub")
    external_id: Mapped[str] = mapped_column(String(64))
    stage: Mapped[str | None] = mapped_column(String(80), nullable=True)
    agent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent.id"), nullable=True)
    # The day it arrived, in the workspace's calendar: what the funnel's period filter reads.
    created_at_src: Mapped[date | None] = mapped_column(Date, nullable=True)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    origin: Mapped[str | None] = mapped_column(String(120), nullable=True)   # FUB `source`: "Zillow"
    # The PRIMARY address only, lowercased. The join key to Sisu and Arive, and the reason this
    # column exists at all -- see the class docstring. Indexed because every attribution query
    # starts from it.
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    # FUB's own flag: false until somebody calls, texts or emails them. NULL = not yet read.
    contacted: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    src_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    src_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # ── lead-source reporting (docs/specs/ulrg-reporting-dashboard-port.md, phase 2) ──
    # Only ever set for a lead inside an active lead-source group: the activity walk and the Sisu
    # contact lookup are bounded to those people, never the whole CRM.
    #   activity_synced_at  when this person's calls, texts, email events and appointments were
    #                       last read into crm_activity
    #   sisu_contact_id     the Sisu contact /v1/contact/external resolved this person to
    #   sisu_checked_at     when that lookup last ran, hit or miss, so a miss is not retried every run
    #   price               FUB's `price`, for What's Working's median-price row only
    activity_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sisu_contact_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sisu_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # ── the scoped Follow Up Boss lead ingestion (services/fub_sync._lead_sources) ──
    #   src_url         the person's page in Follow Up Boss, so a report row opens it
    #   assigned_name   FUB's own assigned-to name: the agent the legacy report showed, kept for a
    #                   person whose FUB user Axcion does not hold as an agent
    src_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    assigned_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "source", "external_id", name="uq_lead_src_ext"),
        Index("ix_lead_follow_up", "tenant_id", "agent_id", "contacted"),
        # Every lead-source query filters on the FUB source strings a group matches.
        Index("ix_lead_origin", "tenant_id", "business_id", "origin"),
    )


class CrmTask(Base):
    """An open task from the CRM -- today's and the recent overdue ones -- as the last sync saw it.

    A SNAPSHOT, not a history: each sync rewrites the set and removes what no longer comes back,
    which is how a task completed in Follow Up Boss leaves Needs You Today.
    """
    __tablename__ = "crm_task"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(24), default="fub")
    external_id: Mapped[str] = mapped_column(String(64))
    person_external_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    task_type: Mapped[str | None] = mapped_column(String(40), nullable=True)   # Call, Text, Follow Up…
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)            # the workspace's day
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "source", "external_id", name="uq_crm_task_src_ext"),
        Index("ix_crm_task_agent_due", "tenant_id", "agent_id", "due_on"),
    )


class CrmActivity(Base):
    """One CRM touch on one person: a call, a text, an email event, an appointment, or a deal.

    THE FACTS THE LEAD-SOURCE REPORT NEEDS AND THE LEAD ROW DOES NOT HOLD. Speed to lead, "was this
    person contacted", stuck leads and every What's Working median are read off these rows
    (docs/specs/ulrg-reporting-dashboard-port.md §4.2, §4.5). The legacy dashboard fetched them from
    Follow Up Boss on every page load; here the full sync stores them and the report reads Postgres.

    NO CONTENT. `has_note` is whether a call carried a note, because a duration-0 call with a note is
    a real conversation logged by hand (the rule in §4.5). The note itself, the recording, the email
    body and the phone number are never stored.

    `external_id` is unique per KIND, not per account: Follow Up Boss numbers calls and texts
    independently, so call 101 and text 101 are different events.

    A DEAL is a row of its own kind, as the legacy report read it per person: `deal_stage` and
    `deal_status` (lowercased), `occurred_at` its close date. The pipeline counts an offer from the
    stage and the cohort table a close from the status, before Sisu has the deal.
    """
    __tablename__ = "crm_activity"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"))
    source: Mapped[str] = mapped_column(String(24), default="fub")
    kind: Mapped[str] = mapped_column(String(16))                  # call | text | email | appointment | deal
    external_id: Mapped[str] = mapped_column(String(64))
    person_external_id: Mapped[str] = mapped_column(String(64))    # the lead's external_id
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    direction: Mapped[str] = mapped_column(String(10), default="unknown")   # outbound | inbound | unknown
    is_live: Mapped[bool] = mapped_column(Boolean, default=False)
    duration_sec: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True)
    has_note: Mapped[bool] = mapped_column(Boolean, default=False)
    outcome: Mapped[str | None] = mapped_column(String(60), nullable=True)  # appointments, lowercased
    channel: Mapped[str] = mapped_column(String(8))                # call | text | email | appt | deal
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deal_stage: Mapped[str | None] = mapped_column(String(80), nullable=True)    # deals only
    deal_status: Mapped[str | None] = mapped_column(String(40), nullable=True)   # deals only
    __table_args__ = (
        UniqueConstraint("tenant_id", "source", "kind", "external_id", name="uq_crm_activity_src"),
        Index("ix_crm_activity_person", "tenant_id", "person_external_id"),
    )


class LeadSourceGroup(Base):
    """A named set of CRM source strings the lead-source report treats as one channel.

    Per tenant AND per business, because the strings are one CRM account's vocabulary: Utah Life's
    Follow Up Boss calls its Realtor.com leads "Realtor.com MVIP" and "Market VIP via Opcity BLA", and
    a second brokerage's account calls them something else (§6.2). Nothing about a group is in code.

    `program_start` is the first cohort month the report counts, compared to `lead.created_at_src`
    (the workspace's calendar date), never to the UTC timestamp.

    THERE IS NO COST COLUMN. Spend is read from the business's QuickBooks lines through
    `LeadSourceSpendRule` and reduced by `LeadSourceCostShare` (§4.7). A typed monthly fee was what
    the legacy app had, and it billed a flat number against every month that had leads.
    """
    __tablename__ = "lead_source_group"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(64))
    display_name: Mapped[str] = mapped_column(String(120))
    variants: Mapped[list] = mapped_column(JSONType, default=list)
    match_mode: Mapped[str] = mapped_column(String(10), default="contains")   # exact | contains | regex
    program_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    # Used when Sisu's commission-info carries no "EXP Risk Management" adjustment (§4.3). Zero for a
    # new group: the fee is eXp Realty's, and $69 / $49 are what Utah Life's seed sets, not a product
    # default every brokerage would be charged (§13).
    exp_risk_team_default: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    exp_risk_agent_default: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "business_id", "key", name="uq_lead_source_group_key"),
    )


class LeadSourceSpendRule(Base):
    """Which QuickBooks lines are this group's spend.

    Every field that is set must match (AND); a line is in the group when ANY of the group's rules
    matches it (OR), and counts once however many rules it matches. A rule with nothing set would
    mean "every expense" and is refused, here and in the API.

    `account_qbo_id` is the LINE's expense account (`book_txn_line.account_qbo_id`), never the header
    card or bank account the money left: matching the card would count every charge on it.
    `vendor_qbo_id` is the header vendor (`book_txn.vendor_qbo_id`), because a Purchase's line payee
    is usually blank. `business_id` names the QuickBooks company, by the business whose `qbo`
    integration holds that realm.
    """
    __tablename__ = "lead_source_spend_rule"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    lead_source_group_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("lead_source_group.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id", ondelete="CASCADE"))
    account_qbo_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    vendor_qbo_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    class_label: Mapped[str | None] = mapped_column(String(200), nullable=True)   # substring
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        CheckConstraint("account_qbo_id IS NOT NULL OR vendor_qbo_id IS NOT NULL "
                        "OR class_label IS NOT NULL", name="ck_lead_source_spend_rule_not_empty"),
    )


class LeadSourceCostShare(Base):
    """Another business bearing part of a group's spend, by agreement.

    A percent, not a second QuickBooks pull: net spend is gross × (1 − Σ share / 100). The shares on
    one group sum to 100 or less. Utah Life's Realtor.com spend is half borne by Sympli, and nothing
    in Utah Life's books records that half (§4.7).
    """
    __tablename__ = "lead_source_cost_share"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    lead_source_group_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("lead_source_group.id", ondelete="CASCADE"), index=True)
    bearer_business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id", ondelete="CASCADE"))
    share_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    __table_args__ = (
        UniqueConstraint("lead_source_group_id", "bearer_business_id", name="uq_lead_source_cost_share"),
        CheckConstraint("share_pct >= 0 AND share_pct <= 100", name="ck_lead_source_cost_share_pct"),
    )


class LeadSourceDigest(Base):
    """The weekly coaching email for one lead-source group (§4.6, phase 6).

    Every value the legacy app kept in environment variables or code is a column here, edited in
    Settings: the schedule, the recipients, the ClickUp list, the model, and the coaching bar (the
    floor and target rate for each funnel transition). Off until an admin turns it on.

    `timezone` NULL means the workspace's own zone (`IntranetWorkspace.timezone`). The ClickUp token
    is not here: it is a tenant secret on an `integration` row (provider `clickup`).
    """
    __tablename__ = "lead_source_digest"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    lead_source_group_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("lead_source_group.id", ondelete="CASCADE"), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    send_weekday: Mapped[int] = mapped_column(SmallInteger, default=0)    # 0 = Monday
    send_hour: Mapped[int] = mapped_column(SmallInteger, default=6)
    send_minute: Mapped[int] = mapped_column(SmallInteger, default=0)
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    recipients: Mapped[list] = mapped_column(JSONType, default=list)
    unsubscribed: Mapped[list] = mapped_column(JSONType, default=list)
    max_agents: Mapped[int] = mapped_column(SmallInteger, default=6)
    min_leads: Mapped[int] = mapped_column(SmallInteger, default=1)
    include_reinforce: Mapped[bool] = mapped_column(Boolean, default=True)
    # {"lead_contacted": {"floor": 0.85, "target": 0.90}, ...} plus the speed/attempt/channel bars.
    benchmarks: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    clickup_list_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    clickup_assignee: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent_map: Mapped[dict | None] = mapped_column(JSONType, nullable=True)   # agent name -> ClickUp user id
    model: Mapped[str] = mapped_column(String(80), default="claude-sonnet-4-6")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class LeadSourceDigestDelivery(Base):
    """One send of a digest: the scheduled one for a week, or a test.

    `run_key` is what makes a week send once: `week:2026-11-09` for the scheduled delivery of the week
    ending that day, `test:<uuid>` for each test send. A second tick for the same week finds the row
    and does nothing. `attempts` stops at three, then the row is `failed`.
    """
    __tablename__ = "lead_source_digest_delivery"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    digest_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("lead_source_digest.id", ondelete="CASCADE"), index=True)
    run_key: Mapped[str] = mapped_column(String(64))
    week_ending: Mapped[date] = mapped_column(Date)
    is_test: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(12), default="queued")   # queued | sent | failed | skipped
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    recipients: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    subject: Mapped[str | None] = mapped_column(String(300), nullable=True)
    model_used: Mapped[str | None] = mapped_column(String(80), nullable=True)
    agents: Mapped[list | None] = mapped_column(JSONType, nullable=True)        # names in the email
    clickup_tasks: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("digest_id", "run_key", name="uq_lead_source_digest_run"),
    )


class PLSnapshot(Base):
    """One QuickBooks ProfitAndLoss summary per business per period."""
    __tablename__ = "pl_snapshot"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    revenue: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    cogs: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    gross_profit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    opex: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    noi: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    net_income: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    source: Mapped[str] = mapped_column(String(16), default="qbo")
    realm_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    books_closed: Mapped[bool] = mapped_column(Boolean, default=False)  # clears the Booked "close in progress" flag
    pulled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "business_id", "period_start", "period_end", name="uq_pl_period"),
    )


class CashSnapshot(Base):
    """Cash on hand from the QBO BalanceSheet (bank accounts)."""
    __tablename__ = "cash_snapshot"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("business.id"), nullable=True)
    as_of: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)


class SyncRun(Base):
    __tablename__ = "sync_run"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(24))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="running")  # running|ok|error
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    stats: Mapped[dict | None] = mapped_column(JSONType, nullable=True)  # {"records": 412, "seconds": 3.1}


class MetricRecord(Base):
    """Flexible records behind non-real-estate metrics (Go High Level: members,
    subscriptions, event registrations). Also feeds the audit drawer."""
    __tablename__ = "metric_record"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"))
    source: Mapped[str] = mapped_column(String(24))          # ghl
    kind: Mapped[str] = mapped_column(String(32))            # member | subscription | registration
    external_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)   # active | cancelled | registered
    segment: Mapped[str | None] = mapped_column(String(32), nullable=True)  # becollective | forum
    occurred_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "source", "kind", "external_id", name="uq_metricrec"),)


# ── Phase 3 stub (Arive / flywheel) — create the table, do not populate yet ──
class LoanRecord(Base):
    __tablename__ = "loan_record"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(24), default="arive")
    external_id: Mapped[str] = mapped_column(String(64))
    stage: Mapped[str | None] = mapped_column(String(40), nullable=True)  # preapproval|application|locked|funded
    borrower_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    borrower_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    loan_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    referring_agent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent.id"), nullable=True)
    matched_transaction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("transaction.id"), nullable=True)
    funded_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "source", "external_id", name="uq_loan_src_ext"),)


# ══ Axcion Books module (SPEC-books-module Part 1) ══════════════════════════
# Additive: Books runs the bookkeeping the Command Center reads. The scan pipeline
# and review draft write ONLY to these tables; QuickBooks write-back is a separate,
# feature-flagged, human-approved action. Nothing here replaces PLSnapshot (the
# dashboard's summary source of truth) — PLLine is the detail underneath it.

class BookTxn(Base):
    """One ledger transaction pulled from QBO — the unit the scan pipeline and
    approval queue operate on."""
    __tablename__ = "book_txn"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"))
    realm_id: Mapped[str] = mapped_column(String(64))                 # QBO company id (matches Integration.realm_id)
    qbo_type: Mapped[str] = mapped_column(String(24))                 # Purchase|Deposit|JournalEntry|Transfer|Bill|BillPayment
    qbo_id: Mapped[str] = mapped_column(String(32))
    sync_token: Mapped[str | None] = mapped_column(String(16), nullable=True)   # sparse-update write-back needs it
    txn_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    payee: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # The payee's QuickBooks id: `EntityRef.value` on a Purchase, `VendorRef.value` on a Bill. The
    # name above is for people; this is what a lead-source spend rule matches (spec §4.7).
    vendor_qbo_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # A Purchase with `Credit: true` is a refund to the card, not more spend. Its lines carry no
    # posting type, so this flag is the only thing that tells a refund from a charge.
    purchase_credit: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    memo: Mapped[str | None] = mapped_column(Text, nullable=True)
    account_label: Mapped[str | None] = mapped_column(String(200), nullable=True)   # current category
    account_qbo_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bank_account_label: Mapped[str | None] = mapped_column(String(200), nullable=True)  # feed it rode in on
    came_categorized: Mapped[bool] = mapped_column(Boolean, default=False)  # arrived on a real (non-suspense) account
    scan_state: Mapped[str] = mapped_column(String(16), default="pending")
        # pending -> (cleared | needs_approval | escalated) -> approved -> posted
    suggestion: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
        # {"category", "account_qbo_id", "confidence", "reason"}
    flags: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
        # {"anomaly", "intercompany", "first_vendor", "over_band", "possible_1099", "multi_line"}
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
        # {"action": "approve"|"recategorize"|"escalate"|"ic_characterized", "category", ...}
    posted_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # write-back only
    # The bill this payment settles, when Acumyn approved it before the money moved. A txn
    # carrying one SKIPS the scan queue — it was coded and approved by a human already, and
    # re-reviewing it is the duplicated work this module exists to remove. Deliberately NOT in
    # books_sync._TXN_SOURCE_KEYS: a re-sync must never clear it.
    payable_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True, index=True)
    __table_args__ = (UniqueConstraint("tenant_id", "realm_id", "qbo_type", "qbo_id", name="uq_booktxn_src"),)


class BookTxnLine(Base):
    """One QuickBooks line on one `BookTxn` — its own account, its own amount.

    `BookTxn` keeps the header: one amount, and the FIRST category line's account
    (`books_sync._txn_to_row`). That is right for the review queue, where the unit of work is
    the transaction, and wrong for anything that has to tie to a trial balance: a four-line
    purchase charges its whole header amount to line one's account and nothing to the other
    three. The gap is real money — the Books Cleanup tab reports it per account as
    "transactions short by" — and it is almost all journal entries (99.7% of them are
    multi-line, against 0.8% of purchases; measured on production 2026-10-27).

    Storing the lines costs no extra QuickBooks calls. `sync_qbo_txns` already receives
    `obj["Line"]` and discards everything after the first category line.

    `amount` IS NOT NORMALIZED. It is QBO's own line `Amount`, a magnitude, with direction
    carried by `posting_type` (journal entries) and `detail_type` (everything else).
    `AccountPeriodBalance` normalizes to debit-positive once at ingest and says so, and the
    temptation here is to copy that — but a trial balance arrives with mixed conventions and
    these objects do not, so normalizing would mean DECIDING the sign of an income line against
    no evidence. Phase 2 checks line sums against `AccountPeriodBalance` per account per month;
    the reader applies the convention once that check exists, and until then no consumer may
    assume one.
    """
    __tablename__ = "book_txn_line"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    book_txn_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("book_txn.id", ondelete="CASCADE"), index=True)
    # Position in `obj["Line"]`, 0-based. QBO's own LineNum is absent on some entities and is
    # not contiguous once a line has been deleted, so the array index is the stable key.
    line_num: Mapped[int] = mapped_column(Integer)
    qbo_line_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # AccountBasedExpenseLineDetail (29, the longest) | DepositLineDetail | JournalEntryLineDetail
    # | ItemBasedExpenseLineDetail | SalesItemLineDetail | DescriptionOnly
    detail_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    account_label: Mapped[str | None] = mapped_column(String(200), nullable=True)
    account_qbo_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    posting_type: Mapped[str | None] = mapped_column(String(6), nullable=True)   # debit | credit
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    payee: Mapped[str | None] = mapped_column(String(200), nullable=True)        # line-level Entity
    class_label: Mapped[str | None] = mapped_column(String(200), nullable=True)  # QBO Class
    __table_args__ = (
        UniqueConstraint("book_txn_id", "line_num", name="uq_book_txn_line"),
        # The allocation engine asks which lines hit an account, then joins for the date.
        Index("ix_book_txn_line_account", "tenant_id", "account_qbo_id"),
    )


class PLLine(Base):
    """Account-level P&L detail behind PLSnapshot group totals — feeds the P&L page.
    The (business, period) sum of section lines ties to the snapshot (Part 7 invariant)."""
    __tablename__ = "pl_line"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    section: Mapped[str] = mapped_column(String(16))                  # income | cogs | expense | other
    parent: Mapped[str | None] = mapped_column(String(200), nullable=True)   # report group header path (e.g. Marketing)
    label: Mapped[str] = mapped_column(String(200))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    position: Mapped[int] = mapped_column(Integer, default=0)         # preserve report row order
    __table_args__ = (
        UniqueConstraint("tenant_id", "business_id", "period_start", "period_end",
                         "section", "parent", "label", name="uq_pl_line"),
    )


class ICRule(Base):
    """CFO-set intercompany policy. Transfers matching a rule flow through; everything
    else stops and escalates (never guessed)."""
    __tablename__ = "ic_rule"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(200))                  # "Office rent to holding LLC"
    from_business_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("business.id"), nullable=True)  # null = any
    to_business_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("business.id"), nullable=True)    # null = any
    characterization: Mapped[str] = mapped_column(String(24))        # loan|distribution|contribution|shared_expense|rent|payroll_alloc
    monthly_cap: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)  # null = no cap; over cap escalates
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ICLink(Base):
    """One intercompany movement — two BookTxn sides tied together, or one side awaiting
    its match / a human characterization. Open (non-tied) links block the close."""
    __tablename__ = "ic_link"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    from_business_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("business.id"))
    to_business_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("business.id"))
    from_txn_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("book_txn.id"), nullable=True)
    to_txn_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("book_txn.id"), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    occurred_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="unmatched")
        # unmatched -> matched -> (auto_tied | escalated) -> characterized -> tied
    characterization: Mapped[str | None] = mapped_column(String(24), nullable=True)
    rule_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("ic_rule.id"), nullable=True)  # set when a rule auto-tied it
    decided_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class ClosePeriod(Base):
    """Month-end close checklist state, one row per business per month."""
    __tablename__ = "close_period"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"))
    period: Mapped[date] = mapped_column(Date)                       # month start
    steps: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
        # {"bank_rec", "card_rec", "intercompany", "accruals", "statements"} bools
    status: Mapped[str] = mapped_column(String(16), default="open")  # open | closed
    closed_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "business_id", "period", name="uq_close_period"),)


class BooksReview(Base):
    """Claude's drafted monthly narrative. Draft until the CFO signs off; Claude never
    posts to the official record."""
    __tablename__ = "books_review"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    period: Mapped[date] = mapped_column(Date)                       # month start
    body: Mapped[str] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | signed
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    signed_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "period", name="uq_books_review"),)


# ── Axcion Binder module (SPEC-binder-module Part 1) ─────────────────────────
# A document-driven obligation engine. LegalEntity is tenant data (user-created,
# never seeded); JurisdictionRule is product reference data (seeded). Every
# Obligation is human-confirmed before it is tracked — enforced in the service
# layer, never auto-committed by extraction.

class LegalEntity(Base):
    """Every LLC / corp in the portfolio. The Binder's unit; broader than Business
    (most are holding entities with no P&L). Created/edited by the user in the UI,
    one entity at a time — never seeded, hardcoded, or shipped in a migration."""
    __tablename__ = "legal_entity"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    legal_name: Mapped[str] = mapped_column(String(200))           # "Utah Life Real Estate Group, LLC"
    nickname: Mapped[str | None] = mapped_column(String(120), nullable=True)  # "The Team"
    description: Mapped[str | None] = mapped_column(Text, nullable=True)      # the "what they pay for" note
    entity_type: Mapped[str | None] = mapped_column(String(24), nullable=True)   # llc | s_corp | c_corp | partnership | trust
    jurisdiction: Mapped[str | None] = mapped_column(String(2), nullable=True)   # state code: "UT" | "AZ"
    formation_date: Mapped[date | None] = mapped_column(Date, nullable=True)     # anchor for annual-report derivation
    ein: Mapped[str | None] = mapped_column(String(32), nullable=True)           # stored as-is for v1 (Part 14 security note)
    entity_group: Mapped[str] = mapped_column(String(16), default="operating")   # operating | holding (drives the matrix split)
    ownership: Mapped[str | None] = mapped_column(String(16), nullable=True)     # "100%", "70%", "50%"
    business_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("business.id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", "legal_name", name="uq_legal_entity"),)


class BinderDocument(Base):
    """A stored document. Evidence behind obligations, or filed on its own."""
    __tablename__ = "binder_document"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("legal_entity.id"), nullable=True)  # null until matched + confirmed
    filename: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(24), default="other")   # formation|insurance|tax|lease|registered_agent|estate|other
    storage_ref: Mapped[str | None] = mapped_column(String(500), nullable=True)   # key/path in storage (Part 2)
    content_hash: Mapped[str] = mapped_column(String(64))                # sha256, dedup
    uploaded_via: Mapped[str] = mapped_column(String(16), default="upload")  # upload | email | folder
    extracted: Mapped[dict | None] = mapped_column(JSONType, nullable=True)  # cached raw extraction (incl. entity_attributes)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", "content_hash", name="uq_binder_doc_hash"),)


class Obligation(Base):
    """A tracked obligation. Feeds the matrix. Created ONLY by human confirm — every
    row carries a confirmed_by user (invariant 1)."""
    __tablename__ = "obligation"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("legal_entity.id"))
    kind: Mapped[str] = mapped_column(String(24))            # annual_report|registered_agent|insurance|boi|federal_tax|state_tax|estimated_payments|lease
    jurisdiction: Mapped[str | None] = mapped_column(String(2), nullable=True)
    applicable: Mapped[bool] = mapped_column(Boolean, default=True)      # false -> renders "n/a"
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    cadence: Mapped[str] = mapped_column(String(16), default="annual")   # annual|quarterly|biennial|one_time|none
    lead_days: Mapped[int] = mapped_column(Integer, default=45)          # flag window
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("binder_document.id"), nullable=True)
    rule_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("jurisdiction_rule.id"), nullable=True)
    last_completed: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)  # NOT NULL in practice (invariant 1)
    last_reminded_stage: Mapped[str | None] = mapped_column(String(12), nullable=True)  # none|lead|urgent|overdue
    last_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)                  # cached AI "why" explanation
    ai_summary_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "entity_id", "kind", name="uq_obligation"),)


class ProposedObligation(Base):
    """Claude's derivation from a document. NEVER a tracked obligation until a human
    confirms it — the only thing the extraction pipeline writes (with BinderDocument.extracted)."""
    __tablename__ = "proposed_obligation"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("binder_document.id"))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("legal_entity.id"), nullable=True)  # best guess (null if none)
    entity_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    entity_candidates: Mapped[list | None] = mapped_column(JSONType, nullable=True)  # [{entity_id,name,score}] when ambiguous
    kind: Mapped[str] = mapped_column(String(24))
    method: Mapped[str] = mapped_column(String(8))          # read | rule
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    proposed: Mapped[dict | None] = mapped_column(JSONType, nullable=True)  # {due_date, lead_days, cadence, fields:[[k,v]], jurisdiction?}
    basis: Mapped[str | None] = mapped_column(Text, nullable=True)          # Claude's plain-English derivation
    flavor: Mapped[str] = mapped_column(String(12), default="normal")       # normal | gap | renewal
    renewal_of_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("obligation.id"), nullable=True)
    state: Mapped[str] = mapped_column(String(12), default="pending")       # pending | confirmed | dismissed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class JurisdictionRule(Base):
    """The rules engine (reference data): turns an anchor into a schedule. tenant_id NULL
    means a shared system rule (seeded, Part 4); a tenant may add overrides. The one
    table not strictly tenant-scoped, because jurisdiction rules are not tenant-specific."""
    __tablename__ = "jurisdiction_rule"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), nullable=True, index=True)  # null = system default
    jurisdiction: Mapped[str | None] = mapped_column(String(2), nullable=True)   # state code; null = federal/any
    entity_type: Mapped[str | None] = mapped_column(String(24), nullable=True)   # applies to which types; null = any
    kind: Mapped[str] = mapped_column(String(24))              # obligation kind this rule produces
    cadence: Mapped[str] = mapped_column(String(16))           # annual|quarterly|biennial|one_time|none
    derivation: Mapped[str] = mapped_column(String(24))        # anniversary_month_end|fixed_date|entity_type_calendar|not_applicable|manual
    params: Mapped[dict | None] = mapped_column(JSONType, nullable=True)  # {month, day, offset_days, quarters:[...]}
    lead_days_default: Mapped[int] = mapped_column(Integer, default=45)
    last_verified: Mapped[date] = mapped_column(Date, server_default=func.current_date())  # when a human last checked this is current
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)          # citation / where the rule comes from
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Launch(Base):
    """A single cohort launch (beCollective) tracked against a revenue goal. Config is
    tenant-editable; the current metrics are computed on read from synced opportunity
    data + this config. "ARR" here = annualized revenue ADDED by this cohort (Spring's
    loose usage), not a recurring subscription — renewals live on the other sections."""
    __tablename__ = "launch"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    program: Mapped[str] = mapped_column(String(80), default="beCollective")
    event_start: Mapped[date | None] = mapped_column(Date, nullable=True)      # live event start
    event_end: Mapped[date | None] = mapped_column(Date, nullable=True)        # live event end
    window_start: Mapped[date] = mapped_column(Date)                           # cart opens
    window_end: Mapped[date] = mapped_column(Date)                            # cart closes
    goal_arr: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    ticket_pif: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    ticket_plan: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    plan_installments: Mapped[int] = mapped_column(Integer, default=12)
    mix_pif: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=Decimal("0.50"))   # assumption only
    pipeline_match: Mapped[str] = mapped_column(String(160))                   # GHL pipeline name or id
    cohort_value: Mapped[str | None] = mapped_column(String(80), nullable=True)  # Cohort opp-field value
    pace_model: Mapped[str] = mapped_column(String(10), default="linear")      # linear | curve
    pace_tolerance: Mapped[Decimal] = mapped_column(Numeric(4, 3), default=Decimal("0.100"))  # fraction of goal
    won_grace_days: Mapped[int] = mapped_column(Integer, default=7)            # won-date guard slack past window
    # Goal basis: "arr" → seat_target = ceil(goal_arr/blended); "seats" → seat_target = seat_goal.
    goal_basis: Mapped[str] = mapped_column(String(8), default="arr")          # arr | seats
    seat_goal: Mapped[int | None] = mapped_column(Integer, nullable=True)      # target members when goal_basis=seats
    # ── The Shift (lead-up webinar) — the top-of-funnel layer that feeds memberships.
    #    Registrants pace against an empirical cumulative curve (pace_model="curve"), and a
    #    reg→member ratio (seat_goal / shift_goal) projects the downstream membership goal. ──
    shift_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    shift_event_date: Mapped[date | None] = mapped_column(Date, nullable=True)          # the "0 days to event" anchor
    shift_goal: Mapped[int | None] = mapped_column(Integer, nullable=True)              # registrant goal
    shift_reg_tag: Mapped[str | None] = mapped_column(String(80), nullable=True)        # legacy single GHL tag
    shift_reg_tags: Mapped[list | None] = mapped_column(JSONType, nullable=True)        # GHL tags that mark a registrant
    shift_campaign_match: Mapped[str | None] = mapped_column(String(80), nullable=True)  # utm_campaign substring for Shift-scoped attribution
    shift_actual: Mapped[int | None] = mapped_column(Integer, nullable=True)            # manual seed / fallback count
    shift_pace_curve: Mapped[dict | None] = mapped_column(JSONType, nullable=True)      # {days_to_event: cum_fraction}
    shift_pace_tolerance: Mapped[Decimal] = mapped_column(Numeric(4, 3), default=Decimal("0.080"))
    stage_map: Mapped[dict] = mapped_column(JSONType)                          # group -> [raw stage substrings]
    payment_plan_map: Mapped[dict] = mapped_column(JSONType)                   # {"pif":[...], "plan":[...]}
    # ── Sales Desk / pricing v2 (SPEC-becollective-salesdesk §4–5). price_map supersedes the
    #    two-price ticket_pif/ticket_plan model above (kept until the compute rewrite lands, so
    #    the live Launch tab keeps working); default_tz localizes the prose Call Time; and
    #    history_since marks the first sync with the append-only SalesCall event log live. ──
    price_map: Mapped[dict | None] = mapped_column(JSONType, nullable=True)    # {type:{acv,upfront,monthly,months,provisional}}
    default_tz: Mapped[str] = mapped_column(String(48), default="America/Denver")
    history_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # first sync with the event log live
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class LaunchWeekly(Base):
    """Rolling weekly momentum store — the one launch metric that needs history (opt-ins,
    calls, closes, cumulative enrolled). The sync upserts the current ISO-week row."""
    __tablename__ = "launch_weekly"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    launch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("launch.id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date)             # Monday of the ISO week
    optins: Mapped[int] = mapped_column(Integer, default=0)
    calls: Mapped[int] = mapped_column(Integer, default=0)
    calls_source: Mapped[str] = mapped_column(String(16), default="proxy")   # appointments | proxy
    closes: Mapped[int] = mapped_column(Integer, default=0)
    enrolled_cum: Mapped[int] = mapped_column(Integer, default=0)  # cumulative enrolled seats at week end
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("launch_id", "week_start", name="uq_launch_week"),)


# ── Sales Desk (SPEC-becollective-salesdesk §4) — the rep-level call-throughput view.
#    GHL holds only CURRENT state (Call Outcome is the latest value); the Desk needs HISTORY,
#    so it maintains an append-only event log built by diffing successive syncs. Every rate on
#    the tab is computed from this log, never from live GHL fields. ────────────────────────────
class SalesCall(Base):
    """One row per distinct booking attempt. Append-only in spirit: a rebook creates a NEW row
    rather than mutating the old one, so a no-show survives a later show (spec §3)."""
    __tablename__ = "sales_call"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    launch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("launch.id", ondelete="CASCADE"), index=True)
    opportunity_id: Mapped[str] = mapped_column(String(64), index=True)              # GHL opp id
    contact_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    contact_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    booking_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    rep_email: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    call_time_raw: Mapped[str | None] = mapped_column(String(120), nullable=True)
    call_time_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # parsed; null if unparseable
    outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)           # Showed | No Show | Cancelled | Rescheduled
    outcome_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)      # when Axcion first observed it
    payment_type: Mapped[str | None] = mapped_column(String(24), nullable=True)      # PIF | Financed | Monthly | Custom (§6.1) — feeds the payment mix
    # ── recording. meeting_url arrives from GHL's "Appointment Link" the moment the call is
    # booked; everything below is written by the bot scheduler and the Recall webhook. All
    # nullable — a call with no recording is normal, not an error.
    meeting_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    recall_bot_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    recording_status: Mapped[str | None] = mapped_column(String(32), nullable=True)  # scheduled | waiting | recording | done | failed
    recording_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    recording_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # How many times the transcript fetch has been tried. Without it, a row whose transcript
    # never arrives held a slot in every batch forever and starved everything behind it.
    transcript_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)                  # false once superseded by a rebook
    # A Recall bot belongs to exactly ONE call. The column was merely indexed, so nothing
    # stopped two rows sharing a bot id — and apply_bot_status resolves the webhook's bot with
    # .first(), which would then serve one client's recording on another's Watch link. Partial
    # so the many NULLs are unconstrained (see migration 0044).
    __table_args__ = (Index("uq_sales_call_recall_bot", "recall_bot_id", unique=True,
                            sqlite_where=text("recall_bot_id IS NOT NULL"),
                            postgresql_where=text("recall_bot_id IS NOT NULL")),
                      UniqueConstraint("tenant_id", "opportunity_id", "booking_id",
                                       name="uq_sales_call_booking"),)


class CallTranscript(Base):
    """The words of one recorded call, stored so the corpus can be queried.

    Deliberately one row per CALL, not per segment: ~250 calls a month means ~3k rows a year
    rather than a million, and every question worth asking ("which calls mentioned price")
    is a search over `text` followed by a jump into `segments` for the moment.

    Connor's calls (2026-08-19): store rather than fetch-on-demand, because search and
    trend analysis are the whole point; keep for ONE YEAR, hence purge_after; visible to
    anyone with Sales Desk access, so there is no per-rep scoping here - authorization is
    the tab, exactly like the rest of the Desk. Never exposed on the public share pages.
    """
    __tablename__ = "call_transcript"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    sales_call_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sales_call.id", ondelete="CASCADE"), index=True, unique=True)
    recall_bot_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    # [{speaker, start, end, text}] — start/end are seconds from the top of the recording, so
    # a click in the UI can seek the video straight to that moment.
    segments: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)          # flattened, for search
    speakers: Mapped[dict | None] = mapped_column(JSONType, nullable=True)  # {name: seconds} -> talk ratio
    # [{start, title, len}] — topic segmentation, generated once from `segments` after the
    # transcript lands. Nullable on purpose and never backfilled on read: null means "not
    # generated yet", [] means "generated and this call had no discernible structure", and the
    # UI hides the rail for both. Lives on this row so it purges with the words it describes.
    chapters: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    chapters_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Chaptering attempts. The failure path leaves chapters_at NULL on purpose, so without a
    # counter a call the model keeps failing on was re-sent to Anthropic every 15 minutes,
    # forever — the only unbounded spend loop in the module, and it predates multi-tenancy.
    chapter_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # A verbatim record of a client conversation is not something to keep by accident. The
    # purge job deletes on this date; it is set at write time, never inferred later.
    purge_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)


class SalesCallChange(Base):
    """Audit of every field change the sync observed. Diagnostics + the Data Health strip;
    never the basis for headline counts (spec §4)."""
    __tablename__ = "sales_call_change"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    sales_call_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sales_call.id", ondelete="CASCADE"), index=True)
    field: Mapped[str] = mapped_column(String(32))                                   # outcome | rep_email | booking_id | call_time
    old_value: Mapped[str | None] = mapped_column(String(160), nullable=True)
    new_value: Mapped[str | None] = mapped_column(String(160), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SalesRep(Base):
    """Rep roster: email is the key, display name is presentation (spec §4)."""
    __tablename__ = "sales_rep"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(160))
    display_name: Mapped[str] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Commission rate, percent (12.5 = 12.5%). Null means "not set" and is NOT zero — a rep
    # with no rate is reported as an exception rather than silently earning nothing.
    commission_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 3), nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_sales_rep_email"),)


# ── Commissions (beCollective Sales Desk) ────────────────────────────────────
# Commission is owed on cash that ARRIVED, not on contracts signed: a $14,400 plan pays its
# rep $1,200 at a time. So the unit here is one payment, not one member — a member appears
# once a month for as long as they keep paying.


class CommissionPayment(Base):
    """One cash event, attributed to the rep who closed the member.

    Keyed on the PROVIDER's transaction id, which is what makes a re-sync idempotent and is
    the first half of the no-double-pay guarantee. The second half is `statement_id`: once a
    payment belongs to a closed statement it is frozen, and a later sync must not move it,
    re-rate it, or re-attribute it however much the opportunity changes afterwards. Paying a
    rep twice for the same dollar is the failure this table exists to make impossible.

    `rep_email` is nullable on purpose. An unattributed payment is a real and recurring state
    (an opportunity with no Sales Rep set), and it has to be visible and payable-to-nobody
    rather than dropped from a report somebody invoices against.
    """
    __tablename__ = "commission_payment"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    launch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("launch.id", ondelete="CASCADE"), index=True)
    external_id: Mapped[str] = mapped_column(String(64))          # provider transaction id
    provider: Mapped[str] = mapped_column(String(24), default="ghl")
    contact_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    opportunity_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    member_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    rep_email: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    payment_type: Mapped[str | None] = mapped_column(String(24), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))        # net of refunds
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    statement_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("commission_statement.id", ondelete="SET NULL"), index=True, nullable=True)
    # Frozen when the statement closes. The rate lives on the rep and rates change; a closed
    # statement that re-reads the current rate would quietly restate an invoice already sent.
    rate_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 3), nullable=True)
    commission_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "provider", "external_id", name="uq_commission_payment_ext"),
        Index("ix_commission_payment_period", "tenant_id", "launch_id", "paid_at"),
    )


class CommissionStatement(Base):
    """A month, closed. A row here means the period is settled and its payments are locked.

    An OPEN month has no row — it is computed from the payments themselves — so the presence
    of a statement is the whole state machine, and there is no way to be half-closed.
    """
    __tablename__ = "commission_statement"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    launch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("launch.id", ondelete="CASCADE"), index=True)
    period: Mapped[str] = mapped_column(String(7))                 # "2026-09"
    total_cash: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    total_commission: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    payment_count: Mapped[int] = mapped_column(Integer, default=0)
    vendor_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("vendor.id", ondelete="SET NULL"), nullable=True)
    payable_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("payable.id", ondelete="SET NULL"), nullable=True)
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "launch_id", "period", name="uq_commission_statement_period"),
    )


# ── AI Employees (SPEC-ai-employees-tab §3) ──────────────────────────────────
# An AI employee runs skills → drafts artifacts → a human approves before anything
# ships. AISkill is PRODUCT data (seeded, versioned); everything else is tenant data.
# PKs are GUID (repo convention, not the spec's int); JSONType (not JSONB). Governance:
# no auto-commit — runs land awaiting_approval, artifacts land draft.

class AISkill(Base):
    """Product-seeded skill definition (prompt template + output contract). Enabled per
    employee with per-tenant overrides; the seed row is never mutated by an override."""
    __tablename__ = "ai_skill"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    key: Mapped[str] = mapped_column(String(40), unique=True)          # audit, trend_brief, ...
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text)
    default_prompt: Mapped[str] = mapped_column(Text)                  # template, {placeholders}
    default_schedule: Mapped[str | None] = mapped_column(String(60), nullable=True)  # cron or null (manual)
    artifact_kinds: Mapped[list] = mapped_column(JSONType, default=list)    # ["audit"] etc.
    output_contract: Mapped[dict] = mapped_column(JSONType, default=dict)   # JSON schema the run must satisfy
    version: Mapped[int] = mapped_column(Integer, default=1)


class AIEmployee(Base):
    __tablename__ = "ai_employee"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    role_title: Mapped[str] = mapped_column(String(80))
    avatar_color: Mapped[str] = mapped_column(String(7), default="#227175")
    status: Mapped[str] = mapped_column(String(12), default="active")
        # active | paused | archived. `archived` was missing from this comment while the router
        # both sets it and filters on it — and a value nobody has written down is one the next
        # reader has to discover from a bug.
    writeback_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    config: Mapped[dict] = mapped_column(JSONType, default=dict)        # brand_doc_refs, timezone, quiet_hours, budget knobs
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class AIEmployeeSkill(Base):
    __tablename__ = "ai_employee_skill"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("ai_employee.id", ondelete="CASCADE"), index=True)
    skill_key: Mapped[str] = mapped_column(String(40))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    prompt_override: Mapped[str | None] = mapped_column(Text, nullable=True)
    schedule_override: Mapped[str | None] = mapped_column(String(60), nullable=True)   # cron; null = skill default
    config: Mapped[dict] = mapped_column(JSONType, default=dict)        # skill knobs (Section 5) incl. condition builder
    seed_version: Mapped[int] = mapped_column(Integer, default=1)       # seed version the override was written against
    __table_args__ = (UniqueConstraint("employee_id", "skill_key", name="uq_ai_emp_skill"),)


class AIRun(Base):
    __tablename__ = "ai_run"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("ai_employee.id", ondelete="CASCADE"), index=True)
    skill_key: Mapped[str] = mapped_column(String(40))
    trigger: Mapped[str] = mapped_column(String(12))                   # manual | scheduled | condition
    status: Mapped[str] = mapped_column(String(20), default="queued")
        # queued | running | awaiting_approval | approved | shipped | failed | dismissed | skipped_budget
    trigger_context: Mapped[dict | None] = mapped_column(JSONType, nullable=True)  # {source,label,title,facts} (the EVENT)
    context: Mapped[dict | None] = mapped_column(JSONType, nullable=True)          # pasted source material / pacing facts
    reads: Mapped[list] = mapped_column(JSONType, default=list)        # the diagnosis lines
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)   # one-line, for the run list
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (Index("ix_ai_run_te", "tenant_id", "employee_id"),
                      Index("ix_ai_run_ts", "tenant_id", "status"))


class AIArtifact(Base):
    __tablename__ = "ai_artifact"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("ai_run.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))                     # audit|trend|strategy|design|script|measure
    lane: Mapped[str] = mapped_column(String(20))                     # Intel|Strategy|Creative|Tracking
    title: Mapped[str] = mapped_column(String(160))
    dest_label: Mapped[str | None] = mapped_column(String(60), nullable=True)   # "Claude in Chrome", "GoHighLevel", ...
    payload: Mapped[dict] = mapped_column(JSONType, default=dict)      # shape = mockup preview object
    state: Mapped[str] = mapped_column(String(12), default="draft")    # draft | approved | shipped | dismissed
    approved_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (Index("ix_ai_artifact_tr", "tenant_id", "run_id"),)


class AIRosterAccount(Base):
    __tablename__ = "ai_roster_account"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("ai_employee.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(20), default="instagram")
    handle: Mapped[str] = mapped_column(String(80))
    why: Mapped[str | None] = mapped_column(Text, nullable=True)       # human note on why they're watched
    status: Mapped[str] = mapped_column(String(12), default="watch")   # watch | active | archived
    added_by: Mapped[str] = mapped_column(String(12), default="human") # human | ai (watchlist extension)
    score_overlap: Mapped[int] = mapped_column(Integer, default=0)     # 0-5 audience overlap
    score_offer: Mapped[int] = mapped_column(Integer, default=0)       # 0-5 offer similarity
    score_perf: Mapped[int] = mapped_column(Integer, default=0)        # 0-5 recent performance
    in_launch: Mapped[bool] = mapped_column(Boolean, default=False)
    last_audited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (Index("ix_ai_roster_te", "tenant_id", "employee_id"),)   # priority is computed, not stored


class AIIntelEntry(Base):
    """The compounding pattern library — findings a run files, tagged, retained per settings."""
    __tablename__ = "ai_intel_entry"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("ai_employee.id", ondelete="CASCADE"), index=True)
    source_run_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("ai_run.id"), nullable=True)
    finding: Mapped[str] = mapped_column(Text)
    tags: Mapped[list] = mapped_column(JSONType, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AIMediaAsset(Base):
    """Summer's media library — b-roll, stock, past-event photos she pulls from to build content.
    Blob lives in object storage (R2, shared with the Binder via binder_storage); the row is the
    searchable catalog. `description`/`tags` are what a text model references (Stage 2 auto-captions
    images via a vision pass); the cascade's carousel/reel steps select assets by them (Stage 3)."""
    __tablename__ = "ai_media_asset"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("ai_employee.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="stock")   # broll | stock | event | logo | other
    title: Mapped[str] = mapped_column(String(160), default="")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)   # caption (manual now, auto later)
    tags: Mapped[list] = mapped_column(JSONType, default=list)
    storage_ref: Mapped[str] = mapped_column(String(400))                 # opaque R2/fs key
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(80), default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (Index("ix_ai_media_te", "tenant_id", "employee_id"),)


# ── ULRG L10 Scorecard + Team Rooms (SPEC-ulrg-scorecard Part 2) ──────────────
# Replaces the EOS L10 Google Sheet. Values stored ASCENDING (oldest first), reversed only at
# render. Three row types (flow/rate/snapshot); snapshot never carries a cumulative block. Nothing
# is hardcoded to Spring — groups/metrics are tenant data (seeded per tenant); a new tenant gets none.

class ScorecardGroup(Base):
    __tablename__ = "scorecard_group"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    # NULL = a WORKSPACE board (the Portfolio scorecard), owned by no business. Every per-business board
    # filters on its own business_id, so a workspace group can never leak onto one.
    business_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("business.id"), nullable=True, index=True)
    key: Mapped[str] = mapped_column(String(40))                  # davis | slc | utco | overall
    name: Mapped[str] = mapped_column(String(120))
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    owner_name: Mapped[str | None] = mapped_column(String(120), nullable=True)   # display when no user row
    is_team_room: Mapped[bool] = mapped_column(Boolean, default=True)            # 'overall' is False
    read: Mapped[str | None] = mapped_column(Text, nullable=True)                # authored per group (Part 5.1)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # Sisu office group_id this team maps to (43958=Davis, 43957=Salt Lake, 45345=Utah County for
    # Spring) — tenant data set by the seed, drives per-team resolver attribution. NULL for 'overall'.
    sisu_group_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The loan officer this group reports on (their Arive originator email) — the lending board's
    # counterpart to sisu_group_id, scoping its resolvers to one LO. NULL = not an LO group.
    lo_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    owner_photo_ref: Mapped[str | None] = mapped_column(String(300), nullable=True)   # headshot in object storage
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))   # soft-remove an office
    # Enterprise board (Spring B tiers). Null on every older board, so ULRG / Sympli / Portfolio
    # keep rendering exactly as they do. lens picks the view; dept_* groups a department's seats.
    season: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reviewed_in: Mapped[str | None] = mapped_column(String(160), nullable=True)
    lens: Mapped[str | None] = mapped_column(String(16), nullable=True)   # l10|dept|monthly|event|person|elsewhere
    dept_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    dept_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    lead_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "business_id", "key", name="uq_scorecard_group"),)


class ScorecardGate(Base):
    """A dated plan milestone on a board (the lending board's plan gates). Status is derived, never
    stored: done when done_on is set, missed once due_date has passed without it, otherwise due."""
    __tablename__ = "scorecard_gate"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("business.id"), index=True)
    due_date: Mapped[date] = mapped_column(Date)
    label: Mapped[str] = mapped_column(String(240))
    owner_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    done_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (UniqueConstraint("tenant_id", "business_id", "due_date", "label", name="uq_scorecard_gate"),)


class ScorecardMetric(Base):
    __tablename__ = "scorecard_metric"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    group_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("scorecard_group.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Null = track only (no color, no pace, no miss streak). 0 is a real "≤ 0" target only when
    # scores_zero is set; a stored 0 with scores_zero false stays track-only, which is what every
    # existing board already means by goal 0.
    goal: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    direction: Mapped[str] = mapped_column(String(4), default="gte")             # gte | lte
    type: Mapped[str] = mapped_column(String(10))                                # flow | rate | snapshot
    stage: Mapped[int | None] = mapped_column(Integer, nullable=True)            # funnel position, null off-funnel
    lever: Mapped[str | None] = mapped_column(String(12), nullable=True)         # volume | behavior
    source: Mapped[str] = mapped_column(String(12), default="manual")            # sisu | fub | ghl | manual
    resolver_key: Mapped[str | None] = mapped_column(String(60), nullable=True)
    source_spec: Mapped[dict | None] = mapped_column(JSONType, nullable=True)     # declarative auto-sync (Phase 2); wins over resolver_key
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    owner_initials: Mapped[str | None] = mapped_column(String(4), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Enterprise tiers. All null/default on older boards. slug is the stable seed key.
    tier: Mapped[str | None] = mapped_column(String(16), nullable=True)   # l10|dept|monthly|event|person|elsewhere
    cadence: Mapped[str] = mapped_column(String(12), default="weekly", server_default=text("'weekly'"))
    unit: Mapped[str] = mapped_column(String(8), default="count", server_default=text("'count'"))  # count|pct|usd
    target_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    slug: Mapped[str | None] = mapped_column(String(48), nullable=True)
    provenance: Mapped[str | None] = mapped_column(String(8), nullable=True)   # live|hand|sync
    provenance_from: Mapped[str | None] = mapped_column(String(40), nullable=True)
    provenance_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    scores_zero: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    cadence_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    check_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    why: Mapped[str | None] = mapped_column(Text, nullable=True)
    anchors: Mapped[list | None] = mapped_column(JSONType, nullable=True)


class ScorecardValue(Base):
    __tablename__ = "scorecard_value"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    metric_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("scorecard_metric.id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date)               # Monday of the ISO week
    value: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)   # null ≠ zero (uncollected)
    source: Mapped[str] = mapped_column(String(10), default="manual")             # resolver | manual
    entered_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("metric_id", "week_start", name="uq_scorecard_value"),)


class ScorecardBackfillMark(Base):
    """One row per completed one-time scorecard backfill. Presence means 'do not run again'."""
    __tablename__ = "scorecard_backfill_mark"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(64))
    stats: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="uq_scorecard_backfill_mark"),)


class ScorecardGoal(Base):
    """Per-period goal for a measurable (Phase C). Each measurement period keeps its own goals so
    past periods never shift when a new sprint's goals are set. Absent row → the metric's default
    goal (ScorecardMetric.goal). Unique per (metric, period)."""
    __tablename__ = "scorecard_goal"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    metric_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("scorecard_metric.id", ondelete="CASCADE"), index=True)
    period_key: Mapped[str] = mapped_column(String(40))
    goal: Mapped[Decimal] = mapped_column(Numeric(12, 4))                      # the WEEKLY goal
    # the whole-period total (e.g. 130 homes/quarter); the cumulative block tracks toward it. NULL →
    # cumulative falls back to weekly_goal × weeks. Only meaningful for flow metrics.
    cumulative_goal: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    __table_args__ = (UniqueConstraint("metric_id", "period_key", name="uq_scorecard_goal"),)


class TeamCommitment(Base):
    __tablename__ = "team_commitment"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    group_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("scorecard_group.id", ondelete="CASCADE"), index=True)
    period_month: Mapped[date] = mapped_column(Date)             # first of month
    kind: Mapped[str] = mapped_column(String(10))               # pace | rock | worklist
    title: Mapped[str] = mapped_column(String(200))
    target: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)   # null for worklists
    unit: Mapped[str | None] = mapped_column(String(24), nullable=True)
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    source: Mapped[str] = mapped_column(String(12), default="manual")
    resolver_key: Mapped[str | None] = mapped_column(String(60), nullable=True)
    config: Mapped[dict] = mapped_column(JSONType, default=dict)   # resolver args, e.g. {"sessions":[...]}
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    committed_ref_url: Mapped[str | None] = mapped_column(String(400), nullable=True)   # the ClickUp L10 task
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class TeamCommitmentProgress(Base):
    """Hand-tracked rock progress points (Part 2.5)."""
    __tablename__ = "team_commitment_progress"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    commitment_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("team_commitment.id", ondelete="CASCADE"), index=True)
    as_of: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    entered_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("commitment_id", "as_of", name="uq_commitment_progress"),)


class ShareLink(Base):
    """Read-only share token so the Scorecard / a Team Room can be embedded in ClickUp (Part 2.6)."""
    __tablename__ = "share_link"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    scope: Mapped[str] = mapped_column(String(24))               # <board>_scorecard (ulrg|springb|sympli|portfolio) | ulrg_team | sd_rep
    scope_ref: Mapped[str | None] = mapped_column(String(160), nullable=True)  # team key | rep email (sd_rep)
    token: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StandardAccount(Base):
    """The normalized chart every entity's books are rendered through
    (SPEC-chart-of-accounts, SPEC-coa-mapping-provenance 2.1).

    Tenant-scoped and editable, because the chart is a living policy document rather than a
    constant. Consolidation merges on `bucket`, never on `name` — merging by name is the
    failure mode the earlier COA review flagged, and this column is what replaces it.
    """
    __tablename__ = "standard_account"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(10))                 # e.g. "8010"; unique per tenant
    name: Mapped[str] = mapped_column(String(120))
    # One series, one meaning: 1000 asset, 2000 liability, 3000 equity, 4000 revenue
    # (4900 contra), 5000 cost of sale, 6000-8999 opex, 9000 below the operating line.
    bucket: Mapped[str] = mapped_column(String(32))               # see coa.BUCKETS
    statement: Mapped[str] = mapped_column(String(2))             # pl | bs
    section: Mapped[str] = mapped_column(String(16))
    # revenue | cogs | opex | other_income | other_expense | asset | liability | equity
    normal_balance: Mapped[str] = mapped_column(String(6))        # debit | credit
    # One level of nesting only — depth is enforced in the seeder and the admin UI, not by a
    # DB check, because SQLite (used by the test suite) will not enforce a recursive one.
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("standard_account.id", ondelete="SET NULL"), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # True for Due To / Due From and the 4700 intercompany revenue range. Drives BOTH the
    # consolidation elimination and the provenance-flag exemption, so the two share one
    # mechanism rather than drifting apart (SPEC 6.4).
    is_intercompany_account: Mapped[bool] = mapped_column(Boolean, default=False)
    # What links the chart to the Deferred Revenue schedule. An account marked `ratable` or
    # `event_date` carrying a balance on an entity with no matching schedule entry is a
    # close-blocking exception — that check belongs in the Balance Sheet Tie-Out.
    recognition: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # point_in_time | ratable | event_date | not_applicable
    archetypes: Mapped[list | None] = mapped_column(JSONType, nullable=True)  # which archetypes open it
    definition: Mapped[str | None] = mapped_column(Text, nullable=True)   # tooltip + policy memo
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_standard_account_code"),)


class CoaMapRule(Base):
    """A FullyQualifiedName-prefix rule that maps a whole QBO subtree to one standard account
    (SPEC-coa-mapping-provenance 2.3, extended after Phase 0 discovery).

    Phase 0 found that people-as-accounts are not scattered through the charts, they are
    concentrated in a handful of subtrees: ULRG's "61300 Contract Labor:Virtual Assistants:*",
    Spring B's "Contract Labor:*", beCollective's "Commissions:*". Without a rule, every new VA
    or new closer hired next month arrives as a fresh QBO account and trips the 5.3 unmapped
    guard — forever, on a statement that then refuses to render.

    The rule does NOT replace `coa_map`. On first sight of an account the sync consults the
    rules and writes a normal `coa_map` row, still keyed on `qbo_account_id`. Identity stays on
    the ID; the name is only ever the thing a human wrote a rule *about*.
    """
    __tablename__ = "coa_map_rule"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    # NULL means every entity in the tenant. "Contract Labor:" is a real subtree on Spring B
    # AND The Forum, so a portfolio-wide rule is the common case, not the exotic one.
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("business.id", ondelete="CASCADE"), nullable=True)
    match_type: Mapped[str] = mapped_column(String(8), default="prefix")   # prefix
    # Matched against FullyQualifiedName, case-insensitively. Longest matching prefix wins, so
    # "61300 Contract Labor:Virtual Assistants:" beats "61300 Contract Labor:" with no priority
    # column to get out of sync — two different prefixes of the same length cannot both match.
    pattern: Mapped[str] = mapped_column(String(300))
    standard_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("standard_account.id", ondelete="CASCADE"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)      # why this rule exists
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CoaMap(Base):
    """One row per QBO account per entity: the per-entity map into the standard chart
    (SPEC-coa-mapping-provenance 2.3). The heart of the mapping layer.

    Keyed on `qbo_account_id` and never on name. Names change, duplicate across entities, and
    QBO allows two accounts with the same name at different levels — ULRG carries account
    number 69000 twice, as "69000 Other Expense" and "69000 Insurance", both embedded in the
    NAME rather than in AcctNum. A name-keyed map silently merges those two.

    `standard_account_id IS NULL` means unmapped. A new QBO account is never silently dropped;
    it lands here unmapped and surfaces for a decision (5.1), and from Phase 3 an unmapped
    account WITH activity blocks the render rather than quietly omitting itself.
    """
    __tablename__ = "coa_map"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id", ondelete="CASCADE"), index=True)
    qbo_account_id: Mapped[str] = mapped_column(String(50))
    qbo_account_name: Mapped[str] = mapped_column(String(200))      # leaf name; display only
    # FullyQualifiedName, parent-first and colon-joined. Display only as far as identity goes,
    # but it IS what coa_map_rule matches on — ULRG nests five deep, so a leaf name like
    # "S. Wodrich" carries no meaning without the path above it.
    qbo_account_fqn: Mapped[str | None] = mapped_column(String(400), nullable=True)
    qbo_account_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    qbo_active: Mapped[bool] = mapped_column(Boolean, default=True)  # QBO's own Active flag
    standard_account_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("standard_account.id", ondelete="SET NULL"), nullable=True)
    # How this row got its standard account. A rule pass re-maps `rule` rows when the rule
    # changes and never touches a `manual` one — a human decision outranks a pattern.
    mapped_via: Mapped[str | None] = mapped_column(String(8), nullable=True)   # manual | rule
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("coa_map_rule.id", ondelete="SET NULL"), nullable=True)
    mapped_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    mapped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    is_ignored: Mapped[bool] = mapped_column(Boolean, default=False)
    ignore_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)  # required to ignore
    __table_args__ = (
        UniqueConstraint("tenant_id", "business_id", "qbo_account_id", name="uq_coa_map_account"),
    )


class AccountPeriodBalance(Base):
    """The pulled trial balance: one row per QBO account, per entity, per period
    (SPEC-coa-mapping-provenance 2.4). The ground truth the mapped statement must tie to.

    `amount` is stored **debit-positive, always** — assets and expenses positive, liabilities,
    equity and revenue negative. QBO hands back mixed conventions depending on the report, so
    the convention is applied once here at ingest by `coa_balances.normalize_sign` and never
    re-decided downstream. Render flips the sign for display on credit-normal accounts.

    Keyed on `qbo_account_id`, like everything else in this module. The account NAME is not
    stored at all: `coa_map` already holds it, and a second copy is a second thing to go stale.
    """
    __tablename__ = "account_period_balance"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id", ondelete="CASCADE"), index=True)
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    qbo_account_id: Mapped[str] = mapped_column(String(50))
    # PERIOD ACTIVITY: the movement within [period_start, period_end]. A trial balance is an
    # as-of report — P&L accounts on it carry fiscal-year-to-date, not the range you asked for
    # — so this is the DIFFERENCE of two as-of pulls, which is the only way to get true period
    # activity out of it. Both columns are signed and debit-positive, and both sum to zero
    # across accounts (a difference of two zero-sums is a zero-sum).
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    # AS-OF the period end: the cumulative balance. What the balance sheet needs, and what a
    # trial balance natively reports.
    balance_end: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    source: Mapped[str] = mapped_column(String(20), default="qbo_tb")   # qbo_tb
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "business_id", "period_start", "period_end",
                         "qbo_account_id", name="uq_apb_account_period"),
        Index("ix_apb_period", "tenant_id", "business_id", "period_start", "period_end"),
    )


class CoaSettings(Base):
    """Per-tenant knobs for the mapping and provenance layers (SPEC 2.6). One row per tenant.

    These are settings rather than constants because each is a judgement that can reasonably
    differ: how much intercompany makes a line worth flagging, how many cents of rounding to
    forgive, and whether an unmapped account is allowed to render at all. A magic number buried
    in a service is a judgement nobody can find, let alone change.
    """
    __tablename__ = "coa_settings"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), unique=True, index=True)
    # Below this share of a line, intercompany is not worth flagging (Phase 5).
    ic_flag_threshold_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("5.00"))
    # Cents. Rounding across a few hundred accounts is real; a dollar of drift is not.
    tie_out_tolerance: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.01"))
    # Default TRUE, and it should stay true. A statement that quietly omits accounts is worse
    # than an error message, because it looks right.
    block_render_on_unmapped: Mapped[bool] = mapped_column(Boolean, default=True)
    # Which entities carry shared cost. Their unclaimed P&L expense IS the exception queue, so
    # this is the one setting the applied-allocation module cannot infer: an entity with no
    # rule pointing at it is indistinguishable from an entity nobody has got to yet. A list of
    # business id strings. NULL means not configured, and the queue renders its setup state
    # rather than an empty one — "nothing to do" and "nobody said where to look" are different
    # answers (ALLOCATION-RULES-SPEC §4.5).
    alloc_pool_business_ids: Mapped[list | None] = mapped_column(JSONType, nullable=True)


class AllocationRule(Base):
    """Policy: which QBO subtree on which entity is a shared cost, and who funded it
    (SPEC-coa-mapping-provenance 2.5, extended for the QBO-sourced ingest).

    The spec's `allocation_contribution` carries pool, basis, driver and approver on every row.
    Those are policy, not observation, and they do not vary line by line — so they live here,
    declared once by a person, and the contribution rows inherit them. `approved_by` is
    required for the reason the spec gives: an allocation is a policy decision and never the
    bookkeeper's.

    Matched the same way `coa_map_rule` matches, on a FullyQualifiedName prefix, because the
    shared costs already sit in a named subtree — "Shared Service Expenses:" on The Forum and
    beCollective. Inferring the funder from an account name ("Due To SB Coaching") would work
    today and is exactly the name-keyed reasoning this module refuses everywhere else.
    """
    __tablename__ = "allocation_rule"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    # The entity whose books CARRY the cost. NULL means every entity in the tenant.
    target_business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("business.id", ondelete="CASCADE"), nullable=True)
    # The entity that FUNDED it. Required: an allocation with no counterparty cannot net to
    # zero across the portfolio, which is the invariant in 6.6.
    source_business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("business.id", ondelete="CASCADE"))
    pattern: Mapped[str] = mapped_column(String(300))          # FQN prefix, longest wins
    pool_name: Mapped[str] = mapped_column(String(80))         # e.g. "Shared Services"
    basis: Mapped[str | None] = mapped_column(String(200), nullable=True)      # "Headcount, 40/60"
    driver_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    je_ref: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # ── applied allocations (ALLOCATION-RULES-SPEC §4.1) ──
    # The row above is the rule's IDENTITY. For an `applied` rule, everything that can change
    # over time lives on `AllocationRuleVersion` instead: `target_business_id` stays NULL
    # (targets are on the version, and there can be several), `source_business_id` is the POOL
    # entity, `pattern` is the scope value, `pool_name` is the display name, and `basis`,
    # `driver_source`, `approved_by` and `je_ref` go unused.
    mode: Mapped[str] = mapped_column(String(10), default="observed", server_default="observed")
        # observed (the existing semantics, untouched) | applied
    scope_kind: Mapped[str] = mapped_column(String(12), default="account", server_default="account")
        # account (FQN prefix) | program (FQN prefix, labelled a program in the UI)
        # | vendor (normalized payee equality)
    # Uniqueness for applied rules is enforced in the service, not here: one rule per
    # (tenant_id, scope_kind, normalized pattern, source_business_id). A database constraint
    # would have to agree with the service's normalization, and two normalizations drift.


class AllocationContribution(Base):
    """One shared cost, for one period, on one standard account, between two entities
    (SPEC-coa-mapping-provenance 2.5).

    **Observed, not applied.** The spec assumes contributions are added on top of the books.
    On this portfolio they are already IN them: The Forum's July shared-service charge of
    32,450.07 equals, to the cent, the increase in its `Due To SB Coaching`. The expense sits
    on the target and the receivable sits on the source, and the source never expenses it —
    correctly, because the cost belongs to the target. Adding these amounts to a P&L would
    double-count every one of them.

    So `booking` records which world a row came from, and the composition reads it rather than
    assuming. `observed` rows adjust "as booked" DOWNWARD (the entity's own activity, before
    shared costs); `applied` rows, if a workbook ever feeds them, add to "as allocated" the way
    the spec describes. One column keeps both honest instead of one inverted formula.
    """
    __tablename__ = "allocation_contribution"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    source_business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id", ondelete="CASCADE"))
    target_business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id", ondelete="CASCADE"))
    standard_account_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("standard_account.id", ondelete="CASCADE"))
    # SIGNED, debit-positive. Direction is carried by source and target, never by the sign, so
    # a reader never has to work out which way a negative number points — but a refund of a
    # shared cost is a credit, and `sync_allocations` stores it negative on purpose so it keeps
    # its effect. This comment used to say "always positive" and the service never did that
    # (F5); the service is right.
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    booking: Mapped[str] = mapped_column(String(10), default="observed")   # observed | applied
    pool_name: Mapped[str] = mapped_column(String(80))
    basis: Mapped[str | None] = mapped_column(String(200), nullable=True)
    driver_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    je_ref: Mapped[str | None] = mapped_column(String(20), nullable=True)
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("allocation_rule.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # ── applied allocations (ALLOCATION-RULES-SPEC §4.4) ──
    grain: Mapped[str] = mapped_column(String(8), default="window", server_default="window")
        # window (every existing observed row) | month (applied rows)
    # WHICH version produced this row, and which committed driver month it read. Without them a
    # restated month cannot say what it used to say, which is the whole reason versions are
    # appended rather than edited.
    #
    # Both are plain GUIDs with NO database-level foreign key, like `BookTxn.payable_id`. Not a
    # shortcut: this table already exists, and alembic cannot add a referencing column to it on
    # SQLite ("No support for ALTER of constraints in SQLite dialect"), so a declared FK here
    # would be a constraint production has and the test suite has never once exercised. The
    # relationship is enforced where it is written, and nothing deletes the rows it points at —
    # versions and commits are append-only, and a tenant going away takes this row with it.
    rule_version_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    driver_commit_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    __table_args__ = (
        # An entity cannot allocate to itself: that is a rename, not an allocation, and it
        # would net to zero while looking like movement.
        CheckConstraint("source_business_id <> target_business_id", name="ck_alloc_not_self"),
        Index("ix_alloc_period", "tenant_id", "period_start", "period_end"),
        # The monthly read: one grain, one booking, one month.
        Index("ix_alloc_month", "tenant_id", "grain", "booking", "period_start"),
    )


# ── Applied allocations · drivers and rule versions (ALLOCATION-RULES-SPEC §4.2, §4.3) ──
#
# Why versions rather than the snapshot the commissions module uses. Commissions freeze the
# rate onto each payment row as its month closes, which is exactly right for ONE rate on ONE
# payment. A split is not one number: it is three or four entities whose shares move, sometimes
# retroactively, and every closed month has to stay reconstructable as it stood. So the rule
# keeps its identity and the terms are appended (§9 D2, amendment 25).
#
# `services/books_cleanup.py` is a second, complete, shipped allocation engine and shares
# nothing with this one. The date decides which is authoritative: Books Cleanup owns 2026
# through 31 October, this module owns 1 November onward (amendment 10).


class AllocationDriver(Base):
    """A monthly input a rule can be driven by — staff time, headcount, members.

    The working prior art is the Cleanup tab's people-splitter: per person, per month, per
    entity, with a sum-to-one gate and a wage-weighted derived driver. It has no model behind
    it, only a per-tenant JSON payload (F15, amendment 22). This generalizes it.
    """
    __tablename__ = "allocation_driver"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(40))                   # e.g. staff_time
    label: Mapped[str] = mapped_column(String(80))                 # e.g. "Staff time commitment"
    # split — per subject, per entity (a share, an amount, or the remainder)
    # count — per entity, a count; each entity's share is its count over the total
    kind: Mapped[str] = mapped_column(String(8))
    unit: Mapped[str | None] = mapped_column(String(12), nullable=True)   # percent | people | members
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="uq_alloc_driver_key"),)


class AllocationDriverCommit(Base):
    """One month of one driver, committed by a person. APPEND-ONLY, as §4.2.

    A month is committed, not saved: nothing carries forward by itself, because a driver that
    silently repeats last month's numbers is a number nobody decided. Correcting a committed
    month appends a new commit and supersedes the old one, so the figures a closed month was
    allocated on stay readable.
    """
    __tablename__ = "allocation_driver_commit"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("allocation_driver.id", ondelete="CASCADE"), index=True)
    period_month: Mapped[date] = mapped_column(Date)               # first of the month
    committed_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    committed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    superseded_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("allocation_driver_commit.id", ondelete="SET NULL"), nullable=True)
    __table_args__ = (
        Index("ix_alloc_drv_commit", "tenant_id", "driver_id", "period_month", "is_current"),
    )


class AllocationDriverValue(Base):
    """One number inside one commit. Immutable: written with its commit and never again."""
    __tablename__ = "allocation_driver_value"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    commit_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("allocation_driver_commit.id", ondelete="CASCADE"), index=True)
    # The person a split driver's row is about. NULL on a count driver, which has no subject.
    subject: Mapped[str | None] = mapped_column(String(120), nullable=True)
    business_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("business.id", ondelete="CASCADE"))
    value_kind: Mapped[str] = mapped_column(String(10))            # share | amount | count | remainder
    # NULL only where `value_kind` is remainder, which means "whatever the others leave".
    value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)


class AllocationRuleVersion(Base):
    """One version of one rule's terms. APPEND-ONLY.

    Nothing here is ever UPDATEd except `is_current` and `superseded_by`, on the version being
    replaced — the same narrow exception as `SalesCall.is_current` and
    `VendorBankAccount.superseded_by`. `update_rule`'s `setattr` loop and `delete_rule`'s hard
    delete are what made a March restatement impossible (F2); neither is reachable from here.

    `created_at` doubles as the `as_of` key. "What did this rule say when we closed March" is
    answered by the versions that existed at that moment, not by the current one.
    """
    __tablename__ = "allocation_rule_version"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("allocation_rule.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)                  # 1-based
    # 1 Direct | 2 Traced | 3 Driven | 4 Retained. NULL only where `method` is ended.
    tier: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # direct (T1) | traced (T2) | driven (T3, by a driver) | split (T3, a reviewed split)
    # | retained (T4) | ended
    method: Mapped[str] = mapped_column(String(10))
    # [{"business_id": "...", "share": "0.5"}] on direct and split. SHARES ARE FRACTIONS
    # between 0 and 1 as decimal strings, summing to exactly 1 — the house convention, set by
    # `books_cleanup.pct` ("A share is a number between 0 and 1"), amendment 12. The drawer
    # still lets somebody type 50. The pool entity may appear, and its share is what it keeps.
    targets: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    driver_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("allocation_driver.id", ondelete="SET NULL"), nullable=True)
    # On a split driver, whose values apply: a person. Longest realistic value is a full name.
    driver_subject: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_spec: Mapped[dict | None] = mapped_column(JSONType, nullable=True)    # traced only, §5.4
    effective_from: Mapped[date] = mapped_column(Date)             # always a first of month
    # forward | from_date | retro. What the author chose, recorded for the audit trail and for
    # the restatement warning, never re-derived from the dates.
    reach: Mapped[str] = mapped_column(String(10))
    # Why, in a person's own words. Non-empty after strip, refused otherwise. This is the
    # column the Statement shows when somebody asks why a cost landed on their entity.
    rationale: Mapped[str] = mapped_column(Text)
    # The author. A person, never a process — an allocation is a policy decision.
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    superseded_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("allocation_rule_version.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("rule_id", "version", name="uq_alloc_rule_version"),
        Index("ix_alloc_ver_rule", "tenant_id", "rule_id", "is_current"),
    )


# ── Meta Ads module (SPEC-ads-module.md Part 6) ────────────────────────────────────────
#
# The point of this module is the JOIN, not the click metrics. Meta owns impression, click and
# its own lead count; Axcion already owns the registration, the booked call, the outcome, the
# signature and the cash. Nobody owned the seam between them, and campaigns rank differently by
# clicks than by customers - that difference is the whole product.
#
# Platform-neutral on purpose: `platform` and `external_id` mean a Google Ads account lands in
# these tables without a migration.


class AdAccount(Base):
    """One connected advertising account.

    Sits UNDER an Integration, which holds the Fernet-encrypted token, the same way a QuickBooks
    realm does - one System User token routinely carries several ad accounts.

    `business_id` is the entity that BOOKS this spend, and its archetype selects the funnel
    definition. It is NOT a filter: one Meta account routinely runs campaigns for several
    programmes at once, which is exactly what campaign grouping exists to untangle.
    """
    __tablename__ = "ad_account"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    integration_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("integration.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("business.id", ondelete="SET NULL"), nullable=True)
    platform: Mapped[str] = mapped_column(String(16), default="meta")   # meta | google | tiktok
    external_id: Mapped[str] = mapped_column(String(64))                # act_587749862890426
    name: Mapped[str] = mapped_column(String(200))
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    # The ACCOUNT's reporting timezone. Meta's day boundaries follow it - not UTC, and not the
    # tenant's. Every date boundary in this module uses it. scorecard_tick learned the same
    # lesson: a naive UTC date flips the week a day early.
    timezone_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active")   # active | paused | archived
    # Tenant overrides. NULL means "use the code default" in every case, so a tenant that
    # configures nothing still gets correct behaviour.
    group_rules: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    lead_actions: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    thresholds: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    funnel_override: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    # The URL-parameter template every ad is expected to carry. The readiness check compares
    # ad.url_tags against it. Ad-level revenue is impossible without utm_content={{ad.id}}.
    utm_template: Mapped[str | None] = mapped_column(String(400), nullable=True)
    # Planned weekly spend by brand group label. Null means no plan has been entered.
    weekly_budgets: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    # True stops every live write for this account. Previews still run.
    writes_killed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # ads_management once a validate_only call is accepted; ads_read when Meta refuses the scope;
    # null until that check has run.
    write_scope: Mapped[str | None] = mapped_column(String(24), nullable=True)
    write_scope_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Per brand: {on, pause_only, max_daily_spend, max_increase_pct, max_daily_increase_pct,
    # min_spend, min_impressions}. Missing brand means autopilot is off.
    autopilot: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    backfill_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "platform", "external_id", name="uq_ad_account_ext"),
    )


class AdCampaign(Base):
    """Status and budget are not on insight rows, so they come from /campaigns and live here."""
    __tablename__ = "ad_campaign"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    ad_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ad_account.id", ondelete="CASCADE"), index=True)
    external_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(400))   # long by design; truncation is a display concern
    objective: Mapped[str | None] = mapped_column(String(48), nullable=True)
    status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    effective_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    daily_budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    lifetime_budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # From INSIGHT rows, not the dimension: a campaign can be ACTIVE and have delivered nothing
    # for a month. "Spending" is a delivery question, not a status question.
    first_seen_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_seen_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "ad_account_id", "external_id", name="uq_ad_campaign_ext"),
    )


class Ad(Base):
    """One ad, creative fields inline. No separate creative table: this module never needs a Meta
    AdCreative independent of the ad running it. Keyed on the Meta AD id."""
    __tablename__ = "ad"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    ad_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ad_account.id", ondelete="CASCADE"), index=True)
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ad_campaign.id", ondelete="SET NULL"), nullable=True)
    external_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(400))
    adset_external_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    adset_name: Mapped[str | None] = mapped_column(String(400), nullable=True)
    status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    effective_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    creative_external_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    headline: Mapped[str | None] = mapped_column(String(300), nullable=True)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    # SIGNED and SHORT LIVED. Refreshed every sync; never treated as a permalink.
    thumbnail_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)   # stable - the cache key
    image_ref: Mapped[str | None] = mapped_column(String(500), nullable=True)   # storage_ref once cached
    permalink: Mapped[str | None] = mapped_column(Text, nullable=True)
    url_tags: Mapped[str | None] = mapped_column(Text, nullable=True)   # the readiness check reads this
    creative_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_seen_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_seen_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "ad_account_id", "external_id", name="uq_ad_ext"),
        Index("ix_ad_campaign", "tenant_id", "campaign_id"),
    )


class AdWrite(Base):
    """One attempted change to Meta, including previews that were not sent as live writes.

    This is the audit the Ads tab undoes from. The generic audit_log row points here; the
    before and after live on this row because undo has to restore a budget, not a sentence.
    """
    __tablename__ = "ad_write"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    ad_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ad_account.id", ondelete="CASCADE"), index=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("user.id"), nullable=True)
    actor_label: Mapped[str] = mapped_column(String(200), default="Someone")
    source: Mapped[str] = mapped_column(String(16), default="user")  # user | autopilot | undo
    action: Mapped[str] = mapped_column(String(32))
    object_level: Mapped[str] = mapped_column(String(16))            # campaign | adset | ad
    object_external_id: Mapped[str] = mapped_column(String(64))
    object_name: Mapped[str | None] = mapped_column(String(400), nullable=True)
    before: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    dry_run: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    validated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    validation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="preview")  # preview | applied | failed | undone
    meta_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    undo_of_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdDigest(Base):
    """The morning note for one account on one date. Email is a copy of this row."""
    __tablename__ = "ad_digest"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    ad_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ad_account.id", ondelete="CASCADE"), index=True)
    digest_on: Mapped[date] = mapped_column(Date, index=True)
    body: Mapped[dict] = mapped_column(JSONType, default=dict)
    emailed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("ad_account_id", "digest_on", name="uq_ad_digest_day"),
    )


class AdReadout(Base):
    """The Forum weekly read-out for one account and one week (Monday to Sunday, in the ad
    account's timezone). Written only by the Monday job, and only when the account's
    weekly_readout setting is switched on and names recipients. The email is a copy of `body`."""
    __tablename__ = "ad_readout"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    ad_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ad_account.id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date, index=True)
    body: Mapped[dict] = mapped_column(JSONType, default=dict)
    emailed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("ad_account_id", "week_start", name="uq_ad_readout_week"),
    )


class AttendanceSync(Base):
    """One row per workspace. Rules are the session-type map; null means the code defaults."""
    __tablename__ = "attendance_sync"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), unique=True, index=True)
    rules: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_stats: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    backfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AttendanceSession(Base):
    """One past Zoom meeting or webinar. The type is resolved from the topic, not stored."""
    __tablename__ = "attendance_session"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    zoom_id: Mapped[str] = mapped_column(String(64))
    zoom_uuid: Mapped[str | None] = mapped_column(String(128), nullable=True)
    kind: Mapped[str] = mapped_column(String(16))  # meeting | webinar
    topic: Mapped[str] = mapped_column(String(400))
    host_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="report")  # report | past
    __table_args__ = (
        UniqueConstraint("tenant_id", "kind", "zoom_id", name="uq_attendance_session"),
    )


class AttendancePerson(Base):
    """One person at one session, after rejoins are folded together."""
    __tablename__ = "attendance_person"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("attendance_session.id", ondelete="CASCADE"), index=True)
    person_key: Mapped[str] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    contact_external_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    contact_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    match_method: Mapped[str] = mapped_column(String(16), default="none")  # email | name | none
    __table_args__ = (
        UniqueConstraint("session_id", "person_key", name="uq_attendance_person"),
    )


class AdInsightDaily(Base):
    """One day of delivery for one object at one level.

    BOTH levels are stored. Campaign totals are not always the sum of their ads - spend on
    deleted ads survives at the campaign level, some account costs never land on an ad - so
    headlines read level='campaign' and the creative wall reads level='ad'. The gap is REPORTED,
    never quietly reconciled away.

    NO RATIOS ARE STORED. Meta returns ctr, cpm and cpc and this table deliberately keeps none of
    them, so there is no rate here for anyone to accidentally sum. A mean of daily CTRs is not the
    period CTR, and the surest way nobody averages one is for it not to exist. Every rate is
    derived at read time from summed numerators and denominators.
    """
    __tablename__ = "ad_insight_daily"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    ad_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ad_account.id", ondelete="CASCADE"), index=True)
    level: Mapped[str] = mapped_column(String(10))              # campaign | ad
    object_external_id: Mapped[str] = mapped_column(String(64))
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ad_campaign.id", ondelete="CASCADE"), nullable=True)
    ad_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ad.id", ondelete="CASCADE"), nullable=True)     # level='ad' only
    occurred_on: Mapped[date] = mapped_column(Date)                 # in the AD ACCOUNT's timezone
    spend: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    reach: Mapped[int | None] = mapped_column(Integer, nullable=True)      # 13-month retention
    clicks: Mapped[int] = mapped_column(Integer, default=0)                # ALL clicks
    inline_link_clicks: Mapped[int] = mapped_column(Integer, default=0)    # the honest CTR numerator
    frequency: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)  # 6-month retention
    # Kept WHOLE, so a new action_type never needs a re-sync and `leads` can be re-resolved from
    # stored rows when the configured lead types change.
    actions: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    action_values: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    leads: Mapped[int] = mapped_column(Integer, default=0)     # resolved from actions at write
    purchase_roas: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    attribution: Mapped[str | None] = mapped_column(String(40), nullable=True)  # setting this row used
    pulled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "ad_account_id", "level", "object_external_id",
                         "occurred_on", name="uq_ad_insight_day"),
        Index("ix_ad_insight_range", "tenant_id", "ad_account_id", "occurred_on"),
        Index("ix_ad_insight_obj", "tenant_id", "level", "campaign_id"),
    )


class AdAttribution(Base):
    """First touch, FROZEN. One row per attributed identity. The spine of the whole module.

    WRITE ONCE. GHL records are written by _ghl_snapshot, which REPLACES the row set every sync,
    so a contact's UTM is CURRENT STATE rather than history. Re-deriving attribution each sync
    would move closed revenue between campaigns weeks after the fact, and nobody would be able to
    say why last month's report changed. Only last_seen_on is ever updated after insert.

    The Sales Desk hit precisely this and answered it the same way: its own append-only log, with
    every rate computed from that log rather than from live GHL fields.
    """
    __tablename__ = "ad_attribution"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    identity_kind: Mapped[str] = mapped_column(String(16))      # ghl_contact | sisu_client | email
    identity_key: Mapped[str] = mapped_column(String(160))      # GHL contact id, or a normalized email
    email_norm: Mapped[str | None] = mapped_column(String(255), nullable=True)
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("business.id", ondelete="SET NULL"), nullable=True)
    ad_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ad_account.id", ondelete="SET NULL"), nullable=True)
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ad_campaign.id", ondelete="SET NULL"), nullable=True)
    # Set ONLY when match_method == 'ad'. The read service must never infer an ad from a campaign
    # match, and there is a test on exactly that.
    ad_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ad.id", ondelete="SET NULL"), nullable=True)
    utm_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    utm_medium: Mapped[str | None] = mapped_column(String(120), nullable=True)
    utm_campaign: Mapped[str | None] = mapped_column(String(300), nullable=True)
    utm_content: Mapped[str | None] = mapped_column(String(300), nullable=True)
    utm_term: Mapped[str | None] = mapped_column(String(300), nullable=True)
    landing_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Meta | Google | TikTok | Email | Paid (other) | Organic / Existing | Comped
    channel: Mapped[str] = mapped_column(String(24))
    # The grain this row is ALLOWED to grant revenue at. Never present a channel-level match as
    # ad-level; the read service enforces this rather than trusting the caller.
    match_method: Mapped[str] = mapped_column(String(12))       # ad | campaign | channel | none
    confidence: Mapped[str] = mapped_column(String(8))          # exact | probable | channel
    first_seen_on: Mapped[date] = mapped_column(Date)           # THE COHORT DAY
    last_seen_on: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "identity_kind", "identity_key", name="uq_ad_attr_identity"),
        Index("ix_ad_attr_cohort", "tenant_id", "first_seen_on"),
        Index("ix_ad_attr_campaign", "tenant_id", "campaign_id"),
    )


class AdConversion(Base):
    """One row per (identity, funnel stage) reached. Revenue lands on the closing stage.

    MATERIALIZED rather than derived, because time-to-close needs a stage DATE and the underlying
    rows do not all carry one. A stage whose source has no reliable date is written dated=False:
    COUNTED in the funnel, and excluded from every duration and from the curve fit. Counting it is
    honest; timing it is not.

    Written from rows that already exist - bc_shift_reg, SalesCall, the classify_stage groups,
    bc_onboarded. This table never invents a stage the source systems do not already assert, and
    it never re-derives stage semantics that migration 0032 already settled.
    """
    __tablename__ = "ad_conversion"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    attribution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ad_attribution.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"), index=True)
    # registered | booked | applied | held | committed | closed
    stage_key: Mapped[str] = mapped_column(String(24))
    occurred_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    dated: Mapped[bool] = mapped_column(Boolean, default=True)   # False -> counted, never timed
    # THE FULL SIGNED CONTRACT, priced off the launch's own price sheet - not the GHL
    # opportunity's monetaryValue, which is a cash figure and was silently standing in for this.
    value_contracted: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # Cash MEASURED against this person: succeeded payment rows, joined by email.
    value_collected: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # Cash MODELLED as due at signing, from the same price sheet. Written on the committed rung
    # too, because "Cash received" is where that money actually is and the rung had no dollars.
    value_upfront: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # True when a rolling monthly membership was modelled at twelve months. A modelling choice,
    # not a signed number, so the UI has to be able to say so.
    value_annualized: Mapped[bool] = mapped_column(Boolean, default=False)
    # The four-type Payment Type when the Sales Desk logged one (PIF | Financed | Monthly |
    # Custom), else the legacy two-value snapshot field (pif | plan | custom).
    payment_type: Mapped[str | None] = mapped_column(String(12), nullable=True)
    # price_map | ticket | ghl_amount | unpriced. A modelled price and a signed one must never be
    # presented as the same fact, so the number carries how it was arrived at.
    value_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Provenance, so any number here opens to the row that produced it.
    source_kind: Mapped[str] = mapped_column(String(32))
    source_ref: Mapped[str] = mapped_column(String(64))
    __table_args__ = (
        UniqueConstraint("tenant_id", "attribution_id", "stage_key", name="uq_ad_conv_stage"),
        Index("ix_ad_conv_stage", "tenant_id", "stage_key", "occurred_on"),
    )


class AdCohortCurve(Base):
    """The MEASURED maturity curve: of a cohort's eventual closes, what share have landed by day N
    since first touch.

    Never assumed. Refitted from cohorts old enough to be complete, and until there are enough of
    those, no row exists, maturity reads unknown, and the projection is SUPPRESSED rather than
    modelled. A guessed curve is worse than an absent one because it looks like a number.

    DEFAULT_SHIFT_CURVE is the shape precedent, not the source of these values: a registration-
    pace curve and a close-lag curve are different clocks.
    """
    __tablename__ = "ad_cohort_curve"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"), index=True)
    funnel_key: Mapped[str] = mapped_column(String(24))     # the archetype funnel this describes
    day: Mapped[int] = mapped_column(Integer)               # days since first touch
    share: Mapped[Decimal] = mapped_column(Numeric(6, 4))   # 0..1 cumulative share landed by `day`
    sample_cohorts: Mapped[int] = mapped_column(Integer)    # how many COMPLETE cohorts fitted this
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "business_id", "funnel_key", "day", name="uq_ad_curve_day"),
    )


# ── ULRG Recruiting (RECRUITING-SPEC §4) — the brokerage's own recruiting pipeline, out of a
#    SECOND GoHighLevel location under the `ghl_recruiting` provider.
#
#    WHY THESE TABLES EXIST AT ALL. `sync._ghl_snapshot` REPLACES a kind's row set on every run,
#    because GHL fields are current state and carry no history. Recruiting needs history for
#    every figure that matters -- stage durations, "signed this month", speed to lead, show rate
#    -- so it keeps its own append-only spine and upserts its current-state rows instead of
#    replacing them. Sales Desk reached the same conclusion for the same reason (SalesCall).
#
#    It must NOT reuse MetricRecord(kind="recruiting"): the Forum's funnel already uses that kind
#    as a current-state count, and a snapshot sync would wipe it. ────────────────────────────────
class RecruitingSeat(Base):
    """Who does what. The three Team Leaders and the one SDR, editable in Settings › Recruiting.

    `User.role` is owner | admin | member and models none of this, so a seat is its own row.
    It is also where the GHL identity OVERRIDE lives: seats are matched to GHL users by email
    (services/member_identity does the same for FUB and Sisu), and FUB-SPEC finding A7 is what
    happens when a mismatch cannot be corrected from the UI -- so `ghl_user_id` is editable.
    """
    __tablename__ = "recruiting_seat"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"), index=True)
    # Both nullable: a seat can exist before its holder has an Axcion login or a roster profile.
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"), nullable=True, index=True)
    member_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("intranet_member.id", ondelete="SET NULL"), nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(16))               # team_leader | sdr
    display_name: Mapped[str] = mapped_column(String(160))
    title: Mapped[str | None] = mapped_column(String(160), nullable=True)   # "Team Leader · Draper"
    ghl_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    calendar_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # E.164, so +1 plus up to 15 digits. String(20) is the column the sync must truncate against:
    # an over-long value passes SQLite in tests and raises on Postgres in production.
    from_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Gate 3 of 4 (§5.2). Default CLOSED, so a seat added later cannot start sending because
    # somebody opened the workspace gate months ago.
    writeback_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        Index("ix_recruiting_seat_tenant_role", "tenant_id", "role"),
    )


class RecruitingCandidate(Base):
    """Current state of one person in the recruiting pipeline, keyed to their GHL opportunity.

    UPSERTED by (tenant_id, opportunity_id) and never delete-and-replaced. The unique constraint
    is what makes that true rather than aspirational: a sync bug that tried to insert a duplicate
    fails loudly instead of quietly doubling the pipeline.
    """
    __tablename__ = "recruiting_candidate"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business.id"), index=True)
    opportunity_id: Mapped[str] = mapped_column(String(64), index=True)
    contact_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    pipeline_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stage_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # The label from config.recruiting_stage_groups. Denormalised on purpose: every rule and
    # every metric filters on the GROUP, and re-deriving it per query would make the group map
    # a hot-path dependency of code that only wants to count.
    stage_group: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    status: Mapped[str | None] = mapped_column(String(16), nullable=True)   # open|won|lost|abandoned
    owner_seat_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_seat.id", ondelete="SET NULL"), nullable=True, index=True)
    booker_seat_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_seat.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    brokerage: Mapped[str | None] = mapped_column(String(200), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source: Mapped[str | None] = mapped_column(String(120), nullable=True)   # attributionSource / source
    gci_ttm: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    entered_stage_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at_src: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at_src: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_outbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Per-channel do-not-contact, as GHL reports it: {"sms": true, "email": false, "call": false}.
    # Read before every send (§5.5) and never overridable from the UI.
    dnd: Mapped[dict] = mapped_column(JSONType, default=dict)
    # The open "Recruiting next step" task in GHL, so the drawer upserts ONE task per candidate
    # rather than a new one per keystroke (§5.4).
    ghl_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "opportunity_id", name="uq_recruiting_candidate_opp"),
        Index("ix_recruiting_candidate_group", "tenant_id", "stage_group", "status"),
    )


class RecruitingStageEvent(Base):
    """APPEND-ONLY. One row each time a candidate's stage changes, whoever changed it.

    "Signed in September" is this table filtered to to_group='Signed' over the period. It is
    never inferred from current state, because current state cannot tell you WHEN -- and a
    candidate who signed in August and is still in the Signed stage would count again every month.
    """
    __tablename__ = "recruiting_stage_event"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    candidate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recruiting_candidate.id", ondelete="CASCADE"), index=True)
    from_stage_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    to_stage_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    to_group: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    source: Mapped[str] = mapped_column(String(16))             # sync | axcion | webhook
    # Who owned the candidate AT THE TIME. Attribution has to survive a later reassignment:
    # a signing belongs to whoever closed it, not to whoever holds the row today.
    actor_seat_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_seat.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        Index("ix_recruiting_stage_event_period", "tenant_id", "to_group", "occurred_at"),
    )


class RecruitingAppointment(Base):
    """One booked appointment, upserted by its GHL event id.

    Booked, Held, show rate and the "Booked this week, by calendar" strip all read this table,
    which is why `booked_by_seat_id` is separate from `seat_id`: the SDR books onto a Team
    Leader's calendar, and the two figures answer different questions about different people.
    """
    __tablename__ = "recruiting_appointment"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    event_id: Mapped[str] = mapped_column(String(64), index=True)          # GHL calendar event id
    calendar_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    seat_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_seat.id", ondelete="SET NULL"), nullable=True, index=True)
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_candidate.id", ondelete="SET NULL"), nullable=True, index=True)
    contact_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # GHL's own vocabulary, stored verbatim rather than mapped: new|confirmed|showed|noshow|
    # cancelled|invalid. D8 decides what "Held" means on top of it; normalising here would
    # destroy the evidence that decision rests on.
    status: Mapped[str | None] = mapped_column(String(24), nullable=True, index=True)
    created_at_src: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    booked_by_seat_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_seat.id", ondelete="SET NULL"), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(16), default="ghl")         # axcion | ghl
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "event_id", name="uq_recruiting_appt_event"),
        Index("ix_recruiting_appt_window", "tenant_id", "start_at", "status"),
    )


class RecruitingActivity(Base):
    """APPEND-ONLY. One row per touch: message, call, note, task, booking or stage move.

    THIS IS ALSO THE DEDUPE SPINE. A text we send through the outbox comes back through the
    Phase 6 conversations poll carrying the same `ghl_message_id`, so the id columns are what
    stop one text being counted as two.

    PII (§5.5): `summary` is 280 characters and is a description, not a transcript. The full text
    of what WE sent is kept in recruiting_action.request for audit and purged at 365 days; the
    body of what a candidate sent back is never stored at all.
    """
    __tablename__ = "recruiting_activity"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_candidate.id", ondelete="CASCADE"), nullable=True, index=True)
    seat_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_seat.id", ondelete="SET NULL"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(24), index=True)
    # sms_out|sms_in|email_out|email_in|call_out|call_in|note|task|booking|stage_move
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ghl_message_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ghl_note_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ghl_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ghl_event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)   # calls; D9 counts >= 60
    summary: Mapped[str | None] = mapped_column(String(280), nullable=True)
    source: Mapped[str] = mapped_column(String(16))             # axcion | ghl_poll | webhook
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        # Partial uniques: the great majority of these ids are NULL (a note has no message id),
        # and a plain UniqueConstraint over a nullable column behaves differently on SQLite and
        # Postgres. Partial indexes make the rule "at most one row per GHL id" true on both.
        Index("uq_recruiting_activity_msg", "tenant_id", "ghl_message_id", unique=True,
              sqlite_where=text("ghl_message_id IS NOT NULL"),
              postgresql_where=text("ghl_message_id IS NOT NULL")),
        Index("uq_recruiting_activity_event", "tenant_id", "ghl_event_id", unique=True,
              sqlite_where=text("ghl_event_id IS NOT NULL"),
              postgresql_where=text("ghl_event_id IS NOT NULL")),
        Index("ix_recruiting_activity_feed", "tenant_id", "candidate_id", "occurred_at"),
        Index("ix_recruiting_activity_seat_day", "tenant_id", "seat_id", "kind", "occurred_at"),
    )


class RecruitingQueueItem(Base):
    """One thing to do today, built by the rule engine (RECRUITING-SPEC §4.7, §6).

    THE KEY IS THE IDEMPOTENCY. (tenant, rule, candidate, window) -- so a rule that fires every
    five minutes for the same candidate in the same window produces ONE row, not 288 a day. The
    `window_key` is what a rule considers "the same occasion": a day for the daily rules, the
    appointment's id for the reminder, the stage entry for the stale-stage ones.

    NOTHING HERE IS A COPY OF GHL. An item is a claim the rules make about local tables, and it
    stops being true the moment those tables say otherwise -- which is why `auto_cleared` exists
    and why clearing it is not the same as somebody pressing Done. A text sent from inside GHL
    clears the item on the next tick without anybody touching Axcion.
    """
    __tablename__ = "recruiting_queue_item"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    candidate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recruiting_candidate.id", ondelete="CASCADE"), index=True)
    rule_key: Mapped[str] = mapped_column(String(32), index=True)
    window_key: Mapped[str] = mapped_column(String(64))
    owner_seat_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_seat.id", ondelete="SET NULL"), nullable=True, index=True)
    state: Mapped[str] = mapped_column(String(16), default="open", index=True)   # open|done|snoozed|auto_cleared|expired
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    # Rendered server-side from structured facts, never generated (§5.5: no AI drafting). 400 so a
    # two-sentence reason fits; the renderer truncates rather than letting Postgres refuse it.
    why: Mapped[str | None] = mapped_column(String(400), nullable=True)
    primary_action: Mapped[str | None] = mapped_column(String(16), nullable=True)  # text|call|email|book
    # user  = somebody pressed Done
    # rule  = the condition stopped holding (the work happened, possibly in GHL)
    # action= a write through the outbox cleared it (Phase 4)
    # The three mean different things to a person reading their own history, so they are not one flag.
    cleared_by: Mapped[str | None] = mapped_column(String(8), nullable=True)
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The outbox row that cleared it. No ForeignKey: recruiting_action is Phase 4 and this column
    # is declared now because the shape is settled, not because the table exists.
    action_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "rule_key", "candidate_id", "window_key",
                         name="uq_recruiting_queue_window"),
        Index("ix_recruiting_queue_open", "tenant_id", "state", "due_at"),
        Index("ix_recruiting_queue_seat", "tenant_id", "owner_seat_id", "state"),
    )


class RecruitingAction(Base):
    """The outbox. One row per write ATTEMPT against a customer's GoHighLevel (§4.6, §5.3).

    EVERY WRITE GOES THROUGH HERE, and the row is committed BEFORE the call is made. That order
    is the whole point: if the process dies mid-send there is a record that something was
    attempted, which is the difference between "we do not know" and "nothing happened". A text to
    a recruit cannot be un-sent, so the system has to be able to say which of those it is.

    `idempotency_key` is generated by the CLIENT, once per click. A double-click, a retried
    request or a refresh all carry the same key and collapse to one row -- there is no GHL-side
    idempotency for a message, so this table is the only thing standing between an impatient
    double-click and two texts to the same person.

    A row stuck in `sending` for more than two minutes is NOT auto-retried. It goes to `failed`
    with "unknown outcome, check GHL before resending", because a duplicate text to a recruit is
    worse than a missing one and only a person can tell which happened.

    `request` keeps the exact body we sent, including the message text, for audit -- purged at
    365 days by the outbox tick, in line with RECALL_TRANSCRIPT_RETAIN_DAYS. It never contains the
    token: the redaction happens on the way in, not on the way out.
    """
    __tablename__ = "recruiting_action"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), index=True)
    seat_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_seat.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_candidate.id", ondelete="SET NULL"), nullable=True, index=True)
    queue_item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_queue_item.id", ondelete="SET NULL"), nullable=True)
    # send_sms | send_email | add_note | upsert_task | complete_task | move_stage | book | log_call
    kind: Mapped[str] = mapped_column(String(24), index=True)
    request: Mapped[dict] = mapped_column(JSONType, default=dict)
    # queued | sending | sent | failed | refused | dry_run
    status: Mapped[str] = mapped_column(String(12), default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    ghl_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # What a PERSON should be told. GHL's own message is kept for owners only (§5.7); this is the
    # sentence the drawer shows, already mapped.
    error: Mapped[str | None] = mapped_column(String(400), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        # Per TENANT, not globally: two workspaces generating the same uuid is impossible in
        # practice and catastrophic in principle, and scoping it costs nothing.
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_recruiting_action_idem"),
        Index("ix_recruiting_action_drain", "status", "next_attempt_at"),
    )


class RecruitingCommitment(Base):
    """What a seat says they will do THIS WEEK (RECRUITING-SPEC §4.8).

    ACTUALS ARE NEVER STORED HERE. They are computed from the stage events, appointments and
    activities every time they are asked for, so a commitment and its progress cannot drift apart
    -- which is the failure that makes a weekly number quietly meaningless.

    One row per (seat, week, metric). The week is a MONDAY in business-local time: a week keyed
    off UTC starts on Sunday evening in Denver, and a commitment that appears the night before
    the week it belongs to is worse than no commitment.
    """
    __tablename__ = "recruiting_commitment"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    seat_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recruiting_seat.id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date, index=True)      # Monday, business-local
    metric: Mapped[str] = mapped_column(String(16))                 # held|offers|booked|dials|convos
    commit: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "seat_id", "week_start", "metric",
                         name="uq_recruiting_commitment"),
        Index("ix_recruiting_commitment_week", "tenant_id", "week_start"),
    )


class RecruitingGoal(Base):
    """A monthly target, per period, on the ScorecardGoal pattern (§9 Phase 5, D7).

    PER PERIOD, so a past month's verdict never changes when somebody sets next month's target.
    That is the whole reason ScorecardGoal is keyed this way, and the reason this is a table
    rather than a number on the seat.

    `seat_id` NULL means the TEAM goal. A team goal and the sum of its seats are different
    numbers on purpose: an owner may carry a target the splits do not add up to, and pretending
    otherwise would either inflate the seats or hide the gap.
    """
    __tablename__ = "recruiting_goal"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    seat_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiting_seat.id", ondelete="CASCADE"), nullable=True, index=True)
    period_key: Mapped[str] = mapped_column(String(16), index=True)  # "2026-09"
    metric: Mapped[str] = mapped_column(String(16))                  # signed|booked|show_rate|dials|convos
    goal: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        # A NULL seat_id is the team row. Postgres treats NULLs as distinct in a unique index, so
        # two team goals for one metric would both be allowed -- hence the coalesce-free split:
        # the service reads at most one and the settings screen writes by upsert.
        UniqueConstraint("tenant_id", "seat_id", "period_key", "metric",
                         name="uq_recruiting_goal"),
        Index("ix_recruiting_goal_period", "tenant_id", "period_key", "metric"),
    )


# ── Payables · vendor master (SPEC-payables §2) ───────────────────────────────────────────
class Vendor(Base):
    """A payee, and the gate on paying them.

    Books is read-only over QuickBooks: `BookTxn.payee` is free text off the QBO payload, and
    `first_vendor` / `possible_1099` are string-match guesses over that text. Payables inverts
    the direction — Acumyn is the system of record for a bill BEFORE money moves — so a payee
    has to be a real row carrying a W-9, verified banking, and a status nobody can type.

    Deliberately not a `BookTxn` variant. A bill that has not been paid and a transaction that
    already cleared are opposite things, and one table for both is how somebody approves the
    wrong one.
    """
    __tablename__ = "vendor"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    legal_name: Mapped[str] = mapped_column(String(200))        # exactly as written on the W-9
    # Stored, not computed at query time: the uniqueness constraint is ON this, so it has to be
    # a column the database can index. Populated via binder_extract.normalize_name().
    name_norm: Mapped[str] = mapped_column(String(200))
    display_name: Mapped[str] = mapped_column(String(200))      # "Last, First" for individuals
    dba: Mapped[str | None] = mapped_column(String(200), nullable=True)   # never the display name
    vendor_type: Mapped[str] = mapped_column(String(12), default="business")   # business|individual
    # LAST FOUR ONLY. A sole proprietor's W-9 carries a Social Security number, and
    # binder_storage's own docstring says encryption at rest and per-tenant isolation are out of
    # scope for v1. The full TIN is not stored in Acumyn at all (§2.4) — the W-9 PDF is the record.
    tin_last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    w9_document_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("binder_document.id", ondelete="SET NULL"), nullable=True)
    w9_received_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_1099: Mapped[bool] = mapped_column(Boolean, default=False)
    default_standard_account_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("standard_account.id", ondelete="SET NULL"), nullable=True)
    default_business_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("business.id", ondelete="SET NULL"), nullable=True)
    default_legal_entity_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("legal_entity.id", ondelete="SET NULL"), nullable=True)
    terms_days: Mapped[int] = mapped_column(Integer, default=30)
    # draft | pending_verification | active | inactive. DERIVED, never typed — see
    # payables_vendor.derive_status. `inactive` is the only value a human sets.
    status: Mapped[str] = mapped_column(String(24), default="draft")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "name_norm", name="uq_vendor_name_norm"),
        Index("ix_vendor_status", "tenant_id", "status"),
    )


class VendorBankAccount(Base):
    """Where a vendor's money goes. APPEND-ONLY — never UPDATE a row here.

    A bank change is a new row superseding the prior one. The history of where money was sent
    IS the control: an UPDATE erases the evidence of a change on exactly the occasion somebody
    would want it, which is the shape of vendor-impersonation fraud. It is also what the
    cooldown reads — `created_at` on the active row is how recently banking moved.
    """
    __tablename__ = "vendor_bank_account"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("vendor.id", ondelete="CASCADE"), index=True)
    routing_last4: Mapped[str] = mapped_column(String(4))
    account_last4: Mapped[str] = mapped_column(String(4))
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_method: Mapped[str] = mapped_column(String(16), default="callback")
    # Who was reached, on what number. Prose on purpose: "called the number on last year's
    # invoice, not the one in the email" is the detail that makes the control real.
    verification_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    superseded_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("vendor_bank_account.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ── Payables · bills and approvals (SPEC-payables §3) ─────────────────────────────────────
class Payable(Base):
    """A bill that has NOT been paid.

    Deliberately parallel to BookTxn.scan_state rather than folded into it. A BookTxn is money
    that already cleared, reviewed after the fact; a payable is money that has not moved and
    might not. One table for both is how somebody approves the wrong one — which is also why
    this module never uses the word "queue".
    """
    __tablename__ = "payable"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("vendor.id", ondelete="RESTRICT"), index=True)
    business_id: Mapped[uuid.UUID | None] = mapped_column(          # which P&L
        GUID(), ForeignKey("business.id", ondelete="SET NULL"), nullable=True)
    legal_entity_id: Mapped[uuid.UUID | None] = mapped_column(      # which contracting entity
        GUID(), ForeignKey("legal_entity.id", ondelete="SET NULL"), nullable=True)
    invoice_number: Mapped[str] = mapped_column(String(60))
    invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Derived from vendor.terms_days at creation. An override is a deliberate, audited act —
    # paying earlier than terms is a real decision about cash, not a typo to be absorbed.
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    service_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    service_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("binder_document.id", ondelete="SET NULL"), nullable=True)
    # Model output plus per-field confidence, kept after coding. What the machine proposed is
    # part of the record of how a bill came to be approved, not scaffolding to discard.
    extraction: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    standard_account_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("standard_account.id", ondelete="SET NULL"), nullable=True)
    class_key: Mapped[str | None] = mapped_column(String(60), nullable=True)
    location_key: Mapped[str | None] = mapped_column(String(60), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="received")   # see payables.LIFECYCLE
    is_exception: Mapped[bool] = mapped_column(Boolean, default=False)
    exception_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # WHICH holds a second person cleared, and on which run: {"keys": [...], "run": "<uuid>"}.
    # An override is permission to pay past the risks that were on the screen when it was
    # given — not a standing exemption. Without this, an override granted for "checked, not a
    # duplicate" would go on to silently clear a bank_cooldown hold raised weeks later by
    # banking that changed after the override, which is the exact fraud the cooldown exists for.
    exception_holds: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # No FK until Phase 3 creates payment_run — a forward reference would fail this migration.
    payment_run_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True, index=True)
    # Reserved for write-back, which is deferred. Unused columns beat a schema change later on
    # a table that by then holds every bill the business has approved.
    qbo_bill_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    qbo_sync_token: Mapped[str | None] = mapped_column(String(16), nullable=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        # THE duplicate-payment control. Enforced in the service too, so the screen can name the
        # invoice it collided with rather than surfacing a constraint violation.
        UniqueConstraint("tenant_id", "vendor_id", "invoice_number", name="uq_payable_invoice"),
        Index("ix_payable_status", "tenant_id", "status"),
        Index("ix_payable_due", "tenant_id", "due_date"),
    )


class PayableApproval(Base):
    """One required signature. Several rows per payable, so a two-signature band is a fact in
    the data rather than a rule somebody has to remember to apply."""
    __tablename__ = "payable_approval"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    payable_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("payable.id", ondelete="CASCADE"), index=True)
    approver_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    decision: Mapped[str | None] = mapped_column(String(16), nullable=True)  # approve|reject|request_info
    threshold_band: Mapped[str | None] = mapped_column(String(60), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ApprovalPolicy(Base):
    """The approval matrix, as data. Thresholds change; that must not be a deploy."""
    __tablename__ = "approval_policy"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(60))          # what the approver is told they are in
    business_id: Mapped[uuid.UUID | None] = mapped_column(  # null = every business
        GUID(), ForeignKey("business.id", ondelete="CASCADE"), nullable=True)
    min_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    # Null means "no ceiling" — the top band has to be open-ended or a large invoice falls
    # through the matrix entirely and reaches approved with nobody required.
    max_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    required_role: Mapped[str | None] = mapped_column(String(24), nullable=True)
    required_user_ids: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    requires_second_approver: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PaymentRun(Base):
    """A batch of approved bills, closed and exported. RELEASE DOES NOT MOVE MONEY.

    It marks the batch approved, records who released it, and produces a file. Payment is
    executed by a person in Zions Treasury Internet Banking — Zions publishes no developer API,
    and pretending otherwise in the schema would invite somebody to build against it.

    One run per business, not one across the portfolio: the five entities have separate QBO
    realms and separate bank accounts, so a combined run produces an export a human then has to
    split by hand at the bank. `business_id` is therefore required, not nullable.
    """
    __tablename__ = "payment_run"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("business.id", ondelete="CASCADE"), index=True)
    run_date: Mapped[date] = mapped_column(Date)
    cutoff_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # draft -> released -> reconciled. The spec listed an `approved` state between draft and
    # released; nothing writes it, because the bills in a run are ALREADY individually approved
    # and Connor approves and releases both. A run-level approve step would be a button whose
    # only effect is to enable the next button — and a state no code produces is how somebody
    # later writes `if status == "approved"` and gets silence.
    status: Mapped[str] = mapped_column(String(16), default="draft")
    released_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    item_count: Mapped[int] = mapped_column(Integer, default=0)
    export_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (Index("ix_payment_run_date", "tenant_id", "business_id", "run_date"),)


class PayableEvent(Base):
    """Append-only per-invoice timeline. Redundant with audit_log deliberately: this is readable
    as one bill's history without scanning a tenant-wide table, and it is what an auditor is
    handed when they ask how this particular payment came to be made."""
    __tablename__ = "payable_event"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    payable_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("payable.id", ondelete="CASCADE"), index=True)
    event: Mapped[str] = mapped_column(String(24))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ── Onboarding ────────────────────────────────────────────────────────────────────────────
# A dated plan for one person's first thirty days, and that person's progress through it.
#
# THE PLAN IS DATA, NOT A PAGE. It arrived as a hand-built HTML page for one new hire, with the
# days written into the bundle and every check-off in that browser's localStorage -- which is why
# the original had a "Copy report for Connor & Justin" button: the numbers could not be seen any
# other way. Both halves are rows here instead, so the second hire is an insert rather than a
# deploy, and so the people running the review read the same progress the person is ticking off.
#
# ONE PLAN, ONE PERSON. Progress lives on the plan's own rows rather than in a join table keyed
# by user, because a plan is issued TO somebody: two hires starting the same programme get two
# plans. That keeps every read a single scoped query and makes "what did this person actually
# do" answerable without reconstructing it from an event log.


class OnboardingPlan(Base):
    """One person's dated programme. The row everything else hangs off."""
    __tablename__ = "onboarding_plan"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    # Nullable: a plan is written before the person starts, and often before they have a login.
    # SET NULL rather than CASCADE -- deleting a user must not delete the record of what they
    # were asked to do, which is the half that matters after they leave.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), nullable=True, index=True)
    # Their name as the plan addresses them, kept even once user_id resolves: the plan says
    # "Matt Griner" on its cover and should keep saying it if the account is renamed or removed.
    subject_name: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(200))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    # draft | active | complete. `draft` exists so a plan can be written and reviewed before the
    # person can see it; nothing shows a draft to its subject.
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    # The named motions the script library is organised by, e.g. ["Recruiting", "The Forum"].
    # A list rather than a table: they are labels on a plan, never referenced from elsewhere.
    motions: Mapped[list] = mapped_column(JSONType, default=list)
    # Standing rules shown beside the week that introduces them: [{"h": ..., "p": ...}].
    rules: Mapped[list] = mapped_column(JSONType, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        Index("ix_onboarding_plan_tenant_status", "tenant_id", "status"),
    )


class OnboardingReader(Base):
    """Somebody who may READ a plan without it being theirs — the person running it.

    The scoping rule without this is "your own plan, unless you are an owner or admin", which is
    the right default: a tab grant must not hand out a colleague's day-by-day account of a month
    that went badly. It is also wrong for the one person the plan is built around. The seeded
    plan has its subject in a huddle with Justin at 8:30 on day one, being trained by him at
    nine, debriefing with him at 4:45, and reviewing the whole month with him on day thirty --
    and Justin, as a member, could not see any of it.

    READ ONLY, and that is the point of a separate row rather than a second `user_id` on the
    plan. `may_write` does not consult this table: a coach reads the month, and ticking somebody
    else's blocks off for them would make the record of what happened less true, not more.
    Owners and admins keep their own write access, which is how a correction gets made.

    CASCADE on both sides. Unlike the plan's subject -- SET NULL, because the record of what
    somebody was asked to do outlives their account -- a reader row means nothing once either
    end of it is gone.
    """
    __tablename__ = "onboarding_reader"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("onboarding_plan.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        # One row per person per plan. Adding a coach twice is a no-op rather than a duplicate
        # that makes them appear twice in every list that names them.
        UniqueConstraint("plan_id", "user_id", name="uq_onboarding_reader"),
    )


class OnboardingWeek(Base):
    """A week of the plan, and the prose that frames it."""
    __tablename__ = "onboarding_week"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("onboarding_plan.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(48))                      # "Week 2"
    date_range: Mapped[str] = mapped_column(String(64))                 # "October 5 to 9"
    # An optional qualifier on the week -- "eXpcon week". Distinct from the range so the two can
    # be shown apart, which the narrow layout does.
    subtitle: Mapped[str | None] = mapped_column(String(64), nullable=True)
    intro: Mapped[list] = mapped_column(JSONType, default=list)         # paragraphs, before
    outro: Mapped[list] = mapped_column(JSONType, default=list)         # paragraphs, after
    # Whether this week is where the standing rules are introduced. A flag rather than a copy of
    # the rules, so editing them in one place changes every week that shows them.
    show_rules: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (
        Index("ix_onboarding_week_plan", "plan_id", "sort_order"),
    )


class OnboardingDay(Base):
    """One day of the plan -- or one weekend, which is why `end_date` exists.

    Carries BOTH the authored notes (written with the plan) and the subject's own debrief
    (written on the day). They are different things by different authors and are never merged:
    the first is instruction, the second is what actually happened.
    """
    __tablename__ = "onboarding_day"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("onboarding_plan.id", ondelete="CASCADE"), index=True)
    week_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("onboarding_week.id", ondelete="CASCADE"), index=True)
    day_date: Mapped[date] = mapped_column(Date)
    # Set only for a span -- a weekend shown as one card. Null for an ordinary day.
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    dow: Mapped[str] = mapped_column(String(16))                        # "Thursday" | "Weekend"
    location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # A short badge: "deadline day", "eXpcon", "day 30". Free text on purpose -- it is a label a
    # plan's author writes, and an enum here would mean a migration per new plan.
    tag: Mapped[str | None] = mapped_column(String(48), nullable=True)
    # A day spent somewhere other than the normal place of work, which the UI draws differently.
    offsite: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    notes: Mapped[list] = mapped_column(JSONType, default=list)         # authored paragraphs
    # Written by the subject at the end of the day. Text, not String: it is prose with no length
    # a plan's author could sensibly cap.
    debrief: Mapped[str | None] = mapped_column(Text, nullable=True)
    debrief_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (
        Index("ix_onboarding_day_plan", "plan_id", "sort_order"),
    )


class OnboardingBlock(Base):
    """A timed block within a day, and whether it was done and its outcome met.

    `done` and `outcome` are separate answers to separate questions. A block can be worked
    through and still miss its outcome -- "five appointments set" either happened or it did not,
    and a plan that could only record attendance would hide exactly the thing a thirty-day review
    is for. The original page drew them as three controls for that reason.
    """
    __tablename__ = "onboarding_block"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    day_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("onboarding_day.id", ondelete="CASCADE"), index=True)
    time_label: Mapped[str] = mapped_column(String(32))                 # "9:00-11:00", "8:30"
    task: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text)
    done: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # hit | miss | NULL. Null is "not answered yet" and is NOT the same as a miss -- a day that
    # has not happened would otherwise read as a day that went wrong.
    outcome_state: Mapped[str | None] = mapped_column(String(8), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (
        Index("ix_onboarding_block_day", "day_id", "sort_order"),
    )


class OnboardingTarget(Base):
    """A scoreboard row: a number to reach, or a thing to complete, by a date."""
    __tablename__ = "onboarding_target"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("onboarding_plan.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(200))
    # NULL target means the row is a yes/no -- "all members contacted" -- and `done` answers it.
    # A number means `actual` is counted against it. One table rather than two because they are
    # one scoreboard to the person reading it, and the difference is a column.
    target: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    done: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    due_on: Mapped[date] = mapped_column(Date)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (
        Index("ix_onboarding_target_plan", "plan_id", "due_on"),
    )


class OnboardingScript(Base):
    """A line that worked, saved under the motion it belongs to.

    The plan's own instruction is to write the words down in the speaker's actual language rather
    than paraphrase them, so this is the artefact the first week is meant to produce.
    """
    __tablename__ = "onboarding_script"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("onboarding_plan.id", ondelete="CASCADE"), index=True)
    # One of the plan's `motions`. Not a foreign key: motions are labels on a plan, and a plan
    # whose author renames one should not have its saved lines deleted by a cascade.
    motion: Mapped[str] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        Index("ix_onboarding_script_plan", "plan_id", "motion"),
    )


class OnboardingConversation(Base):
    """One logged conversation: who, where they are, what was said, what happens next.

    Deliberately NOT a CRM record. It is the plan's own instruction -- log the conversation the
    same day, because by Monday the names blur -- and it stays inside the plan rather than
    writing into the recruiting pipeline, which is somebody else's system of record.
    """
    __tablename__ = "onboarding_conversation"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("onboarding_plan.id", ondelete="CASCADE"), index=True)
    name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    team: Mapped[str | None] = mapped_column(String(160), nullable=True)
    context: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_step: Mapped[str | None] = mapped_column(Text, nullable=True)
    # hot | warm | no | NULL. Null is unrated, which is the honest state for a name written down
    # in a hurry and not yet judged.
    heat: Mapped[str | None] = mapped_column(String(8), nullable=True)
    appointment_set: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        Index("ix_onboarding_conversation_plan", "plan_id", "created_at"),
    )


# ── Forum events (FORUM-EVENT-SPEC.md) ──────────────────────────────────────────────────────
class ForumEvent(Base):
    """One quarterly in-person event, and the whole of its configuration.

    Deliberately NOT a `Launch` row. Launch has the right shape — window, event date, goal,
    pipeline match, stage map, registration tags, pace curve — but `active_launch_for` filters
    on (tenant_id, business_id, is_active) with no program discriminator, and four callers bind
    to whatever it returns: the public rep-desk share link, the Sales Desk, the opportunity sync
    and the Shift registrant sync. An Event stored as a Launch on the membership business would
    be served to all four AS the beCollective cohort. Events also recur quarterly and have to be
    comparable across quarters, which the one-active-row assumption does not allow.

    Pricing is nullable on purpose and seeded with nothing. "Are we filling the room" is a count
    against a goal and needs no money in it; every revenue figure degrades to null rather than
    zero until somebody configures a price (spec §9 D8).
    """
    __tablename__ = "forum_event"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), index=True, nullable=False)
    business_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("business.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(64), nullable=False)
    # draft | selling | running | closed — longest is 7, width 16 for headroom. `goal_basis`
    # being String(8) on Launch is why this is spelled out: "vip_seats" is 9 characters, and it
    # would pass SQLite and the whole suite before truncation-erroring on Postgres.
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)
    starts_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    window_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    window_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    venue: Mapped[str | None] = mapped_column(String(120), nullable=True)
    default_tz: Mapped[str] = mapped_column(String(40), default="America/Denver", nullable=False)
    # Matched as substrings against the GHL pipeline name. A LIST because a campaign pipeline
    # can feed the same event alongside the main funnel — Q3 Direct Mailer did exactly that.
    pipeline_match: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    stage_map: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    # Two populations attend and they are tagged differently. Guests match as SUBSTRINGS (so
    # "...guest rsvp paid" is caught by "...guest rsvp"); members match EXACTLY. Deriving one by
    # subtracting the other is the bug this replaces.
    guest_tags: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    member_tags: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    declined_tags: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    comp_tag_match: Mapped[str] = mapped_column(String(32), default="comp", nullable=False)
    guest_goal: Mapped[int | None] = mapped_column(Integer, nullable=True)
    member_goal: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vip_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    price_map: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    pace_curve: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    pace_tolerance: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=0.08, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Tags that make a guest a PAID seat. Empty means each guest tag + " paid"
    # ("forum dallas feb 2027 guest" -> "forum dallas feb 2027 guest paid").
    paid_tags: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    # What the seat goal counts: "paid" seats (the default) or every tagged "guests".
    goal_basis: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # The ad-spend tiles beside the seat goal: brand group, ads start date, membership
    # assumptions for the break-even line (services/forum_event_ads.py). Null = tiles hidden.
    ads_settings: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    # When the guest / member / declined tags last changed. Rows synced before it belong to the
    # old tag set: kept, never shown under this event's numbers (migration 0118).
    scope_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "business_id", "slug", name="uq_forum_event_slug"),
        # NO unique index on (business_id, is_active): many events coexist by design. Quarterly
        # means four a year and a history worth comparing.
        Index("ix_forum_event_scope", "tenant_id", "business_id", "status", "starts_on"),
    )


class ForumEventGuest(Base):
    """One person at one event — VIP guest or registered member, distinguished by `kind`.

    UPSERTED by (event_id, contact_id), never snapshot-deleted. That is the whole reason this is
    a table rather than `metric_record`: `_metric_snapshot` deletes by
    (tenant, business, source, kind) before inserting, so syncing a second event would destroy
    the first one's registrations, and quarterly events would be unbuildable.

    `opportunity_id` is nullable because the TAG is the registration record and the funnel stage
    is only the sales state. Five of Spring's twenty-four Q4 guests have no opportunity at all —
    RSVPs nobody has opened a sale for, which is exactly what a tab like this exists to surface.
    """
    __tablename__ = "forum_event_guest"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), index=True, nullable=False)
    event_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("forum_event.id", ondelete="CASCADE"), index=True, nullable=False)
    contact_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    # guest | member | declined. "declined" is 8 characters, so String(8) would fit it with
    # ZERO headroom - which is the exact shape of the goal_basis String(8) trap this spec
    # calls out. 12 leaves room for the next word.
    kind: Mapped[str] = mapped_column(String(12), default="guest", nullable=False)
    opportunity_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    stage: Mapped[str | None] = mapped_column(String(120), nullable=True)   # raw GHL text, verbatim
    group: Mapped[str] = mapped_column(String(16), default="uncategorized", nullable=False)
    is_comped: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    channel: Mapped[str | None] = mapped_column(String(32), nullable=True)
    invited_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    rep_email: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    payment_type: Mapped[str | None] = mapped_column(String(24), nullable=True)
    registered_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    converted_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # The contact's tags at the last sync (paid-seat tags are read from here), and the event's tag
    # set the row was synced under. NULL on rows written before migration 0118.
    tags: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    scope_sig: Mapped[str | None] = mapped_column(String(32), nullable=True)
    __table_args__ = (
        UniqueConstraint("event_id", "contact_id", name="uq_forum_event_guest"),
        Index("ix_forum_event_guest_kind", "event_id", "kind", "group"),
    )


class ForumEventWeekly(Base):
    """One row per ISO week per event — the only history store, upserted like launch_weekly.

    metric_record cannot hold this: it is current state by construction (delete-then-insert),
    and momentum is a question about last week.
    """
    __tablename__ = "forum_event_weekly"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), index=True, nullable=False)
    event_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("forum_event.id", ondelete="CASCADE"), index=True, nullable=False)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    guests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    members_registered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    converted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    guests_cum: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    paid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scope_sig: Mapped[str | None] = mapped_column(String(32), nullable=True)
    __table_args__ = (
        UniqueConstraint("event_id", "week_start", name="uq_forum_event_week"),
    )


class CleanupDataset(Base):
    """One uploaded Books Cleanup file (services/books_cleanup.py, schema axcion.books_cleanup/1).

    The audit of a year's books ran outside the app; this is its result: every reviewed ledger line,
    QuickBooks' own P&L and trial balances, the review's part of the correcting entries, the timing
    and the words. KEPT, NOT REPLACED: an upload adds a row and the newest is the one in force, so
    "what did the tab say before the card statements came in" stays answerable. The decisions people
    make on the tab live apart, in cleanup_state, and survive every new upload.
    """
    __tablename__ = "cleanup_dataset"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), index=True, nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    schema_id: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONType, nullable=False)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    # Stamped by Python as well: the newest upload is the one in force, and SQLite's CURRENT_TIMESTAMP
    # has one-second resolution, so two uploads in the same second would tie and either could win.
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                  default=lambda: datetime.now(timezone.utc),
                                                  server_default=func.now())
    __table_args__ = (Index("ix_cleanup_dataset_tenant_uploaded", "tenant_id", "uploaded_at"),)


class CleanupState(Base):
    """The decisions made on the Books Cleanup tab, one row per workspace.

    Holds ONLY what somebody changed -- a split, a rate, a charge's treatment, an answer, a posted
    entry number -- as a sparse document laid over the uploaded file's own values
    (books_cleanup.merged_inputs). So a new upload that adds a person or a subscription brings it in
    at the file's value without disturbing anybody's edits. `version` moves on every write, which is
    what the computed books are cached against.
    """
    __tablename__ = "cleanup_state"
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), primary_key=True)
    inputs: Mapped[dict] = mapped_column(JSONType, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())


# ── SkySlope ─────────────────────────────────────────────────────────────────────────────────
# A read-only copy of what a workspace's access keys can see: SKYSLOPE-SPEC.md, and
# docs/skyslope-integration-spec.md for the field mapping. EVERY table here is confidential under
# SkySlope's API terms and has to be purgeable on request, so a new table named skyslope_* is picked
# up by services/skyslope_purge.py automatically and a test holds the two together.
#
# Tenant-wide rather than per key, because co-agent sharing returns one file to several keys. A file
# is credited from its own agent fields, never from the key that happened to return it.
#
# The credentials and sync state are not here: they live on Integration (one row per access key), and
# the run log is SyncRun, the same as every other source.
class SkyslopeUser(Base):
    """Somebody a key can see. Name, email, type and offices ONLY: /api/users also sends each
    person's home address and phones, and they are dropped before anything is written."""
    __tablename__ = "skyslope_user"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    user_guid: Mapped[str] = mapped_column(String(64))
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    email_raw: Mapped[str | None] = mapped_column(String(320), nullable=True)
    # Lowercased and trimmed, with SkySlope's trailing _deleted / _deactivated removed. This is what
    # a match compares; the raw one is kept because that suffix is the only sign of deactivation.
    email_norm: Mapped[str | None] = mapped_column(String(320), nullable=True)
    user_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    office_guids: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    deactivated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_guid", name="uq_skyslope_user_guid"),
        Index("ix_skyslope_user_email", "tenant_id", "email_norm"),
    )


class _SkyslopeFile:
    """What a listing and a sale have in common.

    `source_created_at` and `source_modified_at` are SkySlope's own clocks; `first_seen_at` is when
    this row appeared here. SkySlope's timestamps carry no offset, so they are stored as UTC on an
    assumption SkySlope has not confirmed.

    `status` is the normalized status, set from `status_raw` by services/skyslope_normalize.py after
    every sync (`unmapped` when the map names nothing). `status_raw` is a free string with no
    published list, so nothing may be derived from it except through that map.

    `raw` holds the allow-listed fields as SkySlope sent them, and `content_hash` is a hash of `raw`
    plus `commission_raw`: a row whose hash has not moved is not rewritten, which is what lets an
    immediate second run report zero changes. `last_seen_at` moves regardless and is not a change.

    `removed_from_source_at`: no connected key returned this file on its latest full pull. The API
    has no deletions feed, and a file leaving one key's results may only mean a share ended, so this
    is a statement about what can be seen. Rows are never hard-deleted by a sync.
    """
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("business.id", ondelete="SET NULL"), nullable=True)
    agent_guid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    stage_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    office_guid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    list_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # City, state and ZIP only. A street address is never stored (SKYSLOPE-SPEC.md §8, decision 8).
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    zip: Mapped[str | None] = mapped_column(String(16), nullable=True)
    mls_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_modified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    commission_raw: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    raw: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    removed_from_source_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SkyslopeListing(_SkyslopeFile, Base):
    __tablename__ = "skyslope_listing"
    listing_guid: Mapped[str] = mapped_column(String(64))
    listed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "listing_guid", name="uq_skyslope_listing_guid"),
        Index("ix_skyslope_listing_agent", "tenant_id", "agent_guid"),
        Index("ix_skyslope_listing_seen", "tenant_id", "last_seen_at"),
    )


class SkyslopeSale(_SkyslopeFile, Base):
    __tablename__ = "skyslope_sale"
    sale_guid: Mapped[str] = mapped_column(String(64))
    # The listing this sale was converted from, when it was.
    listing_guid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deal_side: Mapped[str | None] = mapped_column(String(40), nullable=True)
    sale_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    contract_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expected_close_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "sale_guid", name="uq_skyslope_sale_guid"),
        Index("ix_skyslope_sale_agent", "tenant_id", "agent_guid"),
        Index("ix_skyslope_sale_seen", "tenant_id", "last_seen_at"),
    )


class SkyslopeFileAgent(Base):
    """Who is on a file, and how. `role` is primary | co_agent | co_listing | split, and one person
    can hold several roles on one file: the primary agent usually also has a split."""
    __tablename__ = "skyslope_file_agent"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    file_kind: Mapped[str] = mapped_column(String(8))     # listing | sale
    file_guid: Mapped[str] = mapped_column(String(64))
    user_guid: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(16))
    split_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "file_guid", "user_guid", "role", name="uq_skyslope_file_agent"),
        Index("ix_skyslope_file_agent_user", "tenant_id", "user_guid"),
    )


class SkyslopeAgentLink(Base):
    """A person's decision about who a SkySlope user is, and ONLY that.

    Matching on email is derived on read, the way services/member_identity.py does it, so an email
    match has no row here. This holds the cases email cannot settle. `agent_id` NULL records the
    decision that this user is nobody in the agent list.
    """
    __tablename__ = "skyslope_agent_link"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    user_guid: Mapped[str] = mapped_column(String(64))
    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("agent.id", ondelete="SET NULL"), nullable=True)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("tenant_id", "user_guid", name="uq_skyslope_agent_link"),)


class IntranetAiSkillRelease(Base):
    """One uploaded zip of the Utah Life Claude skill. A new upload adds a row. The newest
    row is the one agents download. Older rows stay."""
    __tablename__ = "intranet_ai_skill_release"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    version_label: Mapped[str] = mapped_column(Text)
    changelog: Mapped[str | None] = mapped_column(Text, nullable=True)
    storage_key: Mapped[str] = mapped_column(Text)
    filename: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(Text)
    byte_size: Mapped[int] = mapped_column(Integer)
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        Index("ix_intranet_ai_skill_release_tenant_created", "tenant_id", "created_at"),
    )


class IntranetAiSkillDownload(Base):
    """The skill release a person last downloaded. One row per person. The Home notice
    compares this release with the newest one."""
    __tablename__ = "intranet_ai_skill_download"
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=_uuid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    release_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("intranet_ai_skill_release.id"), nullable=False)
    downloaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_intranet_ai_skill_download_user"),
    )
