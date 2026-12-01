/* PORTAL APPEARANCE (spec 5.4; boards ConsoleHead, ConsoleBrand, ConsoleWording, ConsoleLayout,
 * ConsoleCourses). Was "Brand & identity".
 *
 * Four tabs over ONE draft, so moving between tabs never loses an edit, and one Save. LIVE ON SAVE:
 * there is no publish step for any of it. PATCH /console/workspace stores the workspace's colours,
 * names and appearance, and the portal reads them straight off the row on its next load. A course's
 * summary or lead (Courses tab) is saved to that course, which publishes the way a course does.
 * Logos and course covers upload the moment they are picked.
 *
 * Nothing on this screen names a workspace: every value it shows is this workspace's own data or
 * the product's default. */
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { changes, formFrom, workspacePatch } from "../appearanceForm.js";
import { APPEARANCE_TABS as TABS, COPY } from "../constants.js";
import {
  useCourseCover, useCourses, useMembers, usePatchCourse, usePatchWorkspace, useUploadWorkspaceLogo,
  useWorkspace,
} from "../queries.js";
import { Button, ErrorState, LoadingState } from "../ui.jsx";
import BrandTab, { contrastRows } from "./appearance/BrandTab.jsx";
import CoursesTab from "./appearance/CoursesTab.jsx";
import LayoutTab from "./appearance/LayoutTab.jsx";
import WordingTab from "./appearance/WordingTab.jsx";

function courseBody(fields) {
  const body = {};
  if ("summary" in fields) body.summary = (fields.summary || "").trim() || null;
  if ("led_by_member_id" in fields) body.led_by_member_id = fields.led_by_member_id || null;
  return body;
}

export default function BrandIdentity() {
  const workspace = useWorkspace(true);
  const courses = useCourses(true);
  const members = useMembers({ filter: "active" }, true);
  const saveWorkspace = usePatchWorkspace();
  const patchCourse = usePatchCourse();
  const upload = useUploadWorkspaceLogo();
  const coverUpload = useCourseCover();
  const [params, setParams] = useSearchParams();
  const tab = TABS.some((t) => t.key === params.get("tab")) ? params.get("tab") : "brand";
  const [saved, setSaved] = useState(null);
  const [draft, setDraft] = useState(null);
  const [status, setStatus] = useState({ kind: "", text: "" });
  const [saving, setSaving] = useState(false);

  // What is saved follows the server; the draft is set once, so a logo upload (which refetches the
  // workspace) never throws away an edit in progress.
  useEffect(() => {
    if (!workspace.data) return;
    setSaved(formFrom(workspace.data));
    setDraft((was) => was || formFrom(workspace.data));
  }, [workspace.data]);

  const pending = useMemo(() => (draft && saved ? changes(draft, saved) : []), [draft, saved]);
  const dirty = pending.length > 0;

  // Leaving with unsaved edits asks first.
  useEffect(() => {
    if (!dirty) return undefined;
    const warn = (event) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  if (workspace.isLoading || (!draft && !workspace.isError)) return <LoadingState title={COPY.loading} />;
  if (workspace.isError) return <ErrorState title={COPY.brandError} onRetry={() => workspace.refetch()} />;

  const rows = contrastRows(draft.palette);
  const unreadable = !rows || rows.some((row) => !row.ok);
  const blocked = unreadable ? "Fix the colours on the Brand tab first: every contrast check must pass."
    : !draft.portal_name.trim() ? "The portal needs a name (Wording tab)."
      : "";

  async function save() {
    setStatus({ kind: "", text: "" });
    setSaving(true);
    let next = saved;
    const left = { ...draft.courses };
    try {
      const body = workspacePatch(draft, saved);
      if (Object.keys(body).length) {
        const res = await saveWorkspace.mutateAsync(body);
        next = formFrom(res?.item || res);
      }
      for (const [courseId, fields] of Object.entries(draft.courses)) {
        await patchCourse.mutateAsync({ courseId, body: courseBody(fields) });
        delete left[courseId];
      }
      setSaved(next);
      setDraft({ ...next, courses: {} });
      setStatus({ kind: "ok", text: "Saved. Members see it on their next load." });
    } catch (err) {
      // Whatever did save stays saved; what did not stays in the draft to try again.
      setSaved(next);
      setDraft((d) => ({ ...d, courses: left }));
      setStatus({ kind: "error", text: err.message || COPY.loadFailed });
    } finally {
      setSaving(false);
    }
  }

  const props = { draft, setDraft };
  return (
    <div className="pa-page">
      <div className="pa-head">
        <p className="pa-intro">
          How your team&apos;s portal looks, what things are called and what shows. Changes go live
          for members as soon as you save.
        </p>
        <div className="pa-actions">
          <span className={`pa-pill${dirty ? " dirty" : ""}`} role="status">
            {dirty ? `${pending.length} unsaved ${pending.length === 1 ? "change" : "changes"}` : "All changes saved"}
          </span>
          <a className="console-button pa-preview-link" href="/intranet/" target="_blank" rel="noreferrer">Preview portal</a>
          <Button tone="primary" busy={saving} disabled={!dirty || Boolean(blocked)} onClick={save}
                  title={blocked || undefined}>
            Save changes
          </Button>
        </div>
      </div>
      <nav className="pa-tabs" aria-label="Portal appearance">
        {TABS.map((t) => (
          <button key={t.key} type="button" aria-current={tab === t.key ? "page" : undefined}
                  className={tab === t.key ? "on" : ""}
                  onClick={() => setParams(t.key === "brand" ? {} : { tab: t.key }, { replace: true })}>
            {t.label}
          </button>
        ))}
      </nav>
      {status.text || (dirty && blocked) ? (
        <p className={`pa-status ${status.kind || "warn"}`} role={status.kind === "error" ? "alert" : "status"}>
          {status.text || blocked}
        </p>
      ) : null}

      {tab === "brand" ? (
        <BrandTab {...props} workspace={workspace.data} courses={courses.data?.items || []} upload={upload} />
      ) : null}
      {tab === "wording" ? <WordingTab {...props} /> : null}
      {tab === "layout" ? <LayoutTab {...props} /> : null}
      {tab === "courses" ? (
        <CoursesTab {...props} courses={courses.data?.items || []} members={members.data?.items || []}
                    coverUpload={coverUpload} />
      ) : null}
    </div>
  );
}
