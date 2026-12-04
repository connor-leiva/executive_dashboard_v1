import React from "react";
import { CORE, NEUTRAL, TYPE } from "../../brand/axcion.jsx";
import { DOCS, LEGAL_FACTS } from "../legal.js";
import { body, h1Type, label, Section, displayType } from "../ui.jsx";

/* /privacy and /terms — Axcion's own documents.
 *
 * These replaced Spring Command Center's privacy.html and eula.html, which every host used to
 * serve with Spring's name and unfilled blanks. They are what Google's OAuth
 * verification and a customer's security review will read — so the text lives in legal.js, is
 * written only from what the code does. A fact only the company can supply is a named constant
 * in legal.js; until it is set the page reads around it in plain words instead of inventing it
 * (no company name, no governing law, no date). Naming the wrong company is worse than naming none.
 */

function Fact({ name }) {
  const f = LEGAL_FACTS[name] || {};
  return <>{f.value || f.fallback || ""}</>;
}

const hasFact = (name) => Boolean(LEGAL_FACTS[name]?.value);

/* A paragraph is a list of pieces: strings, or {fact: "name"} for a company fact. */
function Text({ parts }) {
  return (
    <>
      {(Array.isArray(parts) ? parts : [parts]).map((p, i) => (
        typeof p === "string" ? <React.Fragment key={i}>{p}</React.Fragment> : <Fact key={i} name={p.fact} />
      ))}
    </>
  );
}

const para = { ...body, fontSize: 16, lineHeight: 1.7, maxWidth: "68ch" };

function Block({ block }) {
  if (block.list) {
    return (
      <ul style={{ ...para, paddingLeft: 22, display: "grid", gap: 8 }}>
        {block.list.map((item, i) => <li key={i}><Text parts={item} /></li>)}
      </ul>
    );
  }
  if (block.table) {
    return (
      <div style={{ overflowX: "auto", maxWidth: "100%" }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 560, fontFamily: TYPE.text, fontSize: 14.5 }}>
          <thead>
            <tr>
              {block.table.head.map((h) => (
                <th key={h} scope="col" style={{
                  ...label, textAlign: "left", padding: "10px 12px 10px 0",
                  borderBottom: `1px solid ${NEUTRAL[200]}`,
                }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {block.table.rows.map((row) => (
              <tr key={row[0]}>
                {row.map((cell, i) => (
                  <td key={i} style={{
                    padding: "12px 12px 12px 0", verticalAlign: "top", lineHeight: 1.55,
                    color: i === 0 ? CORE.ink : NEUTRAL[600], fontWeight: i === 0 ? 600 : 400,
                    borderBottom: `1px solid ${NEUTRAL[100]}`,
                  }}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  return <p style={para}><Text parts={block} /></p>;
}

export default function Legal({ doc }) {
  const d = DOCS[doc];
  return (
    <Section style={{ paddingBottom: "clamp(56px, 8vw, 96px)" }}>
      <p style={{ ...label, color: CORE.cadet }}>Legal</p>
      <h1 style={{ ...displayType, fontSize: "clamp(36px, 5.4vw, 56px)", marginTop: 18 }}>{d.title}</h1>
      {hasFact("effectiveDate") ? (
        <p style={{ ...body, marginTop: 16 }}>
          Effective <Fact name="effectiveDate" />
        </p>
      ) : null}

      <p style={{ ...para, marginTop: 32 }}><Text parts={d.intro} /></p>

      <div style={{ display: "grid", gap: 40, marginTop: 44 }}>
        {d.sections.filter((s) => !s.requires || hasFact(s.requires)).map((s) => (
          <section key={s.h} aria-labelledby={`legal-${s.id}`} style={{ display: "grid", gap: 14 }}>
            <h2 id={`legal-${s.id}`} style={{ ...h1Type, fontSize: "clamp(20px, 2.4vw, 24px)" }}>{s.h}</h2>
            {s.blocks.map((b, i) => <Block key={i} block={b} />)}
          </section>
        ))}
      </div>
    </Section>
  );
}
