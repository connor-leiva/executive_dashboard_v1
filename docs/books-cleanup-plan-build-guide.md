# Books Cleanup Plan: redesign and build guide

Written 2026-12-07 from four screenshots of the Plan tab, two design rounds with Connor that day
(a clickable prototype, then a colour pass on it), and a read of `main` at `5d8be9f`:
`frontend/src/cleanup/CleanupPlan.jsx`, `kit.jsx`, `useCleanup.js`, `Cleanup.jsx`,
`CleanupForecast.jsx` (`useSaver`, `CF_CSS`), `CleanupStatement.jsx` (the fold pattern),
`books/useBooks.js` (`useEndpoint`), `theme.js` (`LEDGER`), `intranet/shell/icons.jsx`, and on the
server `services/cleanup_plan.py`, `routers/books_cleanup.py` and
`tests/test_books_cleanup_plan.py`. Plan vs actual is not covered, except that it imports `Stat`
from the Plan.

> **The ask:** the Plan tab has the right premise and structure. Make it polished, interactive
> and easy for someone who is not technical and not a finance person to build a forecast with.
> The dollar table should fold both ways (by account group, and months into quarters). The
> inputs under "Everything the plan assumes" do not line up. Small things like Lock need icons
> that say what to do. After the first round: it still read like a static P&L, so use colour
> and segmentation to make it feel less financial and stiff.

House format for this document: no em dashes and no en dashes. The page's existing strings keep
theirs (the server's `span_label` writes its own period labels; do not rebuild them).

**This repository is public.** The prototype in `docs/` and every example here use invented
sample numbers under the Club name. Do not paste a real tenant's figures or people's names
into this file, the prototype, tests or the screenshots attached to §13.

**The headline.** The model does not change and neither does the order of the page. What
changes is how it is read and worked: six numbered steps, with the steps and the answer held
in view (a rail on a wide screen, a strip on a laptop), every change answering back with what
it moved and an Undo, a table that folds by group and by quarter, every input on one grid with
one field width, and colour doing three jobs (which plan, which kind of money, which state).
Phases 0, 1, 2 and 4 are frontend only. Phases 3, 5, 6 and 7 add small fields to payloads that
already exist. Only What if (Phase 8) needs a new endpoint, and it reads without writing.

---

## 0. How to use this document

For Claude Code, in order:

1. Read §2 (findings). Each cites the code. Every finding is resolved by a named phase.
2. Read §3 (principles). They decide every case this document does not spell out.
3. Open `docs/Books Cleanup Plan v1.dc.html` in a browser and click through it. It needs
   `docs/support.js`, which is already in the repo beside the Allocation Rules mockups. It is the
   visual target (§9) and every interaction below works in it. Read §9.3 before copying
   anything out of it: it computes its own figures, which production must not. It was opened
   that way on 2026-12-08 (headless Chrome, this repo's `support.js`) and drew with no script
   errors. The browser logs eight notes about SVG attributes while it first reads the
   template; they are harmless.
4. Build the phases in order (§10). Each ends in a **Done when** that can be checked from outside
   the code. Do not start a phase until the previous gate is met and recorded in §13.
5. §11 lists what was decided with Connor and on his behalf. Build to them. §12 lists what only
   Connor can answer.
6. After each frontend phase, screenshot the changed steps on the sample tenant with the
   browser window 1680, 1440 and 1280 wide and the app's side nav open, and attach them to
   §13. Those are window widths; §4.1 says what each one leaves this page. This page is
   desktop and laptop only (D1).
7. The standing rules of this folder still hold and are restated in §3: the server computes,
   `theme.js` holds every colour, owners and admins change the plan, nothing here changes the
   books.

### 0.1 What Connor chose (2026-12-07)

| Question | Answer |
|---|---|
| How is a first-time person led through it? | The same page, as numbered steps, with the steps and the answer held in view and one plain hint per step. No wizard. |
| Where is it used? | Laptop and desktop. |
| What does the table open on? | All twelve months, as today. Folding is there when wanted. |
| Can numbers be changed in the table? | No. The table stays read only. A line's name jumps to the assumption behind it. |
| What happens when an assumption changes? | It saves at once, says what moved, and offers Undo. |
| Which extra interactions? | All four: drag milestones on the chart, explain any number, compare plans side by side, What if sliders. |
| Second round | More colour and segmentation, so it does not read as a ledger. |

---

## 1. What production shows

| Section | What is on it today |
|---|---|
| Controls strip | "Plan from" and "through" month selects, the month count, Reset when set. On the right: "Show by" Month, Quarter, Year, and the save line. |
| Where we sit today | Five identical stat tiles (members, price, costs, profit, the owner's share), then the "normal month" chips and a footnote. |
| What it has to make | One sentence with two number fields, a band with the members it takes, three bullets, the partner note. |
| Three plans | A members chart (read only), a summary table of the three plans, three milestone cards. |
| The floor plan, line by line | A table of every month plus the year. Revenue, Costs and The bottom line are label rows. |
| Everything the plan assumes | Seven settings in a wrapping list, the "How each line grows" table, costs that start as members grow, one-time costs. |
| Lock a plan as the budget | A note, then one row: a segmented control, a name field, the lock button. |

---

## 2. Findings

**Structure and controls.**

| # | Finding | Evidence | Fix | Phase |
|---|---|---|---|---|
| P1 | **The inputs share no column.** Each assumption is a wrapping flex row with its own field width (110, 70, 70, 70, 120, 70, 90) and `justifyContent: "space-between"`, and `NumberField` puts `$` and `%` outside the box, so the boxes start and end at seven different places. | `CleanupPlan.jsx` `Assumptions` (`items`), `kit.jsx` `NumberField` | §6.5, §8.1 | 2 |
| P2 | **The table cannot fold.** Revenue, Costs and The bottom line are `{ band }` label rows with no total and no `aria-expanded`. Months cannot fold into quarters. The Statement already folds sections and keeps each total in view. | `CleanupPlan.jsx` `ByLine`; `CleanupStatement.jsx` (`closed`, "A collapsed section still shows what it's worth") | §6.4 | 3 |
| P3 | **The table's grain is set four sections away from it.** "Show by" sits in the top Controls strip and `grain` lives in the page shell. | `CleanupPlan.jsx` `Controls`, `grain` | §6.4 | 1 |
| P4 | **A change says nothing where it was made.** `SaveLine` prints "Saved." in the top strip. What the change did is somewhere else on a long page. | `useSaver`, `SaveLine` | §5.3 | 5 |
| P5 | **There is no way back from the last change.** Reset goes to the starting value, not to the value before. | every `set(k, null)` | §5.3, §7.1 | 5 |
| P6 | **The target and the owner's share are typed in two places.** The sentence in "What it has to make" and the list in "Everything the plan assumes". | `Floor`, `Assumptions` `items` | §6.5 | 2 |
| P7 | **Two settings in the assumptions list do not change the plan.** `over_pct` and `over_min` only decide what Plan vs actual flags. | `Assumptions` `items` | §6.5 | 2 |
| P8 | **No icon on the page, and Lock is one unlabelled row.** What locking does is a faint footnote, and nothing asks before it happens. | `Lock` | §6.6, §8.2 | 2 |
| P9 | **Small text is too faint to read.** Footnotes use `L.ghost` (about 2.2:1 on paper), eyebrows `L.faint` (2.9:1), sub-lines `L.muted` (3.4:1). Gold `L.flagInk` on `L.flagBg` is 3.6:1. WCAG AA asks 4.5:1. | `Stat`, `EYEBROW`, every `color: L.ghost` | §9.1 | 1 |
| P10 | **Three control heights.** Chips 28, buttons and inputs 30, segmented buttons 32. | `kit.jsx` `Chip`, `Button`, `inputStyle`, `Seg` | §8.1 | 2 |
| P11 | **The chart is read only.** Milestones are typed into three cards under it. | `MembersChart`, `Milestones` | §6.3 | 7 |
| P12 | **Nothing can be tried without saving it.** Every change is saved and stamped. | `save` | §6.3, §7.3 | 8 |

**Reads as a ledger.**

| # | Finding | Evidence | Fix | Phase |
|---|---|---|---|---|
| P13 | **Every section is the same white sheet and every figure the same ink.** Only the chart has colour, so nothing separates money in from money out, or one plan from another, except reading the labels. | all screenshots | §9, §6.1, §6.4 | 3, 6 |
| P14 | **Magnitude is only in digits.** Nine cost lines print twelve identical figures each; that two of them are most of the cost is invisible. | line by line screenshot | §6.4, §6.5 | 3, 6 |
| P15 | **People in decimals in sentences.** "73.2 new members". | `Plans` (`dec1(t.new)`) | §8.3 | 1 |

**Against the folder's own rule.**

| # | Finding | Evidence | Fix | Phase |
|---|---|---|---|---|
| P16 | **The browser adds and subtracts money.** The table's last column is `total(r.vals)`, Over or short is `r.take - r.target`, the floor's shortfall is `f.target - f.at_floor.take`, the partner note adds two percentages. `useCleanup.js` opens with "Nothing here computes a figure". The redesign prints more totals, so they move to the server now. | `ByLine`, `Floor` | §7.2 | 3, 6 |

---

## 3. Principles

These decide anything this document does not spell out.

1. **The server computes, the browser formats.** Any printed figure comes from a payload. Two
   things are formatting and stay in the browser: geometry (a bar's width from two server
   figures) and a comparison of two server figures shown together ("+$54,000" in the what-moved
   line, "vs Floor", What if's "from"). The prototype breaks this rule on purpose (§9.3).
2. **One page, six steps, top to bottom.** Today, the number, the plans, the months, the dials,
   the lock. The order is the explanation.
3. **The answer stays in view.** The owner's share for the plan picked never leaves the
   screen: it sits in the rail on a wide screen and in the step strip on a laptop (§4.1).
4. **Every change answers back where it was made.** What moved, in words, with Undo.
5. **One input, one place.** One grid, one field width, units inside the box.
6. **Fold to the level you need.** A folded group still shows what it is worth (the Statement's
   rule).
7. **Colour has three jobs and no others.** Which plan (hue), which kind of money (tone), which
   state (gold, red, green, always with a word or a sign). Text stays in ink.
8. **An icon marks an action and sits with its word.** Icon-only is for remove, close,
   explain and a line's Reset in step 5, each with `aria-label` and `title`.
9. **Plain words, in the page's own voice.** Whole people in sentences.
10. **The prototype is the look.** Where this document and the prototype disagree on appearance,
    the prototype wins. On behaviour and data, this document wins. On any figure, the server
    wins.

---

## 4. Layout of the page

The page has two layouts. It picks one from the width it is given, not from the window (§4.1).

**Wide (the Panel is 1348 or wider): a rail beside the steps.**

```
[dark bar]  Plan  (Club)                                              Club, Jan to Dec 2027
[controls]  Plan from [Jan 2027 v] through [Dec 2027 v]  12 months  (Reset)

  RAIL (220, sticky)              MAIN (the rest)
  +----------------------+        (1) Where we sit today
  | Six steps            |        (2) What it has to make
  | 1 Where we sit today |        (3) Three plans           [What if]
  | 2 What it has to make|        (4) The floor plan, line by line   (Floor)(Goal)(Stretch)
  | 3 Three plans        |        (5) What the plan assumes
  | 4 Line by line       |        (6) Lock it as the budget
  | 5 What the plan ...  |
  | 6 Lock it ...        |
  +----------------------+
  | Owner's share        |
  | on the Floor plan    |
  | $763,200  [====  ]   |
  | 76% of the target    |
  | (Short $236,800)     |
  | (Floor)(Goal)(Str.)  |
  +----------------------+
  | Saved just now       |
  | what moved   [Undo]  |
  +----------------------+
```

**Laptop (narrower than that): a step strip across the top, and the steps take the full width.**

```
[dark bar]  Plan  (Club)                                              Club, Jan to Dec 2027
[controls]  Plan from [Jan 2027 v] through [Dec 2027 v]  12 months  (Reset)
[step strip, sticky]
  (1 Where we sit today)(2)(3)(4)(5)(6)      (Floor)(Goal)(Stretch)
                               Owner's share $763,200 (Short $236,800)   Saved [Undo]
  (all of that is one row, 49 high)

  (1) Where we sit today
  (2) What it has to make
  (3) Three plans           [What if]
  (4) The floor plan, line by line   (Floor)(Goal)(Stretch)
  (5) What the plan assumes
  (6) Lock it as the budget
```

- The rail and the main column sit in one flex row: rail `flex: 1 1 220px`, main
  `flex: 999 1 560px; min-width: 0`, gap 18, padding 18. In the laptop layout the rail is not
  drawn and the main column is the whole row.
- The plan picked (`pick`) is page state, as today. The chips in the rail or the step strip,
  the step 4 chips, a plan card's "See it line by line" and pressing a chart dot all set it.

### 4.1 The width this page really gets

The app shell takes its share first (`CommandCenter.jsx`): the side nav is 240 wide
(`.cc-rail`) and the content sits in a box with `maxWidth: 1440` and
`padding: clamp(16px, 4vw, 32px)`. So the Panel is `min(window - 240, 1440) - 64` wide.

| Browser window | The Panel | Layout | Twelve months and the year |
|---|---|---|---|
| 1280 | 976 | step strip | Scroll inside the table's box, first column held. Quarters fit. |
| 1440 | 1,136 | step strip | Fit. |
| 1512 | 1,208 | step strip | Fit. |
| 1680 and wider | 1,376 (the cap) | rail | Fit. |

The table needs 1,068 (§6.4). It gets the Panel less about 40 in the laptop layout, and less
about 278 beside the rail. That is why the rail waits for a Panel of 1348: on a laptop it would
cost the table its twelve months, and Connor chose twelve months (D3, D21).

Build the switch as a container query on the page's root, so it answers to the Panel and keeps
working if the nav or the cap ever changes:

```css
.pl-root  { container: plan / inline-size; }
.pl-strip { display: none; }
@container plan (max-width: 1347px) { .pl-rail { display: none; } .pl-strip { display: flex; } }
@container plan (max-width: 1099px) { .pl-strip .pl-step-name { display: none; } }
@container plan (min-width: 1348px) { .pl-rail { position: sticky; } }
```

These rules go in `PLAN_CSS` (§8.1). Keep `display` for the rail and the strip in these classes,
not in an inline style, or the inline style wins and both show. The prototype uses the same
query and the same numbers. They were measured on it on 2026-12-08 at Panel widths 1376, 1136,
1119, 976 and 720: the layout switched where the table says, the rail and the strip each held
while the page scrolled, and at none of them did the page itself scroll sideways.

---

## 5. Page shell

### 5.1 Frame, bar and controls

- `Panel`, `Bar` and the company chips stay as they are. `Panel` sets `overflow: "hidden"`,
  which stops anything inside it from sticking. Pass `style={{ overflow: "clip" }}` on this page
  (clip does not make a scroll container) and confirm in the running app that the rail and
  the step strip hold. The page's root inside it carries `className="pl-root"` (§4.1).
- The Controls strip keeps the period and its Reset, with a calendar icon in front. "Show by"
  leaves it (§6.4). The save line leaves it (§5.2).

### 5.2 The rail, and the step strip

The rail is three blocks, gap 12. Recipes are in §9.2.

1. **Steps.** Caption "Six steps, top to bottom". Six links to `#s1` to `#s6`, each with its
   number, its name and one line that reads the plan back:

   | Step | Name in the rail | The line under it |
   |---|---|---|
   | 1 | Where we sit today | "{today_view.members} members today" |
   | 2 | What it has to make | "{money(target)} a year for {owner}" |
   | 3 | Three plans | "90, 120 and 150 members" (each plan's `end_members`) |
   | 4 | Line by line | "{Plan} plan, month by month" |
   | 5 | What the plan assumes | "{n} changed from the start", or "All at the starting numbers" |
   | 6 | Lock it as the budget | "Locked: {locked.label}", or "Not locked yet" |

   `n` counts every `settings[k].set`, `lines[].set` and `plans[].set` that is true, plus one
   each for a non-empty `steps` and `once`. The current step carries `aria-current="step"`.
   It follows the scroll (an `IntersectionObserver` over the six sections, root margin about
   `-15% 0px -70% 0px`) and a click sets it at once.
2. **The bottom line.** Dark card. A dot in the plan's colour, "{owner}'s share on the {Plan}
   plan", `money(totals.take)`, a meter filled in the plan's colour to `pct_of_target` (§7.2),
   "{pct_of_target}% of the {money(totals.target)} target", the plan's pill ("Gets there" with a
   check, or "Short {money(short_by)}"), and the three plan chips.
3. **The save state.** "All changes saved", "Saving...", "Saved just now" or the server's
   sentence when a save fails. Under it the what-moved line and Undo (§5.3). When nothing has
   changed yet: "Every change saves by itself and tells you what moved."

**Sticking.** The rail is `position: sticky` with `top` equal to any sticky app header plus 14.
Find the page's real scroll container before choosing `top`. If the rail is taller than the
window, give it `max-height: calc(100vh - top - 14px)` and `overflow: auto`.

**The step strip** is the same three blocks in one row, for the laptop layout (§4.1). It sits
directly under the Controls strip, sticks at `top` equal to any sticky app header, and is drawn
in place of the rail, never beside it. Left to right:

1. The six steps as round numbered links, 32 high, gap 4. The current one is filled and shows
   its name beside its number; the name drops out below a Panel of 1100. Each link has the
   step's name as `title`, and the current one carries `aria-current="step"`.
2. A gap that takes the spare width.
3. The three plan chips (28 high, the plan's dot and its name), then "{owner}'s share",
   `money(totals.take)` in `F.num` 17/600, and the plan's pill.
4. The save state as a check and one word: "Saved", "Saving..." or, in gold, "Not saved". The
   full sentence is its `title`, and the note at the row says it in words (§5.3). Undo follows
   when there is something to undo.

It is 49 high on one row down to a Panel of 976 (a 1280 window) and wraps to two rows below
that. A jump must land clear of it: give the six steps and every `a-...` row a
`scroll-margin-top` of the strip's height plus 14. The prototype uses 66, 96 where the strip
wraps, and 14 beside the rail.

The rail and the step strip are two drawings of the same values. Feed `Rail.jsx` and
`StepStrip.jsx` from one hook (`useRail.js`: the current step, the pick, the picked plan's
figures, the save state) so they cannot disagree.

### 5.3 Saving, what moved, Undo

Saving itself does not change: `saveChanges([{ path, value }])` when a field is left or Enter is
pressed, `onSaved()` bumps `rev`, every hook re-reads. `useEndpoint` keeps the old payload on
screen during a re-read, so the page stays mounted and fold state survives a save.

New hook `plan/usePlanSaver.js`, used by this page instead of `useSaver`:

- `save(changes, { where, planKey, note })`. `where` is the id of the row or step that shows
  the answer (`a-price`, `a-l-{slug of the line}`, `steps`, `once`, `s2`, `s3`, `top`).
- Before the PUT it keeps, for each plan, the server totals it will compare: `totals.take`,
  `totals.new`, `totals.target`, `meets`, `short_by`.
- On success it keeps `{ changes, was: res.was, where, planKey, before }` as `last` (`was` is
  §7.1) and calls `onSaved(res)`.
- When the next payload lands (`p` changes after `rev` bumps) it builds the sentence with
  `moved(before, p, planKey ?? pick, owner)` (§8.4), unless `note` was given.
- `undo()` saves `last.changes.map((c, i) => ({ path: c.path, value: last.was[i] }))`, then
  shows "Put back the way it was." with no further Undo.

Where it shows: always in the rail (in the step strip, as its one word and Undo), and at
`where`, as a green note directly under the row (or
at the top of the step's body): check icon, **Saved.**, the sentence, an Undo button. It carries
`role="status"` and stays until the next change. A failed save shows the server's sentence
(`reasonOf(e)`) in the same place as a gold note, and the field returns to the saved value, as
`NumberField` does today.

The sentence, for plan X, comparing before and after:

1. If the take moved by 50 cents or more: "{owner}'s share on the {X} plan: +$54,000." (or with
   a true minus sign).
2. If the rounded new members changed: "New members to sign: 48 → 55."
3. If neither, and the target total did not change: "Nothing in the {X} plan moved." and stop.
4. Then the state: "It still gets there." / "It now gets there." / "It is short $182,800." /
   "It is now short $182,800." When no sentence came before it, it starts "The {X} plan"
   instead of "It".

The figures in these examples are the prototype's Floor plan after the price goes from $20,000
to $21,000: the share rises $54,000 and the plan is short $182,800.

Fixed notes: the two flag settings, "This only changes what Plan vs actual flags. The plans did
not move."; a new milestone, "Added a milestone to the {X} plan. Set its members and month."; a
new cost, "Added. Give it a name and an amount."; the period, "The plan now runs
{period.label}.".

Undo is one level deep (D15). A What if "Keep" is one change set, so one Undo reverts all of it.

### 5.4 A step

`plan/controls.jsx` `PlanStep({ n, id, title, hint, right, children })`. Do not change `kit.jsx`
`Sheet`: other tabs use it.

- Header band: the number in a dark round badge, the title as an `h2`, one hint sentence under
  it, a right slot.
- The section has `id="s{n}"` and a scroll margin so a jump does not hide its header.
- Steps 1, 2, 4 and 5 end with a quiet "Next: ..." link with a down arrow to the next step.

| n | Title | Hint |
|---|---|---|
| 1 | Where we sit today | A normal month right now, taken from the books. Every plan starts from these numbers. |
| 2 | What it has to make | Type what {owner} needs to take home. The page works out how many members that takes. |
| 3 | Three plans | Three ways the year could go. Drag a dot on the chart, or type the numbers underneath. |
| 4 | The {plan} plan, line by line | Every month of the plan, in dollars. Close a group or a quarter to see just its total. Click any number to see how it was worked out. |
| 5 | What the plan assumes | Every number above comes from these. Change one and the page tells you what moved. |
| 6 | Lock it as the budget | When a plan looks right, lock it. Plan vs actual then measures every month against it. |

Next links: "Next: what it has to make", "Next: three plans", "Next: what the plan assumes",
"Next: lock it as the budget".

### 5.5 Reading only (`can_decide` false)

The prototype does not draw this state. Build it so:

- Every field shows its value as text in the same place and width, with no box. Not a greyed
  box.
- Reset, Add, Remove, Undo, the lock controls and "Keep these numbers" are not rendered.
  The checkboxes on the two cost lists stay, disabled.
- Chart dots are plain markers, not buttons.
- Folding, the presets, the plan chips, Side by side, explaining a number and What if all work:
  they read (D16).
- The closing note stays: "Only an owner or admin changes the plan. Everything on it is a
  setting, and each says where it starts."

---

## 6. Steps

### 6.1 Step 1: Where we sit today

Header right: "The average of {today_view.label}".

**Who.** Two blocks side by side, each with a round icon chip, the figure, its words, a
sub-line and a "?" button (§6.7):

- "{num(members)} members today". Sub-line: "on the records, paying", or today's `left_out`
  sentence.
- "{money(price)} is what a member pays a year". Sub-line: "the books earned
  {money(price_books)} a member over these months" when `price_books` is not null.

**A normal month, as a sum.** Four tiles in a row with the operators between them (a minus
sign, an equals sign, an arrow):

| Tile | Figure | Sub-line | Ground |
|---|---|---|---|
| Money in | `revenue_month` | revenue a month | mint (`inSoft`), with a bar |
| Money out | `costs_month` | costs a month, {money(cost_member_month)} a member | stone (`outSoft`), with a bar |
| What's left | `profit_month`, with `Loss` | profit a month | `leftBand`, or `L.lossBg` with the figure in `L.loss` when it is a loss |
| {owner}'s share, over a year | `take_year`, with `Loss` in `L.onDeepLoss` | {pct(share)} of a year's profit, before taxes | `L.deep` |

The two bars are on one scale (each figure over the larger of the two), so a month that
spends more than it earns shows it before a number is read.

**Which months are a normal month.** Behaviour unchanged (`set("lookback", next)`, Reset, the
stamp, the three footnote sentences). The chips become 30 high with a check icon when on, and
the tags move into brackets: "Nov 2026 (QuickBooks)", "Dec 2026 (QuickBooks, so far)". Keep each
chip's `title`.

### 6.2 Step 2: What it has to make

- The sentence keeps its two fields and its words: "{owner} needs [$ target] a year before
  taxes, as {owner}'s [share %] of the profit." Fields 150 and 96 wide, units inside. When
  either is set, its stamp and a quiet Reset sit on the line under the sentence. These are the
  only inputs for the target and the share on the page (P6).
- **The answer.** A band: "So {short} has to make {money(profit_needed)} of profit a year. That
  takes", then "{num(members_needed)} members" large, then "at {money(price)} a year each,
  with today's costs, held for a year." When `members_needed` is null, today's sentence instead
  ("No number of members gets there at these prices and costs...") and no bar.
- **The members bar** (`floor.bar`, §7.2). One bar in segments, with a marker and the label
  "It takes {members_needed}" above it:

  | Segment | Figure inside | Legend under the bar | Fill |
  |---|---|---|---|
  | today | 60 | "60 members today" | `L.accentInk`, white figure |
  | what the Floor plan adds | +30 | "+30 on the Floor plan" | `series1Soft` |
  | still to find | 20 | "20 still to find" | hatched gold (`shortHatch`, diagonal lines, a `L.flagRing` edge) |
  | to spare (only when the Floor plan passes the need) | +10 | "10 to spare on the Floor plan" | `series1Faint` |

  Segments grow by their count with 2px gaps. A figure shows inside only when its segment is
  at least 5% of the bar; the legend always carries it. `role="img"` with one sentence.
- **Three facts**, as tinted panels: the Floor plan's (`series1Tint`, blue dot: "At
  {floor_members} members, the Floor plan", `money(at_floor.take)` "a year", then "That is
  {money(short_at_floor)} short. For {n} members to get there, each would pay
  {money(price_needed)} a year." or "That gets {owner} to the number."), today's (`inSoft`,
  green dot: "Today, at {members_now} members", `money(at_today.take)` "a year" with `Loss`), and
  "Each member adds {money(per_member)} to a year's profit" with "After serving them and
  replacing the ones who leave. The year costs {money(base)} before the first member."
- The partner note keeps its sentence and gains an info icon. It prints `partner.with_owner`
  (§7.2) instead of adding in the browser.

### 6.3 Step 3: Three plans

Header right: the **What if** toggle (sliders icon, `aria-pressed`).

A toolbar row: [Chart | Side by side], and with Chart, [Members | {owner}'s share]. The legend
sits at its right.

**The chart.** Rebuild `MembersChart` as `plan/PlanChart.jsx`.

- Three columns: the y labels (46), the plot (240 high), the end labels (128). The x labels
  run under the plot. In the prototype the lines are one stretched `svg` and everything else
  (grid lines, labels, dots, handles, the tooltip) is HTML placed by percent, which makes each
  handle a real button. Any structure is fine if the handles are reachable by keyboard.
- **Members**: `grains.month.rows[].members`, from zero, ticks from the same step list as today
  with half a step of headroom so a dot can be dragged up.
- **{owner}'s share**: `rows[].take_to_date` (§7.2). The scale includes zero and the target. A
  dashed 2px line at `totals.target`, labelled "Target {money}" at its left end.
- A soft band fills the range between the Floor and Stretch lines.
- Lines 2px in the plan colours, an end dot and an end label each, the hover crosshair and
  tooltip as today. In the share measure the tooltip reads "{Plan} {money} so far".
- Under the chart, one line: "Drag a dot to move a target. Each dot is a milestone: a member
  count by a month. The line runs straight between them." In the share measure: "{owner}'s
  share added up month by month. A plan gets there when its line ends on or above the dashed
  target."

**Milestone dots** (members measure, `can_decide`, What if closed). One button for every
milestone whose month is in the period and after today's month: 18 across for the plan
picked, 13 for the others, the picked plan's on top. `aria-label`: "{Plan} plan: {n} members by
{Mon YYYY}. Drag to move it, or use the arrow keys."

- Pressing a dot picks its plan. While dragging, the dot follows the pointer snapped to whole
  members (the scale is frozen at the press) and whole months, kept between its neighbours'
  months and inside the period. It can never share a month with another milestone of the same
  plan: the server merges two on one month.
- During the drag the saved lines stay where they are. Draw dashed segments from the dragged
  dot to its neighbours and a dark tip beside it: "{Plan}: {n} members by {Mon YYYY}".
- On release, one save: `["plan", company, "plans", key] = { milestones }`, with
  `where: "s3"` and `planKey`. No movement, no save. Escape cancels.
- Arrow keys: up and down one member, left and right one month, same limits. They change a
  local draft; it saves once on blur or after 800 ms without a key.

**Plan cards.** Three, under the chart, hidden while What if is open. Each: a header strip in
the plan's tint with its dot, name and pill; `money(totals.take)`; "{owner}'s share over the
plan. {first_members} to {end_members} members, about {round(totals.new)} new members to sign.";
under the caption "Milestones: members, by month", the milestones on a small grid
(`72px auto minmax(96px, 1fr) 36px`: members field, "by", month select, a remove button with a
bin icon); "Add a milestone" (plus icon); Reset when `set`; the stamp, or "Starting numbers";
and "See it line by line", which picks the plan and scrolls to step 4. The card of the plan
picked has a dark edge. Saves and limits are today's (up to twelve milestones).

Today's sentence about new members stays under the cards: "New members are what it takes to
reach each month's count, plus replacing those who don't renew ({pct} renew). Members start
from {start_members} the month before the plan."

**Side by side.** Replaces the old summary table with the same figures turned on their side:
one column per plan (header tinted, with its dot), rows Members at the end, New members to sign,
Revenue, Costs, Profit and {owner}'s share (a band, larger), then "Against the {money} target"
with the pills. Under each Goal and Stretch figure, its difference from Floor: "+$300,000 vs
Floor", "+30 vs Floor", "same as Floor". Floor reads "the baseline".

**What if.** A gold panel that opens above the toolbar.

- Head: "Trying it out on the {Plan} plan." "Nothing is saved until you keep it." Close.
- Three sliders: "What a member pays a year" (half to one and three quarter times the saved
  price; step 250 from $10,000, 100 from $2,000, else 25), "Members who renew" (40 to 100),
  "Members by the end" (0 to the larger of 200 and twice the plan's last milestone). The last
  one moves the picked plan's last milestone, or adds one on the period's last month.
- Three results, each the previewed figure with "+$X, from $Y" or "no change" under it:
  "{owner}'s share", "New members to sign", "Members it takes to hit the target"
  (`floor.members_needed`).
- "Keep these numbers" (primary, check icon) and "Put them back" (undo icon), both disabled
  while nothing differs. The picked plan's pill at the right.
- Opening it switches the chart to the share measure and hides the cards and the dots. Once
  anything differs, the chart draws the previewed lines solid and the saved lines dashed. Side
  by side shows the previewed figures.
- Data: `POST /cleanup/plan/preview` (§7.3), 150 ms after the last movement, newest request
  wins, the last preview stays on screen while the next loads. A refused value shows the
  server's sentence in the panel.
- Keep sends one `saveChanges` holding only the paths that differ (`price`, `renew_pct`,
  `plans/{key}`) with `where: "s3"`, then closes. Picking another plan while it is open resets
  "Members by the end" to that plan's.

### 6.4 Step 4: The plan, line by line

Header: a dot in the plan's colour before the title; the three plan chips at the right, each
with its dot.

**Where each dollar goes** (`plans[].split`, §7.2). A heading and one sentence: "Of every dollar
of revenue, 29¢ goes to costs, 42¢ is {owner}'s and 29¢ is the rest of the profit." Then one
bar, 46 high, in parts that grow by their amount: the cost parts in stone (`outFill`), the
owner's share in `L.deep`, the rest of the profit in `restFill`. A part prints its name and
short money ("$252k") when it is at least 12% of the bar, the money alone from 6%, nothing
below that. Every part has a `title`. A legend row under it lists every part with its money
and its cents. When the plan makes no profit, the sentence is "Costs are {money} more than
revenue on this plan, so there is no profit to share." in `L.loss` and the bar shows the costs
only.

**Toolbar.** "Show" [Months | Quarters | Year] on the left. "Close all groups" or "Open all
groups" on the right.

**Columns** (`plan/columns.js`, pure). State `{ mode, closed }`, starting at `months` (D3). A
quarter is folded when `closed[key] ?? (mode === "quarters")`.

| Column | Reads | Header |
|---|---|---|
| a month | `grains.month.rows[i]`, `grains.month.lines` | "Jan" |
| a folded quarter | `grains.quarter.rows[j]` (key `YYYY-Qn`), `grains.quarter.lines` | its first and last month, joined as `span_label` joins them |
| a calendar year (Year preset) | `grains.year` | "2027" |
| the last column | `totals`, `line_totals`; members reads `end_members` | "The year" for twelve months in one calendar year, else "Total" |

Above the labels sits a row of quarter buttons, one per quarter across its visible columns:
a chevron and "Q1" ("Q1 '27" when the period runs past one year), `aria-expanded`, and a
`title` ("Close Q1 2027 into one total"). The Year preset hides that row. A preset button
shows pressed only when every quarter matches it.

Widths. The first column is 212 and stays put when the table scrolls sideways. Month columns
are at least 64, folded and last columns at least 88, and all of them share any spare width.
So twelve months and the year need 1,068, which a browser window 1412 or wider gives them
(§4.1): at a 1440 laptop they fit with no sideways scroll. Narrower than that the table scrolls
inside its own box and the page does not; the Quarters preset needs 652 and fits any laptop. A
line's name too long for the first column ends in an ellipsis on one line and carries the full
name as `title`.

**Bars over the months.** The first header row draws one stacked bar per visible column: costs
in stone, what is left in green on top, costs beyond revenue in red. Height is the column's
revenue per month over the largest month, so a folded quarter is comparable. The first column
captions it: "Each bar is a month's revenue." with the two swatches. `aria-hidden`.

**Rows.**

| Row | Figures | Kind | Look |
|---|---|---|---|
| Members ("at month end") | `members` | group, folds | `neutralBand`, people icon |
| New members to sign | `new`, one decimal | child | white |
| Members who leave | `leaving`, one decimal | child | white |
| Revenue ("money in") | `revenue` | group, folds | `inBand`, arrow-in icon |
| each of `rev_lines` (dues first) | `lines[l]` | child | white, data bar in the last column |
| Costs ("money out") | `costs` | group, folds | `outBand`, arrow-out icon |
| each of `cost_lines` | `lines[l]` | child | white, data bar in the last column |
| Profit ("what's left") | `profit` | band | `leftBand` (`L.lossBg` when the period is a loss); a negative cell in `L.loss` |
| {owner}'s share ("{pct} of the profit") | `take` | band | `L.deep` with `L.onDeep` figures; a negative cell in `L.onDeepLoss` |
| Target | `target` | plain | `L.bodyDim` |
| Over or short | `over_short` | plain | each cell tinted: short in `shortCell` with `flagDeep`, over in `overCell` with `accentDeep`; the sign stays |

- A group row is a button: chevron, a round icon chip, the name, a short hint, and
  `aria-expanded`. Folded, it is the only row of its group and already carries the group's
  figure in every column.
- A child row is indented, with a 3px guide down the first column in its group's tone. Its
  name is a link that scrolls to its setting in step 5 and flashes that row once (dues go to
  "What a member pays a year"; the two member rows go to "Members who renew"). The "· Fixed"
  notes leave the labels; the explanation and step 5 say it.
- In the last column, child rows of Revenue and Costs carry a data bar behind the figure,
  right anchored, as wide as the line's share of its group.
- The last column is slightly shaded on every row. Zero figures are `L.bodyDim`.
- Every figure is a button (§6.7). Hover must not turn a cell of the dark row light.
- Footer: "Click a line's name to jump to the assumption behind it." and the Next link.

### 6.5 Step 5: What the plan assumes

Five blocks in this order: The basics, How each line grows, Costs that start as members grow,
One-time costs, When Plan vs actual raises a flag.

**One grid for settings.** `minmax(200px, 1.1fr) 150px minmax(180px, 1.5fr) 96px`, gap 6 16.
Columns: Assumption (name and one help line), Value (the field), Where it comes from, Reset.

| Row | Field | Help line |
|---|---|---|
| What a member pays a year | `price`, $ | The yearly price of one membership. |
| Members who renew | `renew_pct`, % | Of the members due to renew, how many stay. |
| Refunds | `refunds_pct`, % | How much of the dues gets refunded. |
| What {owner} needs a year, before taxes | text only | "Set in step 2", and a "Change" link (up arrow) to step 2 |
| {owner}'s share of the profit | text only | the same |

"Where it comes from" is today's sentence: "{stampOf(stamp)}, started at {default}" in
`L.infoInk` when set, "Starts from {source}" otherwise. Each row has `id="a-{field}"`.

The last block uses the same grid for the two flag settings, under "These two do not change
the plan. They decide how far off a line has to be before it gets marked.": "Flag a line that
runs over by more than" (`over_pct`, %; "Plan vs actual marks a line once it is this far
over.") and "and by at least" (`over_min`, $; "So small lines do not raise a flag over a few
dollars.").

**How each line grows.** Today's paragraph shortens to "Every line starts as fixed, the same
each month at today's pace, which is how the books spend today. Move the ones that grow with
members." Three cards explain the choices, each with an icon:

| Choice | Words |
|---|---|
| Fixed | The same every month, however many members. Salaries, software, the office. |
| A member | That much a month for every member. Card fees, gifts, seats. |
| A new member | That much once, when each one joins. Commissions, onboarding. |

Then the lines on their own grid, `minmax(150px, 1.1fr) 96px 272px 150px minmax(130px, 1fr)
40px`, gap 6 12, inside an `overflow-x: auto` box with an 898 minimum, which a 1280 window
holds without scrolling (§4.1). Columns: Line, Today a month, How it grows, Amount, What that
means, Reset. Reset is icon only in this grid, to keep it that narrow: 36 square, `aria-label`
"Reset this line", `title` "Reset: back to fixed, at today's pace", drawn only on a line that
is `set`.

- Two band rows split the list: "Money in" with "other revenue, on top of membership dues"
  before the first revenue line, "Money out" with "the cost lines from the books. The bar
  under each amount is its share of today's costs." before the first cost line.
- Line: the name, and under it "{share_today}% of today's costs" ("under 1% of today's costs"
  below one, "nothing spent today" at zero; for revenue "on the books today" or "nothing on
  the books yet"). An `uncertain` line says "Not identified in the books yet" there instead.
- Today a month: `money(avg)`, and for a cost a thin bar under it as wide as `share_today`.
- How it grows: a segmented control with three cells of fixed proportion, so the cells line
  up down the list. A revenue line has no "A new member".
- Amount: the field ($, 150). Saves are today's: a new choice sends `{ bucket, amount: null }`,
  an amount sends `{ bucket, amount }`, Reset sends `null`.
- What that means: the unit ("a month", "a member a month", "each new member") and today's
  `from(l)` sentence under it. A line's `flag` sentence shows here and the row keeps its gold
  ground.
- Today's sentence about `refund_lines` stays under the grid.

**The two cost lists.** Same logic as `ItemList`, on a grid: the checkbox, the name (placeholder
"A second hire" or "The summer retreat"), the cost line, the amount, the words ("a month, from"
[n] "members", or "in" [month]), a remove button. Empty: "None yet." Buttons: "Add a cost that
starts later" and "Add a one-time cost". The server allows 24 one-time costs; let the page
allow them.

### 6.6 Step 6: Lock it as the budget

Header right: today's "Plan vs actual" button, with an arrow.

- **The state.** Locked: a green note with a lock icon and today's sentence, and "Clear the
  budget". Not locked: a plain note with an open lock, "No budget is locked yet. Until one is,
  Plan vs actual only shows what was earned and spent."
- **Which plan becomes the budget?** Three option buttons (`aria-pressed`), each with a radio
  dot, the plan's dot and name, `money(totals.take)` and its pill. The one picked takes the
  plan's tint and a dark edge. It starts on the plan picked on the page, as today.
- **What to call it.** A labelled text field with today's placeholder.
- **The button.** 40 high, lock icon, "Lock the {plan} plan". Pressing it opens a confirmation
  in place, not a modal: "Lock the {plan} plan as the budget?", "The {Plan} plan as it stands
  now: {period.months} months, {n} lines, {owner}'s share {money(totals.take)}.", and when one
  is already locked "It replaces the budget locked now. The one before is kept." Buttons: "Yes,
  lock it" and "Not yet". "Clear the budget" asks the same way.
- **Three facts** under a rule, each with an icon: a lock, "Locking keeps the plan exactly as
  it stands now, month by month and line by line."; a pencil, "Changing the plan afterwards
  does not move the budget."; a clock, "Lock again to replace it. The one before is kept."
- The calls do not change: `lockPlan({ company, plan, label })` and
  `lockPlan({ company, clear: true })`.

### 6.7 Explain any number

**In the table.** Pressing a figure selects it (a 2px ring inside the cell) and opens one row
directly under its row: a help icon, "{row}, {column}: {figure}", one or two sentences, a
button to the setting behind it when there is one, and a close button. The row's content
sticks to the left edge so it stays readable when the table is scrolled. One is open at a
time. Pressing the figure again, Escape, the close button or folding a column shuts it. The
cell carries `aria-expanded`; the row `role="status"`.

Sentences (`plan/words.js`). Every figure in them is a payload field.

| Row | A month | A folded quarter, a year, the total | Button |
|---|---|---|---|
| Members | The {Plan} plan has {members} members at the end of {month}. It moves in a straight line between the milestones you set, starting from {members_now} today. | The member count at the end of the last month shown here. Members are a count, so they are not added up. | Change the milestones (step 3) |
| New members to sign | About {new} people to sign: enough to move the count from {members before} to {members} and to replace about {leaving} who leave. When the count holds: "About {new} people to sign, all to replace members who leave. The count holds at {members}." | {sum} Each month is the growth in members plus the ones needed to replace members who leave. | Change how many renew |
| Members who leave | With {renew}% renewing, {100 less renew}% of members leave over a year. Spread evenly, that is about {leaving} of the {members before} members from the month before. | {sum} With {renew}% renewing, {rest}% of members leave over a year, spread evenly across the months. | Change how many renew |
| Membership dues | {members} members × {money(price)} a year ÷ 12 months. (Add ", less {refunds}% refunds" when refunds are set.) | {sum} Each month is members × {money(price)} a year ÷ 12. | Change what a member pays |
| a fixed line | Fixed: the same {money(amount)} every month, whatever the member count. | {sum} then the same | Change this line |
| a line by member | {money(amount)} a member a month × {members} members. | {sum} {money(amount)} a member a month, times the members in each month. | Change this line |
| a line by new member | {money(amount)} for each new member × {new} new members. | {sum} {money(amount)} for each new member, times the new members in each month. | Change this line |
| Revenue | Everything coming in: membership dues plus any other revenue lines. Open Revenue to see each one. | {sum} then the same | |
| Costs | All {n} cost lines added up. Open Costs to see each one. | {sum} then the same | |
| Profit | Revenue of {money} minus costs of {money}. | {sum} Each month is revenue minus costs. | |
| {owner}'s share | {pct} of the profit: {pct} × {money(profit)}. | {sum} Each month is {pct} of that month's profit. | Change {owner}'s share (step 2) |
| Target | {money(target)} a year ÷ 12 months. | {money(target)} a year, for the {n} months shown here. | Change the target (step 2) |
| Over or short | {owner}'s share of {money} minus the target of {money}. | {sum} Each month is {owner}'s share minus the monthly target. | |

`{sum}` is "The {n} months of this quarter, added up." for a quarter and "Every month of the
plan, added up." for the total. A line that carries a cost added in step 5 for that month adds
"Plus {money} from a cost you added for this month." (the line's figure less its own amount is
a comparison, not a new figure).

**In step 1.** Each of the six figures has a round "?" button (`aria-expanded`, label "How
this number is worked out") that opens one sentence inside its block:

| Figure | Sentence |
|---|---|
| members | People on the member records who are paying and have a renewal date. |
| price | The average of what members on record pay for a year. The books show less because some members joined partway through these months. |
| Money in | What the books earned in a normal month: the average of the months picked below. |
| Money out | The {n} cost lines in a normal month, added up. The bar is on the same scale as money in. |
| What's left | Money in of {money} minus money out of {money}. |
| {owner}'s share | Twelve months at {money(profit_month)}, times the {pct} share. |

---

## 7. Backend changes

All additive. No existing field changes its meaning, and the model in `cleanup_plan.py` is not
touched. Each gets a test in `tests/test_books_cleanup_plan.py`, worked by hand on the invented
file as the tests there already are.

### 7.1 `PUT /cleanup/inputs` says what each path held before (P5)

`put_inputs` already collects `before` for the audit rows. Return it: `"was": before`, in the
order of `changes`. Check that for a plan path that was never saved it is `None` (it is read
from `eng.merged_inputs`; if that merges a default in, read the raw saved value instead), so
that an Undo returns a setting to "Starts from..." and not to "Set by...".

Test: saving `price` on a fresh plan returns `was == [None]`; saving it again returns the first
value; saving `was` back leaves `settings.price.set` false and the stamp gone.

### 7.2 `GET /cleanup/plan` carries the figures the page now prints (P16)

| Field | Where | What |
|---|---|---|
| `plans[].line_totals` | `summarize` | each line summed over the period, `{ line: amount }` |
| `plans[].grains[g].rows[].over_short`, `plans[].totals.over_short` | `roll`, `summarize` | take less target |
| `plans[].grains.month.rows[].take_to_date` | `summarize` | the take added up from the plan's first month |
| `plans[].pct_of_target` | `summarize` | the take as a whole percent of the target, 0 when there is no target |
| `plans[].split` | `summarize` | where each dollar of revenue goes (below) |
| `lines[].share_today` | `Plan._lines` | a cost line's average as a percent of today's costs, one decimal; `None` for revenue |
| `floor.bar` | `Plan.floor` | `{ today, gain, gap, spare }` in whole members; `None` when `members_needed` is |
| `floor.short_at_floor` | `Plan.floor` | the target less the take at the floor's members, never below zero |
| `partner.with_owner` | `build` | the partner's rate plus the owner's share |

`floor.bar`: `gain = max(0, min(floor_members, members_needed) - members_now)`,
`gap = max(0, members_needed - max(floor_members, members_now))`,
`spare = max(0, floor_members - max(members_needed, members_now))`.

`split`: `{ costs_cents, take_cents, rest_cents, loss, over, parts }`. Each cost line whose
total is at least 2% of the larger of revenue and costs is its own part, largest first. The
rest fold into one part labelled "Other costs ({n} lines)" (or the line's own name when there
is one). With a profit, two more parts follow: the owner's share and the rest of the profit.
A part is `{ label, kind: "cost" | "take" | "rest", amount, cents }`, cents being the whole
cents of each revenue dollar. `rest_cents` is 100 less the other two, so the three always add
to 100. With no profit, `loss` is true, `over` is costs less revenue, and there are no take or
rest parts.

Tests: every `line_totals` value equals the sum of its months; the three cents add to 100; a
plan that loses money has `loss` and no take part; `bar` on the fixture where the floor passes
the need has `spare` and no `gap`.

### 7.3 `POST /cleanup/plan/preview` (P12)

Body: `{ company, changes: [{ path, value }] }`, the same `Change` shape as `PUT /inputs`, at
most 12, every path under `["plan", company]`.

- Validate each with `cleanup_plan.validate` exactly as a save does. A `PlanError` is a 400
  with its sentence.
- Lay the validated values over a deep copy of the saved plan settings. Write nothing: no
  `CleanupState` change, no stamps, no audit row.
- Return `cleanup_plan.build(...)` over that copy with the same extras `GET /cleanup/plan` adds
  (`short`, `can_decide`, `lines_all`), plus `"preview": true`.
- It reads, so anyone who can read the plan may call it (D16).

It rebuilds the members' records and the QuickBooks months on every call, as `GET` does.
Measure it on the sample tenant. If the 95th percentile is over 300 ms, cache the pair
`(block, qb)` for that tenant for 30 seconds inside this endpoint only.

Tests: a preview of `price` moves `plans[0].totals.take` and leaves a following
`GET /cleanup/plan` as it was; the overview's `version` does not change; no stamp is written;
a refused value is a 400 with the server's sentence; someone without the tab is refused as on
`GET`.

### 7.4 Docs

Add the three changes to `BOOKS-CLEANUP.md` under "The Plan, and Plan vs actual", and point its
file table at `frontend/src/cleanup/plan/`.

---

## 8. Shared frontend pieces

### 8.1 `plan/controls.jsx`

Every `button`, `input` and `select` on the page comes from here (Appendix A, check C3).
`kit.jsx` does not change: its `Button`, `Chip`, `Seg`, `NumberField` and `inputStyle` serve the
other tabs (D14).

| Piece | Notes |
|---|---|
| `Field` | A number. 36 high, 150 wide unless told, `F.num` 14, right aligned, units inside the box (`$` at the left, `%` at the right) with the same padding either way so every figure ends on the same x. `type="text"` with `inputMode="decimal"`. Shows thousands separators when not focused, selects all on focus, saves on blur or Enter only if the number changed (the `NumberField` contract). `readOnly` renders the value as text in the same box size. |
| `TextField`, `MonthSelect` | Today's, 36 high. |
| `Btn` | 36 high. `primary`, `quiet` (no border) and plain. Takes an `icon`. |
| `IconBtn` | Icon only, with `label` (used for both `aria-label` and `title`). 36 square, or 26 round for "?". |
| `Segs` | The segmented control, 32 high cells, optional icons, `aria-pressed`. |
| `PlanChip` | A chip with the plan's dot. |
| `StatePill` | "Gets there" with a check (green), "Short $X" (gold). |
| `MovedNote` | §5.3. Green; gold for a refused save. |
| `PlanStep` | §5.4. |

Hover and focus need CSS. Put the classes in the page's `PLAN_CSS` string, built from tokens
(no hex literal), with one focus rule: `:focus-visible` is a 2px `L.deep` outline, offset 2.
Honour `prefers-reduced-motion`: the row flash and smooth scrolling only without it.

### 8.2 `plan/icons.jsx`

The intranet's recipe (`intranet/shell/icons.jsx`): a 24 grid, 1.6 stroke, `currentColor`,
round caps and joins, `aria-hidden`. A `PATHS` map and an `Icon({ name, size = 16 })`. Do not
import across apps (D17); copy the paths that exist there (`calendar`, `close`, `check`,
`lock`, `arrow`, `expand` for the chevron, `studio` for the pencil) and add the rest from the
prototype, where every icon is an inline `svg` with its path:

`lockOpen`, `plus`, `bin`, `undo`, `help`, `info`, `sliders`, `columns`, `chartLine`, `move`,
`rowsClose`, `rowsOpen`, `moneyIn`, `moneyOut`, `arrowDown`, `arrowUp`, `tag`, `people`,
`person`, `personPlus`, `clock`, `equals`.

### 8.3 Words and numbers

- Money: `money()` from `kit.jsx`, always. Short money on the chart and the dollar bar only:
  "$252k", "$1.12M".
- People: whole numbers in sentences and on cards ("about 48 new members to sign"). One
  decimal in the table's two member rows, as today.
- A loss says "loss" (`Loss`). Short of the target says "Short" or keeps its minus sign. Never
  colour alone.
- Group names keep the books' words (Revenue, Costs, Profit) with the plain ones beside them
  (money in, money out, what's left).
- Sentence case everywhere. No pronoun for the owner: use `{owner}`.

### 8.4 Pure modules, with tests

Run as the other frontend tests are: `node --test src/cleanup/plan/*.test.js` from `frontend/`.

| File | Does | Tested for |
|---|---|---|
| `columns.js` | From the three grains, the mode and the folded quarters: the visible columns, the quarter buttons and their spans. | twelve months; quarters; one quarter open; a period across two years; a one-month period |
| `moved.js` | §5.3's sentence from two sets of server totals. | each of the four branches; a note passed in; a target change alone |
| `words.js` | §6.7's sentences from a payload, a row and a column. | every row kind, for a month and for a total, against a small fixture payload |

### 8.5 Files

```
frontend/src/cleanup/
  CleanupPlan.jsx          a re-export: the default, and Stat, MonthSelect, addMonths,
                           monthRange, stampOf (CleanupTrack.jsx imports Stat from here)
  plan/
    index.jsx              the page: company, pick, the rail or the step strip, the six steps
    usePlanSaver.js        §5.3
    Rail.jsx  StepStrip.jsx  useRail.js      §5.2
    Today.jsx  Need.jsx  Plans.jsx  PlanChart.jsx  WhatIf.jsx  SideBySide.jsx
    ByLine.jsx  DollarBar.jsx
    Assumptions.jsx  Lock.jsx
    controls.jsx  icons.jsx
    columns.js  moved.js  words.js   (+ .test.js each)
```

---

## 9. Visual target: the prototype

`docs/Books Cleanup Plan v1.dc.html`. Open it in a browser and use it: every state below is
in it except the ones §9.4 lists.

### 9.1 Colours

The cleanup folder spells no colour (`kit.jsx`: "The palette is theme.js LEDGER"). Map each hex
in the prototype to a token and use the token.

**Already in `LEDGER`.**

| Prototype | Token | Prototype | Token |
|---|---|---|---|
| `#F7F2EA` | `L.card` | `#0E2B22` | `L.deep` |
| `#D8CDBC` | `L.cardEdge` | `#17402F` | `L.deepHover` |
| `#FFFFFF` | `L.paper` | `#F3EFE6` | `L.onDeep` |
| `#FDFBF7` | `L.controls` | `#40564B`, `#2E4439` | `L.body` |
| `#FBF7F1` | `L.colHead` | `#5C7367` | `L.bodyDim` |
| `#FBF8F2`, `#F6F1E8` | `L.totalBand` | `#9DBDAE`, `#C9DAD1` | `L.onDeepPct` |
| `#EFE8DC` | `L.sectionBand` | `#3E6455` | `L.onDeepPillEdge` |
| `#F0E9DD` | `L.track` | `#F2B8AE` | `L.onDeepLoss` |
| `#E2D9CA` | `L.ruleInner` | `#5F9C82` | `L.accent` |
| `#E8E0D3` | `L.ruleHeader` | `#3F7A63`, `#2F6A52` | `L.accentInk` |
| `#F4EDE2` | `L.ruleGroup` | `#EEF4F0` | `L.accentBg` |
| `#CFC4B1` (a button's edge) | `L.ruleSection` | `#CFE2D8` | `L.accentEdge` |
| `#FEFAEE` | `L.flagBg` | `#8FAE9F` | `L.accentMuted` |
| `#E0C476`, `#EBDDAE` | `L.flagEdge` | `#93413A` | `L.loss` |
| `#D4B45F` | `L.flagRing` | `#F7EDEB` | `L.lossBg` |
| `#FBF3DE`, `#FBEFC9` | `L.flagBgHover` | `#E8C9C4` | `L.lossEdge` |
| `#2F5D7C` | `L.infoInk` | `#257DE0`, `#F47230`, `#00B894` | `L.series1`, `2`, `3` |

Shadows and overlays (`rgba(14,43,34,...)`, `rgba(255,255,255,...)`) are `alpha(L.deep, ...)`
and `alpha(L.paper, ...)`. `#EFEAE0` is only the prototype's page ground; the app has its own.

**New tokens**, added to `LEDGER` in `theme.js` with a comment each. Where two sit within a
shade of each other, one may serve both; no hex goes anywhere else.

| Token | Hex | Job |
|---|---|---|
| `accentDeep` | `#1F4A39` | ink on mint and on green notes (4.5:1 where `accentInk` is not) |
| `flagDeep` | `#5E5220` | ink on gold (replaces `flagInk` on this page) |
| `fieldEdge` | `#82948A` | the edge of a box a person types in, 3:1 on paper |
| `series1Tint`, `series2Tint`, `series3Tint` | `#E8F2FD`, `#FEEFE6`, `#DFF6EF` | a plan's own surface, behind its name |
| `series1Soft`, `series1Faint` | `#8EBEF2`, `#D6E8FB` | what the Floor plan adds, and members to spare, on the members bar |
| `inBand`, `inSoft`, `inChip`, `inBar`, `inGuide` | `#E3F1EA`, `#EAF4EE`, `#C6E2D3`, `#CBE5D8`, `#8CC3A9` | money in: a group band, a tile, an icon chip, a data bar, the guide beside child rows |
| `outBand`, `outSoft`, `outEdge`, `outBar`, `outGuide` | `#EDE6DA`, `#F1EBE0`, `#DDD3C2`, `#E4DACA`, `#CFC4B1` | money out: the same five |
| `outFill`, `outFillEdge`, `outMark`, `outInk` | `#D6CBB8`, `#C3B7A2`, `#8A7F6C`, `#3D372B` | a cost part on the dollar bar and its edge, a cost's share bar, ink on stone |
| `leftBand`, `leftEdge` | `#D5EADF`, `#B9D9C8` | what's left: the Profit row and tile |
| `restFill`, `restEdge` | `#7CC6A6`, `#5FAE8C` | the rest of the profit on the dollar bar |
| `sparkLeft`, `sparkLoss` | `#6FBF9D`, `#D98A80` | the bars over the months: what's left, and costs beyond revenue |
| `neutralBand` | `#F3EEE4` | the Members group |
| `shortCell`, `shortHatch`, `overCell` | `#FBF1D0`, `#F6E3A1`, `#DDEFE6` | short of the target as a cell and as the hatched segment; over it |

**Contrast (P9).** On this page no text is lighter than `L.bodyDim`. `L.ghost`, `L.faint` and
`L.muted` are for rules and placeholders only. Gold text is `flagDeep`. Text on mint is
`accentDeep` or `L.deep`.

**The segment fills were checked** with the dataviz validator: every neighbouring pair is
apart for colour-blind and normal vision. Three are light against paper, so each keeps its
edge and its label, and the table under every chart says the same figures.

**Type.** The prototype's Archivo is `F.num` and its Inter is `F.body`. Never the family names.

### 9.2 Recipes, by piece

Sizes are px. Copy anything not listed from the prototype's inline styles.

**Step.** 1px `L.ruleInner`, radius 13, `L.paper`. Header band `L.colHead`, padding 15 20 13,
bottom rule `L.ruleHeader`. Badge 28 round, `L.deep`, `L.onDeep`, `F.num` 14/600. Title `F.num`
17/600 `L.deep`. Hint `F.body` 13.5 `L.body`, at most 70ch. Body padding 16 20 18, gap 16.

**Rail.** Steps card: `L.colHead`, 1px `L.ruleInner`, radius 13, padding 8. A step: padding 8,
radius 9, badge 24 round with a 1px `L.deep` edge; current is `L.paper` with a 1px `L.cardEdge`
edge and a filled badge. Bottom line: `L.deep`, radius 13, padding 14; caption `F.num` 12
`L.onDeepPct`; figure `F.num` 27/600; meter 6 high on `alpha(L.paper, .18)`; chips 28 high.
Save card: `L.paper`, 1px `L.ruleInner`, radius 13, padding 12.

**Field.** 36 high, radius 8, 1px `fieldEdge`, `L.paper`, `F.num` 14 tabular, padding `0 26px 0
24px`; units `F.num` 13 `L.bodyDim` at 10 from each side. Hover edge `L.deep`.

**Buttons.** 36 high, radius 8, 1px `L.ruleSection`, `L.paper`, `F.body` 13/600, gap 7 to the
icon (16). Hover `L.colHead` with a `fieldEdge` edge. Primary `L.deep` and `L.onDeep`, hover
`L.deepHover`. Quiet has no edge and hovers `L.track`. Disabled is 45% opacity. Segmented: a
`L.sectionBand` tray, radius 10, padding 3, cells 32 high; pressed is `L.deep`.

**Pills.** Radius 999, padding 2 10, `F.body` 12/600. Gets there: `L.accentBg`, 1px
`L.accentEdge`, `accentDeep`, a 13 check. Short: `L.flagBg`, 1px `L.flagEdge`, `flagDeep`.

**Notes.** Moved: `L.accentBg`, 1px `L.accentEdge`, radius 10, padding 8 12, `accentDeep`,
Undo 30 high. What if: `L.flagBg`, 1px `L.flagEdge`, radius 12, padding 14 16.

**Sum tiles (step 1).** Radius 12, padding 10 10 12 14, figure `F.num` 25, bar 6 high on
`alpha(L.deep, .10)`.

**Members bar (step 2).** 30 high, 2px gaps, outer corners 8, inner 3, figures `F.num` 13/600.
Hatch: lines of `alpha(flagDeep, .32)`, 2 wide every 8, at 135 degrees, over `shortHatch`, with
an inset 1px `L.flagRing`.

**Chart.** Plot 240 high. Lines 2px. End dots 10 with a 2px paper ring. Handles 18 and 13 with
a 2px paper ring and a soft shadow, `cursor: grab`, `touch-action: none`. Range band
`L.accent` at 11%. Ghost lines 1.5px, dashed 5 4, 60%. Target 2px dashed `L.deep`.

**Plan card.** 1px `L.ruleInner`, radius 12; picked adds a 1px `L.deep` ring. Header strip in the
plan's tint, padding 10 14, a 10 dot. Take `F.num` 23.

**Step strip.** `L.card`, a 1px `L.ruleInner` rule under it, padding 8 18, gap 8 16, `z-index`
above the steps. Step links 32 high and fully round, holding a 24 round number drawn as in the
rail; the current link's name is `F.body` 13/600 in `L.deep`. Chips 28 high, 12/600, an 8 dot.
"{owner}'s share" 12 in `L.body`, the figure `F.num` 17/600 in `L.deep`, the pill as below. The
save word 13/600 in `L.accentInk` behind a 16 check; Undo 28 high.

**Table.** First column 212. Month columns at least 64, folded and last columns at least 88.
Figures `F.num` 12 tabular. Group and band rows 38 high, child rows 34. Group chip 20 round.
Child indent 34 and a guide `inset 3px 0 0`. Data bar from 7 below the top to 7 above the
bottom, corners 3 on its left. The last column is `alpha(L.deep, .045)` over the row
(`alpha(L.paper, .10)` on the dark row). Selected cell: an inset 2px ring. Explanation row:
`L.accentBg`, top rule `L.accentEdge`, padding 12 16, at most 820 wide.

**Dollar bar.** 46 high, 2px gaps, radius 5, name 11.5 over money `F.num` 13/600.

**Lock.** Option: radius 12, padding 12 14, an 18 radio ring with a 9 dot. Confirmation: 1px
`L.deep`, `L.totalBand`, radius 12, padding 14 16. The lock button is 40 high.

### 9.3 Where the prototype is a stand-in

It is a picture that happens to work. Do not port its logic.

1. **It computes the plan in the browser** (`compute`, `need`, the split, the totals).
   Production reads every figure from the server (§7.2).
2. **Its numbers are invented.** Club, 60 members at $20,000, five cost lines.
3. **The "normal month" chips toggle but nothing recomputes.** Production saves `lookback`
   and re-reads.
4. **A line switched to "A new member" divides by a made-up two joins a month.** Production
   sends `{ bucket, amount: null }` and shows the server's amount.
5. **A dragged dot moves its line live.** Production draws dashed segments until the save
   returns (§6.3).
6. **What if runs locally.** Production calls the preview (§7.3).
7. **The current step follows the pointer.** Production follows the scroll (§5.2).
8. **The Year preset is one total column.** Production shows each calendar year, then the
   total.
9. **Stamps read "Set by you, just now".** Production prints `stampOf(stamp)`.
10. **It allows six milestones and offers 2027 and 2028.** Production keeps twelve and today's
    `months` list.

### 9.4 What the prototype does not draw (keep or build)

- More than one plan company: the chips in the dark bar, as today.
- The period's Reset and the lookback's Reset and stamp.
- `today_view.left_out`, `history.missing`, the QuickBooks footnote's three forms.
- A line with a `flag` (gold row, its sentence) or `uncertain`.
- A partner whose share with the owner's passes 100% (the gold note).
- Loss states: step 1's "What's left" in red with "loss", a plan with no profit on the dollar
  bar, red bar tops over the months.
- Reading only (§5.5).
- Loading and failure: `StatePanel`, as today. A failed re-read after a save must not lose the
  what-moved line.
- The "Plan vs actual" button in step 6's header.

### 9.5 Visual check (Phase 9)

For each step, with the prototype beside the app on the sample tenant:

1. Do the same things line up? Every field in step 5 on one left and one right edge.
2. Squint. Is the plan picked the only strong colour apart from the dark bands?
3. In greyscale, can each segment of the two bars still be told apart with its label?
4. Tab through. Does every control show a focus ring, in an order that follows the page?
5. Is any text lighter than `L.bodyDim`?
6. With the window 1440 wide, do twelve months and the year fit? With it 1280 wide, does the
   table scroll inside its box with the first column held, and does the page itself never
   scroll sideways?
7. Does the step strip stay on one row at 1280 and at 1440, and does a jump land a step's
   header clear of it?

---

## 10. Phases

Every frontend phase builds to §9 and the prototype. Phase 9 checks it.

### Phase 0: Groundwork

§8.5 (move the code into `plan/` with no behaviour change), §9.1 (the new tokens), §8.2, and an
empty `controls.jsx`.

**Done when:**
- `npm --prefix frontend run build:dashboard` passes and `cd backend && pytest
  tests/test_books_cleanup_plan.py` passes.
- Plan and Plan vs actual look and behave as before (screenshots of each with the window 1440
  wide, before and after).
- `CleanupPlan.jsx` is a re-export under 12 lines and `CleanupTrack.jsx` still imports `Stat`
  from it.
- Check C1 returns 0.

### Phase 1: Shell, rail and step strip

§4, §5.1, §5.2 (the save card shows `SaveLine`'s state for now), §5.4, the contrast rule of
§9.1, §8.3. "Show by" moves from the Controls strip into step 4's toolbar, still driving the
three grains as today.

**Done when:**
- The six steps carry their numbers, titles and hints from §5.4, in order.
- With the window 1680 wide the rail shows, and stays in view from step 1 to step 6. With it
  1440 and 1280 wide the step strip shows instead, on one row, and stays in view (three
  screenshots down the page at each width). The two never show together.
- A link in the rail or the step strip scrolls to its step, lands the step's header clear of
  the strip, and marks it current; scrolling marks the step in view.
- The rail's dark card shows the picked plan's take, meter, percent of target and pill. The
  step strip shows the take and the pill. Changing the plan in either changes step 4's table.
- The Controls strip has no "Show by" and no save line.
- Check C9 passes: the switch is a container query, not a window breakpoint.
- Check C4 returns 0, and no sentence prints a fraction of a person.

### Phase 2: Inputs on one grid, and Lock

§8.1, §6.5, §6.6, §5.5, and step 2's two fields as `Field`.

**Done when:**
- In step 5 every field is 150 wide with its left and right edges on two vertical lines
  (screenshot with guides), and `$` and `%` are inside the boxes.
- The target and the share are typed in step 2 only; step 5 shows them as text with a Change
  link that lands on step 2.
- The two flag settings are the last block, under their sentence.
- Lines sit under "Money in" and "Money out"; a line with a `flag` is still gold and says why.
- The lock button asks before it locks and names the plan, the months, the lines and the
  take; "Not yet" changes nothing; "Clear the budget" asks too.
- Signed in as someone who is not an owner or admin: values are text, and there is no Reset,
  Add, Remove or lock control.
- Check C3 matches only `plan/controls.jsx`.

### Phase 3: The table

§6.4 without the dollar bar and the bars over the months, `columns.js`, and from §7.2:
`line_totals`, `over_short`.

**Done when:**
- Members, Revenue and Costs fold, and a folded group shows its figure in every column. "Close
  all groups" leaves seven rows.
- Each quarter folds into one column whose figures equal `grains.quarter` in the network tab.
  Months, Quarters and Year set them all.
- The page opens on all twelve months. With the window 1440 wide and the side nav open they
  fit with the year, and nothing scrolls sideways. With it 1280 wide the table scrolls inside
  its box with the first column held, the Quarters preset fits, and the page itself does not
  scroll sideways.
- The bands, the dark share row, the guides and the gold and green Over or short cells match
  the prototype.
- A line's name lands on its row in step 5 and that row flashes once.
- Check C2 returns 0. `node --test src/cleanup/plan/columns.test.js` passes. The new pytest
  cases pass.

### Phase 4: Explain any number

§6.7, `words.js`.

**Done when:**
- Pressing any figure in the table opens exactly one explanation under its row; pressing it
  again, Escape, the close button or folding a column shuts it.
- Its button, where there is one, lands on the right setting and flashes it.
- Each of step 1's six figures opens its sentence.
- `node --test src/cleanup/plan/words.test.js` covers every row kind for a month and a total.
- No sentence prints a figure that is not in the payload (read `words.js` against §6.7).

### Phase 5: What moved, and Undo

§5.3, `usePlanSaver.js`, `moved.js`, §7.1.

**Done when:**
- Changing the price in step 5 shows, under that row and in the rail, "Saved.", what moved,
  and Undo. In the laptop layout the step strip shows "Saved" and Undo.
- Undo puts the value back. A setting that was at its start reads "Starts from..." again, not
  "Set by...".
- A refused value (a share of 150) shows the server's sentence under the row in gold and the
  field returns to what was saved.
- The two flag settings say they did not move the plans.
- `node --test src/cleanup/plan/moved.test.js` and the `was` pytest case pass.

### Phase 6: The pictures

§6.1's sum tiles, §6.2's members bar and tinted facts, §6.4's dollar bar and bars over the
months, §6.5's share bars. From §7.2: `split`, `share_today`, `floor.bar`,
`floor.short_at_floor`, `partner.with_owner`, `pct_of_target`.

**Done when:**
- Step 1 reads as a sum with its two bars on one scale.
- The members bar's segments and legend match `floor.bar`; with a target low enough that the
  Floor plan passes it, "to spare" replaces "still to find".
- The dollar bar's three cents add to 100 and match `split`; on a plan made to lose money
  (raise a cost) it shows the loss sentence and no split.
- The year column's data bars and step 5's share bars show the largest lines at a glance.
- A greyscale screenshot of steps 2 and 4 still reads.
- The floor's shortfall and the partner's total are no longer computed in the browser.

### Phase 7: The chart

§6.3 except What if: the share measure (`take_to_date`), the range band, the dots, the cards,
Side by side.

**Done when:**
- Dragging the Goal plan's last dot to 130 sends one PUT on release (network tab), the line
  moves when it returns, and step 3 says what moved with Undo.
- A dot cannot be dropped on another milestone's month, or outside the period.
- With a dot focused, the arrow keys move it and one save follows 800 ms after the last key.
- The share measure shows the dashed target and each plan's take adding up to its total.
- Side by side shows the six rows with each difference from Floor.
- Someone who cannot decide sees markers, not buttons.

### Phase 8: What if

§6.3's What if, `WhatIf.jsx`, §7.3.

**Done when:**
- Opening it switches the chart to the share measure and hides the cards.
- Moving a slider calls the preview, never more than one request in flight, and the saved
  lines stay on the chart, dashed.
- While sliding, `GET /cleanup` shows the same `version` (nothing was written).
- "Keep these numbers" sends one PUT with only the changed paths; one Undo reverts all of it.
  Close throws the trial away.
- The preview's pytest cases pass.

### Phase 9: Look at it

Screenshots of all six steps on the sample tenant with the window 1680, 1440 and 1280 wide,
attached to §13, plus: What if open, a number explained, a quarter folded, all groups closed,
the lock confirmation, reading only. Run §9.5 on each. A keyboard-only pass from the period control to
the lock button. Update `BOOKS-CLEANUP.md` (§7.4). Fix what the screenshots show before calling
the work done.

---

## 11. Decisions made with Connor, and for him (change any of them)

**D1. Desktop and laptop only.** Connor's call. Nothing new is designed for a phone or a
tablet. Below a 1280 window the step strip wraps to two rows and the wide grids scroll inside
their own boxes, which keeps the page readable and no more.

**D2. One page, six numbered steps.** Connor's call. No wizard.

**D3. The table opens on all twelve months.** Connor's call.

**D4. The table is read only.** Connor's call. A line's name jumps to its setting.

**D5. Save at once, say what moved, offer Undo.** Connor's call.

**D6. All four interactions:** drag, explain, side by side, What if. Connor's call.

**D7. The target and the share are typed in step 2 only.** One place per number.

**D8. The two flag settings close step 5,** marked as not changing the plan.

**D9. Whole people in sentences,** one decimal in the table.

**D10. Short of the target is gold, not red.** It matches the "Short" pill. Red is a loss.

**D11. Step 1 shows Money in as its own figure.** It was small print under Profit.

**D12. The row reads "{owner}'s share" with "{pct} of the profit" beside it.**

**D13. Plans keep `series1` to `series3`; kinds of money are tones.** The new tokens are in
§9.1. No new hue was added to the palette.

**D14. This page's controls are 36 high and live in `plan/controls.jsx`.** `kit.jsx` is not
changed, so no other tab moves.

**D15. Undo goes back one change.** The audit log already keeps the rest.

**D16. Anyone who can read the plan can use What if.** Only owners and admins can keep it.

**D17. The Plan has its own `icons.jsx`,** drawn to the intranet's recipe.

**D18. Every figure this design adds is computed on the server** (§7.2).

**D19. Sample data only in this repository.** The prototype, the examples and the screenshots
for §13 use the sample tenant.

**D20. The Year preset shows each calendar year, then the total.**

**D21. On a laptop the rail becomes a strip.** The app's nav and padding leave this page 1,136
at a 1440 window (§4.1). A 220 rail would leave the table about 860, and Connor chose twelve
months on screen (D3). So the rail shows only where the table still fits beside it, from a
1680 window up, and a one-row strip holds the same three things at every width below that.

---

## 12. Only Connor can answer

1. **The repository is public.** D19 keeps real figures out of this work. Is that the rule for
   the screenshots attached to other specs too?
2. **Is one step of Undo enough,** or should the page list the last few changes with a way
   back for each?
3. **Should someone who can only read the plan be able to try What if?** D16 says yes.
4. **"Money in", "money out", "what's left"** beside Revenue, Costs and Profit: are those the
   words?
5. **Should the other Cleanup tabs take these controls** (36 high, units inside the box, the
   icons) once this ships? Not in this guide.
6. **A history of locked budgets.** The server keeps the last five; the page still shows only
   the current one. Worth a list in step 6?
7. **The rail on a laptop.** D21 trades the side rail for a strip below a 1680 window so the
   twelve months fit. If the rail matters more to you, the table can open on quarters at those
   widths instead. Which?

---

## 13. Build record

Fill per phase: commit, what changed, the gate as measured, screenshots, anything corrected
while building.

### Phase 0

- **Commit:** the squash of PR #58 on `main`.
- **What changed:** `CleanupPlan.jsx` is now a 3 line re-export of `plan/index.jsx` (the default, `Stat`,
  `MonthSelect`, `addMonths`, `monthRange`, `stampOf`). The page's code moved as it was into `plan/`: `index.jsx`,
  `Today.jsx`, `Need.jsx`, `Plans.jsx`, `PlanChart.jsx`, `ByLine.jsx`, `Assumptions.jsx`, `Lock.jsx`. `plan/icons.jsx`
  holds the 29 icons of §8.2. `plan/controls.jsx` is empty. `theme.js` `LEDGER` has the 32 new tokens of §9.1, one
  comment each.
- **Gate, as measured:**
  - `npm --prefix frontend run build:dashboard`: passes. `pytest tests/test_books_cleanup_plan.py`: 26 passed.
  - Plan and Plan vs actual at a 1440 window, before and after, on the invented Club workspace: the two pairs of
    screenshots are identical pixel for pixel (compared with an image difference, no differing pixel).
  - `CleanupPlan.jsx` is 3 lines; `CleanupTrack.jsx` still imports `Stat` from it.
  - C1 returns 0.
- **Screenshots:** `docs/books-cleanup-plan-shots/phase0-before-plan-1440.png`, `phase0-after-plan-1440.png`,
  `phase0-before-track-1440.png`, `phase0-after-track-1440.png`.
- **Decided while building:**
  - Two small files §8.5 does not list hold what the steps share until Phase 2 moves it into `controls.jsx`:
    `plan/format.js` (`num`, `dec1`, `pct`, the month helpers, `stampOf`, the plan colours) and `plan/parts.jsx`
    (`Stat`, `MonthSelect`, `TextField`). Principle 5 (one place) decided it: seven step files would otherwise each
    carry a copy.
  - Icons use the prototype's 1.7 stroke, not the intranet's 1.6 (principle 10: the prototype is the look).
  - Screenshots for this record live in `docs/books-cleanup-plan-shots/`, as palette PNGs to keep the repository
    small. They are taken on a local workspace built from the test suite's invented file (Club, 60 members at
    $20,000, five cost lines), never on a real tenant (D19).
  - The kickoff asks for one branch per phase. The build session may push to one branch only, so each phase reuses
    that branch name, restarted from the latest `main` after the previous squash merge. One PR per phase is kept.

### Phase 1

- **Commit:** the squash of PR #59 on `main`.
- **What changed:** `plan/index.jsx` is the shell: the dark bar, the period strip with a calendar icon, the step
  strip, then the rail beside the six steps. `plan/useRail.js` feeds `Rail.jsx` and `StepStrip.jsx`.
  `plan/controls.jsx` now holds `PLAN_CSS` and the page's controls (`Btn`, `IconBtn`, `Segs`, `PlanChip`,
  `StatePill`, `Field`, `TextField`, `Select`, `MonthSelect`, `MovedNote`, `PlanStep`, `NextLink`). Each of the six
  sections is a `PlanStep` with its number, title and hint from §5.4 and its Next link. "Show by" left the period
  strip for step 4's toolbar ("Show": Months, Quarters, Year) and still drives the three grains. The save line left
  the period strip for the rail's save card and the strip's one word. No text on the page is lighter than
  `L.bodyDim`.
- **Gate, as measured** (headless Chromium, the invented Club workspace, side nav open):
  - The six steps carry §5.4's numbers, titles and hints, in order.
  - Window 1680: the rail shows, the strip does not, and the rail's top stays at 14 at three scroll positions down
    the page. Windows 1440 and 1280: the strip shows, the rail does not, the strip is 49 high on one row and its
    top stays at 0 at three scroll positions. At none of the three does the page scroll sideways.
  - A link to step 4 in the rail or the strip lands the step's top at 14 (rail) or 66 (strip, which is 49 high) and
    marks it `aria-current="step"`; scrolling step 2 into view marks step 2.
  - The rail's dark card shows the take, the meter, "76% of the $1,000,000 target" and "Short $236,800". The strip
    shows the take and the pill. Picking Goal in either retitles step 4 "The Goal plan, line by line" and changes
    its table.
  - The period strip has no "Show by" and no save line.
  - C9: `@container plan` finds the four rules of §4.1 in `controls.jsx`; the `@media ... width` grep finds
    nothing. C4: 0. C1: 0. C5: 0. C6: 0.
  - `build:dashboard` passes; `pytest tests/test_books_cleanup_plan.py`: 27 passed.
- **Screenshots:** `docs/books-cleanup-plan-shots/phase1-{1680,1440,1280}-scroll{1,2,3}.png` (three down the page at
  each width).
- **Decided while building:**
  - **`pct_of_target` came forward from Phase 6.** This phase's gate asks the rail for "76% of the target", and
    principle 1 says a printed figure comes from a payload. So the one field was added to `summarize` now, with a
    hand-worked test, instead of dividing in the browser until Phase 6. The rail hides the meter and its line when
    the field is absent (a browser tab still open against an older server).
  - **`Stat` took the contrast rule too.** It lives in `plan/` and check C4 covers the folder, so its label and
    sub-line are `L.bodyDim`. Plan vs actual borrows `Stat`, so its five tiles read slightly darker. Nothing else
    on that tab moved.
  - **Whole people (§8.3).** The summary table's "New members" is a whole number until Phase 7 replaces the table.
    A line's "today's pace over 2.0 new members a month" reads "over about 2 new members a month", or "with fewer
    than one new member a month" when the records show less than one.
  - **The step strip's "Gets there" pill carries the check** (§9.2), which the prototype draws only in the rail.
  - `StatePanel` is kept as it is for loading and failure (§9.4).

### Phase 2

- **Commit:** the squash of PR #60 on `main`.
- **What changed:** `plan/controls.jsx` gained what §8.1 lists and the steps still lacked (`Check`, `Range`, `Say`,
  `Sub`, read-only forms of `Field`, `TextField`, `Select` and `MonthSelect`). `plan/Assumptions.jsx` is rebuilt as
  §6.5's five blocks: the basics on the settings grid, the three cards and the lines grid under "Money in" and
  "Money out", the two cost lists on their grids, and the two flag settings last under their sentence.
  `plan/Lock.jsx` is rebuilt as §6.6: the state note, three option buttons, the name field, the 40 high button, the
  confirmation in place for locking and for clearing, and the three facts. Step 2's two fields and step 3's
  milestone fields are `Field`s. No file under `plan/` other than `controls.jsx` draws a `button`, `select` or
  `input`.
- **Gate, as measured** (headless Chromium, the invented Club workspace, window 1440, side nav open):
  - Step 5: the five settings fields (price, renew, refunds, and the two flag settings) all run from x 650 to 800,
    150 wide. The six line amounts all run from x 945 to 1095, 150 wide. The amount in each cost list is 150 wide.
    `$` and `%` sit inside the boxes. `phase2-1440-step5-guides.png` draws the guides.
  - The target and the share are fields in step 2 only. Step 5 prints them as text with "Set in step 2" and a
    Change link, which lands step 2's top at 66 (under the 49 high strip).
  - The two flag settings are the last block, under "These two do not change the plan...".
  - Lines sit under "Money in" and "Money out". A line with a `flag` keeps its gold ground and prints the sentence.
  - "Lock the Floor plan" opens, in place: "Lock the Floor plan as the budget? The Floor plan as it stands now: 12
    months, 7 lines, Owner's share $763,200." with "Yes, lock it" and "Not yet". "Not yet" leaves "No budget is
    locked yet". After locking, "Clear the budget" asks "Clear the budget?" with "Yes, clear it" and "Not yet".
  - Signed in as a reader: 0 inputs, 0 selects, and no button that says Reset, Add, Remove, Undo, Lock or Clear the
    budget anywhere on the page. The closing note of §5.5 shows.
  - C3 lists only `plan/controls.jsx`. C1: 0. C4: 0. C5: 0. C6: 0. C9: four rules, and no width media query.
  - `build:dashboard` passes; `pytest tests/test_books_cleanup_plan.py`: 27 passed.
- **Screenshots:** `docs/books-cleanup-plan-shots/phase2-{1680,1440,1280}-step{2,5,6}.png`,
  `phase2-1440-step5-guides.png`, `phase2-1440-lock-asks.png`, `phase2-1440-clear-asks.png`,
  `phase2-1440-step{5,6}-readonly.png`.
- **Decided while building:**
  - **Two pairs of guides, not one.** §6.5 puts the settings on one grid and the lines "on their own grid", and
    the prototype draws them so. The gate's two vertical lines are read per grid: one pair for the settings and
    the flag settings, one pair for the line amounts. The cost lists are their own grids too, as in the prototype
    (`22px minmax(140px, 1.2fr) minmax(170px, 1fr) 150px ...`), so their amount is 150 wide but starts where its
    own columns put it. The "from how many members" count is 84 wide, the prototype's width, since it is a count
    and not a sum of money.
  - **Reading only.** A value prints as text in the field's place, a line's choice prints as its one word ("Fixed",
    "A member", "A new member") instead of a greyed control, and the cost lists print their rows without the
    tick, the remove button or the Add button. Step 6 keeps the state note and the three facts and drops the rest.
  - **"Clear the budget" asks with** "Clear the budget? Plan vs actual goes back to showing only what was earned
    and spent. The budget locked now is kept." §6.6 says it asks the same way but gives no words; these say what
    happens in the page's own terms, and "is kept" is true because the server keeps every lock.
  - **Step 3's milestone fields became `Field`s now**, not in Phase 7, because C3 has to hold from this phase on.
    Their layout is still the old one until the chart phase.
  - **A line's sub-line and share bar wait for Phase 6.** "{share_today}% of today's costs" and the thin bar need
    `share_today` from §7.2, which arrives with the pictures. The row is wired to draw them when the field is
    there, and draws nothing until then, so no share is worked out in the browser.
  - **The messages under a row** ("Saved", what moved, Undo) are wired as an optional slot and stay empty until
    Phase 5 builds `usePlanSaver.js`. Saving still shows in the rail and the strip as in Phase 1.

### Phase 3

- **Commit:** the squash of PR #61 on `main`.
- **What changed:** `plan/columns.js` (pure, with `columns.test.js`) says which columns the table shows, the quarter
  buttons above them and the grid they sit on. `plan/ByLine.jsx` is rebuilt as §6.4's table: a toolbar ("Show":
  Months, Quarters, Year; "Close all groups"), a row of quarter buttons, three groups that fold (Members, Revenue,
  Costs), child rows with a guide and a link to their setting, the Profit band, the dark share row, Target, and
  Over or short with its tinted cells. The first column is 212 and held. Backend, additive, in
  `cleanup_plan.py`: `plans[].line_totals`, `over_short` on every grain row and in `totals`, and
  `floor.short_at_floor`. The dollar bar and the bars over the months wait for Phase 6, as §10 says.
- **Gate, as measured** (headless Chromium, the invented Club workspace, side nav open):
  - Members, Revenue and Costs fold. "Close all groups" leaves seven rows (Members, Revenue, Costs, Profit, the
    share, Target, Over or short) and each folded group still prints its figure in every column (Costs: $44,000 a
    month, $528,000 the year).
  - Quarters: the columns are "Jan – Mar | Apr – Jun | Jul – Sep | Oct – Dec | The year". Revenue, a cost line and
    Over or short were read off the screen and equal `grains.quarter.rows[].revenue`, `grains.quarter.lines[...]`
    with `line_totals[...]`, and `over_short` in the response to `GET /cleanup/plan`. Opening Q2 alone gives
    "Jan – Mar | Apr | May | Jun | Jul – Sep | Oct – Dec | The year" with no preset pressed. Months, Quarters and
    Year each set every quarter and show pressed.
  - The page opens on twelve months and the year. Window 1440: the table's box is 1,096 wide, the table needs
    1,068, nothing scrolls sideways. Window 1280: the box is 936, the table scrolls inside it with the first column
    held at the box's left edge, the Quarters preset fits without scrolling, and the page does not scroll sideways.
    Window 1680 (rail showing): fits.
  - Bands, the dark share row, the guides and the gold Over or short cells were compared side by side with the
    prototype's step 4 at the same width (`phase3-1440-months.png`).
  - "Staff and contractors" in the table lands its row in step 5 at the top of the page (66 under the strip, 14
    beside the rail) and the row carries the flash class. "Membership dues" lands on "What a member pays a year".
  - C2: 0. `node --test src/cleanup/plan/columns.test.js`: 9 pass. `pytest tests/test_books_cleanup_plan.py`: 29
    passed (two new cases). C1, C4, C5, C6: 0. C3 lists only `controls.jsx`. C9 holds. `build:dashboard` passes.
- **Screenshots:** `docs/books-cleanup-plan-shots/phase3-{1680,1440,1280}-{months,quarters,groups-closed}.png`.
- **Decided while building:**
  - **The Year preset** first shipped showing the last column alone when the period sits in one calendar year, as
    the prototype does. That went against D20 ("each calendar year, then the total") and was put right in Phase 4:
    Year now shows "2027" and then "The year".
  - **`floor.short_at_floor` came forward from Phase 6**, with a hand-worked test, because C2 has to return 0 in
    this phase and step 2 was still subtracting the floor's take from the target. Step 2 now prints the server's
    figure. The rest of step 2's pictures still wait for Phase 6.
  - **`over_short` is worked from the unrounded take and target** and then rounded, so a quarter's figure is its
    months' figure and not the difference of two rounded sums.
  - **A cost line that exists only because a cost was added in step 5** has no row under "How each line grows", so
    its name in the table lands on the list that holds it ("Costs that start as members grow" or "One-time
    costs").
  - **The two member rows link to "Members who renew"** (`a-renew_pct`), the row id this build gave that setting
    in Phase 2 (the prototype calls it `a-renew`).
  - **Figures are not buttons yet.** §6.4 says every figure is a button; that is Phase 4's explanation. Until
    then a figure is text and the header's "Click any number..." sentence runs one phase ahead of the page.
  - **A folded quarter's header joins its months as `span_label` does** ("Jan – Mar"), built from the month keys.
    Over or short prints "$0" within fifty cents of the target and keeps its sign otherwise.

### Phase 4

- **Commit:** the squash of PR #62 on `main`.
- **What changed:** `plan/words.js` (pure, with `words.test.js`) holds §6.7's sentences for the table and for step
  1. Every figure in step 4's table is a `Figure` button (in `controls.jsx`); pressing one rings the cell and opens
  one explanation under its row, held to the left edge, with a button to the setting behind it and a close button.
  `plan/Today.jsx` is §6.1: two "who" blocks, then a normal month as a sum in four tiles with the operators
  between them, each of the six figures with a round "?" that opens its sentence. Step 2's two fields carry ids so
  the table's buttons can flash them.
- **Gate, as measured** (headless Chromium, the invented Club workspace, at windows 1680, 1440 and 1280):
  - Pressing a figure opens exactly one explanation (one `role="status"` in the table) and sets `aria-expanded` on
    the cell. Pressing another figure moves it; still one. Pressing the same figure again: none. Escape: none. The
    close button: none. Folding a quarter: none. Folding a group: none. Picking another plan: none.
  - Buttons: "Change this line" lands on the line's row in step 5 and flashes it; "Change how many renew" on
    "Members who renew"; "Change what a member pays" on the price; "Change Owner's share (step 2)" and "Change the
    target (step 2)" land on step 2 and flash the field; "Change the milestones (step 3)" lands on step 3. Each
    lands clear of the strip (66) or beside the rail (14).
  - Step 1 has six "?" buttons and each opens its sentence (read back from the page and matched to §6.7).
  - Hovering a figure in the dark share row leaves the cell dark (`rgba(255, 255, 255, 0.14)` over `L.deep`).
  - `node --test src/cleanup/plan/words.test.js`: every row kind for a month and for a total, plus a quarter and a
    year for some; 22 node tests pass in all. `pytest tests/test_books_cleanup_plan.py`: 29 passed. C1, C2, C4, C5,
    C6: 0. C3 lists only `controls.jsx`. C9 holds. `build:dashboard` passes.
  - `words.js` was read against §6.7: each figure in a sentence is a payload field passed through a formatter.
    The two that are not a single field are the ones §6.7 itself writes: "{100 less renew}%" beside the renewal
    rate, and the count of months in a column.
- **Screenshots:** `docs/books-cleanup-plan-shots/phase4-{1680,1440,1280}-{step1,step1-explained,explain,explain-dark-row}.png`.
- **Decided while building:**
  - **The Year preset now follows D20:** each calendar year, then the total ("2027 | The year"). Phase 3 had shown
    the last column alone for a one-year period. A year column's explanation says "The 12 months of 2027, added
    up."
  - **Step 1 was drawn in full now, not in Phase 6.** This phase's gate needs six figures with a "?" each, and the
    old five tiles had no Money in. So §6.1's blocks, tiles, operators and the two bars are in. The bars are
    geometry from two payload figures (each over the larger). Phase 6 has nothing left to do in step 1.
  - **Whole people (D9) in the explanations too.** "About 31 people to sign", "about 1 person", "fewer than one
    person", "no one". The one place a decimal stays is a sum that multiplies by the table's own figure ("$100 for
    each new member × 1.5 new members"), where a whole number would make the sum look wrong.
  - **The new-members sentence** reads "...enough to move the count from 60 to 90 and to replace about 1 person who
    will not renew." so it stays grammatical for one or many. A month where the count comes down, which §6.7 does
    not cover, reads "No one to sign. The count comes down from 90 to 88, and about 2 people will not renew."
  - **"Plus {money} from a cost you added for this month"** quotes the added cost's own amount from `steps` or
    `once` (a payload field), not the line's figure less its amount. A line that grows by new member is worked on
    the server from an unrounded count, so subtracting in the browser could be a few dollars off. Two added costs
    read "Plus $6,000 and $1,500 from costs you added for this month."
  - **A cost line that only an added cost uses** (§6.7 has no row for it) says "This line holds only the costs you
    added in step 5." and its button, "Change the costs you added", lands on the list that holds it.
  - **The step 2 buttons carry "(step 2)" and the milestones one "(step 3)"** as §6.7's table writes them, since
    they leave the step the reader is in. The prototype leaves the step out.
  - **The second sentence about the price** ("The books show less because...") shows only when the books do show
    less than the records.

### Phase 5

- **Commit:** the squash of PR #63 on `main`.
- **What changed:** `plan/usePlanSaver.js` replaces `useSaver` on this page: it keeps each plan's server totals
  before a save, keeps `was` from the response, and when the next payload lands says what moved.
  `plan/moved.js` (pure, with `moved.test.js`) writes §5.3's sentence. The answer shows as a green note under the
  row that was changed (or at the top of its step, or under the period strip), in the rail's save card and as one
  word in the step strip, each with Undo. A refused save shows the server's sentence in gold in the same place.
  Backend, additive: `PUT /cleanup/inputs` returns `"was"`, what each path held before, in the order of `changes`.
- **Gate, as measured** (headless Chromium, the invented Club workspace, at windows 1680, 1440 and 1280):
  - Price from $20,000 to $21,000 in step 5: under the row, "Saved. Owner's share on the Floor plan: +$54,000. It
    is short $182,800." and Undo. The rail (1680): "Saved just now", the same sentence, Undo. The strip (1440,
    1280): "Saved" and Undo. These are the figures §5.3 gives for this change.
  - Undo: the field reads 20,000 again, the row reads "Starts from what the 60 members on record pay a year, on
    average" (not "Set by..."), the note reads "Put back the way it was." and no Undo is left on the page.
  - A share of 150 in step 2: "Not saved. A percentage from 0 to 100." in gold at the top of step 2, the strip
    reads "Not saved", and the field shows 60 again.
  - A flag setting: "Saved. This only changes what Plan vs actual flags. The plans did not move."
  - Also tried, each with its Undo: a line's amount (the note sits under that line's row), the target alone ("The
    Floor plan now gets there."), a new milestone, a new one-time cost, and the period ("The plan now runs Jan –
    Jun 2027.").
  - `node --test src/cleanup/plan/moved.test.js`: the four branches, a note passed in, a target change alone; 32
    node tests pass in all. `pytest tests/test_books_cleanup_plan.py`: 30 passed, with the `was` case. C1, C2, C4,
    C5, C6: 0. C3 lists only `controls.jsx`. C9 holds. `build:dashboard` passes.
- **Screenshots:** `docs/books-cleanup-plan-shots/phase5-{1680,1440,1280}-price-saved.png`,
  `phase5-1680-rail.png`, `phase5-{1440,1280}-strip.png`, `phase5-{1680,1440,1280}-refused.png`.
- **Decided while building:**
  - **`was` for a plan path is the saved value alone.** `merged_inputs` lays the saved plan over whatever the file
    carries, so the audit row keeps reading the merged value as before, and `was` reads the raw saved one. A plan
    setting nobody had saved comes back `None`, and Undo returns it to "Starts from...". For every other path
    `was` is what the audit row already calls `from`.
  - **"Saved." shows as soon as the PUT answers**, with Undo. The sentence fills in when the re-read lands. If the
    re-read fails, the note still says the change was saved and still offers Undo, instead of saying nothing.
  - **The months picked in step 1 answer at the top of step 1** (`where: "s1"`), which §5.3's list of places does
    not name. The period answers under the period strip (`top`).
  - **A milestone change answers at the top of step 3**, about the plan whose milestones moved (`planKey`), not
    the plan picked in the rail.
  - **Someone who only reads never sees Undo** (§5.5); they cannot save, so there is nothing to undo.
  - **An Undo is a save**, so the setting it restores to an earlier typed value is stamped by whoever pressed Undo.
    Restoring to "never saved" clears the stamp.

### Phase 6

- **Commit:** the squash of PR #64 on `main`.
- **What changed:** Step 2 (`plan/Need.jsx`) is §6.2: the answer as a band with the member count large, the
  members bar from `floor.bar` with its marker and legend, three tinted facts, and the partner note with an info
  icon. Step 4 gains `plan/DollarBar.jsx` ("Where each dollar goes", from `plans[].split`) and the bars over the
  months. Step 5's lines print "{share_today}% of today's costs" with a thin share bar under today's amount.
  Backend, additive, in `cleanup_plan.py`: `plans[].split`, `lines[].share_today`, `floor.bar` and
  `partner.with_owner` (`floor.short_at_floor` and `pct_of_target` came in Phases 3 and 1). Step 1's sum tiles were
  drawn in Phase 4.
- **Gate, as measured** (headless Chromium, the invented Club workspace, at windows 1680, 1440 and 1280):
  - Step 1 reads as a sum: Money in $100,000, minus Money out $44,000, equals What's left $56,000, then the
    owner's share over a year, with the two bars on one scale (the Money out bar is 44% of the Money in bar).
  - The members bar: `floor.bar` is `{ today: 60, gain: 30, gap: 20, spare: 0 }` and the page draws "60", "+30",
    "20" with the legend "60 members today", "+30 on the Floor plan", "20 still to find", the marker at "It takes
    110". With the target at $600,000 the server sends `{ today: 60, gain: 17, gap: 0, spare: 13 }`, it takes 77,
    and "13 to spare on the Floor plan" replaces "still to find"; the Floor fact reads "That gets Owner to the
    number."
  - The dollar bar: 29¢, 42¢ and 29¢, which add to 100 and equal `split.costs_cents`, `take_cents` and
    `rest_cents`; every part's amount and cents on the page equals `split.parts`. With Staff and contractors
    raised to $150,000 a month: "Costs are $276,000 more than revenue on this plan, so there is no profit to
    share." and the bar holds only cost parts (`split.loss` true, `over` 276000). Undo brings the split back.
  - The year column's data bars and step 5's share bars put Staff and contractors (48% of today's costs) and
    Event costs (32%) ahead at a glance.
  - Greyscale copies of steps 2 and 4 still read: the three segments of the members bar differ in tone and the
    one still to find is hatched; the dollar bar's dark share sits between the lighter costs and rest, and every
    part carries its name or its legend.
  - The floor's shortfall and the partner's total come from the server: no `partner.rate +` and no
    `f.target -` left in `plan/`.
  - `pytest tests/test_books_cleanup_plan.py`: 33 passed (three new cases: the cents add to 100, a losing plan
    has `loss` and no take part, `bar` with spare and no gap, and each cost line's share). 32 node tests pass.
    C1, C2, C4, C5, C6: 0. C3 lists only `controls.jsx`. C9 holds. `build:dashboard` passes.
- **Screenshots:** `docs/books-cleanup-plan-shots/phase6-{1680,1440,1280}-step{1,2,4,5}.png`,
  `phase6-1440-step2-to-spare.png`, `phase6-1440-step4-loss.png`, `phase6-1440-step{2,4}-greyscale.png`.
- **Decided while building:**
  - **Cents round halves up**, as a browser's rounding does and as the prototype's did. Python's own `round`
    sends 50.5 to 50. When rounding would push the three past 100 (50.5¢ of costs and 49.5¢ of share), the
    share gives up the cent, so the three always add to 100.
  - **A cost part is "at least 2% of the larger of revenue and costs"; smaller lines that cost anything fold into
    one part.** A line that costs nothing over the period is not a part at all.
  - **The server labels the share part "The owner's share"** because `summarize` does not know the owner's name;
    the page prints "{owner}'s share" from `kind: "take"`. The other labels print as sent.
  - **On a plan that loses money a part's cents can pass 100** (a line that costs more than all the revenue). They
    are still that part's whole cents of each revenue dollar, which is the point the red sentence makes.
  - **The Today fact keeps the prototype's sentence** ("What {owner} would take home if nothing changed, at the
    plan's price."), which §6.2 does not list. It is true of `at_today`, which is worked at the plan's price.
  - **"It takes N" hugs the bar's end** when the marker is in the last tenth or the first twelfth, so the label
    never runs off either side.
  - **The bars over the months divide a folded column by its months** (`months` from the grain's row), so a
    quarter's bar is a month's worth and compares with the months beside it.

### Phase 7

- **Commit:** the squash of PR #65 on `main`.
- **What changed:** Step 3 is §6.3 without What if. `plan/PlanChart.jsx` is rebuilt: y labels (46), a 240 high
  plot and end labels (128), the lines as one stretched `svg` and everything else HTML placed by percent, the
  soft band between Floor and Stretch, the Members and "{owner}'s share" measures, the dashed target line, and
  one real button a milestone. `plan/chart.js` (pure, with `chart.test.js`) holds the scale, a dot's limits, the
  pointer snap, the arrow keys and the wording against Floor. `plan/SideBySide.jsx` replaces the summary table.
  `plan/Plans.jsx` is the toolbar, the chart or Side by side, and the three plan cards. `controls.jsx` gains
  `Handle` (the dot's button, so C3 still lists one file). `usePlanSaver` now answers `true` or `false` so the
  chart can let go of a dot whose save was refused. `plan/months.js` holds the month-key helpers so tests can
  read them. Backend, additive: `plans[].grains.month.rows[].take_to_date` in `roll`.
- **Gate, as measured** (headless Chromium, the invented Club workspace, at windows 1680, 1440 and 1280):
  - Dragging the Goal plan's last dot from 120 to 130: no PUT while it is held (the saved line stays at 120, a
    dashed line and the tip "Goal: 130 members by Dec 2027" follow the pointer), one PUT on release holding
    `["plan", company, "plans", "goal"] = { milestones: [90 by 2027-01, 130 by 2027-12] }`. When the payload
    returns the line ends at 130 and step 3 reads "Saved. Owner's share on the Goal plan: +$60,000. New members
    to sign: 80 → 91. It now gets there." with Undo. Pressing the dot picked the Goal plan (its card takes the
    dark edge).
  - Limits: dragged far left the dot stops at Feb 2027, the month after the plan's other milestone (Jan 2027);
    dragged far right it stops at Dec 2027, the period's last month. Escape while holding drops the tip and
    sends nothing. A press with no movement sends nothing.
  - Arrow keys: Up, Up, Up, Left, Down on the focused dot show "Goal: 132 members by Nov 2027"; no PUT 500 ms
    after the last key, one PUT by 1,100 ms, and it is the only one. Focus stays on the dot, whose label now
    reads the new figures. Keys followed by Tab save at once (one PUT on blur).
  - Share measure: a 2px dashed line labelled "Target $1,000,000"; the lines end at $763k, $943k and $1.12M, and
    each plan's last `take_to_date` equals its `totals.take` (763,200, 943,200, 1,123,200). The tooltip reads
    "Floor $445,200 so far". No dots in this measure.
  - Side by side: Members at the end (90, 120 "+30 vs Floor", 150 "+60 vs Floor"), New members to sign (about
    48, about 80 "+32 vs Floor", about 113 "+65 vs Floor"), Revenue ("+$300,000 vs Floor"), Costs ("same as
    Floor"), Profit, Owner's share as the larger band, then "Against the $1,000,000 target" with the three
    pills. Floor reads "the baseline".
  - Someone who only reads: five markers (`span`, 18 and 13 across), no button on the chart, the milestones as
    text, no Add, Remove or Reset.
  - No sideways scroll at any of the three widths.
  - `pytest tests/test_books_cleanup_plan.py`: 34 passed (new: the take added up month by month, worked by hand
    for February and ending on the total). 42 node tests pass (10 new in `chart.test.js`). C1, C2, C4, C5, C6: 0.
    C3 lists only `controls.jsx`. C9 holds. `build:dashboard` passes.
- **Screenshots:** `docs/books-cleanup-plan-shots/phase7-{1680,1440,1280}-step3.png`, `phase7-1440-dragging.png`,
  `phase7-1440-after-drag.png`, `phase7-{1440,1280}-share.png`, `phase7-1440-side.png`,
  `phase7-1440-reader-step3.png`.
- **Decided while building:**
  - **The dashed preview's neighbours.** On the left, the milestone before the dot, or where the saved line
    starts when there is none in the period. On the right, the milestone after it, or level to the period's end
    when the dot is the last milestone, because the last count holds. The arrow keys show the same preview and
    tip, so a keyboard user sees what a pointer user sees.
  - **A dot never moves to today's month or earlier**, the same rule that decides which milestones get a dot.
  - **The scale is frozen only while a pointer holds a dot.** With the arrow keys the scale may grow, so a dot
    walked past the top stays on the plot.
  - **After release the dot waits where it was left** (dashed) until the payload returns. If the save is refused
    it goes back, and the server's sentence shows at the top of step 3.
  - **Counts against Floor compare the whole numbers shown.** "about 80" against "about 48" reads "+32 vs Floor",
    never "+33" from the unrounded figures (D9).
  - **Someone who only reads** gets the hint "Three ways the year could go." and, under the chart, the sentence
    about milestones without "Drag a dot to move a target."
  - **The share scale has smaller steps than the prototype's** ($1,000 up) so a small club's chart still has
    grid lines; the larger steps are the prototype's.
  - **The month select keeps today's options** (this month onward, five years), not the prototype's fixed two
    years; "up to twelve milestones" is today's limit and the server's.
  - **The What if toggle in the header waits for Phase 8**, with the panel it opens.
  - **`plan/parts.jsx` stays**: Plan vs actual still borrows `Stat` from it.

### Phase 8

- **Commit:** the squash of PR #66 on `main`.
- **What changed:** `POST /cleanup/plan/preview` (§7.3) in `routers/books_cleanup.py`: each change is checked by
  `cleanup_plan.validate` as a save checks it, laid over a deep copy of the saved plan settings inside
  `_plan_inputs`, and built with the same extras as `GET /cleanup/plan`, plus `"preview": true`. It writes
  nothing. On the page: `plan/WhatIf.jsx` (the gold panel and the `useWhatIf` hook), `plan/whatif.js` (pure, with
  `whatif.test.js`: what the sliders start from, their ranges, the changes a trial makes, a result's words),
  `previewPlan` in `useCleanup.js`, the What if toggle in step 3's header, and the chart's saved lines drawn
  dashed behind a preview.
- **Gate, as measured** (headless Chromium, the invented Club workspace, at windows 1680, 1440 and 1280):
  - Opening it presses "Owner's share" on the chart, hides the three cards and the five dots, and shows the
    sliders at the saved figures ($20,000 from $10,000 to $35,000 in steps of $250; 80% from 40 to 100; 90
    members from 0 to 200) with "no change" under each result. Keep and "Put them back" are disabled.
  - Sixteen arrow presses on the price slider made one preview request (150 ms after the last). A slower run of
    seven more movements made seven; never more than one in flight at once (counted as requests started less
    requests finished). The three saved lines stay on the chart, dashed "5 4" at 60%, and the previewed lines
    are solid.
  - With $24,000, 74% and 104 members on the Floor plan the results read "Owner's share $1,180,800, +$417,600,
    from $763,200", "New members to sign about 70, +22, from about 48" and "Members it takes to hit the target
    92, −18, from 110", the pill reads "Gets there", and Side by side shows the previewed figures.
  - `GET /cleanup` gave the same `version` before and after sliding, and no PUT was sent.
  - Picking the Goal plan while it is open moves "Members by the end" to 120, that plan's last milestone.
  - A refused preview (forced) shows "That can't be tried. A percentage from 0 to 100." in the panel and
    disables Keep; the next good preview clears it.
  - Close: the panel goes, the cards return, no PUT, the version stands. Reopened, the sliders are at the
    saved figures.
  - "Keep these numbers" with $21,000, 74% and 104: one PUT holding exactly `price`, `renew_pct` and
    `plans/floor`, the panel closes, step 3 reads "Saved. Owner's share on the Floor plan: +$230,400. New
    members to sign: 48 → 70. It is short $6,400." with Undo. One Undo sends one PUT that puts all three back
    (each to unset, since none had been saved before) and the plan reads $763,200 again.
  - Someone who only reads can open it and slide; there is no Keep button, the panel says "Only an owner or
    admin can keep these numbers.", and no PUT is sent (D16).
  - The preview took 38 to 47 ms on the sample workspace (eight calls), far under 300 ms, so no cache.
  - `pytest tests/test_books_cleanup_plan.py`: 36 passed (two new: a preview moves the take and writes nothing,
    with the version, the stamp and a following `GET` unchanged, a reader allowed and someone without the tab
    refused; and a preview refuses what a save refuses, with the same sentence). 47 node tests pass (5 new).
    C1, C2, C4, C5, C6: 0. C3 lists only `controls.jsx`. C9 holds. `build:dashboard` passes.
- **Screenshots:** `docs/books-cleanup-plan-shots/phase8-{1680,1440,1280}-whatif.png`, `phase8-1440-kept.png`,
  `phase8-1440-reader-whatif.png`.
- **Decided while building:**
  - **One request at a time, and the newest waits.** A movement made while a preview is out replaces whatever
    was waiting, and goes when the one in flight returns. A preview that returns after the trial was closed or
    put back is dropped.
  - **An empty preview is allowed** (`changes: []` returns the plan as saved), though the page never sends
    one: with nothing different it shows the saved plan it already has.
  - **A path outside `["plan", company]` is a 400**, a company that has no plan a 404, more than twelve
    changes a 422 (the body's own limit).
  - **The renewal slider starts lower than 40 when the saved rate already is**, so the saved figure is always
    on the slider. The price range rounds to the slider's own step, not always to $250.
  - **Keep is disabled while a preview is refused**: a save of the same values would be refused too.
  - **"Members it takes to hit the target" reads "Out of reach"** when a trial leaves no member count that
    gets there (`members_needed` is `None`).
  - **Counts in the results compare the whole numbers shown**, as Side by side does (D9).
  - **During a trial the sentence under the chart quotes the trial's renewal rate**, and the share hint adds
    "The thin dashed lines are the plans as saved."
  - **`usePlanSaver` did not change**: Keep is one `save` of several paths, and the Undo it already had puts
    them all back.

### Phase 9

- **Commit:** the squash of PR #67 on `main`.
- **What changed:** The six steps photographed at 1680, 1440 and 1280 with the states the guide lists, §9.5 run
  on each, and a keyboard-only pass. The pass found three things, fixed here: a number field could take focus
  back (`controls.jsx` `Field`), the lock question dropped focus (`Lock.jsx`), and the last step never became
  the current one (`useRail.js`). A jump now carries focus to its step (`jumpTo`, `PlanStep`).
  `BOOKS-CLEANUP.md` describes the three API changes of §7 and points its file table at
  `frontend/src/cleanup/plan/` (§7.4).
- **§9.5, as measured** (headless Chromium, the invented Club workspace):
  1. **Line up.** Step 5's five setting fields share one left and one right edge (650 and 800 at 1440), and its
     six line amounts share another (945 and 1095). The same holds at 1680 and 1280.
  2. **Squint.** The only saturated fills on the page are the three plan colours, and the plan picked covers
     the most (its dot, chip, card and bar). The dark bands are the only other strong tone.
  3. **Greyscale.** Steps 2 and 4 photographed in greyscale: the members bar's three segments differ in tone,
     the one still to find is hatched, and each carries its number and legend; the dollar bar's dark share sits
     between the lighter costs and rest, each part named.
  4. **Tab through.** 335 stops from "The plan's first month" to "Lock the Floor plan". Every one shows the 2px
     ring, and none goes back to an earlier step (top, strip or rail, then steps 1 to 6 in order).
  5. **Light text.** Of about 715 pieces of text on a light ground, none is lighter than `L.bodyDim`.
  6. **The table.** At 1440 (and 1680) twelve months and "The year" fit: the table needs 1,096 px and has 1,096.
     At 1280 it needs 1,068 in a 936 px box, scrolls inside the box, and the first column stays at the box's left
     edge while it does. The page itself never scrolls sideways at any of the three widths, for an owner or a
     reader.
  7. **The strip.** One row, 49 px high, at 1440 and at 1280 (the rail replaces it at 1680). A jump to steps 1
     to 5 lands the step's header at 66 px, clear of the strip's bottom edge at 49; step 6 is the last thing on
     the page and lands lower, still clear. The step jumped to is marked current each time.
- **Keyboard only.** From the period control to the lock button with Tab alone. Enter on "Lock the Floor plan"
  moves focus to the question "Lock the Floor plan as the budget?"; Tab reaches "Not yet", Enter backs out and
  focus returns to the lock button; nothing was locked. Enter on a figure in step 4 opens how it was worked
  out, Escape shuts it. Enter on a step in the strip moves focus to that step, and the next Tab is its first
  control, so step 4's 232 figures can be passed over. A milestone dot's arrow keys were measured in Phase 7.
- **Reading only:** at all three widths, no input, no select and no handle on the page, the sentence "Only an
  owner or admin changes the plan." at its foot, and no write sent.
- `pytest tests/test_books_cleanup_plan.py`: 36 passed. 47 node tests pass. C1, C2, C4, C5, C6: 0. C3 lists only
  `controls.jsx`. C9 holds. `build:dashboard` passes.
- **Screenshots:** `docs/books-cleanup-plan-shots/final-{1680,1440,1280}-step{1..6}.png`,
  `final-{1680,1440,1280}-reading.png`, `final-1440-page.png`, `final-1440-whatif.png`,
  `final-1440-explained.png`, `final-1440-quarter-folded.png`, `final-1440-groups-closed.png`,
  `final-1440-lock-confirm.png`, `final-1440-step{2,4}-greyscale.png`.
- **Fixed from what the pass showed:**
  - **A number field could take focus back.** It selects its contents one frame after it is focused, and in
    Chromium `select()` also focuses. Tabbing on within that frame put focus back in the field, and a fast
    keyboard could circle between two fields. It now selects only while it still has focus.
  - **The lock question dropped focus.** The button that asks is replaced by the question, so focus fell to the
    page. The question now takes focus, "Not yet" hands it back to the button that asked, and after a lock or a
    clear it returns to the lock button.
  - **Step 6 never became current.** It is short and last, so it cannot reach the band the scroll is read
    from, and the strip marked step 5 after a jump to 6. A step jumped to now stays current until the person
    scrolls or presses a key.
- **Decided while building:**
  - **A jump carries focus to its step** (the section holds it, with the ring when it came from the keyboard).
    This is the way past step 4's table; the figures stay one Tab stop each, as §6.7 has them, and were not
    turned into a grid with arrow keys.
  - **The extra states are photographed at 1440**; What if is also in Phase 8's shots at all three widths.
  - **§9.5's prototype comparison** was made phase by phase against `docs/Books Cleanup Plan v1.dc.html`; the
    differences kept on purpose are the decisions recorded under each phase above.

---

## Appendix A. Checks

`$P` is `frontend/src/cleanup/plan/`.

| # | Check | Expect |
|---|---|---|
| C1 | `grep -rnE "#[0-9A-Fa-f]{3,8}\b" frontend/src/cleanup/` | 0. Colours are tokens. |
| C2 | `grep -rnE "total\(r\.vals\)\|r\.take - r\.target\|f\.target - f\.at_floor" frontend/src/cleanup/` | 0. No money added or subtracted in the browser. |
| C3 | `grep -rnE "<(button\|select\|input)\b" $P` | matches only in `plan/controls.jsx` |
| C4 | `grep -rnE "color: *L\.(ghost\|faint\|muted)" $P` | 0. No text lighter than `L.bodyDim`. |
| C5 | `grep -rn "position: *\"fixed\"" $P` | 0. Nothing floats over the page. |
| C6 | `grep -rnE "Archivo\|Inter\b" $P` | 0. Fonts are `F.num` and `F.body`. |
| C7 | `cd backend && pytest tests/test_books_cleanup_plan.py` | passes |
| C8 | `cd frontend && node --test src/cleanup/plan/*.test.js` | passes |
| C9 | `grep -rn "@container plan" $P` and `grep -rnE "@media[^{]*(min\|max)-width" $P` | the first finds the rules of §4.1; the second finds nothing |

## Appendix B. Screen to code

| Screen | File | Reads |
|---|---|---|
| Shell, period, pick | `plan/index.jsx` | `GET /cleanup/plan` (`period`, `settings.period`, `can_decide`) |
| Rail and step strip | `plan/Rail.jsx`, `plan/StepStrip.jsx`, `plan/useRail.js` | `plans[].totals`, `pct_of_target`, `meets`, `short_by`, `locked`, every `set` |
| Step 1 | `plan/Today.jsx` | `today_view`, `history.months`, `settings.lookback`, `quickbooks` |
| Step 2 | `plan/Need.jsx` | `floor` (with `bar`, `short_at_floor`), `settings.target`, `settings.owner_share`, `partner` |
| Step 3 | `plan/Plans.jsx`, `PlanChart.jsx`, `SideBySide.jsx` | `plans[]` (`grains.month.rows` with `take_to_date`, `milestones`, `set`, `stamp`, `totals`) |
| What if | `plan/WhatIf.jsx` | `POST /cleanup/plan/preview` |
| Step 4 | `plan/ByLine.jsx`, `DollarBar.jsx`, `columns.js`, `words.js` | `plans[pick].grains`, `rev_lines`, `cost_lines`, `totals`, `line_totals`, `split` |
| Step 5 | `plan/Assumptions.jsx` | `settings`, `lines[]` (with `share_today`), `steps`, `once`, `refund_lines`, `lines_all` |
| Step 6 | `plan/Lock.jsx` | `locked`, `plans[]`; `POST /cleanup/plan/lock` |
| Saving | `plan/usePlanSaver.js`, `moved.js` | `PUT /cleanup/inputs` (`was`) |
| Visual target | `docs/Books Cleanup Plan v1.dc.html` | its own invented numbers |

## Appendix C. The prototype's names, and the payload's

For reading the prototype's `renderVals()` beside the real payload.

| Prototype | Payload |
|---|---|
| `s1.members`, `s1.price` | `today_view.members`, `left_out`, `price`, `price_books` |
| `s1.inn`, `s1.out`, `s1.left`, `s1.take` | `today_view.revenue_month`, `costs_month`, `cost_member_month`, `profit_month`, `take_year` |
| `look[]` | `history.months[]` (`key`, `source`, `partial`, `in_lookback`) |
| `f2.target`, `f2.share` | `settings.target`, `settings.owner_share` |
| `n2.*` | `floor.*` |
| `bar2` | `floor.bar` |
| `chart.l1` to `l3`, `chart.handles` | `plans[].grains.month.rows[]`, `plans[].milestones` |
| `cards[]`, `cmp` | `plans[]` |
| `wif` | the preview payload beside the saved one |
| `split` | `plans[pick].split` |
| `tbl.rows[].cells` | `plans[pick].grains[...]`, `line_totals`, `totals` |
| `basics[]`, `flags[]`, `a5` | `settings.*` |
| `lineRows[]` | `lines[]` |
| `lists.steps`, `lists.once` | `steps`, `once` |
| `lock` | `locked`, `plans[]` |
| `rail` (drawn twice: the rail and the step strip) | the rows above |
