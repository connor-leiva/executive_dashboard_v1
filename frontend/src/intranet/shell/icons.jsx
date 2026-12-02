/* Line icons for the rail, 24px grid, 1.6 stroke, drawn in the text colour. Keyed by the `icon`
   field of each NAV_GROUPS item. An unknown key falls back to a plain page. */
const PATHS = {
  home: "M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z",
  wtd: "M12 3v2m0 14v2M3 12h2m14 0h2M5.6 5.6 7 7m10 10 1.4 1.4m0-12.8L17 7M7 17l-1.4 1.4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
  follow: "M9 12l2 2 4-4m6 2a9 9 0 1 1-18 0 9 9 0 0 1 18 0z",
  first30: "M5 21V4m0 0h12l-2 4 2 4H5",
  training: "M3 9l9-5 9 5-9 5-9-5zm4 2.5V16c1.5 1.5 3.2 2 5 2s3.5-.5 5-2v-4.5",
  sops: "M7 3h7l5 5v12a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zm7 0v5h5M9 13h6m-6 4h6",
  calendar: "M4 6h16v14H4zm0 4h16M8 3v4m8-4v4",
  tools: "M4 4h7v7H4zm9 0h7v7h-7zM4 13h7v7H4zm9 0h7v7h-7z",
  numbers: "M5 20V10m7 10V4m7 16v-7",
  coach: "M4 5h16v11H9l-5 4z",
  people: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zm-6 9c0-3.3 2.7-6 6-6s6 2.7 6 6m1-15.5a3.5 3.5 0 0 1 0 6.5m2 3.5c1.8.9 3 2.8 3 5",
  brand: "M12 3s6 6.2 6 10.5a6 6 0 0 1-12 0C6 9.2 12 3 12 3z",
  studio: "M4 20l4.2-.8L18.5 9a1.8 1.8 0 0 0 0-2.5L17.5 5.5a1.8 1.8 0 0 0-2.5 0L4.8 15.8 4 20z",
  requests: "M4 13l3-8h10l3 8v6H4zm0 0h5l1 2h4l1-2h5",
  partners: "M9 15.5a5.5 5.5 0 1 0 0-11 5.5 5.5 0 0 0 0 11zm6 4a5.5 5.5 0 1 0 0-11",
  page: "M7 3h7l5 5v12a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zm7 0v5h5",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zm9 2-4-4",
  close: "M6 6l12 12M18 6 6 18",
  ask: "M4 5h16v11H9l-5 4z",
  chevron: "M6 9l6 6 6-6",
  "chevron-up": "M6 15l6-6 6 6",
  video: "M8 5v14l11-7z",
  reading: "M5 6h14M5 10h14M5 14h9M5 18h11",
  document: "M7 3h7l5 5v12a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zm7 0v5h5",
  live: "M4 6h16v14H4zm0 4h16M8 3v4m8-4v4",
  task: "M9 12l2 2 4-4M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z",
  lock: "M8 11V8a4 4 0 0 1 8 0v3m-9 0h10v8H7z",
  check: "M5 12l5 5 9-10",
  play: "M9 7l7 5-7 5z",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  download: "M12 4v11m-5-5 5 5 5-5M5 20h14",
  collapse: "M15 6l-6 6 6 6",
  expand: "M9 6l6 6-6 6",
};

export function Icon({ name, size = 18, stroke = 1.6, className = "" }) {
  return (
    <svg className={className} width={size} height={size} viewBox="0 0 24 24" fill="none"
         stroke="currentColor" strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round"
         aria-hidden="true" focusable="false">
      <path d={PATHS[name] || PATHS.page} />
    </svg>
  );
}
