// Re-exported from the one place that owns it. A second literal here is how the console
// came to have its own session rule in the first place.
export { TOKEN_KEY } from "../session.js";
export const TENANT_HOST_KEY = "cc_console_tenant_host";

export const NAV_SECTIONS = [
  {
    label: "Workspace",
    items: [
      { to: "/", label: "Overview" },
      { to: "/brand", label: "Portal appearance" },
    ],
  },
  {
    label: "Access",
    items: [
      { to: "/roster", label: "People & roster" },
      { to: "/perms", label: "Roles & permissions" },
    ],
  },
  {
    label: "Content",
    items: [
      { to: "/training", label: "Training library" },
      { to: "/sops", label: "SOP library" },
      { to: "/wtd", label: "Win the Day" },
      { to: "/whos-who", label: "Who's Who" },
      { to: "/launchpad", label: "Tool launchpad" },
      { to: "/leadership", label: "From Leadership" },
      { to: "/pages", label: "Pages" },
    ],
  },
  {
    label: "Connections",
    items: [
      { to: "/calendar", label: "Team calendar" },
      { to: "/integrations", label: "Integrations" },
      { to: "/marketing", label: "Marketing requests" },
    ],
  },
  {
    label: "Intelligence",
    items: [
      { to: "/assistant", label: "AI assistant" },
      { to: "/ai-skill", label: "AI skill" },
      { to: "/audit", label: "Audit log" },
    ],
  },
];

export const ROLE_OPTIONS = [
  { key: "buyer_agent", label: "Buyer agent" },
  { key: "listing_agent", label: "Listing agent" },
  { key: "ops_admin", label: "Ops / admin" },
  { key: "team_leader", label: "Team leader" },
  { key: "jv_partner", label: "JV partner" },
];

export const ROSTER_FILTERS = [
  { key: "active", label: "Active" },
  { key: "pending", label: "Pending" },
  { key: "guests", label: "Guests" },
  { key: "leadership", label: "Leadership" },
  { key: "everyone", label: "Everyone" },
];

export const AUTH_SOURCE_OPTIONS = [
  { key: "Manual", label: "Manual" },
  { key: "Guest", label: "Guest" },
  { key: "SSO", label: "SSO" },
];

export const TILE_AUTH_OPTIONS = [
  { key: "SSO", label: "SSO" },
  { key: "Deeplink", label: "Deeplink" },
  { key: "Invite", label: "Invite" },
  { key: "Link", label: "Link" },
];

export const COURSE_STATE_OPTIONS = [
  { key: "Draft", label: "Draft" },
  { key: "Live", label: "Live" },
  { key: "Needs Review", label: "Needs review" },
];

export const SOP_STATE_OPTIONS = [
  { key: "Draft", label: "Draft" },
  { key: "Live", label: "Live" },
  { key: "Needs Review", label: "Needs review" },
];

export const LESSON_SOURCE_OPTIONS = [
  { key: "HERE", label: "Hosted" },
  { key: "LOOM", label: "Loom" },
  { key: "SKOOL", label: "Skool" },
  { key: "PLACE", label: "PLACE" },
  { key: "EXP", label: "eXp" },
  { key: "PDF", label: "PDF" },
];

/* How a course names its sections. The label is GENERATED from this plus the section's position,
   so switching schemes renames every section at once and moves nothing. `example` is what the
   picker shows, because "Part" means nothing until you have seen "Part III". */
export const GROUPING_OPTIONS = [
  { key: "none", label: "No sections", example: "One flat list of lessons" },
  { key: "day", label: "Days", example: "Day 1, Day 2, Day 3" },
  { key: "module", label: "Modules", example: "Module 1, Module 2" },
  { key: "week", label: "Weeks", example: "Week 1, Week 2" },
  { key: "phase", label: "Phases", example: "Phase 1, Phase 2" },
  { key: "part", label: "Parts", example: "Part I, Part II, Part III" },
  { key: "custom", label: "Custom names", example: "Whatever you type" },
];

/* WHAT a lesson is. Deliberately not LESSON_SOURCE_OPTIONS, which is WHERE it lives: a reading
   lesson has no host at all, and both chips can appear on the same lesson. */
export const LESSON_KIND_OPTIONS = [
  { key: "video", label: "Video", glyph: "▶" },
  { key: "reading", label: "Reading", glyph: "¶" },
  { key: "document", label: "Document", glyph: "❐" },
  { key: "live", label: "Live session", glyph: "◷" },
  { key: "task", label: "Task", glyph: "☑" },
];

export const LESSON_KIND_CHIP = {
  video: ["#E7EFF6", "#2F5B84"],
  reading: ["#EEE7F6", "#6B4E9E"],
  document: ["#F6E9E6", "#A44A33"],
  live: ["#E6F2EC", "#2F6A4E"],
  task: ["#F4EFE2", "#7A5A1C"],
};

export const SECTION_RELEASE_OPTIONS = [
  { key: "immediate", label: "Available straight away" },
  { key: "after_previous", label: "After the previous section" },
  { key: "day_n", label: "On day…" },
  { key: "fixed_date", label: "On a fixed date" },
];

export const SECTION_DUE_OPTIONS = [
  { key: "none", label: "No due date" },
  { key: "end_of_day_n", label: "End of day…" },
  { key: "end_of_week_n", label: "End of week…" },
  { key: "before_next_section", label: "Before the next section opens" },
];

export const LESSON_SOURCE_COLORS = {
  HERE: "#395262",
  LOOM: "#8E4EA8",
  SKOOL: "#2F6444",
  PLACE: "#C9A227",
  EXP: "#4D6FB3",
  PDF: "#A44A33",
};

export const DEFAULT_ROSTER_FILTER = "active";
export const GUEST_AUTH_SOURCE = "Guest";
export const GUEST_ROLE_KEY = "jv_partner";
export const REMOVED_MEMBER_STATUS = "Removed";
export const DEFAULT_TILE_GROUP = "Tools";
export const DEFAULT_TILE_AUTH = "Link";

export const BRAND_SWATCHES = [
  { key: "ink", label: "Ink", role: "Navigation rail, headings" },
  { key: "brand", label: "Brand", role: "Buttons, links, progress" },
  { key: "accent", label: "Accent", role: "Highlights on the rail" },
  { key: "canvas", label: "Canvas", role: "Page background" },
];

export const BRAND_LOGO_SLOTS = [
  { kind: "light", key: "logo_light_key", label: "Navigation rail (light logo)" },
  { kind: "dark", key: "logo_dark_key", label: "Light surfaces (dark logo)" },
  { kind: "mark", key: "logo_mark_key", label: "Mark (collapsed rail and phones)" },
];

/* PORTAL APPEARANCE (pages/BrandIdentity.jsx): its four tabs, and the three logo slots in the
   board's order -- the dark logo on light surfaces first, then the rail's light one, then the mark. */
export const APPEARANCE_TABS = [
  { key: "brand", label: "Brand" },
  { key: "wording", label: "Wording" },
  { key: "layout", label: "Layout and modules" },
  { key: "courses", label: "Courses" },
];

export const APPEARANCE_LOGOS = [
  { kind: "dark", label: "Light surfaces", ground: "canvas" },
  { kind: "light", label: "Navigation rail", ground: "ink" },
  { kind: "mark", label: "Mark", ground: "ink" },
];

/* What a workspace with no saved colours wears: the product's own neutral palette, Axcion
   evergreen (spec 4.3). Never a customer's colours. A workspace's own are saved from this tab. */
export const DEFAULT_BRAND_PALETTE = {
  ink: "#16201F",
  brand: "#3F6B66",
  accent: "#BDD5D0",
  canvas: "#F5F6F3",
};

export const CALENDAR_VIEW_OPTIONS = [
  { key: "week", label: "Week" },
  { key: "month", label: "Month" },
  { key: "agenda", label: "Agenda" },
];

export const WEEK_START_OPTIONS = [
  { key: 0, label: "Sunday" },
  { key: 1, label: "Monday" },
  { key: 2, label: "Tuesday" },
  { key: 3, label: "Wednesday" },
  { key: 4, label: "Thursday" },
  { key: 5, label: "Friday" },
  { key: 6, label: "Saturday" },
];

export const TIMEZONE_OPTIONS = [
  "America/Denver",
  "America/Chicago",
  "America/New_York",
  "America/Los_Angeles",
  "America/Phoenix",
];

export const GAP_STATUS_OPTIONS = [
  { key: "Open", label: "Open" },
  { key: "Assigned", label: "Assigned" },
  { key: "Resolved", label: "Resolved" },
  { key: "No Action", label: "No action" },
];

export const AI_BEHAVIOUR_FIELDS = [
  { key: "always_cite", label: "Always cite sources" },
  { key: "refuse_without_source", label: "Refuse without source" },
  { key: "offer_escalation", label: "Offer escalation" },
  { key: "learn_from_corrections", label: "Learn from corrections" },
];

export const AUDIT_FILTERS = [
  { key: "Everything", label: "Everything" },
  { key: "Publish", label: "Publish" },
  { key: "Access", label: "Access" },
  { key: "Content", label: "Content" },
  { key: "Read", label: "Read" },
];

export const PERMISSION_LEVELS = ["Full", "View", "Limited", "None"];
export const DEFAULT_PERMISSION_LEVEL = "None";
export const CONSOLE_ACCESS_KEY = "console_access";
export const CONSOLE_ACCESS_LEVELS = ["Full", "None"];
export const LEVEL_CLASS = {
  Full: "full",
  View: "view",
  Limited: "limited",
  None: "none",
};

export const OVERVIEW_COUNTS = [
  { key: "members", label: "People" },
  { key: "courses", label: "Courses" },
  { key: "sops", label: "SOPs" },
  { key: "tiles", label: "Tiles" },
  { key: "wtd_lists", label: "WTD lists" },
];

export const COPY = {
  productName: "Workspace",          // fallback only, until /console/workspace answers
  consoleName: "Admin console",
  // The PLATFORM, not a brokerage. This said "Powered by PLACE" -- one customer's brokerage --
  // on every tenant's admin console. productName is only a fallback now: the rail reads the
  // workspace's own name from the API.
  poweredBy: "Powered by Axcion",
  loginTitle: "Sign in to continue",
  loginButton: "Sign in",
  tenantHostLabel: "Tenant host",
  emailLabel: "Email",
  passwordLabel: "Password",
  signOut: "Sign out",
  loading: "Loading",
  retry: "Retry",
  noAccess: "You don't have access to this console",
  loadFailed: "Console data failed to load",
  overview: "Overview",
  publish: "Publish",
  discard: "Discard",
  pending: "pending",
  noPending: "No draft changes",
  setupTitle: "Setup checklist",
  recentTitle: "Recent activity",
  rosterTitle: "People & roster",
  rosterSearch: "Search name or email",
  rosterInvite: "Add person",
  rosterSync: "Sync roster",
  rosterEmpty: "No people match this view",
  rosterName: "Full name",
  rosterEmail: "Email",
  rosterMarket: "Market",
  rosterRole: "Role",
  rosterAuth: "Auth source",
  rosterStatus: "Status",
  rosterActive: "Active",
  rosterPending: "Pending",
  rosterGuests: "Guests",
  rosterLeadership: "Leadership",
  rosterRemoved: "Removed this month",
  rosterLastSync: "Last sync",
  rosterNeverSynced: "Not synced",
  rosterRemove: "Remove",
  rosterInvited: "Added. Nothing was sent: press Send invite on their row when you are ready.",
  rosterSaved: "Saved",
  permissionsTitle: "Roles & permissions",
  permissionsEmpty: "No permission matrix is configured",
  permissionsSave: "Save matrix",
  permissionsSaving: "Saving",
  permissionsDirty: "Unsaved permission changes",
  permissionsClean: "Matrix is current",
  permissionsCapability: "Capability",
  permissionsDescription: "Description",
  permissionsError: "Permission matrix failed to load",
  permissionsSaved: "Permissions saved",
  launchpadTitle: "Tool launchpad",
  launchpadEmpty: "No launchpad tiles are configured",
  launchpadPreview: "Role preview",
  launchpadVisible: "visible",
  launchpadNew: "New tile",
  launchpadSave: "Save tile",
  launchpadCreate: "Create tile",
  launchpadRemove: "Set inactive",
  launchpadName: "Name",
  launchpadLogo: "Logo key",
  launchpadGroup: "Group",
  launchpadUrl: "URL",
  launchpadAuth: "Auth type",
  launchpadDescription: "Description",
  launchpadSignIn: "Sign-in tag",
  launchpadSignInPlaceholder: "Google sign-in",
  launchpadSignInHint: "Optional. Leave blank and the card uses the auth type: SSO and deeplink show as SSO, invite as Invite, link as Own login.",
  launchpadActive: "Active",
  launchpadRoles: "Role visibility",
  launchpadSaved: "Tile saved",
  launchpadCreated: "Tile created",
  launchpadError: "Launchpad tiles failed to load",
  launchpadNoSelection: "Select a tile or create a new one",
  leadershipTitle: "From Leadership",
  leadershipEmpty: "No posts yet",
  leadershipNew: "New post",
  leadershipSave: "Save post",
  leadershipCreate: "Create post",
  leadershipHide: "Set inactive",
  leadershipTitleField: "Title",
  leadershipBody: "Body",
  leadershipAuthor: "Author",
  leadershipDate: "Date",
  leadershipLink: "Link",
  leadershipActive: "Active",
  leadershipSaved: "Post saved. Publish to send a new post to Home.",
  leadershipCreated: "Post created. It stays off Home until you publish.",
  leadershipError: "Leadership posts failed to load",
  leadershipHint: "Home shows the five newest active posts, and hides the card when there are none. A new post stays off Home until you publish.",
  moveUp: "Up",
  moveDown: "Down",
  wtdTitle: "Win the Day",
  wtdEmpty: "No Win the Day lists are configured",
  wtdError: "Win the Day lists failed to load",
  wtdListsInRun: "Lists in run",
  wtdPairedScripts: "Paired scripts",
  wtdDailyTarget: "Daily touch target",
  wtdName: "List name",
  wtdExternalId: "External list id",
  wtdScript: "Paired script",
  wtdTarget: "Daily target",
  wtdActive: "Active",
  wtdProvider: "Provider",
  wtdLink: "Open list",
  wtdDisconnected: "Disconnected",
  wtdSave: "Save list",
  wtdSaved: "List saved",
  trainingTitle: "Training library",
  trainingEmpty: "No courses are configured",
  trainingError: "Training library failed to load",
  trainingNewCourse: "New course",
  trainingCreateCourse: "Create course",
  trainingSaveCourse: "Save course",
  trainingArchiveCourse: "Archive course",
  trainingCourseSaved: "Course saved",
  trainingCourseCreated: "Course created",
  trainingLessonSaved: "Lesson saved",
  trainingLessonCreated: "Lesson created",
  trainingCourseTitle: "Title",
  trainingCategory: "Category",
  trainingDescription: "Description",
  trainingState: "State",
  trainingTrackProgress: "Track progress",
  trainingRequiredOnboarding: "Required for onboarding",
  trainingCertificate: "Issue certificate",
  trainingSequential: "Lock lessons in order",
  trainingVisibility: "Role visibility",
  trainingLessons: "Lessons",
  trainingAddLesson: "Add lesson",
  trainingSaveLesson: "Save lesson",
  trainingRemoveLesson: "Remove",
  trainingImportSkool: "Import from Skool",
  trainingImportUnavailable: "Import from Skool is out of scope for this phase",
  trainingLessonTitle: "Lesson title",
  trainingSourceType: "Source",
  trainingSourceRef: "URL or storage key",
  trainingSourceLabel: "Source label",
  trainingDuration: "Minutes",
  trainingRequiredLesson: "Required",
  trainingSelectCourse: "Select a course to edit",
  sopTitle: "SOP library",
  sopEmpty: "No SOPs are configured",
  sopError: "SOP library failed to load",
  sopCurrent: "Current",
  sopDueSoon: "Due within 30 days",
  sopOverdue: "Overdue",
  sopNew: "New SOP",
  sopCreate: "Create SOP",
  sopSave: "Save SOP",
  sopArchive: "Archive SOP",
  sopSaved: "SOP saved",
  sopCreated: "SOP created",
  sopTitleField: "Title",
  sopCategory: "Category",
  sopOwner: "Owner",
  sopState: "State",
  sopReviewDue: "Review due",
  sopCategories: "Categories",
  sopCategoryName: "Category name",
  sopAddCategory: "Add category",
  sopSaveCategory: "Save",
  sopDeleteCategory: "Delete",
  sopVersions: "Versions",
  sopUploadVersion: "Upload version",
  sopVersionLabel: "Version label",
  sopFile: "File",
  sopCurrentVersion: "Current version",
  sopNoVersion: "No version uploaded",
  sopDownload: "Download",
  sopUploaded: "Version uploaded",
  sopSelect: "Select an SOP to edit",
  brandTitle: "Portal appearance",
  brandError: "Portal appearance failed to load",
  brandIdentity: "Identity",
  brandPalette: "Palette",
  brandLogos: "Logo slots",
  brandPreview: "Live preview",
  brandPortalName: "Portal name",
  brandTagline: "Tagline",
  brandSubdomain: "Subdomain",
  brandCustomDomain: "Custom domain",
  brandDomainStatus: "Domain status",
  brandSave: "Save brand",
  brandSaveColours: "Save colours",
  brandLiveOnSave: "Members see this as soon as you save.",
  brandSaved: "Brand saved",
  brandUpload: "Upload",
  brandLogoLight: "Light wordmark",
  brandLogoDark: "Dark wordmark",
  brandLogoMark: "Mark",
  brandStoredKey: "Stored key",
  brandNoLogo: "No logo uploaded",
  brandVerified: "Verified",
  brandNotVerified: "Not verified",
  calendarTitle: "Team calendar",
  calendarError: "Team calendar failed to load",
  calendarDefaults: "Calendar defaults",
  calendarCategories: "Calendar categories",
  calendarPreview: "Week preview",
  calendarName: "Category name",
  calendarColor: "Colour",
  calendarAddress: "External calendar address",
  calendarVisibility: "Role audience",
  calendarActive: "Active",
  calendarSave: "Save category",
  calendarSaveDefaults: "Save defaults",
  calendarCreate: "Add category",
  calendarRemove: "Set inactive",
  calendarSaved: "Calendar saved",
  calendarCreated: "Calendar category created",
  calendarDefaultsSaved: "Calendar defaults saved",
  calendarDefaultView: "Default view",
  calendarWeekStart: "Week starts on",
  calendarTimezone: "Timezone",
  calendarDisconnected: "Connect Google Workspace to preview",
  calendarNoEvents: "No calendar events available",
  integrationsTitle: "Integrations",
  integrationsError: "Integrations failed to load",
  integrationsEmpty: "No integrations are configured",
  integrationsSettings: "Connection settings",
  integrationsSync: "Sync status",
  integrationsConfig: "Configuration",
  integrationsName: "Name",
  integrationsRole: "Role",
  integrationsDescription: "Description",
  integrationsBaseUrl: "Base URL",
  integrationsConfigKey: "Config key",
  integrationsConfigValue: "Config value",
  integrationsAddConfig: "Add config",
  integrationsSave: "Save integration",
  integrationsSaved: "Integration saved",
  integrationsConnect: "Connect",
  integrationsTest: "Run test",
  integrationsUnavailable: "Not yet available",
  integrationsNeverSynced: "Never synced",
  integrationsNotConnected: "Not connected",
  integrationsActionNeeded: "Action needed",
  integrationsConnected: "Connected",
  aiTitle: "AI assistant",
  aiError: "AI Assistant configuration failed to load",
  aiBehaviour: "Behaviour",
  aiSources: "Sources",
  aiContentGaps: "Content gaps",
  aiAlwaysCite: "Always cite sources",
  aiRefuseWithoutSource: "Refuse without source",
  aiOfferEscalation: "Offer escalation",
  aiLearnCorrections: "Learn from corrections",
  aiEscalationChannel: "Escalation channel",
  aiSaveBehaviour: "Save behaviour",
  aiSaveSource: "Save source",
  aiSaved: "AI settings saved",
  aiSourceSaved: "Source saved",
  aiMinimumRole: "Minimum role",
  aiEveryUser: "Every user",
  aiEnabled: "Enabled",
  aiIndexed: "Indexed",
  aiNotIndexed: "Not yet indexed",
  aiNoGaps: "No content gaps yet",
  aiQuestion: "Question",
  aiAsks: "Asks",
  aiAssignee: "Assignee",
  aiGapStatus: "Status",
  aiResolution: "Resolution note",
  aiSaveGap: "Save gap",
  aiGapSaved: "Gap saved",
  aiNoAssignee: "Unassigned",
  auditTitle: "Audit log",
  auditError: "Audit log failed to load",
  auditEmpty: "No audit events match this filter",
  auditLoadMore: "Load more",
  auditTimestamp: "Timestamp",
  auditActor: "Actor",
  auditSummary: "Summary",
  auditCategory: "Category",
  auditAction: "Action",
  emptyActivity: "No activity yet",
  emptySetup: "No setup tasks yet",
  previewingAs: "Viewing as",
  ask: "Ask",
  search: "Search configuration",
  tenant: "Tenant",
  updateTenant: "Use tenant",
  configured: "configured",
  complete: "complete",
  draftChanges: "Draft changes",
  publishReady: "Ready to publish",
  allClear: "All clear",
  signedOut: "Signed out",
  overviewEmpty: "No console configuration exists yet",
  incompleteScreen: "This screen will be wired in its build phase",
};

export const DEFAULT_TENANT_HOST = "";

/* Derived from NAV_SECTIONS, not listed again.
 *
 * This was a second hand-kept map of every route to its heading, and it had to agree with the nav
 * for the page title to be right. It silently did not: adding Marketing Requests to the nav gave
 * it a working screen with "Overview" in the header, because the title map had never heard of it
 * and titleFor() falls back to "/".
 *
 * The nav already carries the route and its label for every screen, so the map is the same facts
 * a second time. Deriving it means a screen added to the nav cannot ship with the wrong heading.
 * Verified lossless against the literal it replaces: all twelve entries were already identical. */
export const ROUTE_TITLES = Object.fromEntries(
  NAV_SECTIONS.flatMap((section) => section.items.map((item) => [item.to, item.label])),
);

export const COUNT_ROUTES = {
  members: "/roster",
  courses: "/training",
  sops: "/sops",
  tiles: "/launchpad",
  wtd_lists: "/wtd",
};

export const PARKED_ROUTES = {
  "/brand": "Portal appearance",
  "/roster": "People & roster",
  "/perms": "Roles & permissions",
  "/training": "Training library",
  "/sops": "SOP library",
  "/wtd": "Win the Day",
  "/launchpad": "Tool launchpad",
  "/calendar": "Team calendar",
  "/integrations": "Integrations",
  "/assistant": "AI assistant",
  "/audit": "Audit log",
};

// The console's Win the Day sections, in the order of the portal's tabs.
export const WTD_SECTIONS = [
  { key: "page", label: "Page" },
  { key: "run", label: "Today’s run" },
  { key: "lists", label: "Lists" },
  { key: "call", label: "The call" },
  { key: "scripts", label: "Scripts" },
  { key: "numbers", label: "Numbers & targets" },
  { key: "tools", label: "Tools" },
  { key: "followups", label: "Needs you today" },
];

export const WTD_KIND_LABEL = { clear: "Clear It", top_down: "Top Down", scan: "Scan" };
