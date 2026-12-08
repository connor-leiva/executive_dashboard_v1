/* Books Cleanup · Plan -- small pieces the steps share (and Plan vs actual borrows `Stat`). */
import { useEffect, useState } from "react";
import { EYEBROW, F, L, Loss, inputStyle, keyLabel } from "../kit.jsx";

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

export function MonthSelect({ value, options, onChange, disabled, label, width = 112 }) {
  return (
    <select value={value} disabled={disabled} aria-label={label} onChange={(e) => onChange(e.target.value)}
            style={{ ...inputStyle, fontFamily: F.body, width }}>
      {options.map((k) => <option key={k} value={k}>{keyLabel(k)}</option>)}
    </select>
  );
}

/* Text somebody names a thing with: saved when they leave the field, and only if it changed. */
export function TextField({ value, onSave, disabled, label, width = 180, placeholder }) {
  const [draft, setDraft] = useState(value || "");
  useEffect(() => { setDraft(value || ""); }, [value]);
  return (
    <input type="text" value={draft} disabled={disabled} aria-label={label} placeholder={placeholder} maxLength={80}
           onChange={(e) => setDraft(e.target.value)}
           onBlur={() => { if (draft.trim() !== (value || "")) onSave(draft.trim()); }}
           onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }}
           style={{ ...inputStyle, fontFamily: F.body, width }} />
  );
}
