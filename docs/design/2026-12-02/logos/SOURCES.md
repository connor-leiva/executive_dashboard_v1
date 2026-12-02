# Launchpad logo sources

Pulled 2026-12-02 from the vendors' own sites (or, for Slack, Wikimedia Commons' copy of Slack's mark). All are the
vendors' trademarks; used here only to label links to those tools in Utah Life's private intranet.
Square-ish marks are preferred; wordmarks are listed where no usable mark exists. Team Calendar, Sunburst and Media
Request keep the custom line icons from the design (`Launchpad.dc.html`, `I` map).

| File | Tool(s) | Type | Size | Source |
|---|---|---|---|---|
| `slack.svg` | Slack | official hash mark, SVG, 4 brand colors | 127x127 vb | https://commons.wikimedia.org/wiki/Special:FilePath/Slack_icon_2019.svg (Slack_icon_2019.svg) |
| `sisu.svg` | Sisu | mark only, SVG, orange #FF5000 | 30x29 vb | Orange mark paths cut out of Sisu's own site logo: https://cdn.prod.website-files.com/5f4444910aa0ad6a50bb4f52/6994d5de83695abc5a2e4c10_logo-dark-mode-sisu.svg (from https://sisu.co) |
| `follow-up-boss.png` | Follow Up Boss | chevron mark, transparent | 256x256 | https://cdn.prod.website-files.com/644fec6f9633da07ea1323cb/660c9d9611500e8ebcccde2d_favicon.png (apple-touch-icon on https://www.followupboss.com) |
| `brivity.png` | Brivity | speech-bubble house mark, transparent | 512x512 (resized from 1200) | https://www.brivity.com/wp-content/uploads/2019/08/1200x1200-Brivity-Icon.png (site icon source on https://www.brivity.com) |
| `utahrealestate.png` | UtahRealEstate.com (MLS) | "URE" house icon, white rounded square | 96x96 | https://www.utahrealestate.com/site/img/common/favicon2-96x96.png (**lowest-res of the set; the site publishes nothing larger. Show it at 48px or smaller**) |
| `skyslope.svg` | SkySlope | "S" mark, SVG, blue | vector | https://skyslope.com/wp-content/uploads/2022/02/SkySlope_favicon.svg |
| `exp-realty.png` | My eXp, eXp World & Campus (per brief) | eXp Realty logo, transparent, trimmed | 600x312 | https://exprealty.ca/next/assets/images/eXp-Realty-logo.png (linked from https://www.exprealty.com) |
| `exp-world-mark.png` | optional alt for eXp World & Campus | black "X" app mark | 512x512 (resized from 1024) | https://exp.world/logo-1024x1024.png (apple-touch-icon on https://exp.world) |
| `place.png` | PLACE Academy, Our PLACE | PLACE "P" chevron mark | 374x373 | https://place.com/wp-content/uploads/2020/07/PLACE-Inc-favicon.png (site icon source on https://place.com) |
| `place-wordmark.png` | optional alt | PLACE wordmark, black, transparent | 699x125 | https://place.com/wp-content/uploads/2021/09/PLACE-web-logo.png |
| `canva.png` | Canva | "C" app icon, round, gradient | 193x192 | https://static.canva.com/domain-assets/canva/static/images/android-192x192-2.png (https://www.canva.com) |
| `sympli-mortgage.png` | Sympli Mortgage | wordmark ("sympli MORTGAGE"), navy, transparent | 700x130 | https://symplimortgage.com/wp-content/uploads/2026/01/6984f81b-867e-4f48-9315-8cf9fe5e7f3a.png (sticky-header logo on https://symplimortgage.com) |
| `meraki-title.png` | Meraki Title | wordmark with flame, black, transparent (white bg removed) | 900x209 | https://static.wixstatic.com/media/536485_a1ae93f47cd94155b8788e0a28c467e2~mv2.png (logo on https://www.merakititle.com) |
| `meraki-title-mark.png` | Meraki Title | flame mark only, black, transparent | 295x295 | Flame cropped out of the same Meraki logo file |

## Processing
Only mechanical edits: trim transparent margins, resize large rasters, make Meraki's white background transparent
(black-on-white to alpha), crop the Sisu and Meraki marks. No recoloring or redrawing. Every file was rendered in
headless Chrome to check it displays correctly.

## Notes / not ideal
- **Sympli Mortgage** and **Meraki Title** only publish wordmarks. Sympli's favicon "S" (32px, light-blue square) is
  not their brand mark, so it was not used. Use the wordmark in a wide slot, or the Meraki flame as the square icon.
- **UtahRealEstate.com**: 96px favicon only.
- **eXp**: the brief says one eXp Realty logo for both My eXp and eXp World & Campus; `exp-world-mark.png` is there if
  you want World & Campus to carry eXp World's own "X".
- Slack's SVG comes from Wikimedia Commons, not slack.com (Slack's press kit is a zip download behind a page).
- The older PNGs in `frontend/src/intranet/assets/logos/` are wide wordmarks, which is why the tiles looked off.
