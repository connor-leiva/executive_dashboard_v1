/* What a lesson shows: its article, its video and its handouts. Moved unchanged from
   IntranetApp.jsx; the screens around them are in Lesson.jsx. */
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { fileUrl, getBlob, getJSON } from "../../api.js";
import { attachmentDownloadName } from "../training.js";

/* An authored body, with its links behaving.
 *
 * WHY A CLICK HANDLER AND NOT `target` IN THE MARKUP. Whether a link leaves the portal is a
 * RENDER decision made from the href, so storing `target`/`rel` on the anchor would put that
 * decision in the database as well as here -- and only one of the two would ever be updated. The
 * sanitizer keeps `href` and nothing else for exactly this reason.
 *
 * An internal `/…` link routes client-side, which is the whole point of it being internal: a full
 * page load would drop the member out of the portal shell and back through the login check.
 * Everything else opens in a new tab with `noopener`, so the article they were reading is still
 * there when they come back.
 */
export function LessonArticle({ html }) {
  const navigate = useNavigate();

  /* Heading anchors, and a contents list once there are enough of them to be worth one.
   *
   * DONE AT RENDER, not stored. An `id` is a link target, which is a property of the page rather
   * than of the document -- and the sanitizer strips `id` precisely so an author cannot collide
   * with the portal's own. Three is the threshold because one or two headings are already visible
   * on screen, and a contents list of two entries is furniture. */
  const { body, contents } = useMemo(() => {
    const seen = new Map();
    const found = [];
    const withIds = (html || "").replace(/<h2>([\s\S]*?)<\/h2>/g, (whole, inner) => {
      const text = inner.replace(/<[^>]*>/g, "").trim();
      let slug = text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")
        || `section-${found.length + 1}`;
      // Two headings with the same words would otherwise share an id, and the second link would
      // scroll to the first.
      const n = (seen.get(slug) || 0) + 1;
      seen.set(slug, n);
      if (n > 1) slug = `${slug}-${n}`;
      found.push({ slug, text });
      return `<h2 id="${slug}">${inner}</h2>`;
    });
    return { body: withIds, contents: found.length >= 3 ? found : [] };
  }, [html]);

  function onClick(event) {
    const anchor = event.target.closest?.("a[href]");
    if (!anchor || event.defaultPrevented) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    const href = anchor.getAttribute("href") || "";
    if (href.startsWith("/")) {
      event.preventDefault();
      navigate(href);
      return;
    }
    if (/^https?:/i.test(href)) {
      event.preventDefault();
      window.open(href, "_blank", "noopener,noreferrer");
    }
    // mailto: and anything else the sanitizer allowed is left to the browser.
  }

  return (
    <>
      {contents.length ? (
        <nav className="ut-contents" aria-label="On this page">
          <span>On This Page</span>
          <ol>
            {contents.map((item) => (
              <li key={item.slug}>
                <a href={`#${item.slug}`} onClick={(e) => {
                  // Not a route change: a hash link that went through the router would remount
                  // the lesson and lose the scroll position it was trying to set.
                  e.preventDefault();
                  document.getElementById(item.slug)
                    ?.scrollIntoView({ behavior: "smooth", block: "start" });
                }}>{item.text}</a>
              </li>
            ))}
          </ol>
        </nav>
      ) : null}
      <article
        className="ut-lesson-body-copy"
        onClick={onClick}
        // eslint-disable-next-line react/no-danger
        dangerouslySetInnerHTML={{ __html: body }}
      />
    </>
  );
}

/* An uploaded video. The library payload names a grant route, not a file URL: a signature minted
   when the course list loaded would expire while somebody was still choosing a lesson, and a
   <video> cannot send the session header. This fetches the grant with the session, then points
   the element at the short-lived URL — a bucket URL when storage is configured, which is what
   answers Range and seek, or a ticketed stream on the API in local dev. One retry covers a URL
   that expired mid-lesson. */
export function VideoPoster({ title }) {
  return (
    <div className="ut-player-poster" role="status">
      <span>Video</span>
      <strong>{title}</strong>
    </div>
  );
}

export function HostedVideo({ stream, title }) {
  const [src, setSrc] = useState("");
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let alive = true;
    setSrc("");
    setError("");
    setReady(false);
    getJSON(stream)
      .then((body) => {
        if (!alive) return;
        const url = body && body.url;
        if (!url) {
          setError("This video is not available.");
          return;
        }
        setSrc(url.startsWith("http") ? url : fileUrl(url));
      })
      .catch(() => {
        if (alive) setError("This video could not be loaded.");
      });
    return () => { alive = false; };
  }, [stream, attempt]);

  if (error) {
    return <div className="ut-player-link"><p>{error}</p></div>;
  }
  return (
    <>
      {!src || !ready ? <VideoPoster title={title} /> : null}
      {src ? (
        <video
          controls
          playsInline
          preload="metadata"
          src={src}
          referrerPolicy="no-referrer"
          onLoadedMetadata={() => setReady(true)}
          onError={() => {
            if (attempt < 1) setAttempt(1);
            else setError("This video could not be played.");
          }}
        />
      ) : null}
    </>
  );
}

/* A handout. A link is the author's URL; a file is fetched through our own authenticated route,
   because a bare href sends no Authorization header and 401s. */
export function LessonAttachment({ attachment }) {
  const [busy, setBusy] = useState(false);
  const note = attachment.note
    || (attachment.byte_size ? `${Math.max(1, Math.round(attachment.byte_size / 1024))} KB` : "");
  const badge = attachment.kind === "link"
    ? "Link"
    : (attachment.content_type || "").includes("pdf") ? "PDF" : "File";

  if (attachment.kind === "link") {
    return (
      <a className="ut-attach" href={attachment.url} target="_blank" rel="noreferrer noopener">
        <span className="ut-attach-badge">{badge}</span>
        <strong>{attachment.title}</strong>
        <em>{note}</em>
      </a>
    );
  }

  async function download() {
    if (busy) return;
    setBusy(true);
    try {
      const blob = await getBlob(attachment.url);
      const href = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = href;
      a.download = attachmentDownloadName(attachment);
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(href);
    } finally {
      setBusy(false);
    }
  }

  return (
    <button type="button" className="ut-attach" onClick={download} disabled={busy}>
      <span className="ut-attach-badge">{badge}</span>
      <strong>{attachment.title}</strong>
      <em>{busy ? "Downloading…" : note}</em>
    </button>
  );
}
