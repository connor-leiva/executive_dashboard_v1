# Design reference — Utah Life intranet overnight batch (2026-12-02)

Staged for Claude Code to build from. Nothing here is imported by the app; it is reference only.
Both folders are unpacked from Claude Design exports (single-file "bundler" HTML pages). Fonts are dropped (the
`@font-face` blocks and woff2 files are gone; the pages load DM Sans / DM Mono from Google Fonts and fall back from
TT Drugs / TT Norms Pro / TT Norms Pro Mono). Images: none were embedded.

## How to read the sources
- `*.dc.html` are Claude Design "design component" files: HTML with `{{ binding }}` placeholders, `<sc-if>`/`<sc-for>`,
  and a `<script type="text/x-dc">` block (a `Component extends DCLogic`) that holds the sample data, state and props.
  The markup + inline styles + CSS variables are the spec. Translate to the portal's React (`frontend/src/intranet`).
- `components/` is the real source of each screen (and Rail / TopBar / MobileBar). `pages/` holds the small wrapper
  pages the board used for mobile variants (`device="mobile"` etc.). Desktop boards are identical to their component and
  were not duplicated; `boards.json` lists every board: title, size, component, props.
- `_shared/dc-runtime.js` is Claude Design's preview runtime. It's only needed to open these files in a browser
  (serve the folder, e.g. `python3 -m http.server`, and open a `pages/*.dc.html` or a component). Don't ship it.

## `refinements/` — the NEW design (Utah Life Intranet Refinements; 16 boards, desktop 1440 + mobile 390)
| Component | Boards |
|---|---|
| `Main.dc.html` (Home) | Home · This Week + New Skill Version (1440x1820); Home · Mobile |
| `Launchpad.dc.html` | Tool Launchpad (1440x1960); Mobile |
| `FollowUps.dc.html` | Follow-Ups · Detail Drawer Open; Mobile List; Mobile Detail |
| `BrandKit.dc.html` | Brand Kit · Design System (1440x3100); Mobile |
| `JVPartners.dc.html` | JV Partners · Our Joint Ventures; Mobile |
| `AIStudio.dc.html` | AI Studio · 3-Step Setup; Mobile |
| `Rail.dc.html`, `TopBar.dc.html`, `MobileBar.dc.html` | shared chrome |

## `lms-revamp-motion/` — Connor's approved LMS revamp mockup (Axcion Portal & LMS Revamp; 9 boards)
Training library (`components/Main.dc.html`), Course page (`pages/course-page.dc.html`), Lesson video / reading /
live session / task (`components/Lesson.dc.html`, `kind=` prop), Home (`pages/home.dc.html`), Your first 30 days
(`pages/your-first-30-days.dc.html`), Library with the rail collapsed. This is the source for the motion refinements and
the Home layout where numbers sit outside cards. Note it uses plain DM Sans/DM Mono and also carries a Sympli theme
(`.t-sy`: Poppins/Archivo, square corners) which is out of scope for Utah Life.

## `logos/` and `reference/`
- `logos/` real brand logos for the Launchpad, with `SOURCES.md` (source URL per file, what is a mark vs wordmark).
- `reference/` the screenshots Connor sent (janky logos, This Week too long, JV partners mockup to match, Follow Ups
  Home block), `design-brief.md` (the brief given to Claude Design) and `launchpad-tiles.csv` (tool names, URLs, auth types,
  descriptions, who sees what).

## Things to carry over from the design
- Motion tokens (shared by every board): `--ease: cubic-bezier(.22,1,.36,1)`, `--t1:140ms`, `--t2:200ms`, `--t3:300ms`.
  Hover/color/border/transform transitions 140ms; arrow nudge on card hover (`.go`, translateX(3px), 200ms); press
  `scale(.98)`; page content `.in` 300ms (opacity 0 + translateY(8px)); notices/popovers `.in2` 200ms (translateY(-6px));
  detail drawer `.dr` 300ms (translateX(18px), refinements only); rail collapse/expand slides the content column 184px over
  260ms (`shl`/`shr`); progress bars `.bar` transform scaleX 300ms from the left; skeleton sweep 1.6s linear; spinner .7s
  linear; everything drops to ~0ms under `prefers-reduced-motion`.
- Home: numbers sit outside cards as a hairline-ruled strip; "Your first 30 days" is a no-card block with a top rule.
- Title Case: headings and buttons are Title Case in the design, with misses: the JV band heading "How the JV works" (and its eyebrow) and Home eyebrows like "Continue learning" / "Loop them in when" are sentence case in the source (eyebrows render uppercase via CSS). Fix these when building.
- Content to double-check against reality before shipping: the JV card copy ("same-day pre-approvals", "assigned by region", "assigned per file", the SH/MT contact initials) and the "Sympli Mortgage" logo blob in `Launchpad.dc.html` (`logo:/_blob/...`, not in the bundle).
