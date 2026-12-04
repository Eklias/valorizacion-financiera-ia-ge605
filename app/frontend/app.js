/* CSCO & Tech — Suite de Valorización Automatizada + IA (GE605 UNI) — Dark Executive Theme */

const STATE = {
  ticker: "CSCO",
  full: null,
  bursatil: null,
  finSubtab: "er",
  simTimer: null,
};

const PALETTE = {
  sky: "#38BDF8",
  blue: "#3B82F6",
  indigo: "#818CF8",
  emerald: "#34D399",
  amber: "#FBBF24",
  rose: "#FB7185",
  slate: "#94A3B8",
  ink: "#F8FAFC",
  grid: "rgba(51, 65, 85, 0.42)",
  plotBg: "rgba(9, 15, 30, 0.68)",
  paperBg: "rgba(0, 0, 0, 0)",
};

function fmtUsd(v, dec = 2) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec });
}

function fmtMil(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 0 }) + "M";
}

function fmtPct(v, dec = 1, signed = false) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  const n = Number(v);
  const s = signed && n > 0 ? "+" : "";
  return s + n.toFixed(dec) + "%";
}

function setStatus(visible, text = "") {
  const bar = document.getElementById("status-bar");
  const txt = document.getElementById("status-text");
  if (!bar) return;
  if (visible) {
    txt.textContent = text;
    bar.classList.remove("hidden");
  } else {
    bar.classList.add("hidden");
  }
}

function darkPlotlyLayout(extra = {}) {
  return {
    paper_bgcolor: PALETTE.paperBg,
    plot_bgcolor: PALETTE.plotBg,
    font: {
      family: "Inter, system-ui, sans-serif",
      size: 11,
      color: "#CBD5E1",
    },
    ...extra,
  };
}

function showTab(tabKey) {
  const keys = ["comp", "fund", "burs", "man"];
  for (const k of keys) {
    document.getElementById(`tab-${k}`).classList.toggle("hidden", k !== tabKey);
    document.getElementById(`tab-btn-${k}`).classList.toggle("active", k === tabKey);
  }
  setTimeout(() => {
    window.dispatchEvent(new Event("resize"));
  }, 50);

  if (tabKey === "burs" && !STATE.bursatil) {
    loadBursatil(false);
  }
}

function showFinSubtab(subKey) {
  STATE.finSubtab = subKey;
  for (const k of ["er", "fcf", "bs"]) {
    document.getElementById(`subbtn-${k}`).classList.toggle("active", k === subKey);
  }
  renderFinancialsTable();
}

async function fetchJson(url, opts = {}) {
  const res = await fetch(url, opts);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      if (err.detail) msg = err.detail;
    } catch (_) {}
    throw new Error(msg);
  }
  return res.json();
}

function updateActiveTickerChips(ticker) {
  document.querySelectorAll("#ticker-chips .ticker-chip").forEach((btn) => {
    const active = btn.dataset.ticker === ticker;
    btn.className = active
      ? "ticker-chip px-2 py-1 text-xs font-bold rounded-md bg-sky-500/20 text-sky-300 border border-sky-400/60"
      : "ticker-chip px-2 py-1 text-xs font-semibold rounded-md bg-slate-800/90 hover:bg-sky-500/20 hover:text-sky-300 text-slate-200 border border-slate-700";
  });
}

async function loadFullValuation(ticker, refresh = false) {
  let clean = (ticker || "CSCO").toUpperCase().trim() || "CSCO";
  if (clean === "KLA") clean = "KLAC";
  STATE.ticker = clean;
  document.getElementById("ticker-input").value = clean;
  updateActiveTickerChips(clean);
  const bursSel = document.getElementById("burs-ticker");
  if (![...bursSel.options].some((o) => o.value === clean)) {
    const opt = document.createElement("option");
    opt.value = clean;
    opt.textContent = clean;
    bursSel.appendChild(opt);
  }
  bursSel.value = clean;

  setStatus(true, `Consultando Yahoo Finance y ejecutando valorización + IA para ${clean}...`);
  try {
    const data = await fetchJson(
      `/api/valuation/full?ticker=${encodeURIComponent(clean)}&refresh=${refresh}`
    );
    STATE.full = data;
    syncSlidersFromData(data);
    renderAllFull();
  } catch (err) {
    alert(`Error cargando ${clean}: ${err.message}`);
  } finally {
    setStatus(false);
  }
}

function syncSlidersFromData(data) {
  const w = data.wacc;
  document.getElementById("rng-ko").value = (w.wacc_used * 100).toFixed(2);
  document.getElementById("rng-tax").value = (w.tax_rate * 100).toFixed(1);
  document.getElementById("rng-g").value = (data.valuation.dcf_base.g * 100).toFixed(1);
  document.getElementById("sim-source").value = data.model_source;
  document.getElementById("lbl-ko-auto").textContent = `CAPM Auto: ${(w.wacc_auto * 100).toFixed(2)}%`;
  onSliderMove();
}

function onSliderMove() {
  document.getElementById("lbl-ko").textContent = Number(document.getElementById("rng-ko").value).toFixed(2) + "%";
  document.getElementById("lbl-tax").textContent = Number(document.getElementById("rng-tax").value).toFixed(1) + "%";
  document.getElementById("lbl-g").textContent = Number(document.getElementById("rng-g").value).toFixed(1) + "%";
}

function triggerSimulate() {
  clearTimeout(STATE.simTimer);
  STATE.simTimer = setTimeout(runSimulationNow, 120);
}

async function runSimulationNow() {
  const ko = Number(document.getElementById("rng-ko").value) / 100.0;
  const tax = Number(document.getElementById("rng-tax").value) / 100.0;
  const g = Number(document.getElementById("rng-g").value) / 100.0;
  const src = document.getElementById("sim-source").value;
  if (ko <= g) {
    alert("El WACC (Ko) debe ser mayor que el crecimiento terminal g.");
    return;
  }
  setStatus(true, "Recalculando DCF, sensibilidad y 6 métodos...");
  try {
    const data = await fetchJson("/api/valuation/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ticker: STATE.ticker,
        k_o: ko,
        tax_rate: tax,
        g: g,
        model_source: src,
      }),
    });
    STATE.full = data;
    renderAllFull();
  } catch (err) {
    alert(`Error en simulación: ${err.message}`);
  } finally {
    setStatus(false);
  }
}

function loadTickerFromInput() {
  const t = document.getElementById("ticker-input").value.trim().toUpperCase();
  if (t) {
    STATE.bursatil = null;
    loadFullValuation(t, false).then(() => loadBursatil(false));
  }
}

function switchTicker(t) {
  document.getElementById("ticker-input").value = t;
  STATE.bursatil = null;
  loadFullValuation(t, false).then(() => loadBursatil(false));
}

function refreshFromYahoo() {
  STATE.bursatil = null;
  loadFullValuation(STATE.ticker, true).then(() => loadBursatil(true));
}

async function handleExcelUpload(inputEl) {
  const file = inputEl.files?.[0];
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  setStatus(true, `Procesando archivo manual "${file.name}" y reentrenando Red Neuronal MLP...`);
  try {
    const data = await fetchJson(
      `/api/valuation/upload-excel?ticker=${encodeURIComponent(STATE.ticker)}&model_source=ml_mlp`,
      { method: "POST", body: fd }
    );
    STATE.full = data;
    syncSlidersFromData(data);
    renderAllFull();
    showTab("comp");
  } catch (err) {
    alert(`No se pudo procesar el Excel: ${err.message}`);
  } finally {
    inputEl.value = "";
    setStatus(false);
  }
}

async function resetToAutoYahoo() {
  setStatus(true, "Restaurando modo automático desde Yahoo Finance...");
  try {
    const data = await fetchJson(`/api/valuation/reset-auto?ticker=${encodeURIComponent(STATE.ticker)}`, {
      method: "POST",
    });
    STATE.full = data;
    syncSlidersFromData(data);
    renderAllFull();
  } catch (err) {
    alert(err.message);
  } finally {
    setStatus(false);
  }
}

function downloadWorkbook() {
  const ko = Number(document.getElementById("rng-ko").value) / 100.0;
  const tax = Number(document.getElementById("rng-tax").value) / 100.0;
  const g = Number(document.getElementById("rng-g").value) / 100.0;
  const src = document.getElementById("sim-source").value;
  window.location.href = `/api/valuation/export-excel?ticker=${encodeURIComponent(STATE.ticker)}&k_o=${ko}&tax_rate=${tax}&g=${g}&model_source=${src}`;
}

function downloadTemplateExcel() {
  window.location.href = `/api/valuation/template-excel?ticker=${encodeURIComponent(STATE.ticker)}`;
}

async function retrainAll() {
  const days = Number(document.getElementById("burs-days").value || 30);
  setStatus(true, `Reentrenando modelos IA (Fundamental + Bursátil ${days}d) para ${STATE.ticker}...`);
  try {
    const res = await fetchJson("/api/retrain", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ticker: STATE.ticker, days }),
    });
    STATE.full = res.valuation;
    STATE.bursatil = res.bursatil;
    syncSlidersFromData(res.valuation);
    renderAllFull();
    renderBursatil(res.bursatil);
  } catch (err) {
    alert(`Error reentrenando IA: ${err.message}`);
  } finally {
    setStatus(false);
  }
}

/* ========================================================================== */
/* RENDERIZACIÓN PRINCIPAL                                                    */
/* ========================================================================== */

function renderAllFull() {
  const d = STATE.full;
  if (!d) return;
  const m = d.market;
  const v = d.valuation;
  const rec = d.recommendation;

  // Header badges & meta
  const badge = document.getElementById("badge-source");
  if (d.input_mode === "MANUAL_EXCEL") {
    badge.textContent = `MODO MANUAL: ${d.uploaded_filename || "Excel"}`;
    badge.className = "text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/35";
  } else if (d.data_source === "YAHOO_LIVE" || d.data_source === "CACHE") {
    badge.textContent = `${d.data_source === "YAHOO_LIVE" ? "YAHOO LIVE" : "YAHOO CACHE"} · AUTO`;
    badge.className = "text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/35";
  } else {
    badge.textContent = "RESPALDO LOCAL CSCO";
    badge.className = "text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700";
  }

  document.getElementById("company-meta-bar").textContent =
    `${m.company} (${m.ticker}) · Cap: ${fmtMil(m.market_cap_m)} · Beta: ${m.beta.toFixed(2)} · WACC: ${(d.wacc.wacc_used * 100).toFixed(2)}% · ${d.fetched_at}`;

  // KPIs Pestaña 1
  const manualRow = d.comparator.find((x) => x.key === "manual_ge605");
  const mlpRow = d.comparator.find((x) => x.key === "ml_mlp");

  document.getElementById("kpi-mkt-price").textContent = fmtUsd(m.price);
  document.getElementById("kpi-mkt-sub").textContent = `52W: ${fmtUsd(m.week52_low)} – ${fmtUsd(m.week52_high)} · P/E ${m.trailing_pe.toFixed(1)}x`;

  document.getElementById("kpi-manual-wfv").textContent = fmtUsd(manualRow.weighted_price);
  document.getElementById("kpi-manual-dcf").textContent = `DCF: ${fmtUsd(manualRow.dcf_price)} (${fmtPct(manualRow.gap_vs_market_pct, 1, true)})`;

  document.getElementById("kpi-ia-wfv").textContent = fmtUsd(mlpRow.weighted_price);
  document.getElementById("kpi-ia-dcf").textContent = `DCF IA: ${fmtUsd(mlpRow.dcf_price)} (${fmtPct(mlpRow.gap_vs_market_pct, 1, true)})`;

  const vCard = document.getElementById("verdict-card");
  const vTitle = document.getElementById("kpi-verdict");
  const vBox = document.getElementById("verdict-detail-box");
  vTitle.textContent = rec.verdict;
  document.getElementById("kpi-verdict-sub").textContent = `Justo activo: ${fmtUsd(v.weighted_fair_value)} (${fmtPct(v.weighted_diff_pct, 1, true)})`;

  if (rec.color === "teal") {
    vCard.className = "card-panel p-4 border-l-4 border-l-emerald-400 bg-gradient-to-br from-emerald-500/15 to-[#0E1629]";
    vTitle.className = "text-lg font-extrabold text-emerald-300 mt-1 leading-tight";
    vBox.className = "mt-3 p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-200 leading-relaxed";
  } else if (rec.color === "amber") {
    vCard.className = "card-panel p-4 border-l-4 border-l-amber-400 bg-gradient-to-br from-amber-500/15 to-[#0E1629]";
    vTitle.className = "text-lg font-extrabold text-amber-300 mt-1 leading-tight";
    vBox.className = "mt-3 p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200 leading-relaxed";
  } else {
    vCard.className = "card-panel p-4 border-l-4 border-l-rose-400 bg-gradient-to-br from-rose-500/15 to-[#0E1629]";
    vTitle.className = "text-lg font-extrabold text-rose-300 mt-1 leading-tight";
    vBox.className = "mt-3 p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-200 leading-relaxed";
  }
  vBox.innerHTML = `<b>Veredicto (${d.model_source}):</b> ${rec.summary}<br><span class="text-slate-400">Zona de Compra: ≤ ${fmtUsd(rec.buy_zone_max)} · Consenso Wall St: ${fmtUsd(m.analyst_target_mean)} (${m.analyst_count} analistas) · Toma ganancias: ≥ ${fmtUsd(rec.take_profit)}.</span>`;

  document.getElementById("wacc-pill-comp").textContent =
    `WACC ${(d.wacc.wacc_used * 100).toFixed(2)}% · g ${(v.dcf_base.g * 100).toFixed(1)}% · Activo: ${d.model_source}`;

  // Simulador bridge
  const dcf = v.dcf_base;
  document.getElementById("sim-vp-fcf").textContent = fmtMil(dcf.sum_pv_fcf);
  document.getElementById("sim-vp-tv").textContent = fmtMil(dcf.pv_tv);
  document.getElementById("sim-ev").textContent = fmtMil(dcf.ev);
  document.getElementById("sim-nd").textContent = fmtMil(dcf.net_debt);
  document.getElementById("sim-eq").textContent = fmtMil(dcf.equity);
  document.getElementById("sim-dcf-px").textContent = fmtUsd(dcf.price_per_share);

  // Badges ML
  const mlf = d.ml_fundamental;
  document.getElementById("ml-fund-badge").textContent = `MLP MAPE ${mlf.metrics_mlp.mape_pct.toFixed(1)}% · R² ${mlf.metrics_mlp.r2.toFixed(3)}`;
  document.getElementById("ml-obs-badge").textContent = `${mlf.observations} trimestres`;

  // Modo Manual status + auditoría
  const manBox = document.getElementById("manual-status-box");
  if (d.input_mode === "MANUAL_EXCEL") {
    manBox.innerHTML = `<b class="text-amber-300">Modo Manual Activo:</b> Archivo <code>${d.uploaded_filename}</code> cargado (${mlf.observations} trimestres). Todos los cálculos de IA y DCF usan este archivo.`;
    manBox.className = "p-3 rounded-lg bg-amber-500/10 border border-amber-500/35 text-xs text-amber-200";
  } else {
    manBox.innerHTML = `<b class="text-emerald-300">Modo Automático Activo:</b> Datos obtenidos en tiempo real desde Yahoo Finance (${d.data_source}).`;
    manBox.className = "p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/35 text-xs text-emerald-200";
  }
  document.getElementById("audit-ts").textContent = d.fetched_at;

  // Render plots & tables
  renderFootballField();
  renderDecisionZones();
  renderComparatorTable();
  renderSensitivityTable();
  renderAnnualSalesPlot();
  renderQuarterlySalesPlot();
  render6MethodCards();
  renderPeersTable();
  renderFinancialsTable();
  renderAuditTable();
}

/* ========================================================================== */
/* GRÁFICAS PLOTLY (DARK EXECUTIVE PALETTE)                                   */
/* ========================================================================== */

function renderFootballField() {
  const d = STATE.full;
  const methods = [...d.valuation.methods];
  methods.push({
    name: "Valor Justo Ponderado",
    price: d.valuation.weighted_fair_value,
    weight: 1,
    category: "Síntesis",
  });
  const p0 = d.market.price;
  const xVals = methods.map((m) => m.price);
  const yLabels = methods.map((m) => m.name);
  const colors = methods.map((m) => {
    if (m.category === "Síntesis") return PALETTE.amber;
    if (m.weight >= 0.4) return PALETTE.sky;
    if (m.weight > 0) return PALETTE.indigo;
    return "#475569";
  });

  const maxVal = Math.max(...xVals, p0, 1);
  const textPositions = xVals.map((v) => (v >= maxVal * 0.45 ? "inside" : "outside"));
  const textColors = xVals.map((v, idx) => {
    if (v < maxVal * 0.45) return "#E2E8F0";
    return methods[idx].category === "Síntesis" || methods[idx].weight >= 0.4 ? "#070B14" : "#F8FAFC";
  });

  Plotly.newPlot("plot-football-field", [{
    type: "bar",
    orientation: "h",
    x: xVals,
    y: yLabels,
    marker: {
      color: colors,
      line: { color: "rgba(255,255,255,0.12)", width: 1 },
    },
    text: xVals.map((v) => fmtUsd(v)),
    textposition: textPositions,
    insidetextanchor: "end",
    textfont: { size: 11, color: textColors, family: "JetBrains Mono, monospace" },
    cliponaxis: false,
    hovertemplate: "%{y}: <b>$%{x:.2f}</b><extra></extra>",
  }], darkPlotlyLayout({
    margin: { l: 215, r: 58, t: 44, b: 42 },
    xaxis: {
      title: "Valor por Acción ($ USD)",
      gridcolor: PALETTE.grid,
      zerolinecolor: "#334155",
      range: [0, maxVal * 1.24],
      tickfont: { color: "#94A3B8" },
      titlefont: { color: "#CBD5E1", size: 11 },
    },
    yaxis: {
      automargin: false,
      tickfont: { size: 10.5, color: "#CBD5E1" },
    },
    shapes: [{
      type: "line",
      x0: p0,
      x1: p0,
      y0: -0.5,
      y1: methods.length - 0.35,
      layer: "above",
      line: { color: PALETTE.rose, width: 2.2, dash: "dash" },
    }],
    annotations: [{
      x: p0,
      y: methods.length - 0.1,
      yshift: 16,
      text: `Mercado ${fmtUsd(p0)}`,
      showarrow: false,
      font: { color: "#FDA4AF", size: 11, family: "JetBrains Mono, monospace" },
      bgcolor: "#3B0F1A",
      bordercolor: PALETTE.rose,
      borderwidth: 1,
      borderpad: 4,
    }],
  }), { responsive: true, displayModeBar: false });
}

function renderDecisionZones() {
  const d = STATE.full;
  const p0 = d.market.price;
  const rec = d.recommendation;
  const wfv = d.valuation.weighted_fair_value;
  const highMax = Math.max(rec.take_profit * 1.18, p0 * 1.25, wfv * 1.25);

  Plotly.newPlot("plot-decision-zones", [{
    type: "indicator",
    mode: "gauge+number+delta",
    value: p0,
    delta: {
      reference: wfv,
      prefix: "vs Justo ",
      valueformat: ".2f",
      increasing: { color: PALETTE.rose },
      decreasing: { color: PALETTE.emerald },
      font: { size: 13, family: "JetBrains Mono, monospace" },
    },
    number: {
      prefix: "$",
      valueformat: ".2f",
      font: { size: 28, color: "#F8FAFC", family: "JetBrains Mono, monospace" },
    },
    title: {
      text: `Spot vs Justo (${fmtUsd(wfv)})`,
      font: { size: 12, color: "#94A3B8" },
    },
    gauge: {
      axis: {
        range: [0, highMax],
        tickformat: "$.0f",
        tickcolor: "#64748B",
        tickfont: { color: "#94A3B8", size: 10 },
      },
      bar: { color: PALETTE.sky, thickness: 0.28 },
      bgcolor: "#090F1E",
      bordercolor: "#1E293B",
      steps: [
        { range: [0, rec.buy_zone_max], color: "rgba(16, 185, 129, 0.28)" },
        { range: [rec.buy_zone_max, rec.fair_zone_high], color: "rgba(251, 191, 36, 0.24)" },
        { range: [rec.fair_zone_high, highMax], color: "rgba(251, 113, 133, 0.28)" },
      ],
      threshold: {
        line: { color: "#F8FAFC", width: 3 },
        thickness: 0.8,
        value: wfv,
      },
    },
  }], darkPlotlyLayout({
    margin: { l: 24, r: 24, t: 38, b: 10 },
  }), { responsive: true, displayModeBar: false });
}

function renderAnnualSalesPlot() {
  const d = STATE.full;
  const hY = d.hist.years.map((y) => `FY${y}`);
  const pY = d.projections.is_proj.map((r) => `FY${r.year}E`);
  const allX = [...hY, ...pY];

  const revHist = d.hist.rev;
  const nH = revHist.length;
  const lastH = revHist[nH - 1];
  const padNull = Array(nH - 1).fill(null);

  const manualS = [...padNull, lastH, ...d.ml_fundamental.annual_proj_mlp_m.map((_, idx) => {
    const row = d.comparator.find((x) => x.key === "manual_ge605");
    if (idx === 0) return row.rev_y1_m;
    if (idx === pY.length - 1) return row.rev_y5_m;
    return null;
  })];
  const activeSeries = [...padNull, lastH, ...d.projections.is_proj.map((r) => r.rev)];
  const mlpSeries = [...padNull, lastH, ...d.ml_fundamental.annual_proj_mlp_m];
  const linSeries = [...padNull, lastH, ...d.ml_fundamental.annual_proj_linear_m];

  Plotly.newPlot("plot-annual-sales", [
    { x: hY, y: revHist, name: "Real Histórico", type: "bar", marker: { color: "#334155", line: { color: "#475569", width: 1 } } },
    { x: allX, y: activeSeries, name: `Activo (${d.model_source})`, mode: "lines+markers", line: { color: PALETTE.sky, width: 3 }, marker: { size: 7, color: PALETTE.sky } },
    { x: allX, y: mlpSeries, name: "IA MLP Neuronal", mode: "lines+markers", line: { color: PALETTE.emerald, width: 2.3, dash: "dot" }, marker: { size: 5 } },
    { x: allX, y: linSeries, name: "IA Ridge Estacional", mode: "lines", line: { color: PALETTE.amber, width: 2, dash: "dash" } },
    { x: allX, y: manualS, name: "Hito Manual GE605", mode: "markers", marker: { color: PALETTE.rose, size: 7, symbol: "diamond" }, connectgaps: false, showlegend: false },
  ], darkPlotlyLayout({
    margin: { l: 58, r: 16, t: 18, b: 44 },
    legend: { orientation: "h", y: -0.22, font: { size: 10, color: "#CBD5E1" } },
    yaxis: { title: "$ Millones", gridcolor: PALETTE.grid, zerolinecolor: "#334155", tickfont: { color: "#94A3B8" } },
    xaxis: { tickfont: { color: "#94A3B8" } },
  }), { responsive: true, displayModeBar: false });
}

function renderQuarterlySalesPlot() {
  const mlf = STATE.full.ml_fundamental;
  const hx = mlf.historical_quarterly.map((r) => r.period);
  const hyAct = mlf.historical_quarterly.map((r) => r.actual_m);
  const hyMlp = mlf.historical_quarterly.map((r) => r.mlp_fit_m);

  const fx = mlf.projected_quarterly.map((r) => r.period);
  const fyMlp = mlf.projected_quarterly.map((r) => r.mlp_m);
  const fyLin = mlf.projected_quarterly.map((r) => r.linear_m);

  Plotly.newPlot("plot-quarterly-sales", [
    { x: hx, y: hyAct, name: "Trimestre Real", mode: "lines+markers", line: { color: PALETTE.slate, width: 2 }, marker: { size: 4 } },
    { x: hx, y: hyMlp, name: "Ajuste MLP", mode: "lines", line: { color: PALETTE.sky, width: 2, dash: "dot" } },
    { x: fx, y: fyMlp, name: "Proyección MLP", mode: "lines+markers", line: { color: PALETTE.emerald, width: 2.8 }, marker: { size: 5 } },
    { x: fx, y: fyLin, name: "Proyección Ridge", mode: "lines", line: { color: PALETTE.amber, width: 1.8, dash: "dash" } },
  ], darkPlotlyLayout({
    margin: { l: 58, r: 16, t: 18, b: 46 },
    legend: { orientation: "h", y: -0.24, font: { size: 10, color: "#CBD5E1" } },
    yaxis: { title: "$ Millones / Trim.", gridcolor: PALETTE.grid, zerolinecolor: "#334155", tickfont: { color: "#94A3B8" } },
    xaxis: { nticks: 8, tickfont: { color: "#94A3B8" } },
  }), { responsive: true, displayModeBar: false });
}

/* ========================================================================== */
/* TABLAS Y TARJETAS                                                          */
/* ========================================================================== */

function renderComparatorTable() {
  const rows = STATE.full.comparator;
  let html = `<thead><tr>
    <th class="text-left">Enfoque / Modelo</th>
    <th class="text-right">Ventas Año 1</th>
    <th class="text-right">Ventas Año 5</th>
    <th class="text-right">DCF Base / Acción</th>
    <th class="text-right">Valor Justo Ponderado</th>
    <th class="text-right">Brecha vs Mercado</th>
    <th class="text-center">Referencia</th>
  </tr></thead><tbody>`;

  for (const r of rows) {
    const isIa = r.key === "ml_mlp";
    const isMkt = r.key === "market";
    const cls = isIa ? "row-highlight" : isMkt ? "row-total" : "";
    const diffCls = r.gap_vs_market_pct > 2 ? "text-emerald-300 font-bold" : r.gap_vs_market_pct < -5 ? "text-rose-300 font-bold" : "text-amber-300 font-bold";
    html += `<tr class="${cls}">
      <td class="text-left">${r.label}</td>
      <td class="text-right font-mono-num">${fmtMil(r.rev_y1_m)}</td>
      <td class="text-right font-mono-num">${fmtMil(r.rev_y5_m)}</td>
      <td class="text-right font-mono-num font-semibold">${fmtUsd(r.dcf_price)}</td>
      <td class="text-right font-mono-num font-bold">${fmtUsd(r.weighted_price)}</td>
      <td class="text-right font-mono-num ${diffCls}">${fmtPct(r.gap_vs_market_pct, 1, true)}</td>
      <td class="text-center"><span class="px-2 py-0.5 rounded bg-[#0F172A] border border-slate-700 text-[11px] font-semibold text-slate-300">${r.tag}</span></td>
    </tr>`;
  }
  html += "</tbody>";
  document.getElementById("table-comparator").innerHTML = html;
}

function renderSensitivityTable() {
  const s = STATE.full.sensitivity;
  const p0 = STATE.full.market.price;
  const wCur = Number((STATE.full.wacc.wacc_used * 100).toFixed(2));
  const gCur = Number((STATE.full.valuation.dcf_base.g * 100).toFixed(1));

  let html = `<thead><tr><th class="text-left">WACC \\ g</th>`;
  for (const gv of s.g_grid) html += `<th class="text-right">g = ${gv.toFixed(1)}%</th>`;
  html += `</tr></thead><tbody>`;

  s.wacc_grid.forEach((wv, ri) => {
    html += `<tr><td class="font-bold font-mono-num text-slate-200">${wv.toFixed(2)}%</td>`;
    s.matrix[ri].forEach((px, ci) => {
      const isCenter = Math.abs(wv - wCur) < 0.03 && Math.abs(s.g_grid[ci] - gCur) < 0.06;
      const diff = (px / p0 - 1) * 100;
      let bg = "text-amber-200";
      if (diff >= 10) bg = "bg-emerald-500/15 text-emerald-300 font-bold";
      else if (diff <= -8) bg = "bg-rose-500/15 text-rose-300";
      const ring = isCenter ? "ring-2 ring-sky-400 bg-sky-500/20 font-extrabold text-sky-200" : "";
      html += `<td class="text-right font-mono-num ${bg} ${ring}">${fmtUsd(px)}</td>`;
    });
    html += "</tr>";
  });
  html += "</tbody>";
  document.getElementById("table-sensitivity").innerHTML = html;
}

function render6MethodCards() {
  const v = STATE.full.valuation;
  const el = document.getElementById("cards-6-methods");
  el.innerHTML = v.methods.map((m) => {
    const pos = m.diff_pct >= 0;
    const badgeCls = pos ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30" : "bg-rose-500/15 text-rose-300 border-rose-500/30";
    const borderTop = m.weight >= 0.4 ? "border-t-4 border-t-sky-400" : m.weight > 0 ? "border-t-4 border-t-indigo-400" : "border-t-4 border-t-slate-600";
    return `<div class="p-3.5 rounded-xl bg-[#090F1E] border border-slate-800 ${borderTop} flex flex-col justify-between">
      <div>
        <div class="flex items-center justify-between gap-2">
          <span class="text-[10px] font-bold uppercase tracking-wider text-slate-400">${m.category}</span>
          <span class="text-[10px] font-mono-num font-bold px-2 py-0.5 rounded-full border ${badgeCls}">${fmtPct(m.diff_pct, 1, true)}</span>
        </div>
        <div class="text-xs font-bold text-slate-100 mt-1">${m.name}</div>
        <div class="text-xl font-extrabold font-mono-num text-sky-300 mt-1">${fmtUsd(m.price)}</div>
      </div>
      <div class="mt-2 pt-2 border-t border-slate-800 flex items-center justify-between text-[11px] text-slate-400">
        <span class="line-clamp-2">${m.note}</span>
        <span class="font-mono-num font-bold text-slate-300 shrink-0 ml-2">${(m.weight * 100).toFixed(0)}%</span>
      </div>
    </div>`;
  }).join("") + `
    <div class="p-3.5 rounded-xl bg-gradient-to-br from-sky-500/20 via-blue-600/20 to-indigo-700/20 border border-sky-400/40 text-slate-50 flex flex-col justify-between shadow-md shadow-sky-500/10">
      <div>
        <div class="flex items-center justify-between">
          <span class="text-[10px] font-bold uppercase tracking-wider text-sky-300">SÍNTESIS PONDERADA</span>
          <span class="text-[10px] font-mono-num font-bold px-2 py-0.5 rounded-full bg-amber-400/20 text-amber-300 border border-amber-400/30">${fmtPct(v.weighted_diff_pct, 1, true)}</span>
        </div>
        <div class="text-xs font-bold mt-1 text-slate-100">Valor Justo Intrínseco</div>
        <div class="text-2xl font-extrabold font-mono-num text-amber-300 mt-1">${fmtUsd(v.weighted_fair_value)}</div>
      </div>
      <div class="mt-2 pt-2 border-t border-sky-400/20 text-[11px] text-slate-300">
        50% DCF + 25% EV/EBITDA + 15% PER + 10% P/S
      </div>
    </div>`;
}

function renderPeersTable() {
  const peers = STATE.full.peers;
  let html = `<thead><tr>
    <th class="text-left">Ticker</th>
    <th class="text-left">Empresa</th>
    <th class="text-right">Precio</th>
    <th class="text-right">P/E TTM</th>
    <th class="text-right">Fwd P/E</th>
    <th class="text-right">EV/EBITDA</th>
    <th class="text-right">P/S</th>
    <th class="text-right">Beta</th>
    <th class="text-right">Div Yield</th>
  </tr></thead><tbody>`;
  for (const p of peers) {
    const isMe = p.symbol === STATE.full.ticker;
    html += `<tr class="${isMe ? "row-highlight" : ""}">
      <td class="font-bold font-mono-num">${p.symbol}</td>
      <td>${p.name || p.symbol}</td>
      <td class="text-right font-mono-num">${fmtUsd(p.price)}</td>
      <td class="text-right font-mono-num">${p.trailingPE ? p.trailingPE.toFixed(1) + "x" : "—"}</td>
      <td class="text-right font-mono-num">${p.forwardPE ? p.forwardPE.toFixed(1) + "x" : "—"}</td>
      <td class="text-right font-mono-num">${p.evToEbitda ? p.evToEbitda.toFixed(1) + "x" : "—"}</td>
      <td class="text-right font-mono-num">${p.priceToSales ? p.priceToSales.toFixed(2) + "x" : "—"}</td>
      <td class="text-right font-mono-num">${p.beta ? p.beta.toFixed(2) : "—"}</td>
      <td class="text-right font-mono-num">${p.dividendYield ? (p.dividendYield * 100).toFixed(2) + "%" : "0.00%"}</td>
    </tr>`;
  }
  html += "</tbody>";
  document.getElementById("table-peers").innerHTML = html;
}

function renderFinancialsTable() {
  if (!STATE.full) return;
  const p = STATE.full.projections;
  const sub = STATE.finSubtab;
  const rows = sub === "er" ? p.is_proj : sub === "fcf" ? p.fcf_proj : p.bs_proj;

  const spec = {
    er: [
      ["Ventas / Ingresos", "rev", "m", true],
      ["(-) Costo de Ventas", "cogs", "m", false],
      ["Utilidad Bruta", "gp", "m", true],
      ["(-) Ventas y Marketing", "sm", "m", false],
      ["(-) G&A", "ga", "m", false],
      ["(-) I+D (R&D)", "rd", "m", false],
      ["Utilidad Operativa (EBIT)", "ebit", "m", true],
      ["Intereses Netos", "net_int", "m", false],
      ["Utilidad Antes Impuestos", "ebt", "m", false],
      ["(-) Impuestos", "tax", "m", false],
      ["Utilidad Neta", "ni", "m", true],
      ["EBITDA", "ebitda", "m", true],
      ["BPA Diluido ($/acc.)", "eps", "u", false],
    ],
    fcf: [
      ["Utilidad Operativa (EBIT)", "ebit", "m", false],
      ["(-) Impuesto Operativo", "tax_op", "m", false],
      ["NOPAT", "nopat", "m", true],
      ["(+) Depreciación y Amort.", "da", "m", false],
      ["Flujo de Caja Bruto", "fcb", "m", false],
      ["(-) CapEx", "capex", "m", false],
      ["(-) Variación Cap. Trabajo", "dnwc", "m", false],
      ["Flujo de Caja Libre (FCF)", "fcf", "m", true],
    ],
    bs: [
      ["Caja y Equivalentes (Cuadre)", "cash_st", "m", false],
      ["Cuentas por Cobrar", "ar", "m", false],
      ["Inventarios", "inv", "m", false],
      ["Activo Corriente", "curr_assets", "m", true],
      ["Activo No Corriente", "non_curr_assets", "m", false],
      ["TOTAL ACTIVOS", "total_assets", "m", true],
      ["Cuentas por Pagar", "ap", "m", false],
      ["Pasivo Corriente", "curr_liab", "m", false],
      ["Pasivo No Corriente", "non_curr_liab", "m", false],
      ["TOTAL PASIVOS", "total_liab", "m", true],
      ["PATRIMONIO NETO", "equity", "m", true],
      ["PASIVO + PATRIMONIO", "total_liab_equity", "m", true],
      ["Diferencia Cuadre ($M)", "cuadre_diff", "u", false],
    ],
  }[sub];

  let html = `<thead><tr><th class="text-left">Cuenta ($ Millones USD)</th>`;
  for (const r of rows) html += `<th class="text-right">FY${r.year}E</th>`;
  html += "</tr></thead><tbody>";

  for (const [label, key, kind, bold] of spec) {
    html += `<tr class="${bold ? "row-highlight" : ""}"><td>${label}</td>`;
    for (const r of rows) {
      const val = r[key];
      html += `<td class="text-right font-mono-num">${kind === "u" ? fmtUsd(val) : fmtMil(val)}</td>`;
    }
    html += "</tr>";
  }
  html += "</tbody>";
  document.getElementById("table-financials").innerHTML = html;
}

function renderAuditTable() {
  const d = STATE.full;
  const m = d.market;
  const w = d.wacc;
  const items = [
    ["Fuente de datos activa", `${d.data_source} (${d.input_mode})`],
    ["Última actualización", d.fetched_at],
    ["Modelo activo de ingresos", d.model_source],
    ["Precio Spot / 52W Range", `${fmtUsd(m.price)} (${fmtUsd(m.week52_low)} – ${fmtUsd(m.week52_high)})`],
    ["Acciones Diluidas / Market Cap", `${m.shares_m.toLocaleString("en-US")} M · ${fmtMil(m.market_cap_m)}`],
    ["Caja MRQ / Deuda Total / Deuda Neta", `${fmtMil(m.cash_mrq_m)} / ${fmtMil(m.debt_mrq_m)} / ${fmtMil(m.net_debt_mrq_m)}`],
    ["CAPM Ke (Rf + β·ERP)", `${(w.rf * 100).toFixed(2)}% + ${w.beta.toFixed(3)} × ${(w.erp * 100).toFixed(2)}% = ${(w.ke * 100).toFixed(2)}%`],
    ["Kd después impuestos · Pesos E/D", `${(w.kd_after * 100).toFixed(2)}% · E=${(w.w_e * 100).toFixed(1)}% / D=${(w.w_d * 100).toFixed(1)}%`],
    ["WACC CAPM Automático / Usado", `${(w.wacc_auto * 100).toFixed(2)}% / ${(w.wacc_used * 100).toFixed(2)}%`],
    ["MLP Trimestral (Test RMSE / MAPE)", `${fmtMil(d.ml_fundamental.metrics_mlp.rmse)} · ${d.ml_fundamental.metrics_mlp.mape_pct.toFixed(2)}%`],
    ["Ridge Estacional (Test RMSE / MAPE)", `${fmtMil(d.ml_fundamental.metrics_linear.rmse)} · ${d.ml_fundamental.metrics_linear.mape_pct.toFixed(2)}%`],
  ];
  let html = `<thead><tr><th class="text-left">Parámetro Auditado</th><th class="text-right">Valor Verificado</th></tr></thead><tbody>`;
  for (const [k, v] of items) {
    html += `<tr><td class="font-semibold text-slate-300">${k}</td><td class="text-right font-mono-num text-sky-300">${v}</td></tr>`;
  }
  html += "</tbody>";
  document.getElementById("table-audit").innerHTML = html;
}

/* ========================================================================== */
/* MÓDULO BURSÁTIL DIARIO (PESTAÑA 3)                                         */
/* ========================================================================== */

async function loadBursatil(refresh = false) {
  const ticker = document.getElementById("burs-ticker").value || STATE.ticker || "CSCO";
  const days = Number(document.getElementById("burs-days").value || 30);
  setStatus(true, `Entrenando ensemble bursátil HGB+MLP (${days}d) para ${ticker}...`);
  try {
    const res = await fetchJson(`/api/bursatil/predict?ticker=${encodeURIComponent(ticker)}&days=${days}&refresh=${refresh}`);
    STATE.bursatil = res;
    renderBursatil(res);
  } catch (err) {
    alert(`Error en predicción bursátil: ${err.message}`);
  } finally {
    setStatus(false);
  }
}

function renderBursatil(res) {
  if (!res) return;
  const lastP = res.projection[res.projection.length - 1];
  document.getElementById("kpi-burs-30d").textContent = fmtUsd(lastP.pred_price);
  document.getElementById("kpi-burs-t1").textContent = `T+1: ${fmtUsd(res.t_plus_1.pred_price)} (${fmtPct(lastP.pct_vs_spot, 1, true)} en ${res.days}d)`;

  document.getElementById("burs-period-lbl").textContent = `${res.observations} días (${res.period_start} → ${res.period_end})`;
  document.getElementById("burs-t1-px").textContent = fmtUsd(res.t_plus_1.pred_price);
  document.getElementById("burs-t1-pct").textContent = `${fmtPct(res.t_plus_1.pct_vs_spot, 2, true)} vs ${fmtUsd(res.last_close)}`;
  document.getElementById("burs-t1-band").textContent = `${fmtUsd(res.t_plus_1.lower_band)} – ${fmtUsd(res.t_plus_1.upper_band)}`;
  document.getElementById("burs-rmse").textContent = fmtUsd(res.metrics.rmse);
  document.getElementById("burs-mae").textContent = fmtUsd(res.metrics.mae);
  document.getElementById("burs-mape").textContent = `MAPE ${res.metrics.mape_pct.toFixed(2)}%`;
  document.getElementById("burs-r2").textContent = res.metrics.r2.toFixed(4);
  document.getElementById("burs-dir").textContent = `${res.metrics.directional_accuracy_pct.toFixed(1)}%`;

  // Gráfica 1: reciente + proyección con banda
  const hx = res.recent_history.map((r) => r.date);
  const hy = res.recent_history.map((r) => r.close);
  const px = [hx[hx.length - 1], ...res.projection.map((r) => r.date)];
  const py = [hy[hy.length - 1], ...res.projection.map((r) => r.pred_price)];
  const pUp = [hy[hy.length - 1], ...res.projection.map((r) => r.upper_band)];
  const pDn = [hy[hy.length - 1], ...res.projection.map((r) => r.lower_band)];

  Plotly.newPlot("plot-burs-proj", [
    { x: hx, y: hy, name: "Cierre Real (60d)", mode: "lines", line: { color: "#E2E8F0", width: 2.2 } },
    { x: px, y: pUp, name: "Banda Superior", mode: "lines", line: { width: 0 }, showlegend: false },
    { x: px, y: pDn, name: "Banda ±MAE√t", mode: "lines", fill: "tonexty", fillcolor: "rgba(56, 189, 248, 0.16)", line: { width: 0 } },
    { x: px, y: py, name: "Proyección HGB+MLP", mode: "lines+markers", line: { color: PALETTE.sky, width: 2.8 }, marker: { size: 4 } },
  ], darkPlotlyLayout({
    margin: { l: 54, r: 16, t: 14, b: 44 },
    legend: { orientation: "h", y: -0.22, font: { size: 10, color: "#CBD5E1" } },
    yaxis: { title: "Precio ($ USD)", gridcolor: PALETTE.grid, tickfont: { color: "#94A3B8" } },
    xaxis: { tickfont: { color: "#94A3B8" } },
  }), { responsive: true, displayModeBar: false });

  // Gráfica 2: validación test
  const vx = res.test_validation.map((r) => r.date);
  Plotly.newPlot("plot-burs-val", [
    { x: vx, y: res.test_validation.map((r) => r.actual), name: "Real Test", mode: "lines", line: { color: PALETTE.slate, width: 2 } },
    { x: vx, y: res.test_validation.map((r) => r.predicted), name: "Predicción IA", mode: "lines", line: { color: PALETTE.emerald, width: 2.2, dash: "dot" } },
  ], darkPlotlyLayout({
    margin: { l: 50, r: 16, t: 14, b: 44 },
    legend: { orientation: "h", y: -0.22, font: { size: 10, color: "#CBD5E1" } },
    yaxis: { title: "Precio ($ USD)", gridcolor: PALETTE.grid, tickfont: { color: "#94A3B8" } },
    xaxis: { tickfont: { color: "#94A3B8" } },
  }), { responsive: true, displayModeBar: false });

  // Gráfica 3: top features
  const feats = [...(res.top_features || [])].reverse();
  const featScores = feats.map((f) => Number(f.score ?? f.importance ?? 0));
  Plotly.newPlot("plot-burs-feats", [{
    type: "bar",
    orientation: "h",
    x: featScores,
    y: feats.map((f) => f.feature),
    marker: { color: PALETTE.indigo },
    text: featScores.map((s) => s.toFixed(3)),
    textposition: "outside",
    textfont: { color: "#CBD5E1", size: 10, family: "JetBrains Mono, monospace" },
    cliponaxis: false,
  }], darkPlotlyLayout({
    margin: { l: 105, r: 48, t: 12, b: 32 },
    xaxis: {
      title: "|Correlación| con Retorno T+1",
      gridcolor: PALETTE.grid,
      range: [0, Math.max(...featScores, 0.05) * 1.25],
      tickfont: { color: "#94A3B8" },
    },
    yaxis: { tickfont: { color: "#CBD5E1", size: 10.5 } },
  }), { responsive: true, displayModeBar: false });

  // Tabla
  let html = `<thead><tr>
    <th class="text-left">Paso</th>
    <th class="text-left">Fecha Hábil</th>
    <th class="text-right">Precio Proyectado</th>
    <th class="text-right">Mínimo Banda</th>
    <th class="text-right">Máximo Banda</th>
    <th class="text-right">Var % vs Spot</th>
  </tr></thead><tbody>`;
  for (const r of res.projection) {
    const cls = r.pct_vs_spot >= 0 ? "text-emerald-300" : "text-rose-300";
    html += `<tr>
      <td class="font-mono-num">T+${r.step}</td>
      <td class="font-mono-num">${r.date}</td>
      <td class="text-right font-mono-num font-bold text-sky-300">${fmtUsd(r.pred_price)}</td>
      <td class="text-right font-mono-num text-slate-400">${fmtUsd(r.lower_band)}</td>
      <td class="text-right font-mono-num text-slate-400">${fmtUsd(r.upper_band)}</td>
      <td class="text-right font-mono-num font-semibold ${cls}">${fmtPct(r.pct_vs_spot, 2, true)}</td>
    </tr>`;
  }
  html += "</tbody>";
  document.getElementById("table-bursatil").innerHTML = html;
}

/* ========================================================================== */
/* EXPORTACIONES CSV RÁPIDAS                                                  */
/* ========================================================================== */

function downloadCsv(filename, rows) {
  const csv = rows.map((r) => r.map((x) => `"${String(x).replace(/"/g, '""')}"`).join(",")).join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
}

function exportActiveFinCsv() {
  const table = document.getElementById("table-financials");
  const rows = [...table.querySelectorAll("tr")].map((tr) => [...tr.children].map((td) => td.textContent.trim()));
  downloadCsv(`${STATE.ticker}_EEFF_${STATE.finSubtab}.csv`, rows);
}

function exportBursatilCsv() {
  if (!STATE.bursatil) return;
  const rows = [["Paso", "Fecha", "Precio_Proyectado", "Banda_Inf", "Banda_Sup", "Pct_vs_Spot"]];
  for (const r of STATE.bursatil.projection) {
    rows.push([`T+${r.step}`, r.date, r.pred_price, r.lower_band, r.upper_band, r.pct_vs_spot]);
  }
  downloadCsv(`${STATE.bursatil.ticker}_proyeccion_bursatil_${STATE.bursatil.days}d.csv`, rows);
}

document.addEventListener("DOMContentLoaded", () => {
  loadFullValuation("CSCO", false).then(() => loadBursatil(false));
});
