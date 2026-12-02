/* The skill zip agents download from AI Studio. A new upload is a new row. The
   previous file stays, and agents receive the newest one. */
import { useState } from "react";

import { useAiSkill, useUploadAiSkill } from "../queries.js";
import { Button, EmptyState, ErrorState, Field, LoadingState, Panel } from "../ui.jsx";

function formatUpdated(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export default function AiSkill() {
  const query = useAiSkill(true);
  const upload = useUploadAiSkill();
  const [version, setVersion] = useState("");
  const [changelog, setChangelog] = useState("");
  const [file, setFile] = useState(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  if (query.isLoading) return <LoadingState />;
  if (query.isError) {
    const missing = query.error?.status === 404;
    return (
      <ErrorState
        title={missing ? "AI skill is only for the Utah Life workspace." : (query.error.message || "Could not load the skill.")}
        onRetry={missing ? undefined : () => query.refetch()}
      />
    );
  }

  const current = query.data?.current;
  const versions = query.data?.versions || [];

  async function submit(event) {
    event.preventDefault();
    setMessage("");
    setError("");
    if (!file) {
      setError("Choose a .zip file.");
      return;
    }
    try {
      await upload.mutateAsync({
        version_label: version.trim(),
        changelog: changelog.trim(),
        file,
      });
      setVersion("");
      setChangelog("");
      setFile(null);
      event.target.reset();
      setMessage("Uploaded. Agents download this version from AI Studio.");
    } catch (err) {
      setError(err.message || "Could not upload the skill.");
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <Panel title="Current Skill">
        {current ? (
          <>
            <p><strong>{current.version_label}</strong> · {formatUpdated(current.updated_at)}</p>
            {current.changelog ? <p>{current.changelog}</p> : null}
            <p>{current.filename} · {current.byte_size} bytes</p>
          </>
        ) : (
          <EmptyState title="No skill file yet. Agents cannot download one until you upload it." />
        )}
      </Panel>

      <Panel title="Upload A Version">
        <form onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <Field label="Version label">
            <input value={version} onChange={(e) => setVersion(e.target.value)} required maxLength={40}
                   placeholder="v1" />
          </Field>
          <Field label="Changelog">
            <input value={changelog} onChange={(e) => setChangelog(e.target.value)} maxLength={500}
                   placeholder="Short note for agents" />
          </Field>
          <Field label="Skill zip">
            <input type="file" accept=".zip,application/zip" required
                   onChange={(e) => setFile(e.target.files?.[0] || null)} />
          </Field>
          {error ? <p role="alert">{error}</p> : null}
          {message ? <p role="status">{message}</p> : null}
          <Button type="submit" tone="primary" busy={upload.isPending}>Upload</Button>
        </form>
      </Panel>

      {versions.length > 1 ? (
        <Panel title="Earlier Versions">
          <ul>
            {versions.slice(1).map((item) => (
              <li key={item.id}>
                <strong>{item.version_label}</strong> · {formatUpdated(item.updated_at)}
                {item.changelog ? ` · ${item.changelog}` : ""}
              </li>
            ))}
          </ul>
        </Panel>
      ) : null}
    </div>
  );
}
