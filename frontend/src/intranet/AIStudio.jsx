/* AI STUDIO (board AI Studio). Three steps, done once: get the skill, set up your Content Studio
   project, paste your profile.

   The skill file is shared (the console's AI Skill screen uploads each version). The Claude project
   and the profile block are each agent's own. Wording for Claude's own screens follows Anthropic's
   help ("Use skills in Claude" and "How can I create and manage projects"), for an individual
   account.

   WHICH STEPS ARE DONE is the person's own tick, kept with their other portal state
   (/intranet/state/ai_studio). Step 1 is done FOR A VERSION: a newer skill file opens it again,
   because the new zip has to be uploaded to Claude again. */
import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";

import { API_BASE, getBlob, getJSON, putJSON } from "../api.js";
import { useAuthedImage } from "../useAuthedImage.js";
import { initials } from "./people.js";
import { CopyButton, PageHead } from "./ui.jsx";
import "./ai-studio.css";

const MEMORY_LINE = "Remember this profile.";
const STEP_TITLES = ["Get The Skill", "Set Up Your Project", "Paste Your Profile"];

function formatDay(value) {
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

/** A changelog is one paragraph in the console. Its sentences are the list of what changed. */
function changes(text) {
  return String(text || "").split(/(?<=[.!?])\s+|\s*;\s+|\s+[•·]\s+/).map((line) => line.trim()).filter(Boolean);
}

function listOf(names) {
  if (names.length < 2) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/* The person's ticks. Read once; each change is written straight back. A support view cannot
   write, and an offline preview has nowhere to: the tick still shows for the visit. */
function useSteps() {
  const [steps, setSteps] = useState({});
  useEffect(() => {
    if (!API_BASE) return undefined;
    let live = true;
    getJSON("/intranet/state/ai_studio?state_key=global")
      .then((res) => { if (live && res?.value) setSteps(res.value); })
      .catch(() => {});
    return () => { live = false; };
  }, []);
  function save(next) {
    setSteps(next);
    if (!API_BASE) return;
    try {
      const sent = putJSON("/intranet/state/ai_studio", { state_key: "global", value: next });
      if (sent && sent.catch) sent.catch(() => {});
    } catch {
      /* a support view: shown, not saved */
    }
  }
  return [steps, save];
}

function Download() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 4v11m0 0 4.5-4.5M12 15l-4.5-4.5M5 20h14" /></svg>
  );
}

function StepHead({ n, step, title, id, onToggle }) {
  return (
    <div className="ut-ai-head">
      <div>
        <span className="ut-eb">Step {n} · {step.note}</span>
        <h2 id={id}>{title}</h2>
      </div>
      <button type="button" onClick={onToggle}
              className={`ut-button rf tight ${step.current ? "primary" : step.done ? "quiet" : "secondary"}`}>
        {step.done ? "Undo" : "Mark Done"}
      </button>
    </div>
  );
}

function Headshot({ headshot, name, busy, onDownload }) {
  const src = useAuthedImage(headshot ? headshot.url : null, getBlob);
  if (!headshot) {
    return (
      <>
        <div className="ut-ai-shot">
          <span className="ut-ai-photo none" aria-hidden="true">
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"
                 strokeLinecap="round" strokeLinejoin="round"><path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm-7 8c0-3.5 3-6 7-6s7 2.5 7 6" /></svg>
          </span>
          <span><strong>No Headshot On File</strong><span>Add one so your posts can carry your photo.</span></span>
        </div>
        <NavLink className="ut-button secondary rf" to="/settings">Add One In My Settings</NavLink>
      </>
    );
  }
  return (
    <>
      <div className="ut-ai-shot">
        {src
          ? <img className="ut-ai-photo" src={src} alt={`${name || "Your"} headshot`} />
          : <span className="ut-ai-photo fill" aria-hidden="true">{initials(name)}</span>}
        <span><strong>{headshot.filename}</strong><span>From your Who&rsquo;s Who profile</span></span>
      </div>
      <button type="button" className="ut-button secondary rf" onClick={onDownload} disabled={busy}>
        <Download />{busy ? "Downloading…" : "Download Headshot"}
      </button>
    </>
  );
}

export default function AIStudio({ me }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [earlier, setEarlier] = useState(false);
  const [ticks, saveTicks] = useSteps();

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

  const head = (
    <PageHead eyebrow="Marketing" title="AI Studio"
              sub="Set Claude up to make your posts in the Utah Life brand. Three steps, done once." />
  );

  if (!data && !error) {
    return (
      <div className="ut-rf ut-ai">
        {head}
        <section className="ut-rf-card ut-ai-loading" aria-busy="true" aria-label="Loading AI Studio">
          <span className="ut-sk" /><span className="ut-sk" /><span className="ut-sk" />
        </section>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="ut-rf ut-ai">
        {head}
        <section className="ut-rf-empty">
          <h2>AI Studio Could Not Be Loaded</h2>
          <p>{error}</p>
          <button type="button" className="ut-button secondary rf" onClick={load}>Try Again</button>
        </section>
      </div>
    );
  }

  const current = data.current;
  const released = formatDay(current?.updated_at);
  // A newer file than the one this person downloaded. Somebody who never downloaded one has
  // nothing to update: for them it is simply step 1.
  const newVersion = Boolean(data.notice && current && data.downloaded_version_label);
  const done = [
    Boolean(current && ticks.skill && ticks.skill === current.id),
    Boolean(ticks.project),
    Boolean(ticks.profile),
  ];
  const firstTodo = done.indexOf(false);
  const steps = STEP_TITLES.map((short, i) => ({
    short,
    done: done[i],
    current: i === firstTodo,
    note: done[i] ? "Done" : i === firstTodo ? (i === 0 && newVersion ? "Update ready" : "Up next") : "To do",
  }));
  const count = done.filter(Boolean).length;
  const toggle = (i) => {
    const next = { ...ticks };
    if (i === 0) next.skill = done[0] ? "" : (current?.id || "");
    if (i === 1) next.project = !done[1];
    if (i === 2) next.profile = !done[2];
    saveTicks(next);
  };

  const fields = data.profile_fields || [];
  const blanks = fields.filter((field) => field.blank && field.on_roster).map((field) => field.label);
  const yours = fields.filter((field) => field.blank && !field.on_roster).length;
  const log = changes(current?.changelog);
  const past = data.earlier_versions || [];

  return (
    <div className="ut-rf ut-ai">
      <PageHead eyebrow="Marketing" title="AI Studio"
                sub="Set Claude up to make your posts in the Utah Life brand. Three steps, done once."
                actions={(
                  <div className="ut-ai-progress">
                    <div><strong>{count} of 3 Steps</strong><span>{count === 3 ? "All done" : `${3 - count} to go`}</span></div>
                    <div className="ut-ai-track"><span className="ut-grow" style={{ transform: `scaleX(${count / 3})` }} /></div>
                  </div>
                )} />

      {error ? <p className="ut-note" role="alert">{error}</p> : null}

      <nav className="ut-ai-steps" aria-label="Setup steps">
        {steps.map((step, i) => (
          <a key={step.short} href={`#step-${i + 1}`} className={`${step.done ? "done" : ""}${step.current ? " current" : ""}`}
             onClick={(event) => {
               event.preventDefault();
               document.getElementById(`step-${i + 1}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
             }}>
            <span className="ut-ai-dot" aria-hidden="true">
              {step.done ? (
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"
                     strokeLinecap="round" strokeLinejoin="round"><path d="M5 12l5 5 9-10" /></svg>
              ) : i + 1}
            </span>
            <span><strong>{step.short}</strong><span>{step.note}</span></span>
          </a>
        ))}
      </nav>

      <section id="step-1" className="ut-rf-card ut-ai-step" aria-labelledby="step-1-h">
        <StepHead n={1} step={steps[0]} title="Get The Skill" id="step-1-h" onToggle={() => toggle(0)} />
        <div className="ut-ai-split">
          <div className="ut-ai-main">
            {current ? (
              <>
                <div className="ut-ai-file">
                  <span className="ut-ai-file-icon" aria-hidden="true">
                    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"
                         strokeLinecap="round" strokeLinejoin="round"><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z" /></svg>
                  </span>
                  <div>
                    <div>
                      <strong>Utah Life AI Studio Skill</strong>
                      {newVersion ? <span className="ut-ai-new">New Version</span> : null}
                    </div>
                    <span>{[`Version ${current.version_label}`, released ? `Released ${released}` : "", "ZIP"].filter(Boolean).join(" · ")}</span>
                  </div>
                </div>
                {newVersion ? (
                  <p className="ut-ai-band ut-in2">
                    You downloaded {data.downloaded_version_label}
                    {formatDay(data.downloaded_at) ? ` on ${formatDay(data.downloaded_at)}` : ""}.
                    {" "}Download this one and upload it to Claude again.
                  </p>
                ) : null}
                <div className="ut-ai-row">
                  <button type="button" className="ut-button primary rf" onClick={downloadSkill} disabled={busy === "skill"}>
                    <Download />{busy === "skill" ? "Downloading…" : "Download The Skill"}
                  </button>
                  <span className="ut-ai-quiet">Leave the ZIP zipped.</span>
                </div>
                {log.length || past.length ? (
                  <div className="ut-ai-log">
                    {log.length ? <span className="ut-eb">What changed in {current.version_label}</span> : null}
                    {log.map((line) => <div key={line}><i aria-hidden="true" /><span>{line}</span></div>)}
                    {past.length ? (
                      <button type="button" className="ut-ai-earlier ut-lk" aria-expanded={earlier}
                              onClick={() => setEarlier((open) => !open)}>
                        {earlier ? "Hide Earlier Versions" : "Earlier Versions →"}
                      </button>
                    ) : null}
                    {earlier ? past.map((row) => (
                      <div key={`${row.version_label}-${row.updated_at}`} className="ut-ai-past ut-in2">
                        <span><strong>{row.version_label}</strong>{formatDay(row.updated_at) ? ` · ${formatDay(row.updated_at)}` : ""}</span>
                        {row.changelog ? <span>{row.changelog}</span> : null}
                      </div>
                    )) : null}
                  </div>
                ) : null}
              </>
            ) : (
              <div className="ut-ai-nofile">
                <strong>No Skill File Yet</strong>
                <span>An admin uploads it in the console under AI Skill. It appears here as soon as they do.</span>
              </div>
            )}
          </div>
          <div className="ut-ai-side">
            <span className="ut-eb">Add it to Claude</span>
            <ol className="ut-ai-ol">
              <li><span aria-hidden="true">01</span><span>Open Claude and go to <strong>Customize</strong>, then <strong>Skills</strong>.</span></li>
              <li><span aria-hidden="true">02</span><span>Select the <strong>+</strong> button, then <strong>Create skill</strong>.</span></li>
              <li><span aria-hidden="true">03</span><span>Choose <strong>Upload a skill</strong> and pick the ZIP you just downloaded.</span></li>
              <li><span aria-hidden="true">04</span><span>Check that <strong>{data.skill_key}</strong> shows in your skills list and is switched on.</span></li>
            </ol>
            <p className="ut-ai-quiet">
              Skills need code execution turned on in Claude: Settings, then Capabilities, then Code
              execution and file creation.
            </p>
          </div>
        </div>
      </section>

      <section id="step-2" className="ut-rf-card ut-ai-step" aria-labelledby="step-2-h">
        <StepHead n={2} step={steps[1]} title="Set Up Your Content Studio Project" id="step-2-h" onToggle={() => toggle(1)} />
        <ol className="ut-ai-fields">
          <li>
            <div><span aria-hidden="true">01</span><span><strong>Name The Project</strong>
              <span>In Claude, open <a className="ut-lk" href="https://claude.ai/projects" target="_blank" rel="noreferrer noopener">Projects</a>, create a new project and give it this name. If you see Project coordinator, turn it off.</span></span></div>
            <div><code>{data.project_name}</code><CopyButton text={data.project_name} label="Copy Name" className="ut-button secondary rf tight" /></div>
          </li>
          <li>
            <div><span aria-hidden="true">02</span><span><strong>Add The Instructions</strong>
              <span>Paste this into the project&rsquo;s instructions and save. It is the same text for every agent.</span></span></div>
            <div><code className="tall">{data.project_instructions}</code><CopyButton text={data.project_instructions} label="Copy Instructions" className="ut-button secondary rf tight" /></div>
          </li>
          <li>
            <div><span aria-hidden="true">03</span><span><strong>Say The Word</strong>
              <span>Open a new chat in the project and send this.</span></span></div>
            <div><code>{data.setup_line}</code><CopyButton text={data.setup_line} label="Copy Message" className="ut-button secondary rf tight" /></div>
          </li>
        </ol>
      </section>

      <section id="step-3" className="ut-rf-card ut-ai-step" aria-labelledby="step-3-h">
        <StepHead n={3} step={steps[2]} title="Your Profile, Ready To Paste" id="step-3-h" onToggle={() => toggle(2)} />
        <div className="ut-ai-split">
          <div className="ut-ai-main wide">
            {!data.on_roster ? (
              <div role="status" className="ut-ai-band">
                <strong>You Are Not On The Roster Yet</strong>
                <span>So the block has no name, title, office, phone or email. An admin adds you under People &amp; Roster.</span>
              </div>
            ) : blanks.length ? (
              <div role="status" className="ut-ai-band">
                <strong>{blanks.length} {blanks.length === 1 ? "blank" : "blanks"} to fill</strong>
                <span>{listOf(blanks)} {blanks.length === 1 ? "is" : "are"} not in your roster profile. Fill the brackets after you paste.</span>
                <NavLink className="ut-lk" to="/settings">Update My Profile →</NavLink>
              </div>
            ) : null}
            <div className="ut-ai-profile">
              <div>
                <span className="ut-eb">From your roster profile</span>
                <CopyButton text={data.profile_block} label="Copy Profile" className="ut-button primary rf tight" />
              </div>
              <dl>
                {fields.map((field) => (
                  <div key={field.label}>
                    <dt>{field.label}:</dt>
                    <dd className={field.blank ? "blank" : ""}>{field.value}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <p className="ut-ai-quiet">
              Copy Profile copies this as the one line the skill&rsquo;s setup reads.
              {yours ? " The roster does not hold your website, Instagram, signature looks or where you saved your headshot: those brackets are always yours to fill." : ""}
            </p>
          </div>
          <div className="ut-ai-side">
            <div className="ut-ai-block">
              <span className="ut-eb">Headshot</span>
              <Headshot headshot={data.headshot} name={me?.name} busy={busy === "photo"} onDownload={downloadHeadshot} />
              {data.headshot ? (
                <p className="ut-ai-quiet">Save it on your computer, then put that place where the profile says [where it&rsquo;s saved].</p>
              ) : null}
            </div>
            <div className="ut-ai-block ruled">
              <span className="ut-eb">Keep it in your personal Claude memory</span>
              <p>
                Paste your profile into Claude once and ask it to remember it, so you do not paste it
                again. Keep it out of the project&rsquo;s instructions, which everyone who can open the
                project sees.
              </p>
              <div className="ut-ai-mem">
                <code>{MEMORY_LINE}</code>
                <CopyButton text={MEMORY_LINE} label="Copy" icon={false} className="ut-button secondary rf tight" />
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="ut-ai-train" aria-labelledby="ut-ai-train-h">
        <div>
          <span className="ut-eb">Training</span>
          <h2 id="ut-ai-train-h">Learn AI Studio In Amplified LMS</h2>
        </div>
        <a className="ut-button secondary rf" href={data.training_url} target="_blank" rel="noreferrer noopener">
          Open The Training
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"
               strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M8 16 18 6M10 6h8v8" /></svg>
        </a>
      </section>
    </div>
  );
}
