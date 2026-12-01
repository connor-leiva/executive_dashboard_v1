import assert from "node:assert/strict";
import test from "node:test";

import { contrast } from "../color.js";
import { NEUTRAL, contrastReport, deriveTokens, isNeutral } from "./tokens.js";

const UTAH_LIFE = { ink: "#171E22", brand: "#395262", accent: "#AECBD4", canvas: "#EAE7E6" };
const SECOND = { ink: "#193056", brand: "#193056", accent: "#508DE2", canvas: "#F4F6F9" };
const otherPalettes = [
  { ink: "#2B1B3D", brand: "#7A4E9B", accent: "#E0C36B", canvas: "#F4EFE8" },
  { ink: "#101820", brand: "#E0C36B", accent: "#0E7C66", canvas: "#FFFFFF" },
  { ink: "#0B2E2A", brand: "#C2410C", accent: "#FDE68A", canvas: "#FAF7F2" },
];

for (const [name, palette] of [["neutral", NEUTRAL], ["Utah Life", UTAH_LIFE],
  ["second", SECOND], ...otherPalettes.map((p, i) => [`other ${i + 1}`, p])]) {
  test(`every text token reads at 4.5:1 or better: ${name}`, () => {
    const t = deriveTokens(palette);
    const pairs = [
      ["--onbrand", "--brand"], ["--onink", "--ink"], ["--deep", "--soft"],
      ["--body", "--page"], ["--body", "--card"], ["--muted", "--page"], ["--muted", "--card"],
      ["--rail-text", "--rail"], ["--rail-dim", "--rail"], ["--ink", "--page"],
    ];
    pairs.forEach(([fg, bg]) => {
      assert.ok(contrast(t[fg], t[bg]) >= 4.5, `${fg} on ${bg}: ${contrast(t[fg], t[bg]).toFixed(2)}`);
    });
    // Non-text: the progress bar and the rail's active marker reach 3:1 where they sit.
    assert.ok(contrast(t["--bar"], t["--card"]) >= 3 || t["--bar"] === t["--brand"]);
  });
}

test("Utah Life's button text reads at 8.2:1, as the prototype's Brand tab says", () => {
  const report = contrastReport(UTAH_LIFE);
  assert.equal(report.find((r) => r.key === "button").ratio.toFixed(1), "8.2");
  assert.equal(report.every((r) => r.ok), true);
});

test("the two prototype palettes derive their own soft fill, chip text and progress bar", () => {
  const ul = deriveTokens(UTAH_LIFE);
  const sy = deriveTokens(SECOND);
  assert.equal(ul["--bar"], UTAH_LIFE.brand);      // a pale accent cannot carry a bar on white
  assert.equal(sy["--bar"], SECOND.accent);        // a strong one can
  assert.equal(sy["--deep"], SECOND.brand);        // navy already reads on its soft fill
  assert.notEqual(ul["--soft"], sy["--soft"]);
});

test("an empty or neutral palette keeps the stylesheet; anything else is derived", () => {
  assert.equal(isNeutral({}), true);
  assert.equal(isNeutral(NEUTRAL), true);
  assert.equal(isNeutral({ ...NEUTRAL, gold: "#C9A227" }), true);
  assert.equal(isNeutral(UTAH_LIFE), false);
});

test("a failing Brand is reported before save", () => {
  const report = contrastReport({ ...UTAH_LIFE, brand: "#777777" });
  assert.equal(report.find((r) => r.key === "button").ok, false);
});
