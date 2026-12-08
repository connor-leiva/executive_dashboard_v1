/* Books Cleanup · Plan -- month keys ("2027-01"). Pure, so the tests can read it. */

/* n months on, and every month from a to b. */
export const addMonths = (k, n) => {
  const y = Number(k.slice(0, 4)), m = Number(k.slice(5, 7)) - 1 + n;
  return `${y + Math.floor(m / 12)}-${String(((m % 12) + 12) % 12 + 1).padStart(2, "0")}`;
};
export const monthRange = (a, b) => {
  const out = [];
  for (let k = a; k <= b && out.length < 240; k = addMonths(k, 1)) out.push(k);
  return out;
};
