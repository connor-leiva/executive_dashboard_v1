/* THE PRODUCT'S MENU (spec 5.3), and the registry of every page's id, label, icon and the
   capability that gates it. A workspace will order, group, rename and hide these from its console
   (phase 5); it never adds an id that is not here. The first group has no heading.

   Not in the rail, on purpose: "Ask" lives in the top bar only (and keeps Ctrl K), and "My
   settings" lives in the account menu. Both routes still exist. */
export const NAV_GROUPS = [
  {
    label: "",
    items: [
      { id: "home", label: "Home", icon: "home" },
      { id: "wtd", label: "Win the Day", capability: "wtd", icon: "wtd" },
      { id: "follow-ups", label: "Follow-ups", icon: "follow" },
    ],
  },
  {
    label: "Learn",
    items: [
      { id: "onboarding", label: "Your first 30 days", icon: "first30" },
      { id: "training", label: "Training library", capability: "training_library", icon: "training" },
      { id: "sops", label: "SOPs", capability: "sop_library", icon: "sops" },
    ],
  },
  {
    label: "Work",
    items: [
      { id: "calendar", label: "Team calendar", capability: "team_calendar", icon: "calendar" },
      { id: "tools", label: "Tool launchpad", icon: "tools" },
      { id: "numbers", label: "My numbers", capability: "own_numbers", icon: "numbers" },
      { id: "sunburst", label: "Sunburst coaching", icon: "coach" },
    ],
  },
  {
    label: "Team",
    items: [
      { id: "directory", label: "Who's Who", icon: "people" },
      { id: "brand", label: "Brand kit", icon: "brand" },
      { id: "marketing", label: "Requests", capability: "marketing_requests", icon: "requests" },
    ],
  },
];

/* Pages that have a route but no place in the rail. They still count as "where you are". */
export const ROUTE_ONLY = [
  { id: "ask", label: "Ask" },
  { id: "settings", label: "My settings" },
  { id: "search", label: "Search" },
];

/* A page a workspace authored names a group by the heading it was filed under. Those headings
   moved in the revamp's menu: "Workspace" is now the unheaded first group and Marketing's two
   items are under Team. An authored page follows them rather than opening a group of one. */
export const NAV_GROUP_ALIASES = { Workspace: "", Marketing: "Team" };

export const ONBOARDING = [
  { key: "profile", title: "Profile and accounts", to: "/settings" },
  { key: "tools", title: "Core tools access", to: "/tools" },
  { key: "calendar", title: "Calendar connected", to: "/calendar" },
  { key: "brand", title: "Brand assets reviewed", to: "/brand" },
  { key: "crm", title: "CRM setup complete", to: "/tools" },
  { key: "training", title: "Required training started", to: "/training" },
  { key: "numbers", title: "Production goals entered", to: "/numbers" },
  { key: "mentor", title: "Mentor check-in scheduled", to: "/directory" },
];

/* The checklist is this list unless the workspace payload carries its own. A training
   step with no link of its own opens the course marked required for onboarding, or
   the library when there isn't one. */
export function onboardingItems(config) {
  const custom = config?.content?.onboarding;
  const base = Array.isArray(custom) && custom.length ? custom : ONBOARDING;
  const required = (config?.content?.courses || []).find((course) => course.required_for_onboarding);
  return base.map((item) => {
    if (item.to) return item;
    if (item.key === "training") {
      return { ...item, to: required ? `/training/${required.id}` : "/training" };
    }
    return item;
  });
}

// The reasons somebody is on Needs You Today, most urgent first -- the server's own order
// (services/follow_ups.KINDS). `chip` finishes a count ("3 new"); `plural` heads a group.
export const FOLLOW_UP_KINDS = [
  { key: "new_lead", label: "New lead", plural: "New leads", chip: "new" },
  { key: "overdue", label: "Overdue", plural: "Overdue", chip: "overdue" },
  { key: "due_today", label: "Today", plural: "Due today", chip: "due today" },
  { key: "going_cold", label: "Going cold", plural: "Going cold", chip: "going cold" },
];

// What the floating Ask button names on each page, as the mockup's does ("Ask about Win the Day").
// A page not listed asks about anything.
export const ASK_ABOUT = {
  wtd: "Win the Day",
  sops: "the SOPs",
  training: "training",
  brand: "the brand kit",
  marketing: "a request",
  numbers: "your numbers",
  tools: "a tool",
};

// MY SETTINGS: the options and fields a member may edit about themselves (MySettings.jsx).
export const PRONOUNS = [
  { value: "they", label: "they / them" },
  { value: "she", label: "she / her" },
  { value: "he", label: "he / him" },
];

// The mockup's crop positions, as words rather than percentages. `photo_focus` takes two
// percentages; nobody should have to know that to move their own face out of the crop.
export const FOCUS = [
  { value: "", label: "Centred" },
  { value: "50% 25%", label: "Higher" },
  { value: "50% 12%", label: "Highest" },
  { value: "50% 75%", label: "Lower" },
];

export const SHORT = [
  { key: "full_name", label: "Name", hint: "How you appear in Who's Who and on anything you own." },
  { key: "headline", label: "Headline", hint: "The line under your name." },
  { key: "title", label: "Title" },
  { key: "tag", label: "Tag", hint: "A short chip on your card." },
  { key: "office", label: "Office" },
  { key: "phone", label: "Phone" },
  { key: "help_line", label: "Ask me about", hint: "What a colleague should come to you for." },
  { key: "message_url", label: "Message link",
    hint: "A web, mailto:, sms:, tel: or slack:// address. Left blank, colleagues email you." },
];

export const LONG = [
  { key: "quote", label: "Quote", rows: 2 },
  { key: "owns", label: "What you own", rows: 2 },
  { key: "bio", label: "About you", rows: 5 },
];

/* The prompts the cards offer. Content, not code -- but compiled in for now on purpose: they are
   Sunburst's own three modes rather than anything this workspace authored, and inventing a console
   screen to edit somebody else's product's vocabulary is a setting nobody would ever change. */
export const SUNBURST_PROMPTS = [
  { kind: "Review", title: "Walk me through last week",
    note: "Activity, conversion, and the two things that actually moved.",
    prompt: "Walk me through last week." },
  { kind: "Plan", title: "Build this week's business plan",
    note: "Targets for calls, appointments and follow-up, set against your goal.",
    prompt: "Build this week's business plan against my annual goal." },
  { kind: "Diagnose", title: "Where am I leaking deals?",
    note: "Which stage loses people, and what to change first.",
    prompt: "Where am I leaking deals?" },
];

// Vendor logo matching for tool tiles: a product's words, and the file under
// assets/logos/ that carries its mark. vendor-logos.js holds the files and the matching rules.
export const VENDOR_LOGOS = [
  { words: ["brivity"], logo: "brivity" },
  { words: ["canva"], logo: "canva" },
  { words: ["exp", "world", "campus"], logo: "exp-world-campus" },
  { words: ["exp", "enterprise"], logo: "exp-enterprise" },
  { words: ["follow", "up", "boss"], logo: "follow-up-boss" },
  { words: ["sisu"], logo: "sisu" },
  { words: ["skool"], logo: "skool" },
  { words: ["skyslope"], logo: "skyslope" },
  { words: ["slack"], logo: "slack" },
  { words: ["sunburst"], logo: "sunburst" },
  { words: ["sympli", "mortgage"], logo: "sympli-mortgage" },
  { words: ["sympli"], logo: "sympli-mortgage" },
];

/* ─── PORTAL APPEARANCE (spec 5.1, 5.2) ────────────────────────────────────────────────────────
   The registries a workspace chooses from in the console's Portal appearance screen. The values
   it saves live on its own workspace row; appearance.js turns them into what the portal draws,
   filling anything unset from the defaults here. The backend's copy of the keys is
   backend/app/services/portal_appearance.py, and a backend test reads this file so the two agree. */

// The curated list (no uploads in this build). Headings and body text each pick one.
export const APPEARANCE_FONTS = ["Inter", "DM Sans", "Instrument Sans", "Poppins", "Archivo"];

export const LABEL_STYLES = [
  { key: "mono-caps", label: "DM Mono, capitals" },
  { key: "body-caps", label: "Same as body, capitals" },
  { key: "body", label: "Same as body" },
];

export const CORNER_OPTIONS = [
  { key: "square", label: "Square", r: "0px", rs: "0px" },
  { key: "soft", label: "Soft", r: "12px", rs: "8px" },
  { key: "round", label: "Round", r: "20px", rs: "12px" },
];

export const BUTTON_OPTIONS = [
  { key: "square", label: "Square", rb: "0px" },
  { key: "rounded", label: "Rounded", rb: "8px" },
  { key: "pill", label: "Pill", rb: "999px" },
];

/* HOME'S SECTIONS, in the product's default order. `optIn` sections are left out of that order,
   so a workspace shows one only by switching it on: Sunburst is a vendor's panel, not a feature of
   every workspace's Home (spec 5.2). */
export const HOME_SECTIONS = [
  { key: "continue", label: "Continue learning", source: "From the training library" },
  { key: "first30", label: "Your first 30 days", source: "Onboarding progress" },
  { key: "numbers", label: "My numbers", source: "From Sisu" },
  { key: "sunburst", label: "Sunburst weekly check-in", source: "Vendor panel", optIn: true },
  { key: "needs_you", label: "Needs you today", source: "From Follow Up Boss" },
  { key: "wtd", label: "Win the Day progress", source: "Today's blocks" },
  { key: "quick_launch", label: "Quick launch", source: "Pinned tools" },
];

export const RAIL_DEFAULTS = [
  { key: "expanded", label: "Expanded" },
  { key: "collapsed", label: "Collapsed" },
];

// Where a member lands after signing in. Ids from NAV_GROUPS.
export const LANDING_OPTIONS = ["home", "training", "onboarding"];

// A course with no image wears a generated cover (spec 4.3). Its watermark is one of these.
export const COVER_STYLES = [
  { key: "title", label: "Title in the background" },
  { key: "number", label: "Course number" },
  { key: "plain", label: "Plain colour" },
];

// What a course card shows. `led_by` is off until a workspace turns it on.
export const CARD_FIELDS = [
  { key: "summary", label: "One-line summary", on: true },
  { key: "meta", label: "Lesson count and length", on: true },
  { key: "required", label: "Required badge", on: true },
  { key: "led_by", label: "Who leads it", on: false },
];

// The line under each of three page titles. A workspace can reword one, or clear it to hide it.
export const INTRO_DEFAULTS = {
  "intro.home": "Who is waiting on you today, and how the year is going",
  "intro.training": "Everything we teach, in the order we teach it. Start where you are, not where you think you should be.",
  "intro.onboarding": "Your first weeks, one step at a time",
};

export const INTRO_LABELS = {
  "intro.training": "Training library",
  "intro.home": "Home",
  "intro.onboarding": "Your first 30 days",
};
