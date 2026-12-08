/* Books Cleanup · Plan -- which columns step 4's table shows (build guide §6.4). Pure: from the three grains the server
   sent, the preset and the quarters folded by hand, it says the visible columns, the quarter buttons above them and
   the grid they sit on. It reads no money and adds none: a column only says which server row its figures come from. */

export const FIRST = 212;                 // the held first column
export const MONTH_MIN = 64;              // a month
export const WIDE_MIN = 88;               // a folded quarter, a year, the last column

export const START = { mode: "months", closed: {} };

const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const mon = (k) => MON[Number(k.slice(5, 7)) - 1];

/* "2027-02" -> "2027-Q1", the key the server gives a quarter's row. */
export const quarterOf = (k) => `${k.slice(0, 4)}-Q${Math.floor((Number(k.slice(5, 7)) - 1) / 3) + 1}`;

/* A preset sets every quarter at once, so it forgets the ones folded by hand. */
export const preset = (mode) => ({ mode, closed: {} });

/* Fold or open one quarter. From the Year preset there are no quarters to see, so it goes back to months first. */
export function toggleQuarter(state, key) {
  const mode = state.mode === "year" ? "months" : state.mode;
  const was = state.closed[key] ?? (mode === "quarters");
  return { mode, closed: { ...state.closed, [key]: !was } };
}

export function columns(grains, state = START) {
  const months = grains?.month?.rows || [];
  const quarters = grains?.quarter?.rows || [];
  const years = grains?.year?.rows || [];
  const { mode, closed } = state;
  const oneYear = new Set(months.map((r) => r.key.slice(0, 4))).size <= 1;
  const wholeYear = months.length === 12 && oneYear;
  const yearOnly = mode === "year";
  const cols = [], heads = [];
  let open = 0, shut = 0;

  if (yearOnly) {
    // one calendar year is the last column already, so a year column shows only when the period crosses a year
    if (years.length > 1) years.forEach((r, at) => cols.push({ kind: "year", grain: "year", at, key: r.key, label: r.key, name: r.key }));
  } else {
    quarters.forEach((q, at) => {
      const mine = [];
      months.forEach((r, i) => { if (quarterOf(r.key) === q.key) mine.push(i); });
      if (!mine.length) return;
      const n = q.key.slice(-1), y = q.key.slice(0, 4), full = `Q${n} ${y}`;
      const folded = closed[q.key] ?? (mode === "quarters");
      if (folded) {
        shut += 1;
        const a = months[mine[0]].key, b = months[mine[mine.length - 1]].key;
        cols.push({ kind: "quarter", grain: "quarter", at, key: q.key, label: mine.length > 1 ? `${mon(a)} – ${mon(b)}` : mon(a),
                    name: full, months: mine.length });
      } else {
        open += 1;
        mine.forEach((i) => cols.push({ kind: "month", grain: "month", at: i, key: months[i].key, label: mon(months[i].key),
                                        name: months[i].label }));
      }
      heads.push({ key: q.key, label: oneYear ? `Q${n}` : `Q${n} ’${y.slice(2)}`, span: folded ? 1 : mine.length, open: !folded,
                   title: folded ? `Open ${full} to see its months` : `Close ${full} into one total` });
    });
  }
  cols.push({ kind: "total", grain: null, at: null, key: "total", label: wholeYear ? "The year" : "Total",
              name: wholeYear ? "the year" : "the whole plan", months: months.length });

  const wide = (c) => c.kind !== "month";
  return {
    cols, quarters: heads, yearOnly,
    template: [`${FIRST}px`, ...cols.map((c) => (wide(c) ? `minmax(${WIDE_MIN}px, 1.3fr)` : `minmax(${MONTH_MIN}px, 1fr)`))].join(" "),
    minWidth: FIRST + cols.reduce((a, c) => a + (wide(c) ? WIDE_MIN : MONTH_MIN), 0),
    pressed: { months: !yearOnly && shut === 0, quarters: !yearOnly && open === 0, year: yearOnly },
  };
}
