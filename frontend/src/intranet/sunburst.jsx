import { useState } from "react";
import { NavLink } from "react-router-dom";

import DealsDrawer from "./numbers-drawer.jsx";

import sunburstLogo from "./assets/sunburst-ondark.png";
import { SUNBURST_FEATURED } from "./constants.js";
import { numbersGap } from "./numbers-gap.js";

/* THEIR ACTUAL LOGO, from the design pack -- assets/logos/sunburst-ondark.png, the variant drawn
 * for a dark panel, which is the only kind of panel we put it on.
 *
 * Two earlier versions of this were wrong in the same way: a CSS-bordered circle, then a ring
 * traced with stroke-dasharray. The second was close enough to read as their mark and was not it
 * -- the gaps sat on the wrong axis and the wordmark was DM Sans where theirs is custom lettering.
 * A trademark is the one thing in a UI you never approximate, because "nearly right" ships
 * looking legitimate.
 *
 * Imported rather than referenced by path so Vite fingerprints it and it cannot 404 after a
 * deploy. Sized by HEIGHT with width auto: the file is 200x56 and hard-coding both would squash
 * it the day they publish a logo with different proportions.
 */

/* Sunburst.
 *
 * Sunburst ships with Sisu and Sisu ships with this product's customers, so it is part of the
 * platform: every workspace gets it and there is nothing to configure. The link is DERIVED per
 * member on the server (services/sunburst) and handed over ready to use -- this page never builds
 * a URL, which is why there is no template to interpolate here.
 *
 * TWO LINKS. "Open my check-in" reopens the person's own ongoing conversation. A prompt card or the
 * Ask box uses Sisu's question link where the server hands one over (`ask_url`): the question
 * travels in the link and is sent on arrival, one click. Where it does not -- the setting is off
 * until Sisu's link is live on the host -- a card copies its question to the clipboard and opens
 * the conversation for you to paste, which works everywhere.
 */
/* Opening Sunburst, for the two screens that do it: the home band and this page.
 *
 * ONE IMPLEMENTATION. The band used to be four NavLinks to /sunburst, so a prompt on the home page
 * opened the tab, where the same prompt had to be clicked again to reach Sunburst. A prompt that
 * deep-links on one screen and navigates on the other is the kind of difference nobody notices
 * until somebody asks why their check-in takes three clicks.
 */
export function useSunburst(config) {
  const url = (config?.sunburst?.url || "").trim();
  const askUrl = (config?.sunburst?.ask_url || "").trim();
  const carries = Boolean(config?.sunburst?.carries_prompt);
  const [copied, setCopied] = useState("");

  function open(prompt) {
    const question = (prompt || "").trim();
    // ONE CLICK where Sisu's question link exists: a new chat, asked on arrival. The question is
    // encoded with encodeURIComponent because that is what Sisu decodes -- and the Ask box sends
    // whatever somebody typed, apostrophes, ampersands and line breaks included.
    if (question && askUrl) {
      window.open(`${askUrl}?input=${encodeURIComponent(question)}&autosend=true&view=fullscreen`,
                  "_blank", "noreferrer,noopener");
      return;
    }
    if (!url) return;
    if (!carries && prompt) {
      // Best effort: a blocked clipboard must not stop the link from opening.
      try {
        navigator.clipboard?.writeText(prompt);
        setCopied(prompt);
        setTimeout(() => setCopied(""), 4000);
      } catch { /* the window still opens */ }
    }
    window.open(url, "_blank", "noreferrer,noopener");
  }

  return { url, carries, copied, open };
}

export function SunburstBanner({ config, me, canConfigure }) {
  const numbers = config?.numbers || {};
  const own = numbers.own;
  const { url, copied, open } = useSunburst(config);
  const [week, setWeek] = useState(false);
  // WAS "Last week: 0 appointments set, 0 held, 0 under contract" -- three literal zeroes and an
  // instruction to configure sources, shown to everybody forever. It is their actual week now,
  // and somebody with no figures is told which reason it is instead of shown a row of noughts.
  const line = own
    ? `Last week: ${own.appointments_set} appointments set, ${own.appointments_held} held, `
      + `${own.new_contracts} under contract. Sunburst walks you through what worked, what `
      + "slipped, and what this week needs to look like."
    : `Sunburst reads your Sisu activity, and ${numbersGap(numbers, me, canConfigure).short}`;
  return (
    <section className="ut-sunburst">
      <div className="ut-sunburst-copy">
        {/* Lockup and eyebrow share a row -- the eyebrow sits BESIDE the mark, not under it. */}
        <div className="ut-sunburst-lockup">
          <img className="ut-sb-logo" src={sunburstLogo} alt="Sunburst" />
          <span className="ut-sunburst-kicker">Your AI business partner, inside Sisu</span>
        </div>
        <h2>Your Weekly Check-In Is Ready</h2>
        <p>{line}</p>
        <div className="ut-sunburst-actions">
          {/* Opens the conversation, not the tab that has a button that opens it. Where there is
              no conversation -- somebody who is not on the roster -- the tab is where the reason
              is written, so it stays a link to there. */}
          {url
            ? <button type="button" className="sun-solid" onClick={() => open("")}>Start My Check-In</button>
            : <NavLink className="sun-solid" to="/sunburst">Start My Check-In</NavLink>}
          <NavLink className="sun-outline" to="/sunburst">All Prompts</NavLink>
          {own ? (
            <button type="button" className="sun-outline" onClick={() => setWeek(true)}>See Last Week&apos;s Deals</button>
          ) : null}
        </div>
      </div>
      <DealsDrawer figure={week ? "week" : null} scope="own" onClose={() => setWeek(false)} />
      <div className="ut-sunburst-prompts">
        {SUNBURST_FEATURED.map((p) => (url ? (
          <button type="button" className="sun-prompt" key={p.kind} onClick={() => open(p.prompt)}>
            {p.title}
            {/* The one place the magenta appears on this band, besides a hover border. */}
            <span>{copied === p.prompt ? "Copied" : "\u2192"}</span>
          </button>
        ) : (
          <NavLink className="sun-prompt" key={p.kind} to="/sunburst">
            {p.title}
            <span>{"\u2192"}</span>
          </NavLink>
        )))}
      </div>
    </section>
  );
}
