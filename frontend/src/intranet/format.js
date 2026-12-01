/* Figures as the portal prints them: whole numbers with separators, money in k and M. */
export function formatNumber(value) {
  return Number(value || 0).toLocaleString("en-US");
}

export function formatMoney(value) {
  const n = Number(value || 0);
  if (Math.abs(n) >= 1000000) return `$${(n / 1000000).toFixed(1)}M`;
  if (Math.abs(n) >= 1000) return `$${(n / 1000).toFixed(1)}k`;
  return `$${formatNumber(n)}`;
}
