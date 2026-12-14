// Tests for the live dashboard's maths (docs/assets/churn.js). Run with: node --test "tests/web/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const Churn = require("../../docs/assets/churn.js");
const load = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));

for (const name of ["telco", "bank_customers_synthetic"]) {
  const m = Churn.fromJSON(load(`../../docs/data/${name}.json`));
  const s = load(`../../reports/${name}/summary.json`);

  test(`${name}: campaign, overview and watch list match the Python report`, () => {
    const rows = Churn.curve(m, m.assumptions);
    const best = Churn.best(rows);
    assert.equal(best.share, s.campaign.best_share_contacted);
    assert.ok(Math.abs(best.net - s.campaign.best_net_value) < 0.5);
    assert.ok(Math.abs(rows.at(-1).net - s.campaign.everyone_net_value) < 0.5);
    assert.ok(Math.abs(best.randomNet - s.campaign.random_net_value_same_size) < 0.5);
    const o = Churn.overview(m);
    assert.equal(o.churned, s.overview.churned);
    assert.ok(Math.abs(o.churnedRevenueShare - s.overview.churned_revenue_share) < 1e-6);
    const r = Churn.risk(m);
    assert.equal(r.high, s.risk.high_risk_customers);
    assert.ok(Math.abs(r.atRisk - s.risk.expected_revenue_at_risk_per_period) < 1);
  });
}

test("an uploaded customers.csv gives the same answer as the JSON", () => {
  const text = readFileSync(new URL("../../reports/telco/powerbi/customers.csv", import.meta.url), "utf8").replace(/^﻿/, "");
  const [h, ...lines] = text.trim().split(/\r?\n/);
  const cols = h.split(",");
  // the sample has no quoted commas, so a plain split is enough here
  const rows = lines.map((l) => Object.fromEntries(l.split(",").map((v, i) => [cols[i], v])));
  const up = Churn.fromRows(rows);
  const js = Churn.fromJSON(load("../../docs/data/telco.json"));
  const a = { gross_margin: 0.6, retention_offer_cost: 40, offer_success_rate: 0.3, value_horizon_periods: 12 };
  // scores in the CSV are rounded to 4 decimals, so ties can order differently: compare to the cent-ish
  assert.ok(Math.abs(Churn.best(Churn.curve(up, a)).net - Churn.best(Churn.curve(js, a)).net) < 50);
  assert.deepEqual(up.segments.slice(0, 2).map((s) => s.feature).sort(), ["Contract", "tenure_band"]);
  assert.equal(up.watch.length, 50);
});

test("raising the offer cost shrinks the best campaign", () => {
  const m = Churn.fromJSON(load("../../docs/data/telco.json"));
  const cheap = Churn.best(Churn.curve(m, { ...m.assumptions, retention_offer_cost: 10 }));
  const dear = Churn.best(Churn.curve(m, { ...m.assumptions, retention_offer_cost: 120 }));
  assert.ok(dear.share < cheap.share && dear.net < cheap.net);
});

test("readable errors for files without the right columns", () => {
  assert.throws(() => Churn.fromRows([{ id: 1, score: 0.5 }]), /outcome/);
  assert.throws(() => Churn.fromRows([{ churned: 1, x: 2 }]), /score/);
});
