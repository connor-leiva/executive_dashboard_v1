/* Books Cleanup · Plan -- its line icons, drawn to the intranet's recipe (intranet/shell/icons.jsx): a 24 grid, round
   caps and joins, the text colour. Its own file on purpose: the dashboard does not import across apps (build guide
   D17). The stroke is the prototype's 1.7. An icon marks an action and sits with its word; icon-only is for remove,
   close, explain and a line's Reset, each with a label (controls.jsx `IconBtn`). */
const PATHS = {
  // the intranet's own
  calendar: "M4 6h16v14H4zm0 4h16M8 3v4m8-4v4",
  close: "M6 6l12 12M18 6 6 18",
  check: "M5 12l5 5 9-10",
  lock: "M8 11V8a4 4 0 0 1 8 0v3m-9 0h10v8H7z",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  expand: "M9 6l6 6-6 6",
  studio: "M4 20l4.2-.8L18.5 9a1.8 1.8 0 0 0 0-2.5L17.5 5.5a1.8 1.8 0 0 0-2.5 0L4.8 15.8 4 20z",
  // the prototype's
  lockOpen: "M8 11V8a4 4 0 0 1 7.6-1.7M7 11h10v8H7z",
  plus: "M12 5v14M5 12h14",
  bin: "M5 7h14M10 7V4h4v3m-7 0 1 13h8l1-13",
  undo: "M8 5 3 10l5 5M3 10h11.5a4.5 4.5 0 0 1 0 9H10",
  help: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17v.5",
  info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v6M12 7.5v.5",
  sliders: "M4 7h9.5m4 0H20M4 17h3.5m4 0H20M17.5 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0zM11.5 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0z",
  columns: "M4 5h4.5v14H4zM9.75 5h4.5v14h-4.5zM15.5 5H20v14h-4.5z",
  chartLine: "M4 19h16M5 15l4-5 4 3 6-8",
  move: "M12 4v16M8 8l4-4 4 4M8 16l4 4 4-4",
  rowsClose: "M5 9h14M5 15h14M9 5l3 3 3-3M9 19l3-3 3 3",
  rowsOpen: "M5 9h14M5 15h14M9 6l3-3 3 3M9 18l3 3 3-3",
  moneyIn: "M12 4v10m-4-4 4 4 4-4M5 19h14",
  moneyOut: "M12 14V4m-4 4 4-4 4 4M5 19h14",
  arrowDown: "M12 5v14m-6-6 6 6 6-6",
  arrowUp: "M12 19V5m-6 6 6-6 6 6",
  tag: "M4 11.5V4.5h7l9 9-7 7-9-9zM8 8.2v.6",
  people: "M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM3.5 19c0-2.8 2.5-5 5.5-5s5.5 2.2 5.5 5M16 11a2.6 2.6 0 1 0 0-5.2M17 14.2c2.1.5 3.5 2.3 3.5 4.3",
  person: "M12 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM5 20c0-3.3 3.1-6 7-6s7 2.7 7 6",
  personPlus: "M10 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM3 20c0-3.3 3.1-6 7-6 1.5 0 2.9.4 4 1M18 13v6m-3-3h6",
  clock: "M12 7v5l3 2M4.5 12a7.5 7.5 0 1 0 2.2-5.3M4 5v4h4",
  equals: "M5 9h14M5 15h14",
};

export function Icon({ name, size = 16, style }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.7}
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"
         style={{ flex: "none", ...style }}>
      <path d={PATHS[name] || PATHS.info} />
    </svg>
  );
}
