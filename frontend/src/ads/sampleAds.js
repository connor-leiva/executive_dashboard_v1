/* Offline payload for the ads tab, used only when VITE_API_BASE is unset.
 *
 * Shaped exactly like the real response so the view cannot develop a dependency on a field the
 * server does not send. Internally consistent to the dollar: every derived figure below is what
 * the server's rate() would produce from these components, so a wrong number here would show up
 * as a wrong number on screen rather than hiding.
 *
 * funnel/revenue/maturity are null, matching what the API returns today. That is Phase 1: the
 * click layer is real and the chain to closed revenue is not built yet, and the view says so
 * rather than rendering an empty ladder.
 */
import { AXCION } from "../palette.js";

/* A drawn picture for some of the sample's ads, so an offline preview shows a loaded image as
   well as the initials placeholder. Inline SVG and never a remote URL: a remote link that fails
   HANGS rather than erroring, which is how an earlier sample showed empty boxes. The colours are
   the default palette's own values, because an image cannot read the page's CSS variables. */
const drawn = (ground, mark) => `data:image/svg+xml,${encodeURIComponent(
  "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 120 120\">"
  + `<rect width="120" height="120" fill="${ground}"/>`
  + `<circle cx="60" cy="50" r="22" fill="${mark}"/>`
  + `<rect x="26" y="84" width="68" height="9" rx="4.5" fill="${mark}"/></svg>`)}`;
const PIC = {
  yoga: drawn(AXCION.evergreen, AXCION.meadow),
  yoga2: drawn(AXCION.petalDeep, AXCION.parchment),
  shift: drawn(AXCION.teal, AXCION.mist),
  dallas: drawn(AXCION.daffodil, AXCION.evergreen),
};

const CAMPAIGNS = [
  { external_id: "23851", id: null, name: "Forum Dallas - VIP Guest", group: "Forum Dallas",
    daily_budget: 150, lifetime_budget: 4500,
    spend: 18240, impressions: 1_284_000, clicks: 21_400, link_clicks: 14_820, leads: 214 },
  { external_id: "23852", id: null, name: "KB - The Shift - August2026", group: "beCollective / The Shift",
    daily_budget: 200, lifetime_budget: null,
    spend: 12980, impressions: 962_000, clicks: 13_100, link_clicks: 8_940, leads: 121 },
  { external_id: "23853", id: null, name: "Forum Scottsdale - January", group: "Forum Scottsdale",
    daily_budget: 80, lifetime_budget: 2400,
    spend: 7420, impressions: 511_000, clicks: 6_800, link_clicks: 4_120, leads: 38 },
  { external_id: "23854", id: null, name: "The Edge Webinar", group: "Edge Webinar", status: "ACTIVE",
    daily_budget: 40, lifetime_budget: null,
    spend: 6110, impressions: 402_000, clicks: 5_900, link_clicks: 3_640, leads: 44 },
  { external_id: "23855", id: null, name: "Retargeting - warm list", group: "Other", status: "PAUSED",
    daily_budget: null, lifetime_budget: null,
    spend: 3180, impressions: 148_000, clicks: 2_240, link_clicks: 1_510, leads: 0 },
];

const rate = (n, d, scale = 1) => (d ? (n / d) * scale : null);

const withRates = CAMPAIGNS.map((c) => ({
  ...c,
  ctr: rate(c.link_clicks, c.impressions, 100),
  cpm: rate(c.spend, c.impressions, 1000),
  cpc: rate(c.spend, c.link_clicks),
  cpl: rate(c.spend, c.leads),
}));

const ghl = (id) => `https://app.gohighlevel.com/v2/location/sample/contacts/detail/${id}`;
const ada = {
  name: "Ada Lovelace", email: "ada@example.com", reached: "2026-08-12",
  stage: "Dallas VIP: Opt-In (cart open)", tied: "Ad 120210", utm_content: "120210", url: ghl("ada"),
};
withRates[0].who = {
  leads: {
    meta: 214,
    note: "Meta reported 214 leads; 1 matched to a person in GoHighLevel. 1 person has no ad id on the contact, so they cannot be tied to an ad.",
    people: [ada, { name: "Walk In", reached: "2026-08-18", stage: "VIP Guest: Opt-In", tied: "No ad id on the contact", utm_content: null, url: ghl("walk") }],
  },
  seats: { people: [{ ...ada, reached: "2026-08-20", stage: "VIP Guest: Confirmed" }], note: null },
  booked: { n: 1, people: [{ ...ada, reached: "2026-08-14", stage: "Call booked" }], note: null },
  paid: { n: 1, people: [{ ...ada, reached: "2026-08-19", stage: "Paid seat" }], note: null },
};

const sum = (f) => withRates.reduce((a, c) => a + c[f], 0);
const SPEND = sum("spend");
const IMPR = sum("impressions");
const LINKS = sum("link_clicks");
const LEADS = sum("leads");

const groupsOf = (rows) => {
  const m = {};
  rows.forEach((r) => { (m[r.group] = m[r.group] || []).push(r); });
  return Object.entries(m)
    .map(([name, campaigns]) => ({
      name, campaigns,
      spend: campaigns.reduce((a, c) => a + c.spend, 0),
      link_clicks: campaigns.reduce((a, c) => a + c.link_clicks, 0),
    }))
    .sort((a, b) => b.spend - a.spend);
};

export const sampleAdsOverview = {
  connected: true,
  account: { id: "sample", name: "Spring B · Meta", external_id: "act_587749862890426",
             currency: "USD", timezone_name: "America/Denver" },
  lead_counting: { actions: ["lead"], custom: false, default: ["lead"] },
  booking_sync: {
    ran_at: "2026-12-08T13:05:00Z", appointments: 0,
    targets: [{ id: "calSample01", label: "Sample discovery calendar", kind: "calendar", events: 0 }],
    warnings: ["No calendar or team member matched 'Sample Closer'."],
    summary: "Last booking sync: matched 1 target, 0 appointments. No calendar or team member matched 'Sample Closer'.",
  },
  stage_check: {
    checked_at: "2026-12-08T13:05:00Z",
    warnings: ["Seat request stage name “Dallas VIP: Opt-In (cart open)” matches no stage in GoHighLevel, so new seat requests by stage read 0. Pick the stage instead."],
    notes: [],
  },
  forum_funnel: {
    custom: false,
    config: {
      seat_request_stages: ["Dallas VIP: Opt-In (cart open)"],
      seat_request_paths: ["/vip", "/guest-application", "/invitation"],
      booked_stages: ["call booked"],
      paid_stages: [],
      paid_amount: 997,
      booking_calendar_ids: ["calSample01"],
      booking_user_ids: [],
      seat_request_stage_ids: [],
      booked_stage_ids: ["stgSample02"],
      paid_stage_ids: [],
      exclude_tags: [],
      exclude_email_contains: ["+test"],
      labels: {},
      learning_ends_on: null,
      verdict: {},
    },
    verdict_defaults: { min_spend: 25, min_impressions: 1000, min_leads: 3, min_requests: 3, min_paid: 5,
                        target_cost_per_request: null, target_cost_per_paid: null },
    defaults: {
      seat_request_stages: ["Dallas VIP: Opt-In (cart open)"],
      seat_request_paths: ["/vip", "/guest-application", "/invitation"],
      booked_stages: ["call booked"],
      paid_stages: [],
      paid_amount: 997,
    },
  },
  range: { start: "2026-11-01", end: "2026-11-11", label: "Month to date", days: 11 },
  scope: { kind: "account", id: null, name: "Spring B · Meta" },
  campaigns_available: [
    { id: "g1", name: "KB - The Shift - August2026", spend: 99_200 },
    { id: "g2", name: "KB - ForumVIP - SubmitApplication", spend: 9_900 },
    { id: "g3", name: "KB - Upgrade", spend: 5_400 },
  ],
  basis: "cohort",
  totals: {
    spend: SPEND, impressions: IMPR, clicks: sum("clicks"), link_clicks: LINKS, leads: LEADS,
    // The period rates, computed from SUMS - not the mean of the per-campaign rates. The two
    // differ, and this file existing to be internally consistent is part of the point.
    ctr: rate(LINKS, IMPR, 100),
    cpm: rate(SPEND, IMPR, 1000),
    cpc: rate(SPEND, LINKS),
    cpl: rate(SPEND, LEADS),
  },
  bands: { ctr: "good", cpm: "good", cpl: "good" },
  campaigns: withRates,
  digest: {
    day: "2026-11-09",
    account: "Spring B · Meta",
    brands: [
      { name: "Forum Dallas", spent: 612, daily_plan: 357, pace: 171 },
      { name: "beCollective / The Shift", spent: 480, daily_plan: 571, pace: 84 },
      { name: "Edge Webinar", spent: 90, daily_plan: 114, pace: 79 },
    ],
    recommendations: [
      { name: "Forum-Dallas-1080x1080-v3", verdict: "kill", group: "Forum Dallas",
        reason: "spent $6,420, no seats / no enrollments" },
    ],
    kept: 4,
    autopilot: [],
    fatigue: ["Forum-Dallas-1080x1080-v3"],
    attendance: { attended: 18, missing: false },
    seats: [
      { name: "Forum VIP", spend: 25660, seats: 1, cost_per_seat: 25660 },
      { name: "Edge webinar", spend: 6110, seats: 4, cost_per_seat: 1528 },
    ],
  },
  writes: {
    can_write: false,
    can_manage: true,
    can_undo: false,
    scope: "ads_read",
    killed: false,
    reconnect: "Reconnect Meta to enable changes",
    message: "Reconnect Meta to enable changes",
    detail: "The saved token can read this account. It does not include ads_management, so Apply previews the change and does not send it.",
    autopilot: { "Forum Dallas": { on: false, pause_only: true, max_daily_spend: 400 } },
  },
  week: {
    has_plan: true,
    days: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((label, i) => ({
      date: `2026-11-${String(9 + i).padStart(2, "0")}`, label,
      spend: [900, 1100, 640, 0, 0, 0, 0][i],
      plan: 1214, open: i === 2, future: i > 2,
    })),
    brands: [
      { name: "Forum Dallas", spend: 1400, plan: 2500 },
      { name: "beCollective / The Shift", spend: 800, plan: 4000 },
      { name: "Forum Scottsdale", spend: 220, plan: 1200 },
      { name: "Edge Webinar", spend: 220, plan: 800 },
    ],
  },
  recommendations: [
    { level: "ad", external_id: "yoga-h1", name: "Video - Yoga - ResultsH1", group: "Forum Dallas",
      campaign: "Forum Dallas - VIP Guest", adset: "Yoga", spend: 420, leads: 0, seats: 0, status: "ACTIVE",
      verdict: "kill", action: "pause", metric: "seats", proposed: { status: "PAUSED" },
      reason: "Spent $420, no seats / no enrollments",
      thumbnail_url: PIC.yoga, headline: "Yoga that fits a Tuesday" },
    { level: "ad", external_id: "yoga-h2", name: "Video - Yoga - ResultsH2", group: "Forum Dallas",
      campaign: "Forum Dallas - VIP Guest", adset: "Yoga", spend: 180, leads: 0, seats: 0, status: "ACTIVE",
      verdict: "kill", action: "pause", metric: "seats", proposed: { status: "PAUSED" },
      reason: "Spent $180, no seats / no enrollments",
      thumbnail_url: PIC.yoga, headline: "An hour back in your week" },
    { level: "ad", external_id: "yoga2-h1", name: "Video - Yoga2 - ResultsH1", group: "Forum Dallas",
      campaign: "Forum Dallas - VIP Guest", adset: "Yoga", spend: 205, leads: 0, seats: 0, status: "ACTIVE",
      verdict: "kill", action: "pause", metric: "seats", proposed: { status: "PAUSED" },
      reason: "Spent $205, no seats / no enrollments",
      thumbnail_url: PIC.yoga2, headline: "Yoga that fits a Tuesday" },
    { level: "ad", external_id: "yoga2-low", name: "Video - Yoga2 - ResultsH1", group: "Forum Dallas",
      campaign: "Forum Dallas - VIP Guest", adset: "Yoga", spend: 12, leads: 0, seats: null, status: "ACTIVE",
      verdict: "keep", action: null, metric: "delivery", proposed: null,
      reason: "Below the minimum delivery ($25 and 1,000 impressions) before a change.",
      thumbnail_url: PIC.yoga2, headline: "Yoga that fits a Tuesday" },
    { level: "campaign", external_id: "23854", name: "The Edge Webinar", group: "Edge Webinar",
      campaign: "The Edge Webinar", adset: null, spend: 6110, leads: 44, seats: 4, status: "ACTIVE",
      verdict: "scale", action: "set_daily_budget", metric: "cpl",
      daily_budget: 40, budget_external_id: "23854", proposed: { daily_budget: 48 },
      reason: "CTR and cost are in the good band. Raise the daily budget from $40 to $48." },
    { level: "ad", external_id: "a2", name: "KB-Shift-30s-motion", group: "beCollective / The Shift",
      campaign: "KB - The Shift - August2026", adset: "Motion", spend: 5180, leads: 51, seats: 0, status: "ACTIVE",
      verdict: "keep", action: null, metric: "ctr", proposed: null,
      reason: "The numbers are inside the bands.",
      thumbnail_url: PIC.shift, headline: "Ninety days from now" },
    { level: "ad", external_id: "a3", name: "Event-Research-static-4x5", group: "Forum Dallas",
      campaign: "Forum Dallas - VIP Guest", adset: "Static", spend: 18, leads: 0, seats: null, status: "PAUSED",
      verdict: "keep", action: null, metric: "delivery", proposed: null,
      reason: "Below the minimum delivery ($25 and 1,000 impressions) before a change." },
  ],
  weekly_budgets: {
    "Forum Dallas": 2500, "Forum Scottsdale": 1200,
    "beCollective / The Shift": 4000, "Edge Webinar": 800,
  },
  groups: groupsOf(withRates).map((g) => {
    const weekly = { "Forum Dallas": 2500, "Forum Scottsdale": 1200,
                     "beCollective / The Shift": 4000, "Edge Webinar": 800 }[g.name] || null;
    // The server's rule: weekly x the window's days / 7, and the window above is 11 days.
    const plan = weekly ? weekly * 11 / 7 : null;
    return { ...g, weekly_budget: weekly, plan_spend: plan,
             pace: plan ? Math.round(g.spend / plan * 1000) / 10 : null };
  }),
  unmatched_count: 1,
  alerts: [
    { tone: "bad", metric: "cpl",
      text: "Retargeting - warm list spent $3,180 and reported no leads" },
    { tone: "warn", metric: "grouping",
      text: "1 campaign fell to Other - the grouping rules may have drifted from how the account is being named" },
    { tone: "warn", metric: "fatigue",
      text: "1 ad with rising frequency and falling CTR: Forum-Dallas-1080x1080-v3" },
  ],
  // The ladder. Counts are what the server would return; conversions are computed from them, so
  // a wrong number here shows up on screen rather than hiding.
  brand_funnels: {
    forum: {
      title: "Forum VIP",
      spend: 25660,
      note: "A seat request is an opt-in from the VIP page, the guest application, or the invitation page. A booked call is a Forum calendar appointment. A paid seat is a succeeded $997 payment. Costs use Forum spend only.",
      rungs: [
        { key: "click", label: "Link clicks", zone: "meta", n: 18940, prev: null, conversion: null, cost_per: 1.35, dated: 18940, undated: 0, people: [] },
        { key: "lead", label: "Leads · Meta", zone: "meta", diagnostic: true, n: 252, prev: 18940, conversion: 1.33, cost_per: 101.8, dated: 252, undated: 0, people: [] },
        { key: "qualified", label: "Seat request", zone: "axcion", n: 2, prev: 252, conversion: 0.8, cost_per: 12830, dated: 2, undated: 0, people: [
          { name: "Ada Lovelace", email: "ada@example.com", reached: "2026-08-12", detail: "VIP Page · ad 120210" },
          { name: "Grace Hopper", email: "grace@example.com", reached: "2026-08-18", detail: "forummastermind.com/invitation" },
        ] },
        { key: "booked", label: "Booked call", zone: "axcion", n: 1, prev: 2, conversion: 50, cost_per: 25660, dated: 1, undated: 0, people: [
          { name: "Ada Lovelace", email: "ada@example.com", reached: "2026-08-14", detail: "Calendar · ad 120210" },
        ] },
        { key: "paid", label: "Paid seat", zone: "axcion", n: 1, prev: 1, conversion: 100, cost_per: 25660, dated: 1, undated: 0, people: [
          { name: "Ada Lovelace", email: "ada@example.com", reached: "2026-08-19", detail: "$997 · ad 120210" },
        ] },
        { key: "seat", label: "VIP guest seat", zone: "axcion", n: 3, prev: 1, conversion: 300, cost_per: 8553, dated: 3, undated: 0, people: [
          { name: "Ada Lovelace", email: "ada@example.com", reached: "2026-08-20", detail: "VIP Guest: Confirmed" },
        ] },
        { key: "member", label: "Forum member", zone: "axcion", n: 1, prev: 1, conversion: 100, cost_per: 25660, dated: 1, undated: 0, people: [
          { name: "Ada Lovelace", email: "ada@example.com", reached: "2026-08-28", detail: "Onboarded" },
        ] },
      ],
    },
    edge: {
      title: "Edge webinar",
      spend: 6110,
      note: "Registration is the Edge event list. Attendance is shown only when a registration is marked attended. A purchase is a paid Edge subscription that started in this window.",
      rungs: [
        { key: "click", label: "Link clicks", zone: "meta", n: 3640, prev: null, conversion: null, cost_per: 1.68, dated: 3640, undated: 0, people: [] },
        { key: "lead", label: "Leads · Meta", zone: "meta", diagnostic: true, n: 44, prev: 3640, conversion: 1.2, cost_per: 138.9, dated: 44, undated: 0, people: [] },
        { key: "registered", label: "Webinar registration", zone: "axcion", n: 18, prev: 44, conversion: 40.9, cost_per: 339.4, dated: 18, undated: 0, people: [
          { name: "Katherine Johnson", email: "kj@example.com", reached: "2026-08-04", detail: "Webinar registration" },
        ] },
        { key: "attended", label: "Attended", zone: "axcion", missing: true, n: null, prev: 18, conversion: null, cost_per: null, dated: 0, undated: 0, people: [],
          note: "Attendance is not on the Edge registration, so this rung is blank." },
        { key: "purchase", label: "Edge purchase", zone: "axcion", n: 4, prev: 18, conversion: 22.2, cost_per: 1527.5, dated: 4, undated: 0, people: [
          { name: "Katherine Johnson", email: "kj@example.com", reached: "2026-08-11", detail: "Edge" },
        ] },
      ],
    },
  },
  funnel: [
    { key: "impression", label: "Impressions", zone: "meta", n: IMPR, prev: null,
      conversion: null, cost_per: SPEND / IMPR, dated: IMPR, undated: 0 },
    { key: "click", label: "Link clicks", zone: "meta", n: LINKS, prev: IMPR,
      conversion: (LINKS / IMPR) * 100, cost_per: SPEND / LINKS, dated: LINKS, undated: 0 },
    { key: "lead", label: "Leads · Meta", zone: "meta", diagnostic: true, n: LEADS, prev: LINKS,
      conversion: (LEADS / LINKS) * 100, cost_per: SPEND / LEADS, dated: LEADS, undated: 0 },
    { key: "registered", label: "Registered", zone: "axcion", n: 312, prev: LEADS,
      conversion: (312 / LEADS) * 100, cost_per: SPEND / 312, dated: 312, undated: 0 },
    { key: "booked", label: "Call booked", zone: "axcion", n: 96, prev: 312,
      conversion: (96 / 312) * 100, cost_per: SPEND / 96, dated: 96, undated: 0 },
    { key: "applied", label: "Applied", zone: "axcion", n: 71, prev: 96,
      conversion: (71 / 96) * 100, cost_per: SPEND / 71, dated: 71, undated: 0 },
    { key: "held", label: "Call held", zone: "axcion", n: 58, prev: 71,
      conversion: (58 / 71) * 100, cost_per: SPEND / 58, dated: 46, undated: 12 },
    // Cash received counts everyone who HAS paid, not only those still sitting at the stage -
    // the 14 enrolled members paid to get where they are. 19 + 14 = 33, which is why Enrolled
    // now converts at 42% instead of the impossible 600% the exclusive count produced.
    { key: "committed", label: "Cash received", zone: "axcion", n: 33, prev: 58,
      conversion: (33 / 58) * 100, cost_per: SPEND / 33, dated: 33, undated: 0, value: 118500,
      still_here: 19 },
    { key: "closed", label: "Enrolled", zone: "axcion", closes: true, n: 14, prev: 33,
      conversion: (14 / 33) * 100, cost_per: SPEND / 14, dated: 14, undated: 0, value: 174000 },
  ],
  revenue: {
    // TWO TOTALS. Contracted is signed value over the enrolled; cash is due-at-signing over
    // everyone who has paid, which is the committed rung as well - 19 + 14 = 33 people.
    contracted: 174000, collected: 118500, projected: null,
    roas_contracted: 174000 / SPEND, roas_collected: 118500 / SPEND, roas_projected: null,
    annualized_closes: 2, collected_join: "email",
    collected_source: "upfront", collected_modelled: 118500, collected_measured: 41200,
    cash_people: 33, committed_people: 19,
    unpriced_closes: 1, ghl_priced_closes: 2,
  },
  cac: {
    attributed: SPEND / 14, blended: SPEND / 34,
    blended_label: "Blended - every enrollment in the window, not only those traced to an ad. " +
      "Always lower, and never the ads number.",
    attributed_closes: 14, all_closes: 34, blended_available: true,
  },
  unattributed: {
    closes: 20,
    note: "Enrollments with no attribution row. Counted here and assigned to no campaign.",
  },
  maturity: { fitted: false, pct: null, median_lag_days: null, expected_additional: null,
              note: "No cohort curve has been fitted yet, so no projection is shown." },
  // The two denominators, side by side and never added. The gap is mostly people who DID
  // register and could not be matched - stripped UTM, cross-device, view-through.
  coverage: {
    registrations_total: 1416, registrations_matched: 879, registrations_unattributed: 537,
    by_grade: { campaign: 879 }, campaign_grade_or_better: 879, ad_grade: 0,
    meta_leads: LEADS, gap: LEADS - 879,
    gap_note:
      "Meta counts leads it attributes to itself; Axcion counts registrations it can match to a " +
      "campaign. They measure overlapping populations, so the difference is not a drop-off - much " +
      "of it is people who did register and could not be matched.",
  },
  funnel_available: true,
  archetype: "program",
  freshness: { last_synced_at: "2026-08-30T14:20:00Z", last_error: null },
  accounts_list: [{ id: "sample", name: "Spring B · Meta", external_id: "act_587749862890426",
                    currency: "USD", timezone_name: "America/Denver", business_key: "springb",
                    archetype: "program", funnel_available: false, status: "active",
                    last_synced_at: "2026-08-30T14:20:00Z", last_error: null,
                    campaigns: 5, ads: 34, first_day: "2026-05-01", last_day: "2026-08-30" }],
};

export const sampleAdsWrites = {
  writes: [
    { id: "w1", action: "pause", level: "ad", name: "Forum-Dallas-1080x1080-v3",
      reason: "Spent $6,420, no seats / no enrollments", status: "preview", dry_run: true,
      before: { status: "ACTIVE" }, after: { status: "PAUSED" },
      actor: "Connor", source: "user", at: "2026-11-11T14:10:00Z", meta_error: null },
    { id: "w2", action: "set_daily_budget", level: "campaign", name: "The Edge Webinar",
      reason: "CTR and cost are in the good band", status: "applied", dry_run: false,
      before: { daily_budget: 40 }, after: { daily_budget: 48 },
      actor: "Autopilot", source: "autopilot", at: "2026-11-10T13:00:00Z", meta_error: null },
  ],
};

export const sampleAdsCreatives = {
  connected: true,
  total: 4,
  ads: [
    { id: "a1", external_id: "a1", name: "Forum-Dallas-1080x1080-v3", headline: "The room where it changes",
      group: "Forum Dallas", campaign: "Forum Dallas - VIP Guest",
      thumbnail_url: PIC.dallas, spend: 6420, impressions: 448_000, link_clicks: 5_210, leads: 88,
      ctr: rate(5210, 448000, 100), ctr_prior: rate(6400, 448000, 100),
      frequency: 2.4, fatigue: true, seats: 1, seat_requests: 2, cost_per_seat: 6420,
      cpl: rate(6420, 88), url_tags: "utm_source=meta&utm_content={{ad.id}}",
      booked: 1, paid: 1,
      who: {
        leads: {
          meta: 88,
          note: "Meta reported 88 leads; 2 matched to people in GoHighLevel.",
          people: [
            { name: "Ada Lovelace", reached: "2026-08-12", stage: "Dallas VIP: Opt-In (cart open)", tied: "Ad a1", url: "https://app.gohighlevel.com/v2/location/sample/contacts/detail/ada" },
            { name: "Grace Hopper", reached: "2026-08-18", stage: "VIP Guest: Opt-In", tied: "Ad a1", url: "https://app.gohighlevel.com/v2/location/sample/contacts/detail/grace" },
          ],
        },
        seats: { people: [{ name: "Ada Lovelace", reached: "2026-08-20", stage: "VIP Guest: Confirmed", tied: "Ad a1", url: "https://app.gohighlevel.com/v2/location/sample/contacts/detail/ada" }], note: null },
        booked: { n: 1, people: [{ name: "Ada Lovelace", reached: "2026-08-14", stage: "Call booked", tied: "Ad a1", url: "https://app.gohighlevel.com/v2/location/sample/contacts/detail/ada" }], note: null },
        paid: { n: 1, people: [{ name: "Ada Lovelace", reached: "2026-08-19", stage: "Paid seat", tied: "Ad a1", url: "https://app.gohighlevel.com/v2/location/sample/contacts/detail/ada" }], note: null },
      } },
    { id: "a2", external_id: "a2", name: "KB-Shift-30s-motion", headline: "Ninety days from now",
      group: "beCollective / The Shift", campaign: "KB - The Shift - August2026",
      thumbnail_url: PIC.shift, spend: 5180, impressions: 372_000, link_clicks: 3_640, leads: 51,
      ctr: rate(3640, 372000, 100), cpl: rate(5180, 51), seats: 0, cost_per_seat: null,
      url_tags: "utm_source=meta&utm_campaign=KB-Shift" },
    // a3 and a4 keep no picture, so the preview shows the initials placeholder as well. A broken
    // REMOTE url was tried here once to exercise the expired-image fallback and made the preview
    // worse: the request HANGS rather than erroring, so the tile showed an empty box forever. The
    // fallback renders through the same branch as the null case, which these two cover.
    { id: "a3", external_id: "a3", name: "Event-Research-static-4x5", headline: "What would you call it?",
      group: "Forum Dallas", campaign: "Forum Dallas - VIP Guest",
      thumbnail_url: null, spend: 3110, impressions: 214_000, link_clicks: 1_820, leads: 19,
      ctr: rate(1820, 214000, 100), cpl: rate(3110, 19), url_tags: "utm_source=meta",
      who: {
        leads: { meta: 19, people: [], note: "Meta reported 19 leads; 0 matched to people in GoHighLevel. The link names the ad instead of carrying an ad id, and no contact in this window has this ad's name." },
        seats: { people: [], note: "No confirmed seat is tied to this ad. The link names the ad instead of carrying an ad id, and no contact in this window has this ad's name." },
        booked: { n: 0, people: [], note: "No booked call is tied to this ad. The link names the ad instead of carrying an ad id, and no contact in this window has this ad's name." },
        paid: { n: 0, people: [], note: "No paid seat is tied to this ad. The link names the ad instead of carrying an ad id, and no contact in this window has this ad's name." },
      } },
    { id: "a4", external_id: "a4", name: "Warm-list-carousel", headline: "You already know",
      group: "Other", campaign: "Retargeting - warm list",
      thumbnail_url: null, spend: 2040, impressions: 96_000, link_clicks: 860, leads: 0,
      ctr: rate(860, 96000, 100), cpl: null, url_tags: "utm_source=meta" },
  ],
  seats_available: true,
  revenue_available: false,
  revenue_reason:
    "Ad-level revenue needs utm_content={{ad.id}} on the ad URLs and a matching utm_content field " +
    "mapped in the CRM. 0 of 34 ads carry it today.",
};

/* The grouping editor's offline payload. Uses the live account's real campaign names so the
   preview shows where those names land under the brand defaults. */
export const sampleAdsGrouping = {
  connected: true,
  account: "sample",
  rules: null,
  using_defaults: true,
  fallback: "Other",
  match_kinds: ["prefix", "contains"],
  defaults: [
    { match: "contains", value: "forum dallas", label: "Forum Dallas" },
    { match: "contains", value: "scottsdale", label: "Forum Scottsdale" },
    { match: "contains", value: "the shift", label: "beCollective / The Shift" },
    { match: "contains", value: "edge", label: "Edge Webinar" },
    { match: "contains", value: "forum", label: "Forum" },
  ],
  campaigns: [
    { id: "g1", name: "KB - The Shift - August2026", spend: 99_200, group: "beCollective / The Shift" },
    { id: "g2", name: "KB - ForumVIP - SubmitApplication", spend: 9_900, group: "Forum" },
    { id: "g3", name: "KB - Upgrade", spend: 5_400, group: "Other" },
    { id: "g4", name: "KB - BeCollective", spend: 3_100, group: "beCollective / The Shift" },
    { id: "g5", name: "KB - Utah Life Mastermind - Lead Form", spend: 1_900, group: "Other" },
    { id: "g6", name: "Generate Inner Circle Interest [Messages]", spend: 640, group: "Other" },
  ],
  unmatched: 3,
  period: ["2026-06-02", "2026-08-30"],
};

/* Offline drill rows, so the panel can be opened and looked at in preview. Deliberately shows
   BOTH shapes: a stage with people, and the "we do not record this" note that distinguishes a
   real zero from an unrecorded one. */
export function sampleAdsDrill(stage, label) {
  if (stage === "applied") {
    return {
      metric: `funnel.${stage}`, type: "records", title: label, count: 0,
      subtitle: "0 at this stage · counted where the person was FIRST SEEN in this window",
      columns: ["name", "email", "campaign", "match", "first_seen", "reached", "url"], rows: [],
      note: `No ${String(label).toLowerCase()} records exist anywhere in this workspace, for any `
            + "window or campaign - so this rung reads zero because the stage is not being "
            + "recorded, not because nobody reached it.",
    };
  }
  const cols = stage === "closed"
    ? ["name", "email", "campaign", "match", "payment", "value", "upfront", "cash", "priced",
       "first_seen", "reached", "url"]
    : ["name", "email", "campaign", "match", "first_seen", "reached", "url"];
  // The financed row is the whole point: she CONTRACTED 14,000 and put 5,000 down. Before this,
  // the deposit was what the Contracted column showed - or nothing at all.
  const rows = [
    { name: "Dana Whitfield", email: "dana@example.com", campaign: "KB - The Shift - August2026",
      match: "campaign", payment: "Financed", value: "14,000", upfront: "5,000", cash: "5,000",
      priced: "price sheet", first_seen: "2026-08-04", reached: "2026-08-19",
      url: "https://example.test/contact/1" },
    { name: "Marcus Alvey", email: "marcus@example.com", campaign: "KB - The Shift - August2026",
      match: "campaign", payment: "PIF", value: "12,000", upfront: "12,000", cash: "12,000",
      priced: "price sheet", first_seen: "2026-08-02", reached: "2026-08-15",
      url: "https://example.test/contact/2" },
    { name: "Robin Nkemdi", email: "robin@example.com", campaign: "KB - The Shift - August2026",
      match: "campaign", payment: "Custom", value: "9,500", upfront: "—", cash: "—",
      priced: "GHL amount", first_seen: "2026-08-06", reached: "2026-08-21",
      url: "https://example.test/contact/3" },
  ];
  return {
    metric: `funnel.${stage}`, type: "records", title: label, count: rows.length,
    subtitle: `${rows.length} at this stage · counted where the person was FIRST SEEN in `
              + "this window, wherever the stage landed later",
    columns: cols, rows, note: null,
  };
}

/* Offline Forum funnel table, so the Performance table can be looked at in preview. One person is
   tied to an ad, one only to a campaign, one to nothing, so all three drawer shapes show. */
export function sampleAdsFunnelTable(level = "campaign") {
  const people = {
    p1: { id: "p1", name: "Dana Whitfield", email: "dana@example.com", url: "https://example.test/contact/1",
          stage: "Dallas VIP: Call Booked", steps: { requests: "2026-12-01", booked: "2026-12-03" },
          via: { requests: "Dallas VIP: Opt-In (cart open)", booked: "Dallas VIP: Call Booked" },
          campaign: "Forum Dallas – Guest Seat – Feb 2027", adset: "Dallas – Agents 30-55",
          ad: "Matt – Testimonial v2", tie: "ad name on the link", why: null,
          utm: { source: "meta", campaign: "Forum Dallas – Guest Seat – Feb 2027",
                 content: "Dallas – Agents 30-55", term: "Matt – Testimonial v2" } },
    p2: { id: "p2", name: "Marcus Alvey", email: "marcus@example.com", url: "https://example.test/contact/2",
          stage: "Dallas VIP: Opt-In (cart open)", steps: { requests: "2026-12-02", paid: "2026-12-04" },
          via: { requests: "Dallas VIP: Opt-In (cart open)", paid: "$997 payment" },
          campaign: "Forum Dallas – Guest Seat – Feb 2027", adset: null, ad: null,
          tie: "campaign name on the link",
          why: "No ad in this campaign is named “Matt – Hook v1”. The ad may have been renamed after the link was published.",
          utm: { source: "meta", campaign: "Forum Dallas – Guest Seat – Feb 2027", term: "Matt – Hook v1" } },
    p3: { id: "p3", name: "Priya Shah", email: "priya@example.com", url: null,
          stage: "Dallas VIP: Opt-In (cart open)", steps: { requests: "2026-12-02" },
          via: { requests: "Dallas VIP: Opt-In (cart open)" }, campaign: null, adset: null, ad: null,
          tie: null, why: "The GoHighLevel contact has no ad details (no UTMs on the link or the contact).", utm: {} },
  };
  const camp = { brand: "Forum VIP", campaign: "Forum Dallas – Guest Seat – Feb 2027", forum: true };
  const row = (key, name, extra) => ({ key, name, ...camp, ...extra });
  const tied = level === "ad"
    ? [row("ad:1", "Matt – Testimonial v2", { adset: "Dallas – Agents 30-55", spend: 412.5, leads: 6, cpl: 68.75,
        requests: ["p1"], booked: ["p1"], paid: [], counts: { requests: 1, booked: 1, paid: 0 },
        cost_per: { requests: 412.5, booked: 412.5, paid: null },
        verdict: { key: "too_early", label: "Too early", hold: false,
                   reason: "Only 6 Meta leads and 1 seat request so far." },
        lead_note: "Meta reported 6 leads; 1 seat request is tied to this row in GoHighLevel." }),
       row("ad:2", "Matt – Hook v3", { adset: "Dallas – Agents 30-55", spend: 318, leads: 9, cpl: 35.33,
        requests: [], booked: [], paid: [], counts: { requests: 0, booked: 0, paid: 0 },
        cost_per: { requests: null, booked: null, paid: null },
        verdict: { key: "working", label: "Working", hold: false,
                   reason: "Cost per lead $35.33 is in the good band ($100 or less)." },
        lead_note: "Meta reported 9 leads; none is tied to this row in GoHighLevel yet." }),
       row("ad:3", "Matt – Carousel v1", { adset: "Dallas – Agents 30-55", spend: 249.5, leads: 0, cpl: null,
        requests: [], booked: [], paid: [], counts: { requests: 0, booked: 0, paid: 0 },
        cost_per: { requests: null, booked: null, paid: null },
        verdict: { key: "not_working", label: "Not working", hold: false,
                   reason: "Spent $250, more than $200, with no Meta leads and no seat requests." },
        lead_note: null }),
       row("partial:1", "Ad set and ad not identified", { partial: true, spend: 0, leads: 0, cpl: null,
        note: people.p2.why, requests: ["p2"], booked: [], paid: ["p2"],
        counts: { requests: 1, booked: 0, paid: 1 }, cost_per: { requests: null, booked: null, paid: null } })]
    : [row("campaign:1", level === "brand" ? "Forum VIP" : camp.campaign, { spend: 980, leads: 11, cpl: 89.09,
        requests: ["p1", "p2"], booked: ["p1"], paid: ["p2"], counts: { requests: 2, booked: 1, paid: 1 },
        cost_per: { requests: 490, booked: 980, paid: 980 },
        lead_note: "Meta reported 11 leads; 2 seat requests are tied to this row in GoHighLevel." })];
  const rows = [...tied, { key: "untied:0", name: "Not tied to an ad", untied: true, forum: true,
    note: people.p3.why, spend: null, leads: null, cpl: null, requests: ["p3"], booked: [], paid: [],
    counts: { requests: 1, booked: 0, paid: 0 }, cost_per: { requests: null, booked: null, paid: null },
    lead_note: `These people opted in, but their GoHighLevel contact cannot be tied to a Meta ad. ${people.p3.why}` }];
  return {
    connected: true, level, rows, people, connected_crm: true,
    range: { start: "2026-12-01", end: "2026-12-07", label: "Dec 1 – 7" },
    totals: { spend: 980, leads: 11, cpl: 89.09, counts: { requests: 3, booked: 1, paid: 1 },
              tied: { requests: 2, booked: 1, paid: 1 }, untied: { requests: 1, booked: 0, paid: 0 },
              cost_per: { requests: 326.67, booked: 980, paid: 980 },
              cost_per_tied: { requests: 490, booked: 980, paid: 980 },
              meta: { requests: 11, booked: 2, paid: 0 },
              meta_lines: { requests: "Meta saw 11 / GoHighLevel has 3 seat requests",
                            booked: "Meta saw 2 / GoHighLevel has 1 booked call",
                            paid: "Meta saw 0 / GoHighLevel has 1 paid seat" },
              tied_note: "Not tied to an ad: 1 seat request (for example a member buying a guest seat, or someone who never clicked an ad). The tied cost divides spend by only the people an ad can be credited with." },
    step_labels: { requests: "Seat request", booked: "Booked call", paid: "Paid seat", seats: "VIP guest seat" },
    hidden: { count: 2, reasons: { "email contains “+test”": 2 } },
    learning: { ends_on: null, active: false },
    meta_actions: { requests: ["lead"], booked: ["schedule"], paid: ["purchase"] },
    meta_seen: { lead: 11, "offsite_conversion.fb_pixel_lead": 11, "offsite_conversion.fb_pixel_custom": 4,
                 schedule: 2, link_click: 310 },
    note: "Sample data. Spend and leads are Meta's; seat requests, booked calls and paid seats are people in GoHighLevel. 2 test contacts hidden. Counting only Sample event's people: an opportunity source set on the event, or the event's tags. 1 other person hidden.",
    scope: { events: ["Sample event"], sources: ["sample guest seat opt-in"], out_of_scope: 1 },
    stage_check: { checked_at: "2026-12-08T13:05:00Z", warnings: ["Seat request stage name “Dallas VIP: Opt-In (cart open)” matches no stage in GoHighLevel, so new seat requests by stage read 0. Pick the stage instead."], notes: [] },
  };
}

// The pick lists in Ads > Settings, offline. Invented ids and names.
export const sampleBookingOptions = {
  available: true,
  calendars: [
    { id: "calSample01", name: "Sample discovery calendar" },
    { id: "calSample02", name: "Sample event check-in" },
  ],
  users: [
    { id: "usrSample01", name: "Sample Closer" },
    { id: "usrSample02", name: "Sample Setter" },
  ],
  pipelines: [
    { id: "pipeSample", name: "Sample sales pipeline", stages: [
      { id: "stgSample01", name: "VIP: Opt-In (Abandoned Cart)" },
      { id: "stgSample02", name: "VIP: Call Booked" },
      { id: "stgSample03", name: "VIP: Seat Confirmed" },
      { id: "stgSample04", name: "Won: Onboarded" },
    ] },
  ],
  warnings: [],
  checks: {
    warnings: ["Seat request stage name “Dallas VIP: Opt-In (cart open)” matches no stage in GoHighLevel, so new seat requests by stage read 0. Pick the stage instead."],
    notes: [],
  },
};
