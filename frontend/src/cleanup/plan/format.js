/* Books Cleanup · Plan -- the page's own words, numbers and table styles, shared by its steps. Nothing here computes
   a figure: these only format what the server sent. */
import { EYEBROW, L, dayLabel } from "../kit.jsx";

export const PLAN_COLOR = { floor: L.series1, goal: L.series2, stretch: L.series3 };
export const BUCKET = { fixed: "Fixed", member: "A member", new: "A new member" };
export const UNIT = { fixed: "a month", member: "a member a month", new: "each new member" };

export const num = (n) => Math.round(Number(n) || 0).toLocaleString("en-US");
export const dec1 = (n) => (Math.round((Number(n) || 0) * 10) / 10).toLocaleString("en-US");
export const pct = (n) => `${(Math.round((Number(n) || 0) * 10) / 10).toLocaleString("en-US")}%`;

/* Month keys ("2027-01"): n months on, and every month from a to b. */
export const addMonths = (k, n) => {
  const y = Number(k.slice(0, 4)), m = Number(k.slice(5, 7)) - 1 + n;
  return `${y + Math.floor(m / 12)}-${String(((m % 12) + 12) % 12 + 1).padStart(2, "0")}`;
};
export const monthRange = (a, b) => {
  const out = [];
  for (let k = a; k <= b && out.length < 240; k = addMonths(k, 1)) out.push(k);
  return out;
};

/* "Set by Connor, Dec 4": who changed a setting and when. */
export const stampOf = (st) => (st ? `Set by ${st.by}${st.at ? `, ${dayLabel(st.at.slice(0, 10))}` : ""}` : "");

export const cell = { padding: "7px 12px", borderTop: `1px solid ${L.ruleLine}` };
export const head = (i, n) => ({ ...EYEBROW, textAlign: i === 0 || i === n ? "left" : "right", padding: "9px 12px",
                                 background: L.colHead, whiteSpace: "nowrap" });
export const row = { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" };
