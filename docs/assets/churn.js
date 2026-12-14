/* Churn dashboard maths: the same campaign backtest as churnkit/business.py, in the browser.
   Pure functions so they can be tested in Node (tests/web/churn.test.mjs).

   Customers are ranked from riskiest to safest by their out-of-fold churn score. For a campaign that
   contacts the riskiest k customers:
     value kept = revenue of the churners among them x gross margin x success rate x months of value
     cost       = k x cost per contact
     net value  = value kept - cost
*/
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.Churn = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /** Customers from the toolkit's dashboard JSON (already sorted riskiest first). */
  function fromJSON(d) {
    const c = d.customers;
    const n = c.n;
    const y = new Uint8Array(n);
    for (let i = 0; i < n; i++) y[i] = c.churned.charCodeAt(i) === 49 ? 1 : 0;
    return {
      name: d.project.name, description: d.project.description || "",
      assumptions: Object.assign({}, d.assumptions),
      y, score: Float64Array.from(c.score), revenue: c.revenue ? Float64Array.from(c.revenue) : null,
      segments: d.segments || [], watch: d.watch || [], model: d.model || null, generatedAt: d.generated_at,
    };
  }

  const pick = (headers, names) => headers.find((h) => names.includes(h.trim().toLowerCase().replace(/[\s-]+/g, "_")));
  function num(v) { const s = String(v ?? "").trim().replace(/[,\s]/g, ""); return s === "" ? NaN : Number(s); }
  function flag(v) {
    const s = String(v ?? "").trim().toLowerCase();
    if (["1", "yes", "y", "true", "churned", "left", "exited"].includes(s)) return 1;
    if (["0", "no", "n", "false", "stayed", "active", "retained"].includes(s)) return 0;
    return NaN;
  }

  /** Customers from an uploaded CSV: the toolkit's powerbi/customers.csv, or any file with
      an outcome column, a churn score column and (optionally) revenue and an ID. */
  function fromRows(rows, { minShare = 0.02, maxCategories = 30 } = {}) {
    if (!rows.length) throw new Error("The file is empty.");
    const headers = Object.keys(rows[0]);
    const yCol = pick(headers, ["churned", "churn", "exited", "left", "target", "is_churn", "attrition"]);
    const sCol = pick(headers, ["churn_score", "score", "probability", "churn_probability", "risk_score", "prediction"]);
    const rCol = pick(headers, ["revenue", "revenue_per_period", "monthly_revenue", "monthlycharges", "monthly_charges", "mrr", "arpu"]);
    const idCol = pick(headers, ["customer_id", "customerid", "client_id", "id", "account_id"]);
    if (!yCol) throw new Error("Couldn't find the outcome column. Name it churned (1 = left, 0 = stayed).");
    if (!sCol) throw new Error("Couldn't find the score column. Name it churn_score (0 to 1), e.g. from churnkit's powerbi/customers.csv.");
    const recs = [];
    let bad = 0;
    for (const r of rows) {
      const y = flag(r[yCol]), s = num(r[sCol]), rev = rCol ? num(r[rCol]) : 0;
      if (!isFinite(y) || !isFinite(s) || s < 0 || s > 1) { bad++; continue; }
      recs.push({ r, y, s, rev: isFinite(rev) ? rev : 0 });
    }
    if (recs.length < 20) throw new Error("Fewer than 20 usable rows. Check that churned is 0/1 and churn_score is between 0 and 1.");
    if (!recs.some((x) => x.y === 1)) throw new Error("No churned customers in the file, so there is nothing to backtest.");
    recs.sort((a, b) => b.s - a.s);
    const n = recs.length;
    const out = {
      name: "Your file", description: "", assumptions: null,
      y: Uint8Array.from(recs.map((x) => x.y)), score: Float64Array.from(recs.map((x) => x.s)),
      revenue: rCol ? Float64Array.from(recs.map((x) => x.rev)) : null,
      model: null, skipped: bad,
    };
    // segments: text-like columns with a handful of values
    const skip = new Set([yCol, sCol, rCol, idCol, "risk_band", "tenure"].filter(Boolean));
    const segs = [];
    for (const h of headers) {
      if (skip.has(h)) continue;
      const counts = new Map();
      for (const x of recs) {
        const k = String(x.r[h] ?? "").trim() || "(blank)";
        const c = counts.get(k) || [0, 0];
        c[0]++; c[1] += x.y;
        counts.set(k, c);
      }
      if (counts.size < 2 || counts.size > maxCategories) continue;
      const segments = [...counts].filter(([, c]) => c[0] / n >= minShare)
        .map(([name, c]) => ({ name, customers: c[0], churn_rate: c[1] / c[0] }));
      if (segments.length < 2) continue;
      const numeric = segments.every((s) => s.name !== "" && isFinite(+s.name));
      segments.sort((a, b) => (numeric ? a.name - b.name : b.churn_rate - a.churn_rate));
      const rates = segments.map((s) => s.churn_rate);
      segs.push({ feature: h, label: h, segments, strength: Math.max(...rates) - Math.min(...rates) });
    }
    segs.sort((a, b) => b.strength - a.strength);
    out.segments = segs.slice(0, 8);
    out.watch = recs.filter((x) => x.y === 0)
      .map((x) => ({ id: idCol ? x.r[idCol] : "", churn_score: x.s, risk_band: band(x.s), revenue_per_period: rCol ? x.rev : null, expected_revenue_at_risk: rCol ? x.s * x.rev : null }))
      .sort((a, b) => (rCol ? b.expected_revenue_at_risk - a.expected_revenue_at_risk : b.churn_score - a.churn_score))
      .slice(0, 50);
    return out;
  }

  const band = (s) => (s >= 0.5 ? "High" : s >= 0.25 ? "Medium" : "Low");

  function overview(m) {
    const n = m.y.length;
    let churned = 0, rev = 0, churnedRev = 0;
    for (let i = 0; i < n; i++) {
      churned += m.y[i];
      if (m.revenue) { rev += m.revenue[i]; if (m.y[i]) churnedRev += m.revenue[i]; }
    }
    return { customers: n, churned, churnRate: churned / n, revenue: rev, churnedRevenue: churnedRev, churnedRevenueShare: rev ? churnedRev / rev : NaN };
  }

  /** Net value of contacting the riskiest k% of customers, for k = 1..steps (as churnkit.business.profit_curve). */
  function curve(m, a, steps = 100) {
    const n = m.y.length;
    const factor = a.gross_margin * a.offer_success_rate * a.value_horizon_periods;
    const keptCum = new Float64Array(n), churnCum = new Float64Array(n);
    let k = 0, c = 0;
    for (let i = 0; i < n; i++) {
      if (m.y[i]) { k += (m.revenue ? m.revenue[i] : 0) * factor; c += 1; }
      keptCum[i] = k; churnCum[i] = c;
    }
    const totalKept = keptCum[n - 1], totalChurn = churnCum[n - 1];
    const rows = [];
    for (let s = 1; s <= steps; s++) {
      const cnt = Math.ceil((n * s) / steps);
      const kept = keptCum[cnt - 1], spend = cnt * a.retention_offer_cost;
      rows.push({
        share: s / steps, contacted: cnt, churnersReached: churnCum[cnt - 1], shareOfChurners: churnCum[cnt - 1] / totalChurn,
        kept, cost: spend, net: kept - spend, randomNet: (totalKept * cnt) / n - spend,
      });
    }
    return rows;
  }
  function best(rows) {
    return rows.reduce((b, r) => (r.net > b.net ? r : b), rows[0]);
  }

  /** Churn rate by risk group (10 equal groups, riskiest first) and the share of churners reached. */
  function groups(m, bins = 10) {
    const n = m.y.length, total = overview(m).churned;
    const out = [];
    let cum = 0;
    for (let g = 0; g < bins; g++) {
      const a = Math.floor((g * n) / bins), b = Math.floor(((g + 1) * n) / bins);
      let c = 0;
      for (let i = a; i < b; i++) c += m.y[i];
      cum += c;
      out.push({ group: g + 1, customers: b - a, churned: c, churnRate: c / (b - a), shareOfChurnersCum: cum / total, minScore: m.score[b - 1] });
    }
    return out;
  }

  /** Active customers at risk (score >= 0.5) and revenue at risk weighted by score. */
  function risk(m) {
    let high = 0, medium = 0, atRisk = 0, highRev = 0, active = 0;
    for (let i = 0; i < m.y.length; i++) {
      if (m.y[i]) continue;
      active++;
      const s = m.score[i], r = m.revenue ? m.revenue[i] : 0;
      if (s >= 0.5) { high++; highRev += r; } else if (s >= 0.25) medium++;
      atRisk += s * r;
    }
    return { active, high, medium, atRisk, highRev };
  }

  return { fromJSON, fromRows, overview, curve, best, groups, risk, band };
});
