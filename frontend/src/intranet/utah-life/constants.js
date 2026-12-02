/* UTAH LIFE'S OWN PAGES: what its Brand Kit design system and its Joint Ventures page say.
 *
 * One workspace's content, compiled in, like AI Studio (services/ai_studio.py on the server): these
 * pages exist only for the utah-life workspace and are routed and linked only there. Nothing in
 * here is a figure, a person or a promise: colours and type are the brand guide's, and the partner
 * copy describes how the team works with its partners without quoting a turnaround, a territory
 * or a named contact that nobody has confirmed.
 */
export const UTAH_LIFE_SLUG = "utah-life";

// The brand folder the Marketing lessons already link to (reference/launchpad-tiles.csv, row 22).
export const BRAND_FOLDER_URL = "https://drive.google.com/drive/folders/1pK55jmQP36MBOKIxLpMz6D9tV5XQUgfw";

export const BRAND_COLORS = [
  { name: "Dark", hex: "#41484b", use: "Headlines, body copy and logos on Paper or White." },
  { name: "Color", hex: "#395262", use: "The brand blue. Card backs, sign panels and the UL monogram." },
  { name: "Black", hex: "#171e22", use: "Cover and closing slides. Paper or White text on it." },
  { name: "White", hex: "#ffffff", use: "Cards, email signatures and reversed logos." },
  { name: "Paper", hex: "#eae7e6", use: "The warm ground of light pages." },
  { name: "Accent", hex: "#aecbd4", use: "A highlight, never a ground for body copy." },
];

export const BRAND_SUPPORT = [
  { name: "Navy", hex: "#29404f", use: "Text on Accent, sign bands" },
  { name: "Sky", hex: "#9cbbc5", use: "Status text on Navy bands" },
  { name: "Steel", hex: "#4a6475", use: "Social icon fill" },
  { name: "Gray", hex: "#757575", use: "Titles and descriptions on White" },
  { name: "Hairline", hex: "#dad9d8", use: "Rules and dividers" },
];

export const BRAND_TYPE = [
  { role: "Headlines", face: "TT Drugs", stack: '"TT Drugs", var(--font-display)',
    specs: ["Headline 1 · 48 / 100% / −0.6px", "Heading 4 · 27 / 120%"] },
  { role: "Text", face: "TT Norms Pro", stack: '"TT Norms Pro", var(--font-text)',
    specs: ["Body · 16 / 140%"] },
  { role: "Labels", face: "TT Norms Pro Mono", stack: '"TT Norms Pro Mono", var(--font-label)',
    specs: ["Eyebrow · 13px · 20% tracking"] },
];

export const BRAND_LOGO_GROUNDS = [
  { ink: "dark", ground: "#eae7e6", name: "Dark Ink", on: "on Paper or White" },
  { ink: "light", ground: "#171e22", name: "White Ink", on: "on Black, Dark or photography" },
  { ink: "light", ground: "#395262", name: "White Ink", on: "on Color" },
];

export const BRAND_DOS = [
  "Match the ink to the ground: Dark on Paper or White, White on Dark, Color, Black or photography.",
  "Give each mark visible breathing room.",
  "Carry POWERED BY PLACE on every piece.",
];

export const BRAND_DONTS = [
  "Stretch, outline or add effects to a mark.",
  "Rebuild or re-typeset a lockup.",
  "Recolor beyond the inks the guide shows: Dark, Color, navy and White.",
];

export const BRAND_SPACES = [
  { name: "Tile", px: "10px", use: "Tight gaps between tiles and chips." },
  { name: "Stack", px: "17px", use: "Vertical rhythm between cards." },
  { name: "Row", px: "26px", use: "Horizontal gap between cards." },
  { name: "Page", px: "60px", use: "Outer margin of slides and wide layouts." },
];

export const BRAND_RADII = [
  { name: "Medium", px: "12px", use: "Tiles and small cards." },
  { name: "Large", px: "13px", use: "Larger cards and panels." },
  { name: "Pill", px: "999px", use: "Pill buttons only." },
];

export const BRAND_SECTIONS = [
  { id: "ds-colors", label: "Colors" },
  { id: "ds-type", label: "Typography" },
  { id: "ds-logos", label: "Logo Usage" },
  { id: "ds-space", label: "Spacing" },
  { id: "ds-comp", label: "Components" },
];

/* OUR JOINT VENTURES. `tile` is the launchpad tile whose address the buttons open, so an admin who
   corrects a partner's link in the console corrects it here too; `url` is that tile's address as
   it stands today, for a workspace view where the tile is hidden. */
export const JV_PARTNERS = [
  {
    key: "sympli",
    tile: "Sympli Mortgage",
    name: "Sympli Mortgage",
    tag: "Lending JV",
    url: "https://symplimortgage.com/sympli-mortgage-of-utah/",
    contact_url: "https://symplimortgage.com/sympli-mortgage-of-utah/",
    blurb: "Our in-house lending partner. One point of contact through closing, and rate conversations your client can actually follow.",
    actions: ["Request a Pre-Approval", "Get a Rate Quote"],
    when: [
      "Before the first showing, every time.",
      "A pre-approval from elsewhere looks thin or stale.",
      "You need a net sheet or buy-down scenario for an offer.",
      "A seller needs to understand what their buyer is bringing.",
    ],
    contact: "Your assigned loan partner",
  },
  {
    key: "meraki",
    tile: "Meraki Title",
    name: "Meraki Title",
    tag: "Title & Escrow JV",
    url: "https://www.merakititle.com/",
    contact_url: "https://www.merakititle.com/contact",
    blurb: "Our title and escrow partner. Open the order early, and keep the closing table in the family.",
    actions: ["Open a Title Order", "Order a Property Profile"],
    when: [
      "The day an offer is accepted, before anything else.",
      "You need a property profile or farm package.",
      "A title issue surfaces and you need a straight answer.",
      "Your seller wants their net proceeds explained.",
    ],
    contact: "Your escrow officer",
  },
];

export const JV_HOW = [
  { title: "One Roof", body: "Bring them in early and the whole transaction stays under one roof." },
  { title: "One Point Of Contact", body: "Your client gets one point of contact." },
  { title: "A Shared Result", body: "The team shares in the result." },
];
