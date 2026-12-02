/* OUR JOINT VENTURES (board JV Partners; reference/jv-partners-mockup.png). Utah Life only.
 *
 * Two partner cards and the band underneath. The buttons open the partners' own sites: the same
 * addresses the launchpad tiles carry. The contact row names a role, not a person: nobody is
 * assigned from here, and a made-up name or territory on this page would be read as a fact.
 */
import merakiLogo from "./assets/logos/meraki-title.png";
import sympliLogo from "./assets/logos/sympli-mortgage.png";
import { PersonIcon } from "./followups.jsx";
import { PageHead } from "./ui.jsx";
import { JV_HOW, JV_PARTNERS } from "./utah-life/constants.js";

const LOGOS = { sympli: sympliLogo, meraki: merakiLogo };

/** The partner's address: its launchpad tile's when this person can see that tile. */
function partnerUrl(config, partner) {
  const tiles = (config?.content?.tool_groups || []).flatMap((group) => group.tools || []);
  const tile = tiles.find((tool) => String(tool.name || "").trim().toLowerCase() === partner.tile.toLowerCase());
  return (tile && tile.url) || partner.url;
}

function PartnerCard({ partner, url }) {
  return (
    <article className="ut-jv-card">
      <div className="ut-jv-top">
        <div className="ut-jv-brand">
          <img className={`ut-jv-logo ${partner.key}`} src={LOGOS[partner.key]} alt={partner.name} />
          <span className="ut-jv-tag">{partner.tag}</span>
        </div>
        <h2>{partner.name}</h2>
        <p>{partner.blurb}</p>
        <div className="ut-jv-actions">
          <a className="ut-button primary rf jv" href={url} target="_blank" rel="noreferrer noopener">{partner.actions[0]}</a>
          <a className="ut-button secondary rf jv" href={url} target="_blank" rel="noreferrer noopener">{partner.actions[1]}</a>
        </div>
      </div>
      <div className="ut-jv-bottom">
        <span className="ut-eb">Loop them in when</span>
        <ul>
          {partner.when.map((line) => <li key={line}><i aria-hidden="true" /><span>{line}</span></li>)}
        </ul>
        <span className="ut-eb ut-jv-contact-label">Your contact</span>
        <div className="ut-jv-contact">
          <span className="ut-jv-avatar" aria-hidden="true"><PersonIcon size={18} /></span>
          <span className="ut-jv-contact-text"><strong>{partner.contact}</strong><span>{partner.name}</span></span>
          <a className="ut-button secondary rf tight jv" href={partner.contact_url} target="_blank" rel="noreferrer noopener">Message</a>
        </div>
      </div>
    </article>
  );
}

export default function JVPartners({ config }) {
  return (
    <div className="ut-rf ut-jv">
      <PageHead eyebrow="Partners" title="Our Joint Ventures"
                sub="Sympli Mortgage and Meraki Title are our JV partners. When you bring them in early, the whole transaction stays under one roof, your client gets one point of contact, and the team shares in the result." />
      <div className="ut-jv-cards">
        {JV_PARTNERS.map((partner) => (
          <PartnerCard key={partner.key} partner={partner} url={partnerUrl(config, partner)} />
        ))}
      </div>
      <section className="ut-jv-how" aria-labelledby="ut-jv-how-h">
        <h2 id="ut-jv-how-h" className="ut-eb">How The JV Works</h2>
        <div>
          {JV_HOW.map((item) => (
            <div key={item.title}><h3>{item.title}</h3><p>{item.body}</p></div>
          ))}
        </div>
      </section>
    </div>
  );
}
