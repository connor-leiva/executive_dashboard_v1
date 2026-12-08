/* Books Cleanup · Plan -- small pieces the steps share (and Plan vs actual borrows `Stat`). */
import { EYEBROW, F, L, Loss } from "../kit.jsx";

export function Stat({ label, value, sub, loss }) {
  return (
    <div style={{ border: `1px solid ${L.ruleInner}`, borderRadius: 12, background: L.paper, padding: "12px 14px",
                  display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
      <div style={{ ...EYEBROW, color: L.bodyDim }}>{label}</div>
      <div style={{ fontFamily: F.num, fontVariantNumeric: "tabular-nums", fontSize: 21, color: L.deep,
                    letterSpacing: "-.02em" }}>{value}{loss != null ? <Loss v={loss} size={12} /> : null}</div>
      {sub ? <div style={{ fontFamily: F.body, fontSize: 12, color: L.bodyDim, lineHeight: 1.45 }}>{sub}</div> : null}
    </div>
  );
}
