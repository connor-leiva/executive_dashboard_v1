/* The Forum funnel by brand, campaign, ad set or ad. Spend and leads are Meta's; seat requests,
   booked calls and paid seats are people in GoHighLevel. Every count opens the people behind it,
   and anyone who cannot be tied to an ad sits on a row that says why. */
import { useState } from "react";

import { num, usd } from "./adsTokens.js";
import { Card, Drawer, Empty, ErrorNote, Segmented } from "./ui.jsx";

const LEVELS = [["brand", "Brand"], ["campaign", "Campaign"], ["adset", "Ad set"], ["ad", "Ad"]];
const STEP_KEYS = ["requests", "booked", "paid"];
// What each step is called unless the account's funnel settings rename it (table.step_labels).
const STEP_ONE = { requests: "Seat request", booked: "Booked call", paid: "Paid seat" };
const COST_SHORT = { requests: "request", booked: "booked", paid: "paid" };

// [key, column label, cost column label] from the saved labels.
function stepsFrom(labels) {
  return STEP_KEYS.map((k) => {
    const one = labels?.[k] || STEP_ONE[k];
    const short = one === STEP_ONE[k] ? COST_SHORT[k] : one.toLowerCase();
    return [k, `${one}s`, `Cost / ${short}`, one];
  });
}

function money(v) {
  return v == null ? "—" : usd(v, v < 100 ? 2 : 0);
}

function subline(row, level) {
  if (row.untied) return row.note;
  const bits = [];
  if (level !== "brand" && row.brand) bits.push(row.brand);
  if ((level === "adset" || level === "ad") && row.campaign) bits.push(row.campaign);
  if (level === "ad" && row.adset) bits.push(row.adset);
  if (row.partial && row.adset && level === "ad") bits.push(row.adset);
  return bits.join(" · ") || null;
}

export default function FunnelTable({ table, level, setLevel, state }) {
  const [open, setOpen] = useState(null);
  const rows = table?.rows || [];
  const people = table?.people || {};
  const STEPS = stepsFrom(table?.step_labels);
  const one = Object.fromEntries(STEPS.map(([k, , , o]) => [k, o]));
  const showVerdict = level === "adset" || level === "ad";

  function openList(row, step) {
    const ids = row[step === "leads" ? "requests" : step] || [];
    setOpen({ row, step, ids });
  }

  function countCell(row, step) {
    const n = row.counts?.[step] ?? 0;
    if (!n && !row.forum && !row.untied) return <span className="ax-soft">—</span>;
    if (!n) return <span className="ax-soft">0</span>;
    return (
      <button type="button" className="ax-link" onClick={() => openList(row, step)}
              aria-label={`${n} ${one[step].toLowerCase()}${n === 1 ? "" : "s"}: see who`}>
        {num(n)}
      </button>
    );
  }

  function leadCell(row) {
    if (row.leads == null) return <span className="ax-soft">—</span>;
    if (!row.lead_note) return num(row.leads);
    return (
      <button type="button" className="ax-link" onClick={() => openList(row, "leads")}
              aria-label={`${row.leads} Meta leads: see who`}>
        {num(row.leads)}
      </button>
    );
  }

  const totals = table?.totals;

  return (
    <Card title="Forum funnel by ad"
          meta={table?.range ? `${table.range.label || ""}` : null}
          flush>
      <div className="ax-stack" style={{ padding: "var(--ax-3) var(--ax-pad)", gap: 8 }}>
        <Segmented label="Show by" value={level} onChange={setLevel} options={LEVELS} />
        {table?.note && <p className="ax-meta">{table.note}</p>}
        {table?.learning?.active && (
          <p className="ax-meta">
            Meta is still learning until {table.learning.ends_on}. Every row reads Too early until
            then: hold until learning ends.
          </p>
        )}
        {table?.booking_sync?.summary && <p className="ax-meta">{table.booking_sync.summary}</p>}
        {(table?.stage_check?.warnings || []).length > 0 && (
          <p className="ax-meta" role="status">
            At the last GoHighLevel sync: {table.stage_check.warnings.join(" ")} Fix it in Ads › Settings › Forum funnel.
          </p>
        )}
        {table && table.connected_crm === false && (
          <p className="ax-meta">This ad account is not linked to a business with GoHighLevel, so only Meta&apos;s numbers show.</p>
        )}
      </div>
      {state?.error && <ErrorNote onRetry={state.retry}>Couldn&apos;t load the funnel table.</ErrorNote>}
      <div className="ax-scroll">
        <table className="ax-table ax-table--stack" style={{ "--ax-minw": "1120px" }}>
          <thead>
            <tr>
              <th style={{ minWidth: 240 }}>{LEVELS.find(([k]) => k === level)?.[1] || "Name"}</th>
              <th className="num">Spend</th>
              <th className="num">Meta leads</th>
              <th className="num">Cost / lead</th>
              {STEPS.map(([k, label, costLabel]) => [
                <th key={k} className="num">{label}</th>,
                <th key={`${k}-c`} className="num">{costLabel}</th>,
              ])}
            </tr>
          </thead>
          <tbody>
            {!rows.length && (
              <tr><td className="ax-cell-title" colSpan={10}>
                <Empty>{state?.loading ? "Loading the funnel…" : "No spend and no Forum people in this window."}</Empty>
              </td></tr>
            )}
            {rows.map((row) => (
              <tr key={row.key}>
                <td className="ax-cell-title">
                  <span className="ax-strong">{row.name}</span>
                  {subline(row, level) && <span className="ax-meta" style={{ display: "block" }}>{subline(row, level)}</span>}
                  {row.partial && row.note && <span className="ax-meta" style={{ display: "block" }}>{row.note}</span>}
                  {showVerdict && row.verdict && (
                    <span className="ax-meta" style={{ display: "block", marginTop: 4 }}>
                      <span className="ax-tag" data-v={row.verdict.key} style={{ marginLeft: 0, marginRight: 6 }}>
                        {row.verdict.label}
                      </span>
                      {row.verdict.reason}
                    </span>
                  )}
                </td>
                <td className="num" data-label="Spend">{row.spend == null ? "—" : usd(row.spend)}</td>
                <td className="num" data-label="Meta leads">{leadCell(row)}</td>
                <td className="num" data-label="Cost / lead">{money(row.cpl)}</td>
                {STEPS.map(([k, label, costLabel]) => [
                  <td key={k} className="num" data-label={label}>{countCell(row, k)}</td>,
                  <td key={`${k}-c`} className="num" data-label={costLabel}>{money(row.cost_per?.[k])}</td>,
                ])}
              </tr>
            ))}
            {totals && rows.length > 0 && (
              <tr>
                <td className="ax-cell-title"><span className="ax-strong">Total</span></td>
                <td className="num" data-label="Spend">{usd(totals.spend)}</td>
                <td className="num" data-label="Meta leads">{num(totals.leads)}</td>
                <td className="num" data-label="Cost / lead">{money(totals.cpl)}</td>
                {STEPS.map(([k, label, costLabel]) => [
                  <td key={k} className="num" data-label={label}>
                    {num(totals.counts?.[k] || 0)}
                    {totals.counts?.[k] > (totals.tied?.[k] || 0) && (
                      <span className="ax-meta" style={{ display: "block" }}>{num(totals.tied?.[k] || 0)} tied to an ad</span>
                    )}
                    {totals.meta_lines?.[k] && (
                      <span className="ax-meta" style={{ display: "block" }} title={totals.meta_lines[k]}>
                        Meta saw {num(totals.meta?.[k] || 0)}
                      </span>
                    )}
                  </td>,
                  <td key={`${k}-c`} className="num" data-label={costLabel}>
                    {money(totals.cost_per?.[k])}
                    {totals.cost_per_tied?.[k] != null && totals.cost_per_tied[k] !== totals.cost_per?.[k] && (
                      <span className="ax-meta" style={{ display: "block" }}>{money(totals.cost_per_tied[k])} per tied</span>
                    )}
                  </td>,
                ])}
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {totals?.tied_note && rows.length > 0 && (
        <p className="ax-meta" style={{ padding: "var(--ax-3) var(--ax-pad)", maxWidth: "80ch" }}>{totals.tied_note}</p>
      )}
      {rows.length > 0 && Object.values(totals?.meta_lines || {}).some(Boolean) && (
        <div className="ax-stack" style={{ padding: "0 var(--ax-pad) var(--ax-3)", gap: 2 }}>
          {STEPS.filter(([k]) => totals.meta_lines?.[k]).map(([k]) => (
            <span key={k} className="ax-meta">{totals.meta_lines[k]}.</span>
          ))}
        </div>
      )}
      {Object.keys(table?.meta_seen || {}).length > 0 && (
        <details className="ax-meta" style={{ padding: "0 var(--ax-pad) var(--ax-3)" }}>
          <summary>Meta action types in these rows</summary>
          <p className="ax-meta" style={{ margin: "6px 0" }}>
            What Meta returned, so the types compared with each step (Ads &gt; Settings) can be
            chosen from real names. Custom pixel events arrive together as
            offsite_conversion.fb_pixel_custom, without their names.
          </p>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {Object.entries(table.meta_seen).map(([type, n]) => <li key={type}><code>{type}</code> {num(n)}</li>)}
          </ul>
        </details>
      )}

      {open && (
        <Drawer title={`${open.step === "leads" ? "Meta leads" : one[open.step] + "s"} · ${open.row.name}`}
                onClose={() => setOpen(null)}>
          <PeopleList open={open} people={people} requestsLabel={`${one.requests}s`} />
        </Drawer>
      )}
    </Card>
  );
}

function PeopleList({ open, people, requestsLabel }) {
  const step = open.step === "leads" ? "requests" : open.step;
  const list = open.ids.map((id) => people[id]).filter(Boolean)
    .sort((a, b) => String(b.steps?.[step] || "").localeCompare(String(a.steps?.[step] || "")));
  return (
    <div className="ax-stack" style={{ gap: 10 }}>
      {open.step === "leads" && open.row.lead_note && <p className="ax-meta">{open.row.lead_note}</p>}
      {open.step !== "leads" && open.row.meta_lines?.[open.step] && (
        <p className="ax-meta">{open.row.meta_lines[open.step]} on this row.</p>
      )}
      {open.step === "leads" && list.length > 0 && (
        <div className="ax-label">{requestsLabel || "Seat requests"} tied to this row</div>
      )}
      {open.row.untied && open.step !== "leads" && <p className="ax-meta">Not tied to an ad: {open.row.note}</p>}
      {!list.length && (
        <p className="ax-meta">
          {open.step === "leads"
            ? "No one in GoHighLevel is tied to this row in this window."
            : "No one here."}
        </p>
      )}
      {list.map((p) => <Person key={p.id} p={p} step={step} />)}
    </div>
  );
}

function Person({ p, step }) {
  const when = p.steps?.[step];
  const tie = p.ad
    ? `Ad: ${p.ad}${p.tie ? ` (by ${p.tie})` : ""}`
    : p.adset || p.campaign
      ? `${[p.campaign, p.adset].filter(Boolean).join(" · ")}. Ad not identified: ${p.why || "the link does not name it."}`
      : `Not tied to an ad: ${p.why || "no ad details on the contact."}`;
  const link = p.utm || {};
  const said = [
    link.campaign && `campaign “${link.campaign}”`,
    link.content && `ad set “${link.content}”`,
    link.term && `ad “${link.term}”`,
  ].filter(Boolean).join(", ");
  return (
    <div className="ax-stack" style={{ gap: 2, paddingBottom: 8, borderBottom: "1px solid var(--ax-line, #eee)" }}>
      <span className="ax-strong">{p.name || "Unnamed"}</span>
      <span className="ax-meta">
        {[when === "undated" ? "Date not recorded" : when, p.stage, p.via?.[step]].filter(Boolean)
          .filter((v, i, a) => a.indexOf(v) === i).join(" · ")}
      </span>
      <span className="ax-meta">{tie}</span>
      {said && <span className="ax-meta">Link said: {said}{link.source ? ` (source ${link.source})` : ""}</span>}
      {p.url
        ? <a className="ax-link" href={p.url} target="_blank" rel="noreferrer">Open in GoHighLevel</a>
        : <span className="ax-meta">No GoHighLevel link on this contact.</span>}
    </div>
  );
}
