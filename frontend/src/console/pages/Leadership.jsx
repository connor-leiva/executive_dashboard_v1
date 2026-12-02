import { useEffect, useMemo, useState } from "react";

import { COPY } from "../constants.js";
import { useCreateLeadershipPost, useLeadershipPosts, usePatchLeadershipPost } from "../queries.js";
import { Button, EmptyState, ErrorState, Field, LoadingState, Panel } from "../ui.jsx";

const NEW_ID = "new";

function today() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

function formFromPost(post) {
  return {
    title: post?.title || "",
    body: post?.body || "",
    author: post?.author || "",
    posted_on: post?.posted_on || today(),
    link_url: post?.link_url || "",
    active: post?.active ?? true,
  };
}

function payload(form) {
  return {
    title: form.title.trim(),
    body: form.body.trim(),
    author: form.author.trim(),
    posted_on: form.posted_on,
    link_url: form.link_url.trim() || null,
    active: Boolean(form.active),
  };
}

export default function Leadership() {
  const postsQuery = useLeadershipPosts(true);
  const createMutation = useCreateLeadershipPost();
  const patchMutation = usePatchLeadershipPost();
  const posts = postsQuery.data?.items || [];
  const [selectedId, setSelectedId] = useState("");
  const [form, setForm] = useState(() => formFromPost(null));
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const selected = useMemo(
    () => posts.find((post) => post.id === selectedId) || null,
    [posts, selectedId],
  );
  const isNew = selectedId === NEW_ID || !selectedId;
  const busy = createMutation.isPending || patchMutation.isPending;

  useEffect(() => {
    if (selectedId || postsQuery.isPending || postsQuery.error) return;
    setSelectedId(posts.length ? posts[0].id : NEW_ID);
  }, [selectedId, posts, postsQuery.isPending, postsQuery.error]);

  useEffect(() => {
    if (!selectedId) return;
    setForm(formFromPost(selectedId === NEW_ID ? null : selected));
  }, [selectedId, selected]);

  function updateField(field, value) {
    setMessage("");
    setError("");
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function save(event) {
    event.preventDefault();
    setMessage("");
    setError("");
    try {
      if (isNew) {
        const created = await createMutation.mutateAsync(payload(form));
        setSelectedId(created.item.id);
        setMessage(COPY.leadershipCreated);
      } else {
        await patchMutation.mutateAsync({ postId: selected.id, body: payload(form) });
        setMessage(COPY.leadershipSaved);
      }
    } catch (err) {
      setError(err.detail || err.message);
    }
  }

  async function hide() {
    if (!selected) return;
    setMessage("");
    setError("");
    try {
      await patchMutation.mutateAsync({ postId: selected.id, body: { active: false } });
      setForm((current) => ({ ...current, active: false }));
      setMessage(COPY.leadershipSaved);
    } catch (err) {
      setError(err.detail || err.message);
    }
  }

  if (postsQuery.isPending) return <LoadingState />;
  if (postsQuery.error) {
    return <ErrorState title={COPY.leadershipError} onRetry={() => postsQuery.refetch()} />;
  }

  return (
    <div className="leadership-grid">
      <Panel
        title={COPY.leadershipTitle}
        action={<Button type="button" onClick={() => { setMessage(""); setSelectedId(NEW_ID); }}>{COPY.leadershipNew}</Button>}
      >
        <p className="launchpad-count">{COPY.leadershipHint}</p>
        {!posts.length ? <EmptyState title={COPY.leadershipEmpty} /> : null}
        <div className="launchpad-list">
          {posts.map((post) => (
            <div key={post.id} className={`tile-row ${post.id === selectedId ? "selected" : ""} ${post.active ? "" : "inactive"}`}>
              <button
                type="button"
                className="tile-row-main"
                onClick={() => { setMessage(""); setSelectedId(post.id); }}
              >
                <span>
                  <strong>{post.title}</strong>
                  <small>{post.author} · {post.posted_on}{post.active ? "" : " · inactive"}</small>
                </span>
              </button>
            </div>
          ))}
        </div>
      </Panel>

      <Panel title={isNew ? COPY.leadershipCreate : COPY.leadershipSave}>
        <form className="tile-form" onSubmit={save}>
          <Field label={COPY.leadershipTitleField}>
            <input value={form.title} required maxLength={160} onChange={(event) => updateField("title", event.target.value)} />
          </Field>
          <Field label={COPY.leadershipBody}>
            <textarea value={form.body} required maxLength={2000} rows={5} onChange={(event) => updateField("body", event.target.value)} />
          </Field>
          <Field label={COPY.leadershipAuthor}>
            <input value={form.author} required maxLength={80} onChange={(event) => updateField("author", event.target.value)} />
          </Field>
          <Field label={COPY.leadershipDate}>
            <input type="date" value={form.posted_on} required onChange={(event) => updateField("posted_on", event.target.value)} />
          </Field>
          <Field label={COPY.leadershipLink}>
            <input value={form.link_url} placeholder="https://" onChange={(event) => updateField("link_url", event.target.value)} />
          </Field>
          <label className="tile-active">
            <input type="checkbox" checked={form.active} onChange={(event) => updateField("active", event.target.checked)} />
            <span>{COPY.leadershipActive}</span>
          </label>
          {message ? <p className="roster-form-message">{message}</p> : null}
          {error ? <p className="console-form-error">{error}</p> : null}
          <div className="tile-form-actions">
            <Button type="submit" tone="primary" busy={busy}>
              {isNew ? COPY.leadershipCreate : COPY.leadershipSave}
            </Button>
            {!isNew ? (
              <Button type="button" disabled={!selected?.active} busy={patchMutation.isPending} onClick={hide}>
                {COPY.leadershipHide}
              </Button>
            ) : null}
          </div>
        </form>
      </Panel>
    </div>
  );
}
