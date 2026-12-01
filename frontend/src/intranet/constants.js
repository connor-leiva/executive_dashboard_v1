export const NAV_GROUPS = [
  {
    label: "Workspace",
    items: [
      { id: "home", label: "Home" },
      { id: "ask", label: "Ask Utah Life" },
      { id: "wtd", label: "Win the Day", capability: "wtd" },
      { id: "follow-ups", label: "Follow-ups" },
      { id: "sunburst", label: "Sunburst coaching" },
      { id: "calendar", label: "Team calendar", capability: "team_calendar" },
      { id: "tools", label: "Tool launchpad" },
      { id: "numbers", label: "My numbers", capability: "own_numbers" },
    ],
  },
  {
    label: "Learn",
    items: [
      { id: "onboarding", label: "Your first 30 days" },
      { id: "training", label: "Training library", capability: "training_library" },
      { id: "sops", label: "SOPs", capability: "sop_library" },
    ],
  },
  {
    label: "Team",
    items: [
      { id: "directory", label: "Who's Who" },
      // Not gated on a capability. Editing your own entry is not a privilege a workspace grants;
      // it is the minimum a person has over the thing the directory says about them.
      { id: "settings", label: "My settings" },
    ],
  },
  {
    label: "Marketing",
    items: [
      { id: "brand", label: "Brand kit" },
      { id: "marketing", label: "Requests", capability: "marketing_requests" },
    ],
  },
  {
    label: "Partners",
    items: [
    ],
  },
];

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
