# Axcion Portal & LMS Revamp — build spec v1.2

**Repo:** `connor-leiva/executive_dashboard_v1` @ `c5d3a18` ("Add native lesson video and a Skool classroom importer", 30 Nov 2026)
**Prototype (the oracle):** https://claude.ai/artifact/RXXBojPscSdBwJZdhayGGD — 28 artboards on six pages
**Date:** 30 Nov 2026
**Status:** design approved and every decision closed by Connor on 30 Nov. Ready to build. Nothing in the repo has been changed yet.

---

## Verdict

The training area is well built underneath and under-designed on top. The content model (course → sections → lessons, release rules, draft/publish, role audiences, native video) is solid and stays. What changes is everything a member looks at, plus the smallest set of data additions the new look depends on.

This is a **visual and UX revamp**, by decision. It does not add quizzes, certificates, server-side completion, assignments or reporting. Section 12 lists what was deliberately left out so nobody builds it by accident.

---

## 1. Locked decisions

| Topic | Decision |
|---|---|
| Who builds | Claude Code, from this spec and the prototype. One PR per phase |
| Release | Deploy each phase as it merges |
| Verification | In production, because no members use it yet. See 10.1 for the guard rails |
| Depth | Visual and UX only, on the existing data model |
| Allowed additions | Course cover, one-line summary and lead; `live` and `task` lesson kinds; the bug fixes in section 8 |
| Surfaces | Learner training screens and the whole portal shell (rail, top bar, Home) |
| Not redesigned | Console course builder, any manager or reporting view |
| Direction | Neutral system; each tenant's own colours, logo, type and shape carry the identity |
| Feel | Course catalogue: rich course cards and course pages |
| Tenant controls | Brand, wording, layout and modules, course presentation |
| Devices | Desktop first; phone layouts designed for library, course, lesson |
| Navigation | Left rail with icons and a collapsed mode. **Rail, top bar and the lesson's course outline stay pinned while the page scrolls** |
| Menu | "My settings" lives in the account menu; "Ask" lives in the top bar only; groups are Learn, Work, Team |
| Ctrl K | Opens Ask, as it does today |
| "Viewing as" | One control in the top bar |
| Appearance settings | **Live on save.** No publish step |
| Fonts | Curated list only. No font uploads in this build |
| Gold swatch | Retired |
| Utah Life colours | Saved palette is set to the brand guide values the design uses |
| Sunburst on Home | On for Utah Life. Hidden by default for every other workspace |
| Library layout | Cards only. No list view |
| Course lead | Roster link |
| Live session timing | One free-text line |
| Existing lessons | Re-typed to `live` and `task` by a one-off script, dry run first |
| Tenants shown in the prototype | Utah Life and Sympli |
| Live users | None yet. No progress migration needed |

---

## 2. What is in the prototype

Link form: `…/RXXBojPscSdBwJZdhayGGD#artboard-<name>`.

| Page | Artboards |
|---|---|
| Learner portal, Utah Life | `Main` (training library), `Course`, `Lesson` (video), `LessonReading`, `LessonLive`, `LessonTask`, `Home`, `First30`, `LibraryCollapsed` |
| Second tenant, Sympli | `SympliLibrary`, `SympliCourse` |
| Mobile | `MobileLibrary`, `MobileCourse`, `MobileLesson` |
| Edge states | `StateEmpty`, `StateFinished`, `StateLocked`, `StateNoMedia`, `StateExternal`, `StateLockedLesson` |
| Console settings | `ConsoleBrand`, `ConsoleWording`, `ConsoleLayout`, `ConsoleCourses` |
| Shared parts | `Rail`, `TopBar`, `ConsoleNav`, `ConsoleHead` |

The Sympli and state boards are the same three screen files (`Main`, `Course`, `Lesson`) with a different `tenant`, `variant` or `kind` prop. That is the point: one implementation, themed and configured, not a fork per tenant.

Tenant colours, type and logos were taken from the existing **Utah Life** and **Sympli** design systems in Claude.

---

## 3. Baseline

**Built and staying**
- Learner screens: `Training`, `CourseDetail`, `LessonPlayer` in `frontend/src/intranet/IntranetApp.jsx` (3,123 lines), styled by `frontend/src/intranet/ui.css` (6,204 lines).
- Console course builder: `frontend/src/console/pages/Training.jsx` (1,392 lines) and about twenty `/console/courses…` endpoints in `backend/app/routers/console.py` (2660–3582).
- Models: `IntranetCourse`, `IntranetCourseSection`, `IntranetCourseEnrolment`, `IntranetLesson` (`backend/app/models.py:470–647`).
- Branding: `IntranetWorkspace.palette` (five swatches, `console.py:100`), three logo keys, `portal_name`, `tagline`. Applied by `frontend/src/intranet/palette.js`.
- Pinning: the rail (`ui.css:136–145`), the top bar (`.ut-topbar`, `ui.css:309–325`) and the lesson's side panel (`ui.css:2093`) are already sticky. Keep all three.

**Unchanged by this spec**
- Completion stays a client-written blob in `intranet_user_state` (scopes at `intranet.py:70`).
- `ONBOARDING` stays eight compiled-in steps (`frontend/src/intranet/constants.js:46`).
- Capability gating stays as it is (see the September gap audit for what is and is not enforced server-side).

---

## 4. Theming model

### 4.1 Inputs a tenant sets
Four colours (ink, brand, accent, canvas), three logos, heading font, body font, label style, card corners, button shape.

**Gold is retired.** Remove it from the Brand tab, from `DEFAULT_BRAND_PALETTE` (`frontend/src/console/constants.js:170`) and from `PALETTE_KEYS` (`console.py:100`). Migration `0111` strips the `gold` key from stored palettes. Check `backend/tests/test_migration_0049_palette.py` for anything that expects it.

### 4.2 Tokens the portal derives
Extend the `DIRECT` / `DERIVED` tables in `palette.js`. Values below are what the prototype uses.

| Token | Role | Utah Life | Sympli |
|---|---|---|---|
| `--rail` | Rail ground | `#171E22` | `#193056` |
| `--brand` / `--onbrand` | Primary buttons | `#395262` / white | `#193056` / white |
| `--accent` | Rail highlight, non-text fills | `#AECBD4` | `#508DE2` |
| `--bar` | Progress fill | `#395262` | `#508DE2` |
| `--soft` / `--deep` | Soft chip fill and its text | `#E3EBEE` / `#29404F` | `#E8EFFA` / `#193056` |
| `--page` / `--card` | Canvas and cards | `#EAE7E6` / white | `#F4F6F9` / white |
| `--ink` / `--body` / `--mute` | Text steps | `#171E22` / `#41484B` / `#5D6468` | `#193056` / `#193056` / `#55627A` |
| `--line` | Card borders | `#D6D3D1` | `#D5DBE6` |
| `--r` / `--rb` | Card and button radius | 12px / pill | 0 / 0 |
| Fonts | Heading / body / label | DM Sans / DM Sans / DM Mono caps | Archivo 700 caps / Poppins 300 / Archivo caps |
| `--c1…--c4` (+ `w`) | Generated course covers and their watermark tone | four brand grounds | navy, blue, red, navy |

### 4.3 Rules
- **Contrast is checked on write**, the way `_palette()` already refuses a light ink (`console.py:253`). Add: `--onbrand` on `--brand` must reach 4.5:1.
- **Accent never carries small text.** Sympli's blue is 3.4:1 against white, so accent is used for bars, the rail indicator and cover blocks only.
- **Course covers are generated** when no image is uploaded: a brand ground with the course title (or number) as an oversized watermark one step off the ground. This is why an empty library no longer looks empty.
- **Utah Life's palette is tenant data, not product code.** Its four colours (`#171E22`, `#395262`, `#AECBD4`, `#EAE7E6`) are saved through the console Brand tab once phase 2 ships. Do not put them in a migration or a default. The stylesheet's built-in defaults are Axcion evergreen today (`ui.css:22`, `--primary: #3f6b66`), which is what the screenshots show.

---

## 5. Settings model

### 5.1 Storage
One new column, `IntranetWorkspace.appearance` (JSON, default `{}`), validated in `PATCH /console/workspace` (`console.py:1407`; add `appearance` to the `_unknown` allow-list). Returned to the portal inside `config["workspace"]` (`intranet.py:763`).

**Live on save.** Appearance behaves exactly like the brand fields do today: the portal reads them straight off the workspace row (`intranet.py:763–776`), so a save is what members see on their next load. No publish step and no published snapshot. The audit entry `config.brand.updated` is still written.

Course fields in section 6 are different. They sit on a publishable table, so they go out with Publish like the rest of a course.

```json
{
  "type":    {"heading": "DM Sans", "body": "DM Sans", "label": "mono-caps"},
  "shape":   {"corners": "soft", "buttons": "pill"},
  "wording": {"nav.sops": "Playbooks", "intro.training": "…", "assistant": "Ask Utah Life"},
  "nav":     {"groups": [{"label": "Learn", "items": ["onboarding", "training", "sops"]}], "hidden": []},
  "home":    {"order": ["continue", "first30", "numbers", "sunburst", "needs_you", "wtd", "quick_launch"], "hidden": []},
  "defaults":{"rail": "expanded", "landing": "home"},
  "library": {"featured_course_id": null, "category_order": [], "cover_style": "title",
              "card_fields": {"summary": true, "meta": true, "required": true, "led_by": false}}
}
```

### 5.2 Validation
- `type.*`: one of Inter, DM Sans, Instrument Sans, Poppins, Archivo. This replaces the hard-coded font block in `_default_config()` (`intranet.py:99–105`). No font upload.
- `shape.corners`: `square | soft | round`. `shape.buttons`: `square | rounded | pill`.
- `wording`: fixed key set (menu labels, page titles, three intros, assistant name), trimmed, max 60 characters for labels and 200 for intros. Unknown key is a 422. Missing key falls back to the product default.
- `nav` and `home`: keys must exist in the code registry. `NAV_GROUPS` (`constants.js:1`) stays the registry of ids, routes, icons and capabilities; the workspace only orders, groups, renames and hides. `home` is never hideable from the menu.
- **Sunburst is opt-in.** A Home section shows when it is in `home.order` and not in `home.hidden`. The product's default order leaves `sunburst` out, so a workspace gets it only by adding it from the Layout tab (the example above is Utah Life's). Today the band is ungated and every workspace gets it (`IntranetApp.jsx:681–683`); after phase 5 only Utah Life does, switched on from the Layout tab. The band keeps its existing Sunburst styling and logo; the prototype shows its place and copy, not its look.
- `library.featured_course_id` must be a course of this tenant.

### 5.3 Default menu
Top of menu: Home, Win the Day, Follow-ups. Learn: Your first 30 days, Training library, SOPs. Work: Team calendar, Tool launchpad, My numbers, Sunburst coaching. Team: Who's Who, Brand kit, Requests. "My settings" moves into the account menu in the top bar. "Ask" is a top-bar button only, and keeps Ctrl K.

### 5.4 Console
"Brand & identity" (`frontend/src/console/pages/BrandIdentity.jsx`) becomes **Portal appearance** with four tabs: Brand, Wording, Layout and modules, Courses. The page has a Save button, not Publish. Boards `ConsoleBrand`, `ConsoleWording`, `ConsoleLayout`, `ConsoleCourses`.

---

## 6. Additive schema (one migration, next free number is `0111`)

**`intranet_course`**
- `summary` Text, nullable. One line for cards and the course hero.
- `cover_storage_key`, `cover_content_type` Text, nullable. Upload through `POST /console/courses/{id}/cover` (same pattern as `POST /console/workspace/logo`, `console.py:1955`); served by an authenticated `GET /intranet/courses/{id}/cover`.
- `led_by_member_id`, nullable FK to `intranet_member.id`, `ON DELETE SET NULL`. The payload carries name, member id and photo URL. A lead who is no longer an active member is not shown.
- These join draft/publish automatically, because the table already carries the three columns `_publishable_models()` looks for (`console.py:5445`).

**`intranet_lesson`**
- `kind` check gains `live` and `task` (`models.py:645`, `LESSON_KINDS` at `console.py:89`).
- `meets` Text, nullable, `live` only: one free-text line for when and where.
- `lesson_media.resolve()` (`backend/app/services/lesson_media.py:95`): for `live` and `task`, return a `link` player when there is a URL and `None` when there is not. Never the "no source attached yet" card.
- `course_sections.duration_of()` (`backend/app/services/course_sections.py:62`): `task` has no length; `live` uses `duration_minutes` if set.

**`intranet_workspace`**: `appearance` JSON (section 5), and the `gold` key stripped from `palette`.

**Payload** (`intranet.py:604–625`): add `summary`, `cover_url`, `led_by` to each course and `meets` to each lesson.

**Course builder:** three inputs on the course form and two new options in the kind picker. No redesign.

### 6.1 Re-typing script (one-off)

`backend/scripts/retype_lessons.py`, in the same shape as `backend/scripts/import_skool.py`: dry run is the default, nothing is written without `--apply`, and it takes `--workspace <tenant slug>`.

- **Dry run** lists every lesson in the workspace: course, section, title, current kind, proposed kind and the rule that matched. Written to a CSV as well as the terminal.
- **Rules are a table in the script**, matched on title prefix. Nothing infers a kind at runtime; after this runs once, kind is whatever the author set.
- **No match means no change.** The script never touches a lesson's title, body or source.
- **`--apply`** sets `kind` and `draft_dirty`, so the change ships with the next Publish and can be reviewed in the console first. Running it twice changes nothing the second time.
- **Gate:** Connor signs off the dry-run CSV before `--apply` is run.

Starting table, from the Base Camp titles in the screenshots. For review, not final:

| Title starts with | Proposed kind |
|---|---|
| `Attend:`, `Participate:` | `live` |
| `Login to`, `Add `, `Complete:`, `Bookmark:`, `Register`, `Assignment:`, `Activity:`, `Read:` | `task` |
| `Watch:` | unchanged (`video`) |
| anything else | unchanged |

---

## 7. Screen contracts

| Screen | Reads | Writes | Done when |
|---|---|---|---|
| Shell (`Rail`, `TopBar`) | `workspace` (logos, palette, appearance), capabilities | Rail collapsed state, per user | Both tenants render from config alone; no tenant name, label or colour is compiled in; rail and top bar stay pinned while the page scrolls, and the rail scrolls inside itself when taller than the window; collapsed mode keeps every item reachable with a tooltip; Ctrl K opens Ask |
| Library (`Main`) | `content.courses`, training state, `appearance.library` | none | Resume card picks the furthest-along unfinished course (today's rule, `IntranetApp.jsx:1484`); status tabs and category chips filter client-side; unknown durations are omitted, never "0m"; a course with no image shows a generated cover |
| Course (`Course`) | course, sections (server-resolved state), lessons | `POST /intranet/courses/{id}/start` (unchanged) | A section with nothing done reads "Not started"; locked sections still expand; the next lesson is highlighted once; "In this course" counts are derived from lesson kinds |
| Lesson (`Lesson` and variants) | lesson, `player`, attachments | training state | Title appears once; no empty player frame; Next is always visible and only offered when it opens; the verb follows the kind (complete, read, attended, done); the course outline stays pinned beside a long lesson |
| Home (`Home`) | existing Home sources, `appearance.home` | none | Sections render in the configured order; a hidden section makes no request; Sunburst appears only where switched on |
| First 30 days (`First30`) | `ONBOARDING`, onboarding state, required courses | onboarding state | Current step is singled out; required courses link into the library |
| Console, Portal appearance | `GET /console/workspace` | `PATCH /console/workspace` | Each control passes the Shell Test in its production form (10.1): change it in the UI, see it in psql and, with no publish, in the portal on reload |
| Mobile | same payloads | same | Library, course and lesson usable at 390px with 44px targets; lesson actions stay reachable at the bottom |

---

## 8. Bug fixes (no schema, ship first)

| # | Symptom | Where | Fix |
|---|---|---|---|
| 1 | "Day 82 of 5" | `day_number()` has no upper bound (`course_sections.py:169`); rendered at `IntranetApp.jsx:1928` and `:2220` | Stop reporting a day once the member is past the last day-released section. Extend `test_course_sections.py:210` and `test_intranet_sections.py:192` |
| 2 | Invisible "Next" button | `.ut-button.outline-dark` is white on transparent (`ui.css:642`), used on a light page at `IntranetApp.jsx:2203` and `:2211` | New secondary button for light surfaces |
| 3 | Empty black player above a lesson that has copy | `resolve()` returns `mode: none` for any non-reading lesson with no URL (`lesson_media.py:115`); the portal frames it (`IntranetApp.jsx:2107`) | No frame when `mode` is `none`; a quiet notice, owner-only link to the console. Board `StateNoMedia` |
| 4 | Literal `---` and `- item` in an imported body | Seen on Base Camp lesson 1. `markdown_to_html()` does handle both (`skool_import.py:192`, `:209`) | Run lookup B in section 13 first; cause not established from code alone |
| 5 | Lesson title twice | Page title (`IntranetApp.jsx:2097`) and `<h2>` (`:2140`) | One heading |
| 6 | "In progress" on a section at 0 of 9 | Pill logic (`IntranetApp.jsx:1732`) over server states (`course_sections.py:245–249`) | Add "Not started" |
| 7 | "Required" on every row | `IntranetApp.jsx:1678` | Mark the exception, not the rule: show "Optional" only where a course mixes both |

---

## 9. Frontend structure

- Split `IntranetApp.jsx` into `intranet/shell/`, `intranet/training/`, `intranet/home/`. Split `ui.css` into tokens plus one file per area. Keep the `ut-` prefix.
- No new dependencies are needed.
- Two backend tests name `IntranetApp.jsx` directly and must move with it: `backend/tests/test_member_numbers.py` and `backend/tests/test_frontend_api_imports.py`. About fifteen more read frontend source. One of them, `test_course_builder.py`, reads `console/pages/Training.jsx`, so the new course-form inputs will touch it. Run the whole suite after the split.
- `frontend/scripts/check-no-mock-data.sh` must stay clean. It rejects arrays of objects and hard-coded counts under `frontend/src/intranet` and `frontend/src/console`, which is exactly what the prototype's sample data would be if copied.
- The intranet has no frontend tests (three `.test.js` files exist under `ulrg/` and `ads/`, and `package.json` has no test script), and the repo has no CI workflow. Layout is checked with Playwright at 1440 and 390, as on earlier work.

---

## 10. Phases and gates

One PR per phase, deployed when it merges. Each PR carries the gate's real command output.

1. **Fixes.** Section 8. Gate: backend suite green; before and after screenshots of fixes 1, 2, 3, 5.
2. **Tokens and shell.** Derived tokens, rail with icons and collapsed mode, top bar, button set, gold removed from the UI. Gate: Utah Life's four colours saved from the Brand tab and rendering; a second palette renders; contrast checks pass.
3. **Training screens** on today's data. Gate: Playwright captures match `Main`, `Course`, `Lesson` at 1440.
4. **Migration `0111`**, the course-builder inputs and the re-typing script. Gates: database backed up first; Shell Test for summary, cover, lead, `live`, `task`, `meets`; dry-run CSV signed off by Connor before `--apply`.
5. **Appearance settings** and the four console tabs. Gates: Shell Test per control; a demo workspace themed from the console alone, with no publish; Sunburst showing for Utah Life and for no other workspace.
6. **Home and First 30 days.**
7. **Mobile, edge states, accessibility pass.** Gate: captures at 390 match the mobile boards; all six state boards reproduced from real rows.

### 10.1 Verifying in production

Production is the only environment, and it holds Utah Life's real Base Camp import. So the Shell Test changes shape here:

- **Never stop the backend and never delete existing rows.** Those two steps of the usual Shell Test are dropped.
- **Use scratch rows.** Create a Draft course (for example "ZZ Shell Test"), mutate it through the UI, confirm the change in psql, then delete the scratch course. Draft courses never reach members.
- **Appearance is live on save**, so a test value is visible to anyone signed in until it is reverted. Revert in the same session and paste both psql reads into the PR.
- **Back up the database before migration `0111`.**
- **The second-tenant gate uses a demo workspace**, not Sympli's real one.

---

## 11. Decisions

None open. Closed on 30 Nov 2026 and recorded in section 1: builder, release, verification, appearance live on save, menu changes, Ctrl K, "Viewing as", pinning, fonts, gold, Utah Life palette, Sunburst default, library layout, course lead, live session timing, re-typing script.

---

## 12. Do not port from the prototype

- **All sample data.** Lesson and course titles come from the Base Camp screenshots. Summaries, the Sympli courses, lead rows and "In this course" counts are illustrative. Anything in `[brackets]` is a placeholder for a real value.
- **The prototype's markup.** It is the reference for pixels, copy and behaviour, not code to copy.
- **Out of scope by decision:** quizzes, certificates (`issues_certificate` stays a flag), server-side completion, assignments and due dates per person, learning paths, reminders, manager or reporting views, a course-builder redesign, font uploads, a library list view, dark mode.

---

## 13. Handoff to Claude Code

**Read first:** this spec, then the prototype boards for the phase in hand, then `claude/utah-life-intranet-gap-audit.md` for what is and is not enforced server-side.

**Three lookups Connor runs against production.** The tenant slug is `ulrg` or `utah-life`; confirm with `SELECT slug, name FROM tenant;`.

A. What Utah Life's portal wears today (before phase 2):
```sql
SELECT w.palette
FROM intranet_workspace w JOIN tenant t ON t.id = w.tenant_id
WHERE t.slug = '<slug>';
```

B. The stored body behind the literal `---` (before fix 4):
```sql
SELECT l.title, l.kind, l.source_type, l.body_html
FROM intranet_lesson l
JOIN intranet_course c ON c.id = l.course_id
JOIN tenant t ON t.id = l.tenant_id
WHERE t.slug = '<slug>' AND c.title = 'Base Camp' AND l.title ILIKE 'Base Camp Standard%';
```

C. The re-typing dry run (phase 4, once the script exists):
```
python backend/scripts/retype_lessons.py --workspace <slug>
```

**Content someone enters afterwards, not part of the build:** course summaries, cover images and leads; the "when" line and join link for each live session.
