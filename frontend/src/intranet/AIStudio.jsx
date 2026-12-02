/* AI Studio. The skill file is shared. The Claude project and the profile block are each agent's.
   Wording for Claude's own screens follows Anthropic's help ("Use skills in Claude" and
   "How can I create and manage projects"), for an individual account. */
import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";

import { getBlob, getJSON } from "../api.js";
import { Page, Panel } from "./ui.jsx";
import "./ai-studio.css";

function formatUpdated(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
}

async function saveFile(path, filename) {
  const blob = await getBlob(path);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename || "download";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function CopyBlock({ text, label }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }
  return (
    <div className="ut-copy">
      <pre>{text}</pre>
      <button type="button" className="ut-button secondary" onClick={copy}>
        {copied ? "Copied" : label}
      </button>
    </div>
  );
}

export default function AIStudio() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  function load() {
    setError("");
    getJSON("/intranet/ai-studio")
      .then(setData)
      .catch((err) => setError(err?.status === 404
        ? "AI Studio is not part of this workspace."
        : (err?.detail || "Could not load AI Studio.")));
  }

  useEffect(() => { load(); }, []);

  async function downloadSkill() {
    if (!data?.current || busy) return;
    setBusy("skill");
    setError("");
    try {
      await saveFile("/intranet/ai-studio/skill", data.current.filename || "utah-life-agent-brand.zip");
      load();
    } catch (err) {
      setError(err?.detail || "Could not download the skill.");
    } finally {
      setBusy("");
    }
  }

  async function downloadHeadshot() {
    if (!data?.headshot || busy) return;
    setBusy("photo");
    try {
      await saveFile(data.headshot.url, data.headshot.filename);
    } catch (err) {
      setError(err?.detail || "Could not download the headshot.");
    } finally {
      setBusy("");
    }
  }

  if (!data && !error) {
    return (
      <Page navId="ai-studio" title="AI Studio" subtitle="The agent brand skill, and your own Content Studio">
        <Panel title="AI Studio"><p className="ut-empty">Loading…</p></Panel>
      </Page>
    );
  }
  if (!data) {
    return (
      <Page navId="ai-studio" title="AI Studio">
        <Panel title="AI Studio"><p className="ut-empty">{error}</p></Panel>
      </Page>
    );
  }

  const current = data.current;
  const updated = formatUpdated(current?.updated_at);

  return (
    <Page navId="ai-studio" title="AI Studio"
          subtitle="The skill is shared. Your Claude project and your profile are yours.">
      {error ? <p className="ut-note" role="alert">{error}</p> : null}

      <Panel title="Get the skill"
             kicker={current ? current.version_label : "No file yet"}>
        {current ? (
          <>
            <p className="ut-ai-meta">
              <strong>{current.version_label}</strong>
              {updated ? <span>Updated {updated}</span> : null}
            </p>
            {current.changelog ? <p>{current.changelog}</p> : null}
            <div className="ut-ai-actions">
              <button type="button" className="ut-button primary" onClick={downloadSkill}
                      disabled={busy === "skill"}>
                {busy === "skill" ? "Downloading…" : "Download skill"}
              </button>
            </div>
          </>
        ) : (
          <p className="ut-empty">No skill file has been uploaded yet. An admin adds it in the console.</p>
        )}

        <ol className="ut-ai-steps">
          <li>Download the zip on this page. Each agent adds it to their own Claude account.</li>
          <li>
            In Claude, open Settings, then Capabilities. Turn on Code execution and file creation.
            The updated Settings layout calls this Create and edit files. Skills need it on.
          </li>
          <li>Open Customize, then Skills.</li>
          <li>
            Click +, then + Create skill, then Upload a skill, and choose the zip.
          </li>
          <li>
            {data.skill_key} appears in your skills list. Turn its switch on.
          </li>
        </ol>
      </Panel>

      <Panel title="Set up your Content Studio">
        <p>
          There is no shared starter project. You make your own, and you turn the skill on in it.
        </p>
        <ol className="ut-ai-steps">
          <li>
            Open <a href="https://claude.ai/projects" target="_blank" rel="noreferrer">Projects</a> and
            click + New Project. If you see Project coordinator, turn it off so this stays a classic
            project. Name it as below. Claude does not see the project name.
          </li>
          <li>In the project, click Set project instructions. Paste the block below and click Save instructions.</li>
          <li>Confirm {data.skill_key} is switched on under Customize, then Skills.</li>
          <li>Start a chat in the project and send the line below.</li>
        </ol>
        <CopyBlock text={data.project_name} label="Copy project name" />
        <CopyBlock text={data.project_instructions} label="Copy project instructions" />
        <CopyBlock text={data.setup_line} label="Copy setup line" />
      </Panel>

      <Panel title="Your profile">
        <p>
          This is the block from the skill&apos;s first-time setup, filled from your roster entry.
          A blank in brackets is a field the roster does not have. Fill it yourself.
          Save the block in your personal Claude memory or preferences, not in the project
          instructions. A shared project&apos;s instructions are seen by everyone who can open
          that project.
        </p>
        {!data.on_roster ? (
          <p className="ut-note">
            You are not on the roster yet, so the block has no name, title, office, phone or email.
            An admin adds you under People &amp; roster.
          </p>
        ) : null}
        <CopyBlock text={data.profile_block} label="Copy profile" />
        <div className="ut-ai-actions">
          {data.headshot ? (
            <button type="button" className="ut-button secondary" onClick={downloadHeadshot}
                    disabled={busy === "photo"}>
              {busy === "photo" ? "Downloading…" : "Download headshot"}
            </button>
          ) : (
            <NavLink className="ut-button secondary" to="/settings">Add a headshot in My settings</NavLink>
          )}
        </div>
        <p className="ut-note">
          Save the headshot on your own computer, then replace [where it&apos;s saved] in the
          profile block with that place. The roster does not know where you keep the file.
        </p>
      </Panel>

      <Panel title="Training">
        <p>The how-to for this skill is the Amplified training.</p>
        <div className="ut-ai-actions">
          <a className="ut-button primary" href={data.training_url} target="_blank" rel="noreferrer">
            Training
          </a>
        </div>
      </Panel>
    </Page>
  );
}
