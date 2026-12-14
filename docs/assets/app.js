/* Page logic for the churn dashboard. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const F = Kit.fmt;
  const DEFAULT_A = { gross_margin: 0.6, retention_offer_cost: 40, offer_success_rate: 0.3, value_horizon_periods: 12 };

  const state = { m: null, a: Object.assign({}, DEFAULT_A), base: null, feature: null, currency: "USD", upload: false, demos: [], demo: null };
  let sliders = {};

  const money = (v, d = 1) => F.money(v, state.currency, { d });
  const label = (s) => { const t = String(s).replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); };

  // ------------------------------------------------------------------ data
  async function loadDemos() {
    state.demos = JSON.parse(await Kit.fetchText("data/demos.json"));
    $("demo").innerHTML = state.demos.map((d, i) => `<option value="${i}">${Kit.escape(d.label)}</option>`).join("");
    await loadDemo(0);
  }
  async function loadDemo(i) {
    const d = JSON.parse(await Kit.fetchText("data/" + state.demos[i].file));
    state.demo = i;
    $("demo").value = String(i);
    setModel(Churn.fromJSON(d), false, d.assumptions.currency);
  }
  function setModel(m, upload, currency) {
    state.m = m;
    state.upload = upload;
    state.currency = currency || "";
    state.base = Object.assign({}, DEFAULT_A, m.assumptions ? pickA(m.assumptions) : {});
    state.a = Object.assign({}, state.base);
    state.feature = m.segments.length ? m.segments[0].feature : null;
    $("feature").innerHTML = m.segments.map((s) => `<option value="${Kit.escape(s.feature)}">${Kit.escape(label(s.label))}</option>`).join("");
    buildSliders();
    render();
  }
  const pickA = (a) => ({ gross_margin: a.gross_margin, retention_offer_cost: a.retention_offer_cost, offer_success_rate: a.offer_success_rate, value_horizon_periods: a.value_horizon_periods });

  async function upload() {
    const [file] = await Kit.pickFiles({ accept: ".csv,text/csv" });
    if (!file) return;
    try {
      const m = Churn.fromRows(Kit.parseCSV(await Kit.readFile(file)).rows);
      m.name = file.name;
      setModel(m, true, "");
      Kit.toast(`Loaded ${file.name}: ${F.num(m.y.length)} customers${m.skipped ? `, ${m.skipped} rows skipped` : ""}`);
    } catch (e) { Kit.toast(e.message, "error"); }
  }

  // ------------------------------------------------------------------ controls
  function buildSliders() {
    const box = $("sliders");
    box.innerHTML = "";
    const set = (k) => (x) => { state.a[k] = x; renderMoney(); };
    const cur = state.currency;
    sliders.gross_margin = Kit.slider(box, { label: "Gross margin", min: 0.05, max: 0.95, step: 0.05, value: state.a.gross_margin, fmt: (x) => F.pct(x, 0), hint: "Share of revenue left after direct costs", onInput: set("gross_margin") });
    sliders.retention_offer_cost = Kit.slider(box, { label: "Cost per offer", min: 0, max: Math.max(200, state.base.retention_offer_cost * 3), step: 5, value: state.a.retention_offer_cost, fmt: (x) => F.money(x, cur, { compact: false }), hint: "Discount plus the cost of contacting the customer", onInput: set("retention_offer_cost") });
    sliders.offer_success_rate = Kit.slider(box, { label: "Offer success rate", min: 0.05, max: 0.8, step: 0.05, value: state.a.offer_success_rate, fmt: (x) => F.pct(x, 0), hint: "Share of would-be leavers the offer keeps", onInput: set("offer_success_rate") });
    sliders.value_horizon_periods = Kit.slider(box, { label: "Months of value", min: 1, max: 36, step: 1, value: state.a.value_horizon_periods, fmt: (x) => `${x} months`, hint: "How long a kept customer is counted for", onInput: set("value_horizon_periods") });
    if (!state.m.revenue) box.insertAdjacentHTML("afterbegin", `<p class="hint" style="margin:0 0 12px">Your file has no revenue column, so the money views are off. Add a <span class="kbd">revenue</span> column to see them.</p>`);
  }

  // ------------------------------------------------------------------ render
  function render() {
    Kit.applyChartDefaults();
    renderNotice();
    renderGroups();
    renderCapture();
    renderSegments();
    renderWatch();
    renderMoney();
  }
  /** Everything that moves with the sliders. */
  function renderMoney() {
    const rows = Churn.curve(state.m, state.a);
    const best = Churn.best(rows);
    renderKpis(rows, best);
    renderCurve(rows, best);
    renderBest(rows, best);
  }

  function renderNotice() {
    const m = state.m;
    if (state.upload) {
      $("notice").innerHTML = `${Kit.icon("info")}<span><strong>Showing your file</strong> (${Kit.escape(m.name)}): ${F.num(m.y.length)} customers. It stays in your browser. Money is shown without a currency symbol. <a href="#" id="back">Back to the demo</a></span>`;
      $("back").addEventListener("click", (e) => { e.preventDefault(); loadDemo(state.demo || 0); });
      $("source").textContent = "";
      return;
    }
    const best = m.model && m.model.metrics.find((x) => x.model === m.model.best);
    const desc = m.description.replace(/`([^`]+)`/g, "<span class=\"kbd\">$1</span>");
    $("notice").innerHTML = `${Kit.icon("info")}<span><strong>${Kit.escape(m.name)}.</strong> ${desc}
      ${best ? `Scores from ${Kit.escape(m.model.best.toLowerCase())} (ROC-AUC ${best.roc_auc.toFixed(3)}, out-of-fold).` : ""}
      Want this for your customers? Run the toolkit on your file and upload its <span class="kbd">customers.csv</span>.</span>`;
    $("source").innerHTML = state.demo === 0
      ? 'Telco data: IBM sample dataset "Telco Customer Churn". Assumptions are illustrative; replace them with your own.'
      : "Simulated data, not real customers. Assumptions are illustrative; replace them with your own.";
  }

  function renderKpis(rows, best) {
    const m = state.m, o = Churn.overview(m), r = Churn.risk(m);
    const card = (lab, val, sub, extra = "") => `<div class="kpi ${extra}"><div class="label">${lab}</div><div class="value">${val}</div><div class="sub">${sub}</div></div>`;
    const k = [card("Churn rate", F.pct(o.churnRate, 1), `${F.num(o.churned)} of ${F.num(o.customers)} customers left`)];
    if (m.revenue) {
      k.push(card("Revenue lost", F.pct(o.churnedRevenueShare, 1), `of monthly revenue · ${money(o.churnedRevenue)} a month`));
      k.push(card("Best campaign", best.net > 0 ? money(best.net) : "None pays",
        best.net > 0 ? `net value · contact the riskiest ${F.pct(best.share, 0)} (${F.num(best.contacted)} customers)` : "at these assumptions no campaign size covers its cost", "hero"));
      k.push(card("Revenue at risk", money(r.atRisk), `a month, among ${F.num(r.active)} active customers · ${F.num(r.high)} high risk`));
    } else {
      k.push(card("High-risk active customers", F.num(r.high), `score of 50% or more, of ${F.num(r.active)} active`));
    }
    $("kpis").innerHTML = k.join("");
  }

  function renderCurve(rows, best) {
    const c = Kit.colors();
    const everyone = rows[rows.length - 1];
    const canvas = $("c-curve");
    if (!state.m.revenue) { $("curve-note").textContent = "Needs a revenue column."; Kit.chart(canvas, { type: "line", data: { labels: [], datasets: [] } }); return; }
    $("curve-note").textContent = best.net > 0
      ? `Contacting the riskiest ${F.pct(best.share, 0)} is worth ${money(best.net)} net: ${money(best.net - best.randomNet)} more than the same campaign aimed at random customers, and ${money(best.net - everyone.net)} more than making the offer to everyone.`
      : "At these assumptions every campaign size loses money: the offer costs more than the margin it saves.";
    const markerPlugin = {
      id: "bestMarker",
      afterDatasetsDraw(chart) {
        if (best.net <= 0) return;
        const xs = chart.scales.x, ys = chart.scales.y, ctx = chart.ctx;
        const x = xs.getPixelForValue(rows.indexOf(best)), y = ys.getPixelForValue(best.net);
        ctx.save();
        ctx.strokeStyle = c.axis; ctx.setLineDash([3, 3]);
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x, chart.chartArea.bottom); ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = c.series[0]; ctx.strokeStyle = c.surface; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(x, y, 5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = c.ink; ctx.font = `600 12px ${Chart.defaults.font.family}`;
        const text = `Best: ${F.pct(best.share, 0)} → ${money(best.net)}`;
        const w = ctx.measureText(text).width;
        const left = x + 10 + w > chart.chartArea.right;
        ctx.textAlign = left ? "right" : "left";
        ctx.fillText(text, left ? x - 10 : x + 10, y - 8);
        ctx.restore();
      },
    };
    Kit.chart(canvas, {
      type: "line",
      data: {
        labels: rows.map((r) => r.share),
        datasets: [
          { label: "Riskiest customers first (model)", data: rows.map((r) => r.net), borderColor: c.series[0], backgroundColor: c.series[0] },
          { label: "Random customers", data: rows.map((r) => r.randomNet), borderColor: c.ink3, borderDash: [6, 4] },
        ],
      },
      plugins: [markerPlugin],
      options: {
        layout: { padding: { top: 16 } },
        interaction: { mode: "index", intersect: false },
        scales: (() => {
          const sc = Kit.axes({ yFmt: (v) => money(v, 0), xFmt: (l) => F.pct(+l, 0), beginAtZero: false });
          sc.x.title = { display: true, text: "Share of customers contacted (riskiest first)", color: c.ink2 };
          sc.x.ticks.autoSkip = false;
          sc.x.ticks.callback = function (v, i) { return (i + 1) % 10 === 0 ? F.pct(rows[i].share, 0) : null; };
          return sc;
        })(),
        plugins: {
          tooltip: {
            callbacks: {
              title: (it) => { const r = rows[it[0].dataIndex]; return `Contact the riskiest ${F.pct(r.share, 0)} (${F.num(r.contacted)} customers)`; },
              label: (ctx) => ` ${ctx.dataset.label}: ${money(ctx.raw)}`,
              footer: (it) => { const r = rows[it[0].dataIndex]; return `Reaches ${F.pct(r.shareOfChurners, 0)} of churners · kept ${money(r.kept)} · cost ${money(r.cost)}`; },
            },
          },
        },
      },
    });
  }

  function renderBest(rows, best) {
    if (!state.m.revenue) { $("best").innerHTML = `<span>Needs a revenue column</span><span></span>`; return; }
    const everyone = rows[rows.length - 1];
    $("best").innerHTML = [
      ["Contact", `${F.num(best.contacted)} (${F.pct(best.share, 0)})`],
      ["Churners reached", `${F.num(best.churnersReached)} (${F.pct(best.shareOfChurners, 0)})`],
      ["Value kept", money(best.kept)],
      ["Cost", money(best.cost)],
    ].map(([a, b]) => `<span>${a}</span><span>${b}</span>`).join("") +
      `<span class="net">Net value</span><span class="net">${money(best.net)}</span>` +
      `<span style="color:var(--ink-3)">Offer to everyone</span><span style="color:var(--ink-3)">${money(everyone.net)}</span>`;
  }

  function renderGroups() {
    const c = Kit.colors(), g = Churn.groups(state.m), o = Churn.overview(state.m);
    $("groups-note").textContent = `Customers split into ten equal groups, riskiest first. The top group churns at ${F.pct(g[0].churnRate, 0)}, ${(g[0].churnRate / o.churnRate).toFixed(1)}× the average of ${F.pct(o.churnRate, 1)}.`;
    const avgLine = {
      id: "avgLine",
      afterDatasetsDraw(chart) {
        const y = chart.scales.y.getPixelForValue(o.churnRate), ctx = chart.ctx, { left, right } = chart.chartArea;
        ctx.save(); ctx.strokeStyle = c.ink2; ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(right, y); ctx.stroke();
        ctx.setLineDash([]); ctx.fillStyle = c.ink2; ctx.font = `11px ${Chart.defaults.font.family}`; ctx.textAlign = "right";
        ctx.fillText(`average ${F.pct(o.churnRate, 0)}`, right, y - 5); ctx.restore();
      },
    };
    Kit.chart($("c-groups"), {
      type: "bar",
      data: { labels: g.map((x) => (x.group === 1 ? "Riskiest" : x.group === 10 ? "Safest" : String(x.group))), datasets: [{ data: g.map((x) => x.churnRate), backgroundColor: g.map((x, i) => Kit.alpha(c.series[0], 1 - i * 0.07)), maxBarThickness: 28 }] },
      plugins: [avgLine],
      options: {
        scales: Kit.axes({ yFmt: (v) => F.pct(v, 0) }),
        plugins: { legend: { display: false }, tooltip: { callbacks: {
          title: (it) => `Group ${g[it[0].dataIndex].group} of 10 (score ≥ ${F.pct(g[it[0].dataIndex].minScore, 0)})`,
          label: (ctx) => ` Churn rate ${F.pct(ctx.raw, 1)} · ${F.num(g[ctx.dataIndex].churned)} of ${F.num(g[ctx.dataIndex].customers)} left`,
        } } },
      },
    });
  }

  function renderCapture() {
    const c = Kit.colors(), g = Churn.groups(state.m);
    const pts = [{ x: 0, y: 0 }, ...g.map((x, i) => ({ x: (i + 1) / 10, y: x.shareOfChurnersCum }))];
    $("capture-note").textContent = `Contacting the riskiest 20% reaches ${F.pct(g[1].shareOfChurnersCum, 0)} of everyone who left; picking at random would reach 20%.`;
    Kit.chart($("c-capture"), {
      type: "line",
      data: {
        labels: pts.map((p) => p.x),
        datasets: [
          { label: "Riskiest first", data: pts.map((p) => p.y), borderColor: c.series[0], backgroundColor: c.series[0], pointRadius: 3 },
          { label: "Random", data: pts.map((p) => p.x), borderColor: c.ink3, borderDash: [6, 4] },
        ],
      },
      options: {
        interaction: { mode: "index", intersect: false },
        scales: Kit.axes({ yFmt: (v) => F.pct(v, 0), xFmt: (l) => F.pct(+l, 0), y: { max: 1 } }),
        plugins: { tooltip: { callbacks: {
          title: (it) => `Contact the riskiest ${F.pct(pts[it[0].dataIndex].x, 0)}`,
          label: (ctx) => ` ${ctx.dataset.label}: reach ${F.pct(ctx.raw, 0)} of churners`,
        } } },
      },
    });
  }

  function renderSegments() {
    const c = Kit.colors(), o = Churn.overview(state.m);
    const s = state.m.segments.find((x) => x.feature === state.feature);
    if (!s) { $("seg-note").textContent = "No columns with a handful of values to break churn down by."; Kit.chart($("c-seg"), { type: "bar", data: { labels: [], datasets: [] } }); return; }
    const hi = s.segments.reduce((a, b) => (b.churn_rate > a.churn_rate ? b : a));
    const lo = s.segments.reduce((a, b) => (b.churn_rate < a.churn_rate ? b : a));
    $("seg-title").textContent = `Where churn concentrates: ${label(s.label)}`;
    $("c-seg").parentElement.style.height = Math.max(200, 40 * s.segments.length + 70) + "px";
    $("seg-note").textContent = `${label(s.label)} = ${hi.name} churns at ${F.pct(hi.churn_rate, 1)}, against ${F.pct(lo.churn_rate, 1)} for ${lo.name}. Columns are ordered by how strongly they separate leavers from stayers.`;
    const avgLine = {
      id: "segAvg",
      afterDatasetsDraw(chart) {
        const x = chart.scales.x.getPixelForValue(o.churnRate), ctx = chart.ctx, { top, bottom } = chart.chartArea;
        ctx.save(); ctx.strokeStyle = c.ink2; ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, bottom); ctx.stroke();
        ctx.setLineDash([]); ctx.fillStyle = c.ink2; ctx.font = `11px ${Chart.defaults.font.family}`; ctx.textAlign = "left";
        ctx.fillText(`average ${F.pct(o.churnRate, 0)}`, x + 5, bottom - 6); ctx.restore();
      },
    };
    Kit.chart($("c-seg"), {
      type: "bar",
      data: { labels: s.segments.map((x) => x.name), datasets: [{ data: s.segments.map((x) => x.churn_rate), backgroundColor: s.segments.map((x) => (x.churn_rate > o.churnRate ? c.bad : c.series[0])), maxBarThickness: 26 }] },
      plugins: [avgLine],
      options: {
        indexAxis: "y",
        scales: {
          x: { beginAtZero: true, grid: { color: c.line, drawTicks: false }, border: { display: false }, ticks: { color: c.ink2, callback: (v) => F.pct(v, 0) } },
          y: { grid: { display: false }, border: { color: c.axis }, ticks: { color: c.ink } },
        },
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: (ctx) => ` Churn rate ${F.pct(ctx.raw, 1)} · ${F.num(s.segments[ctx.dataIndex].customers)} customers` } } },
      },
    });
  }

  function renderWatch() {
    const rows = state.m.watch.slice(0, 15);
    const hasRev = rows.length && rows[0].expected_revenue_at_risk !== null && rows[0].expected_revenue_at_risk !== undefined;
    $("watch-note").textContent = hasRev
      ? "Active customers with the most revenue at risk (score × monthly revenue). Call these first."
      : "Active customers with the highest churn scores.";
    const cols = [
      { key: "id", label: "Customer" },
      { label: "Churn score", num: true, html: (r) => `<span class="pill ${r.risk_band === "High" ? "bad" : "neutral"}">${F.pct(r.churn_score, 0)}</span>` },
      { key: "risk_band", label: "Risk" },
    ];
    if (hasRev) {
      cols.push({ key: "revenue_per_period", label: "Monthly revenue", num: true, fmt: (v) => F.money(v, state.currency, { compact: false, d: 2 }) });
      cols.push({ key: "expected_revenue_at_risk", label: "Revenue at risk", num: true, fmt: (v) => F.money(v, state.currency, { compact: false, d: 2 }) });
    }
    Kit.table($("watch"), cols, rows);
  }

  // ------------------------------------------------------------------ start
  function init() {
    Kit.initTheme($("theme"));
    $("upload").innerHTML = Kit.icon("upload") + "Upload scores";
    $("repo").innerHTML = Kit.icon("github");
    $("reset").innerHTML = Kit.icon("reset") + "Reset assumptions";
    $("upload").addEventListener("click", upload);
    $("demo").addEventListener("change", (e) => loadDemo(Number(e.target.value)).catch((err) => Kit.toast(err.message, "error")));
    $("feature").addEventListener("change", (e) => { state.feature = e.target.value; renderSegments(); });
    $("reset").addEventListener("click", () => {
      state.a = Object.assign({}, state.base);
      for (const k of Object.keys(sliders)) sliders[k].set(state.a[k]);
      renderMoney();
    });
    document.addEventListener("themechange", () => render());
    loadDemos().catch((e) => Kit.toast(e.message + " (open the page through a web server, e.g. GitHub Pages)", "error"));
  }
  init();
})();
