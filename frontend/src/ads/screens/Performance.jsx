import { useEffect, useMemo, useState } from "react";

import { API_BASE, postJSON } from "../../api";
import { C, num, pct, usd } from "../adsTokens.js";
import CreativeWall from "../CreativeWall.jsx";
import FunnelTable from "../FunnelTable.jsx";
import ReadoutPreview from "../ReadoutPreview.jsx";
import {
  Btn, Card, Drawer, Empty, ErrorNote, Glyph, MoneyInput, PageTitle, Segmented, Stat, Thumb, rowKeys,
  sentenceStatus,
} from "../ui.jsx";

const COLS = {
  campaigns: [
    { key: "name", label: "Campaign" },
    { key: "group", label: "Brand" },
    { key: "spend", label: "Spend", num: true },
    { key: "ctr", label: "CTR", num: true },
    { key: "cpc", label: "CPC", num: true },
    { key: "cpl", label: "Cost / lead", num: true },
  ],
  ads: [
    { key: "name", label: "Ad" },
    { key: "spend", label: "Spend", num: true },
    { key: "ctr", label: "CTR", num: true },
    { key: "frequency", label: "Frequency", num: true },
    { key: "cpl", label: "Cost / lead", num: true },
    { key: "seat_requests", label: "Requests", num: true },
    { key: "seats", label: "Seats", num: true },
  ],
};

function cell(row, key) {
  if (key === "spend" || key === "cpc" || key === "cpl") return usd(row[key], key === "spend" ? 0 : 2);
  if (key === "ctr") return pct(row[key]);
  if (key === "frequency") return row.frequency == null ? "—" : Number(row.frequency).toFixed(2);
  if (key === "seats" || key === "seat_requests") return row[key] == null ? "—" : num(row[key]);
  return row[key] || "—";
}

export default function Performance({ data, creatives, creativesState, brand, setBrand, onDrill,
                                      funnelTable, level, setLevel, funnelState }) {
  const [mode, setMode] = useState("campaigns");
  // Ads open as the gallery: the pictures are the point of looking at ads rather than campaigns.
  const [view, setView] = useState("gallery");
  const [gsort, setGsort] = useState("spend");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState("spend");
  const [dir, setDir] = useState(-1);
  const [open, setOpen] = useState(null);
  const [whoFocus, setWhoFocus] = useState(null);
  const forum = data.brand_funnels?.forum;
  const forumRungs = (forum?.rungs || []).filter((r) => r.zone === "axcion");

  const rows = useMemo(() => {
    const source = mode === "ads" ? (creatives?.ads || []) : (data.campaigns || []);
    const filtered = source.filter((row) => {
      if (brand && row.group && row.group !== brand) return false;
      if (q && !String(row.name || "").toLowerCase().includes(q.toLowerCase())) return false;
      return true;
    });
    const spend = filtered.reduce((a, r) => a + (Number(r.spend) || 0), 0);
    const impr = filtered.reduce((a, r) => a + (Number(r.impressions) || 0), 0);
    const clicks = filtered.reduce((a, r) => a + (Number(r.link_clicks) || 0), 0);
    const leads = filtered.reduce((a, r) => a + (Number(r.leads) || 0), 0);
    const totals = (brand || q || mode === "ads") ? {
      spend,
      leads,
      ctr: impr ? (clicks / impr) * 100 : null,
      cpc: clicks ? spend / clicks : null,
      cpl: leads ? spend / leads : null,
    } : null;
    return { filtered, rows: filtered.slice().sort((a, b) => {
      const av = a[sort]; const bv = b[sort];
      if (typeof av === "string" || typeof bv === "string") return String(av || "").localeCompare(String(bv || "")) * dir;
      return ((av ?? -1) - (bv ?? -1)) * dir;
    }), totals };
  }, [mode, creatives, data.campaigns, data.totals, brand, q, sort, dir]);
  const tableRows = rows.rows;
  const cards = rows.totals || data.totals || {};
  const leadNote = cards.leads == null ? null : data.lead_counting?.custom
    ? `${num(cards.leads)} leads, using this account's list`
    : `${num(cards.leads)} leads, counted as Ads Manager Results`;

  function head(col) {
    setDir(sort === col.key && dir === -1 ? 1 : -1);
    setSort(col.key);
  }

  const brandOptions = [["", "All brands"], ...(data.groups || []).map((g) => [g.name, g.name])];
  const openKey = open && (open.external_id || open.id);
  const fetched = (creatives?.ads || []).length;
  const adsLoading = mode === "ads" && !!creativesState?.loading;

  return (
    <div className="ax-stack">
      <PageTitle title="Performance" />
      <div className="ax-stats">
        <Stat label="Spend" value={usd(cards.spend)} />
        <Stat label="Link CTR" value={pct(cards.ctr)} />
        <Stat label="CPC" value={usd(cards.cpc, 2)} />
        <Stat label="Meta cost / lead" value={usd(cards.cpl, 2)} note={leadNote} />
      </div>

      {forum && (
        <section className="ax-section" aria-labelledby="ax-forum-vip">
          <h3 id="ax-forum-vip" className="ax-card__title">Forum VIP</h3>
          <div className="ax-stats">
            {forumRungs.map((rung) => (
              <Stat key={rung.key} label={rung.label}
                    value={rung.missing ? "Not recorded" : num(rung.n)}
                    note={rung.missing || rung.cost_per == null ? null : `Cost each ${usd(rung.cost_per)}`}
                    hint={rung.missing ? null : "See who"}
                    onClick={!rung.missing ? () => onDrill?.(forum, rung.key, rung.label) : undefined} />
            ))}
          </div>
          {forum.note && <p className="ax-meta">{forum.note}</p>}
        </section>
      )}

      <FunnelTable table={funnelTable} level={level || "campaign"} setLevel={setLevel || (() => {})}
                   state={funnelState} />

      <ReadoutPreview account={data.account?.id} />

      <div className="ax-row" style={{ gap: 12 }}>
        <Segmented label="Show" value={mode} onChange={setMode}
                   options={[["campaigns", "Campaigns"], ["ads", "Ads"]]} />
        {mode === "ads" && (
          <Segmented label="Show ads as" value={view} onChange={setView}
                     options={[["gallery", "Gallery"], ["table", "Table"]]} />
        )}
        <input className="ax-input ax-search" aria-label="Filter by name" value={q}
               placeholder="Filter by name" onChange={(e) => setQ(e.target.value)} />
        <Segmented label="Brand" value={brand || ""} onChange={(k) => setBrand(k || null)}
                   options={brandOptions} />
      </div>

      {mode === "ads" && view === "gallery" ? (
        <CreativeWall ads={rows.filtered} fetched={fetched} total={creatives?.total ?? fetched}
                      filtered={rows.filtered.length !== fetched}
                      seatsAvailable={!!creatives?.seats_available}
                      revenueReason={creatives?.revenue_reason}
                      sort={gsort} onSort={setGsort} openKey={openKey}
                      onOpen={(row) => { setOpen(row); setWhoFocus(null); }}
                      loading={adsLoading} error={mode === "ads" ? creativesState?.error : null}
                      onRetry={creativesState?.retry} />
      ) : (
      <>
      {mode === "ads" && creativesState?.error && (
        <ErrorNote onRetry={creativesState.retry}>Couldn&apos;t load the ads.</ErrorNote>
      )}
      <Card flush>
        <div className="ax-scroll">
          {/* On a phone each row restacks under its own labels, and the heads become a row of
              sort buttons, so no figure scrolls out of sight. */}
          <table className="ax-table ax-table--stack ax-table--sorts" style={{ "--ax-minw": "640px" }}>
            <thead>
              <tr data-sort-label="Sort by">
                {COLS[mode].map((col) => {
                  const on = sort === col.key;
                  return (
                    <th key={col.key} className={col.num ? "num" : undefined}
                        aria-sort={on ? (dir === -1 ? "descending" : "ascending") : undefined}>
                      <button type="button" className="ax-sort" data-on={on ? "" : undefined}
                              onClick={() => head(col)}>
                        {col.label}
                        <Glyph name={on && dir === 1 ? "up" : "down"} size={12} />
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {tableRows.length === 0 && (
                <tr><td className="ax-cell-title" colSpan={COLS[mode].length}>
                  <Empty>{adsLoading ? "Loading the ads…" : "Nothing matches this filter."}</Empty>
                </td></tr>
              )}
              {tableRows.map((row) => {
                const on = openKey === (row.external_id || row.id);
                return (
                  <tr key={row.external_id || row.id} className={`is-link${on ? " is-on" : ""}`}
                      tabIndex={0} onClick={() => { setOpen(row); setWhoFocus(null); }}
                      onKeyDown={rowKeys(() => { setOpen(row); setWhoFocus(null); })}>
                    {COLS[mode].map((col) => (
                      <td key={col.key} data-label={col.key === "name" ? undefined : col.label}
                          className={col.num ? "num" : col.key === "name" ? "ax-strong ax-cell-title" : "ax-soft"}>
                        {(col.key === "seat_requests" || col.key === "seats" || col.key === "booked" || col.key === "paid")
                          && row[col.key] != null ? (
                          <button type="button" className="ax-link" onClick={(e) => {
                            e.stopPropagation();
                            setOpen(row);
                            setWhoFocus(col.key === "seat_requests" ? "leads" : col.key === "seats" ? "seats" : col.key);
                          }}>{cell(row, col.key)}</button>
                        ) : cell(row, col.key)}
                        {col.key === "name" && row.fatigue ? <span className="ax-tag">Fatigue</span> : null}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
      </>
      )}

      {open && (
        <Drawer title={open.name} onClose={() => { setOpen(null); setWhoFocus(null); }}>
          <RowDetail row={open} creatives={creatives} level={mode === "ads" ? "ad" : "campaign"}
                     data={data} initialWho={whoFocus} />
        </Drawer>
      )}
    </div>
  );
}

function WhoFigure({ label, value, k, open, setOpen }) {
  const shown = value == null ? "—" : num(value);
  return (
    <div>
      <dt>{label}</dt>
      <dd>
        <button type="button" className="ax-link" aria-expanded={open === k}
                onClick={() => setOpen(open === k ? null : k)}>
          {shown}
        </button>
      </dd>
    </div>
  );
}

const WHO_TITLE = {
  leads: "Who these leads are",
  booked: "Who booked a call",
  paid: "Who paid for a seat",
  seats: "Who holds a seat",
};

function WhoList({ block, kind }) {
  const people = block?.people || [];
  return (
    <div className="ax-stack" style={{ gap: 8 }}>
      <div className="ax-label">{WHO_TITLE[kind] || "Who"}</div>
      {block?.note && <p className="ax-meta">{block.note}</p>}
      {!people.length && !block?.note && (
        <p className="ax-meta">No one in GoHighLevel is tied to this.</p>
      )}
      {!!people.length && (
        <div className="ax-stack" style={{ gap: 10, maxHeight: 240, overflowY: "auto" }}>
          {people.map((p) => (
            <div key={`${p.email || p.name}-${p.reached}-${p.stage || ""}`} className="ax-stack" style={{ gap: 2 }}>
              <span className="ax-strong">{p.name || "Unnamed"}</span>
              <span className="ax-meta">
                {[p.reached, p.stage, p.tied].filter(Boolean).join(" · ")}
              </span>
              {p.url
                ? <a className="ax-link" href={p.url} target="_blank" rel="noreferrer">Open in GoHighLevel</a>
                : <span className="ax-meta">No GoHighLevel link on this contact.</span>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function blankWhy(label, value, row) {
  if (value != null && value !== "") return null;
  if (String(row.status || "").toUpperCase() === "PAUSED") return `${label} is blank because this is paused.`;
  if (label === "Frequency") return "Frequency was not fetched for this row.";
  if (label === "Daily budget") return "No daily budget is stored for this campaign.";
  return `${label} is not on this row.`;
}

function RowDetail({ row, creatives, level, data, initialWho }) {
  const extra = (creatives?.ads || []).find((a) => a.external_id && a.external_id === row.external_id) || {};
  const view = {
    ...extra, ...row,
    thumbnail_url: row.thumbnail_url || extra.thumbnail_url,
    people: row.people || extra.people || [],
    who: row.who || extra.who || null,
  };
  return <RowActions row={view} level={level} data={data} initialWho={initialWho} />;
}

function RowActions({ row, level, data, initialWho }) {
  const writes = data.writes || {};
  const [budget, setBudget] = useState(row.daily_budget ?? "");
  const [note, setNote] = useState(null);
  const [busy, setBusy] = useState(false);
  const [whoOpen, setWhoOpen] = useState(initialWho || null);
  useEffect(() => { setWhoOpen(initialWho || null); }, [row.external_id, initialWho]);
  const paused = String(row.status || "").toUpperCase() === "PAUSED";

  async function send(action, params) {
    setBusy(true);
    setNote(null);
    try {
      if (!API_BASE) {
        setNote(writes.can_write
          ? "Approved in this preview."
          : "Preview only. Reconnect Meta to enable changes.");
        return;
      }
      const out = await postJSON("/ads/writes/apply", {
        account: data.account?.id,
        action,
        level,
        external_id: row.external_id,
        reason: action.replaceAll("_", " "),
        params: params || {},
        dry_run: !writes.can_write,
      });
      const r = (out.results || [])[0] || {};
      setNote(r.meta_error || out.message || (r.dry_run ? "Preview. Nothing was sent to Meta." : "Applied."));
    } catch (e) {
      setNote(e.message || "Meta did not accept that change.");
    } finally {
      setBusy(false);
    }
  }

  const blanks = [blankWhy("Daily budget", row.daily_budget, row), blankWhy("Frequency", row.frequency, row)].filter(Boolean);

  return (
    <div className="ax-stack">
      {/* The whole picture, letterboxed rather than cropped: this is where someone judges the
          creative, and a 9:16 video frame cropped to a square is not the ad they ran. */}
      {level === "ad" && <Thumb variant="hero" src={row.thumbnail_url} name={row.name} />}
      <p className="ax-facts ax-meta">
        <span>{row.group || (level === "ad" ? "Ad" : "Campaign")}</span>
        {level === "ad" && row.campaign && <span>{row.campaign}</span>}
      </p>
      {level === "ad" && row.headline && (
        <div>
          <div className="ax-label">Headline</div>
          <p className="ax-text" style={{ color: C.ink }}>{row.headline}</p>
        </div>
      )}
      <dl className="ax-dl">
        <div><dt>Spend</dt><dd>{usd(row.spend)}</dd></div>
        <WhoFigure label="Leads" value={row.leads} k="leads" open={whoOpen} setOpen={setWhoOpen} />
        <WhoFigure label="Booked call" value={row.who?.booked?.n ?? row.booked} k="booked" open={whoOpen} setOpen={setWhoOpen} />
        <WhoFigure label="Paid seat" value={row.who?.paid?.n ?? row.paid} k="paid" open={whoOpen} setOpen={setWhoOpen} />
        <WhoFigure label="Seats" value={row.who ? row.who.seats.people.length : row.seats}
                   k="seats" open={whoOpen} setOpen={setWhoOpen} />
        <div><dt>CTR</dt><dd>{pct(row.ctr)}</dd></div>
        <div><dt>Daily budget</dt><dd>{usd(row.daily_budget)}</dd></div>
        <div><dt>Frequency</dt><dd>{row.frequency == null ? "—" : Number(row.frequency).toFixed(2)}</dd></div>
        {row.status && <div><dt>Status</dt><dd style={{ fontFamily: "var(--font-text)" }}>{sentenceStatus(row.status)}</dd></div>}
      </dl>
      {whoOpen && <WhoList block={row.who?.[whoOpen]} kind={whoOpen} />}
      {blanks.map((line) => <p key={line} className="ax-meta">{line}</p>)}
      {(row.people || []).length > 0 && (
        <div>
          <div className="ax-label">People</div>
          {row.people.map((p) => (
            <div key={p.email || p.name} className="ax-text" style={{ color: C.ink }}>{p.name}</div>
          ))}
        </div>
      )}
      <div className="ax-row">
        <Btn disabled={busy} onClick={() => send(paused ? "activate" : "pause")}>{paused ? "Turn on" : "Pause"}</Btn>
        <Btn disabled={busy} onClick={() => send("duplicate")}>Duplicate</Btn>
      </div>
      {level === "campaign" && (
        <div style={{ display: "grid", gap: 6 }}>
          <span className="ax-label">Daily budget</span>
          <span className="ax-row">
            <MoneyInput label="Daily budget" value={budget} onChange={(e) => setBudget(e.target.value)} />
            <Btn disabled={busy || budget === "" || budget == null} onClick={() => send("set_daily_budget", { daily_budget: Number(budget) })}>Save budget</Btn>
          </span>
        </div>
      )}
      {note && <p className="ax-text">{note}</p>}
    </div>
  );
}
