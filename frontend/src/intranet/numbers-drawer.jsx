import { useEffect, useState } from "react";

import { getJSON } from "../api.js";
import { formatMoney } from "./format.js";

/* The rows behind one Home figure. The cards count; this lists the deals those counts came from.
   Read-only. Sisu already stores the transaction, so nothing new is synced to open a card. */

function when(iso) {
  if (!iso) return "";
  const [year, month, day] = iso.split("-");
  if (!year || !month || !day) return iso;
  return new Date(Number(year), Number(month) - 1, Number(day))
    .toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

function money(value) {
  return value === null || value === undefined || value === "" ? "—" : formatMoney(value);
}

export default function DealsDrawer({ figure, scope = "own", agent = null, onClose }) {
  const [state, setState] = useState({ status: "idle", data: null, error: "" });

  useEffect(() => {
    if (!figure) return undefined;
    let live = true;
    setState({ status: "loading", data: null, error: "" });
    const params = new URLSearchParams({ figure, scope });
    if (agent) params.set("agent", agent);
    getJSON(`/intranet/numbers/deals?${params}`)
      .then((data) => { if (live) setState({ status: "ready", data, error: "" }); })
      .catch((err) => {
        if (live) setState({ status: "error", data: null, error: err.detail || err.message || "Could not load these deals." });
      });
    return () => { live = false; };
  }, [figure, scope, agent]);

  useEffect(() => {
    if (!figure) return undefined;
    const onKey = (event) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [figure, onClose]);

  if (!figure) return null;
  const data = state.data;
  const deals = data?.deals || [];
  const week = figure === "week";
  return (
    <div className="ut-drawer-scrim" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget) onClose();
    }}>
      <aside className="ut-drawer" role="dialog" aria-modal="true" aria-labelledby="ut-drawer-title">
        <header>
          <div>
            <span className="ut-eb">Sisu</span>
            <h2 id="ut-drawer-title">{data?.title || "Deals"}</h2>
          </div>
          <button type="button" className="ut-drawer-close" onClick={onClose} aria-label="Close">Close</button>
        </header>
        {week ? <p>Appointments set, appointments held, and contracts written in the last 7 days.</p> : null}
        {state.status === "loading" ? <p>Loading the deals behind this number…</p> : null}
        {state.status === "error" ? <p>{state.error}</p> : null}
        {data?.reason ? <p>{data.reason}</p> : null}
        {state.status === "ready" && !data?.reason && !deals.length ? (
          <p>No deals in this window. The card is counting the same set, so a zero here is a real zero.</p>
        ) : null}
        {deals.length ? (
          <div className="ut-drawer-scroll" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th scope="col">Address</th>
                  <th scope="col">Client</th>
                  <th scope="col">{figure === "pending" || week ? "Contract" : "Closed"}</th>
                  <th scope="col">Price</th>
                  <th scope="col">GCI</th>
                  {week ? <th scope="col">This week</th> : null}
                </tr>
              </thead>
              <tbody>
                {deals.map((deal) => (
                  <tr key={deal.id}>
                    <th scope="row">
                      {deal.address || "No address"}
                      {deal.side ? <small>{deal.side === "buy" ? "Buyer" : deal.side === "sell" ? "Seller" : deal.side}</small> : null}
                    </th>
                    <td>{deal.client || "—"}</td>
                    <td>{when(figure === "pending" || week ? (deal.contract_date || deal.close_date) : deal.close_date)}</td>
                    <td>{money(deal.price)}</td>
                    <td>{money(deal.gci)}</td>
                    {week ? <td>{(deal.signals || []).join(", ") || "—"}</td> : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
        {data?.truncated ? <p>Showing the first {deals.length}. The card counts every deal in the window.</p> : null}
      </aside>
    </div>
  );
}
