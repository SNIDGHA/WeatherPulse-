"""Stage 7: Generate self-contained interactive 3-page WeatherPulse web dashboard UI."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

from src.config import CITIES, DASHBOARD_DIR, PROCESSED_DIR, SOURCES

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("weatherpulse.dashboard")


def build_dashboard(output_path: Path | None = None) -> Path:
    """Build interactive 3-page HTML/JS dashboard from processed WeatherPulse datasets."""
    DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)
    output_path = output_path or (DASHBOARD_DIR / "index.html")

    obs_df = pd.read_csv(PROCESSED_DIR / "observations_clean.csv")
    rep_df = pd.read_csv(PROCESSED_DIR / "reports_processed.csv")
    flags_df = pd.read_csv(PROCESSED_DIR / "event_flags.csv")
    invalid_df = pd.read_csv(PROCESSED_DIR / "observations_invalid.csv")
    quality = json.loads((PROCESSED_DIR / "data_quality_summary.json").read_text(encoding="utf-8"))

    # Primary Open-Meteo feed for clean time-series & baseline charts
    om = obs_df[obs_df["source_id"] == 1].copy()
    om_records = []
    for _, r in om.iterrows():
        om_records.append(
            {
                "d": r["observation_date"],
                "ym": r["observation_date"][:7],
                "y": int(r["year"]),
                "m": int(r["month"]),
                "s": r["season"],
                "c": r["city_canonical"],
                "st": r["state"],
                "dist": r["district"],
                "rain": 0.0 if pd.isna(r["rainfall"]) else round(float(r["rainfall"]), 2),
                "temp": None if pd.isna(r["temperature"]) else round(float(r["temperature"]), 2),
                "tmax": None if pd.isna(r["temp_max"]) else round(float(r["temp_max"]), 2),
                "wind": None if pd.isna(r["wind_speed"]) else round(float(r["wind_speed"]), 2),
                "hum": None if pd.isna(r["humidity"]) else round(float(r["humidity"]), 2),
                "rmean": None if pd.isna(r["rolling_30d_mean"]) else round(float(r["rolling_30d_mean"]), 2),
                "z": None if pd.isna(r["rainfall_z_score"]) else round(float(r["rainfall_z_score"]), 2),
                "anom": bool(r["is_anomaly"]),
            }
        )

    rep_records = []
    for _, r in rep_df.iterrows():
        rep_records.append(
            {
                "id": r["report_id"],
                "dt": "" if pd.isna(r["report_date"]) else str(r["report_date"]),
                "ym": "" if pd.isna(r["report_date"]) else str(r["report_date"])[:7],
                "c": "Unmapped" if pd.isna(r["city_canonical"]) else str(r["city_canonical"]),
                "st": "Unmapped" if pd.isna(r["state"]) else str(r["state"]),
                "loc": "" if pd.isna(r["reported_location"]) else str(r["reported_location"]),
                "ev": str(r["event_type"]),
                "src": str(r["source_name"]),
                "dup": bool(r["is_potential_duplicate"]),
                "dupt": str(r["duplicate_type"]),
                "dupof": "" if pd.isna(r["duplicate_of_report_id"]) else str(r["duplicate_of_report_id"]),
                "sim": 0.0 if pd.isna(r["similarity_score"]) else float(r["similarity_score"]),
                "status": str(r["verification_status"]),
                "reason": str(r["verification_reason"]),
                "desc": "" if pd.isna(r["description_clean"]) else str(r["description_clean"]),
            }
        )

    invalid_records = []
    for _, r in invalid_df.iterrows():
        invalid_records.append(
            {
                "id": str(r["raw_obs_id"]),
                "dt": str(r["observation_time"]),
                "city": str(r["city"]),
                "rain": None if pd.isna(r["rainfall"]) else float(r["rainfall"]),
                "hum": None if pd.isna(r["humidity"]) else float(r["humidity"]),
                "issue": str(r["validation_issue"]),
                "src": str(r["source_name"]),
            }
        )

    payload = {
        "cities": CITIES,
        "sources": SOURCES,
        "quality": quality,
        "total_clean_all_sources": int(len(obs_df)),
        "total_flags": int(len(flags_df)),
        "observations": om_records,
        "reports": rep_records,
        "invalid_rows": invalid_records,
    }

    html = HTML_TEMPLATE.replace("__WEATHERPULSE_DATA__", json.dumps(payload))
    output_path.write_text(html, encoding="utf-8")
    logger.info("Interactive dashboard built -> %s", output_path)
    return output_path


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>WeatherPulse — National Weather Intelligence &amp; Event Analytics</title>
<style>
  :root {
    --bg: #0b1320;
    --panel: #131f33;
    --panel-2: #192841;
    --border: #273b5e;
    --text: #e6eef8;
    --muted: #93a8c7;
    --accent: #38bdf8;
    --teal: #14b8a6;
    --amber: #f59e0b;
    --red: #ef4444;
    --green: #22c55e;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
  }
  header {
    background: linear-gradient(135deg, #0f1d32 0%, #142a46 100%);
    border-bottom: 1px solid var(--border);
    padding: 16px 24px;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
  }
  .brand h1 { margin: 0; font-size: 20px; letter-spacing: 0.3px; }
  .brand p { margin: 4px 0 0; font-size: 12px; color: var(--muted); }
  .badge-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .pill {
    font-size: 11px;
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: rgba(56, 189, 248, 0.12);
    color: var(--accent);
  }
  .pill.warn { background: rgba(245, 158, 11, 0.12); color: #fbbf24; }
  nav {
    display: flex;
    gap: 8px;
    padding: 12px 24px 0;
    border-bottom: 1px solid var(--border);
    background: #0e1829;
  }
  .tab-btn {
    background: transparent;
    color: var(--muted);
    border: none;
    border-bottom: 2px solid transparent;
    padding: 10px 16px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  .tab-btn.active {
    color: var(--accent);
    border-bottom-color: var(--accent);
  }
  .filters {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    padding: 14px 24px;
    background: #0f1a2b;
    border-bottom: 1px solid var(--border);
    align-items: end;
  }
  .filter-group { display: flex; flex-direction: column; gap: 4px; min-width: 145px; }
  .filter-group label { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.5px; }
  select, input {
    background: var(--panel);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 13px;
  }
  .btn-reset {
    background: var(--panel-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 7px 14px;
    font-size: 12px;
    cursor: pointer;
  }
  .btn-reset:hover { border-color: var(--accent); }
  main { padding: 20px 24px 40px; max-width: 1440px; margin: 0 auto; }
  .page { display: none; }
  .page.active { display: block; }
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 14px;
    margin-bottom: 18px;
  }
  .kpi {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }
  .kpi .label { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.5px; }
  .kpi .val { font-size: 24px; font-weight: 700; margin: 6px 0 2px; color: #fff; }
  .kpi .sub { font-size: 11px; color: var(--muted); }
  .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-bottom: 16px; }
  .grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; margin-bottom: 16px; }
  @media (max-width: 980px) {
    .grid-2, .grid-3 { grid-template-columns: 1fr; }
  }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px;
    overflow: hidden;
  }
  .card h3 { margin: 0 0 4px; font-size: 14px; color: #f8fafc; }
  .card .hint { margin: 0 0 12px; font-size: 11px; color: var(--muted); }
  svg { width: 100%; height: auto; display: block; }
  .bar-row { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; font-size: 12px; }
  .bar-label { width: 125px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--text); }
  .bar-track { flex: 1; height: 10px; background: #0e1726; border-radius: 999px; overflow: hidden; }
  .bar-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, var(--teal), var(--accent)); }
  .bar-val { width: 70px; text-align: right; color: var(--muted); font-variant-numeric: tabular-nums; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
  th { color: var(--muted); font-weight: 600; font-size: 11px; text-transform: uppercase; background: #101b2d; position: sticky; top: 0; }
  .table-wrap { max-height: 390px; overflow: auto; border: 1px solid var(--border); border-radius: 8px; }
  .tag {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
  }
  .tag.Verified { background: rgba(34, 197, 94, 0.16); color: #4ade80; }
  .tag.Pending { background: rgba(56, 189, 248, 0.16); color: #38bdf8; }
  .tag.Needs\ Review { background: rgba(245, 158, 11, 0.18); color: #fbbf24; }
  .tag.Rejected { background: rgba(239, 68, 68, 0.18); color: #f87171; }
  .act-btn {
    border: 1px solid var(--border);
    background: var(--panel-2);
    color: var(--text);
    border-radius: 4px;
    padding: 2px 7px;
    font-size: 11px;
    cursor: pointer;
    margin-right: 4px;
  }
  .act-btn:hover { border-color: var(--accent); }
  .tooltip {
    position: fixed;
    pointer-events: none;
    background: #09111e;
    border: 1px solid var(--accent);
    color: #fff;
    padding: 6px 10px;
    border-radius: 6px;
    font-size: 11px;
    display: none;
    z-index: 99;
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>WeatherPulse — National Weather Intelligence &amp; Event Analytics</h1>
    <p>Independent prototype inspired by SIH26069 · Stack: Python · SQL · Excel · Power BI</p>
  </div>
  <div class="badge-row">
    <span class="pill">Open-Meteo Archive + Historical CSV (2024–2025)</span>
    <span class="pill warn">Synthetic Demo Citizen Reports Labeled</span>
  </div>
</header>

<nav>
  <button class="tab-btn active" data-page="p1">1. National Weather Overview</button>
  <button class="tab-btn" data-page="p2">2. Location &amp; Event Intelligence</button>
  <button class="tab-btn" data-page="p3">3. Report Verification &amp; Data Quality</button>
</nav>

<section class="filters">
  <div class="filter-group">
    <label>Year</label>
    <select id="f-year"><option value="ALL">All Years (2024–2025)</option></select>
  </div>
  <div class="filter-group">
    <label>Season</label>
    <select id="f-season"><option value="ALL">All Seasons</option></select>
  </div>
  <div class="filter-group">
    <label>State</label>
    <select id="f-state"><option value="ALL">All States</option></select>
  </div>
  <div class="filter-group">
    <label>City</label>
    <select id="f-city"><option value="ALL">All Cities</option></select>
  </div>
  <div class="filter-group">
    <label>Event Category</label>
    <select id="f-event"><option value="ALL">All Events</option></select>
  </div>
  <button class="btn-reset" id="btn-reset">Reset Filters</button>
</section>

<main>
  <!-- PAGE 1 -->
  <section id="p1" class="page active">
    <div class="kpi-grid" id="p1-kpis"></div>
    <div class="grid-2">
      <div class="card">
        <h3>Monthly Rainfall &amp; Average Temperature Trend</h3>
        <p class="hint">Bars = monthly rainfall (mm) · Line = average temperature (°C)</p>
        <svg id="chart-monthly" viewBox="0 0 640 250"></svg>
      </div>
      <div class="card">
        <h3>Geographic Distribution (Rainfall &amp; Anomalies by City)</h3>
        <p class="hint">Bubble size scales with total observed rainfall; hover for city details</p>
        <svg id="chart-map" viewBox="0 0 560 290"></svg>
      </div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h3>Weather-Related Reports by Event Category</h3>
        <p class="hint">Rule-based categorization across citizen, web portal, and advisory feeds</p>
        <div id="chart-events"></div>
      </div>
      <div class="card">
        <h3>State-Wise Rainfall &amp; Anomaly Activity</h3>
        <p class="hint">Identifies states experiencing higher precipitation &amp; statistical spikes</p>
        <div id="chart-states"></div>
      </div>
    </div>
  </section>

  <!-- PAGE 2 -->
  <section id="p2" class="page">
    <div class="grid-2">
      <div class="card">
        <h3>City-Wise Total Rainfall Comparison (mm)</h3>
        <p class="hint">Aggregated across filtered period (Open-Meteo primary observation feed)</p>
        <div id="chart-cities"></div>
      </div>
      <div class="card">
        <h3>Karnataka District Spotlight (SIH Scenario)</h3>
        <p class="hint">Comparing Bengaluru, Mysuru, and Mangaluru rainfall, anomalies, and reports</p>
        <div class="table-wrap" style="max-height:280px">
          <table>
            <thead><tr><th>City</th><th>District</th><th>Total Rain (mm)</th><th>Peak Day (mm)</th><th>Anomaly Days</th><th>Reports</th></tr></thead>
            <tbody id="tbl-karnataka"></tbody>
          </table>
        </div>
      </div>
    </div>
    <div class="card" style="margin-bottom:16px">
      <h3>Statistical Anomaly Timeline — Daily Rainfall &amp; Z-Score Spikes (|Z| &gt; 3, shift(1) 30-day baseline)</h3>
      <p class="hint">Select a single city above (e.g. Bengaluru or Mumbai) to inspect its 30-day rolling baseline and highlighted spike days</p>
      <svg id="chart-anomaly" viewBox="0 0 1120 260"></svg>
    </div>
    <div class="card">
      <h3>Top Statistical Rainfall Spikes &amp; Extreme Days</h3>
      <p class="hint">Verified against historical rolling baseline (shift(1) prevents data leakage)</p>
      <div class="table-wrap" style="max-height:260px">
        <table>
          <thead><tr><th>Date</th><th>City</th><th>State</th><th>Rainfall (mm)</th><th>30d Rolling Mean</th><th>Z-Score</th><th>Max Temp (°C)</th></tr></thead>
          <tbody id="tbl-spikes"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- PAGE 3 -->
  <section id="p3" class="page">
    <div class="kpi-grid" id="p3-kpis"></div>
    <div class="grid-2">
      <div class="card">
        <h3>Reports by Source &amp; Verification Status</h3>
        <p class="hint">Citizen reports are never marked Verified solely from weather API matching</p>
        <div id="chart-sources"></div>
      </div>
      <div class="card">
        <h3>Data Quality &amp; Quarantine Audit (All Sources)</h3>
        <p class="hint">Missing rainfall retained as NULL; negative rainfall and out-of-range humidity quarantined</p>
        <div id="quality-summary" style="margin-bottom:10px;font-size:12px;color:var(--muted)"></div>
        <div class="table-wrap" style="max-height:210px">
          <table>
            <thead><tr><th>Raw ID</th><th>Date</th><th>City</th><th>Rain</th><th>Humidity</th><th>Validation Issue</th></tr></thead>
            <tbody id="tbl-invalid"></tbody>
          </table>
        </div>
      </div>
    </div>
    <div class="card">
      <h3>Report Verification &amp; Duplicate Review Queue</h3>
      <p class="hint">Includes exact &amp; RapidFuzz similarity duplicate checks · Try Verify/Reject actions for demo review</p>
      <div style="display:flex;gap:10px;margin-bottom:10px;flex-wrap:wrap">
        <select id="f-status">
          <option value="ALL">All Verification Statuses</option>
          <option value="Needs Review">Needs Review</option>
          <option value="Pending">Pending</option>
          <option value="Verified">Verified</option>
          <option value="Rejected">Rejected</option>
        </select>
        <select id="f-dup">
          <option value="ALL">All (Unique + Duplicates)</option>
          <option value="DUP">Potential Duplicates Only</option>
        </select>
        <input id="f-search" type="text" placeholder="Search city or description..." style="min-width:240px" />
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Report ID</th><th>Date</th><th>City</th><th>Event</th><th>Source</th><th>Duplicate Check</th><th>Status</th><th>Reason &amp; Description</th><th>Reviewer Action</th></tr></thead>
          <tbody id="tbl-reports"></tbody>
        </table>
      </div>
    </div>
  </section>
</main>

<div class="tooltip" id="tooltip"></div>

<script>
const DATA = __WEATHERPULSE_DATA__;
const tip = document.getElementById("tooltip");

const state = {
  year: "ALL", season: "ALL", st: "ALL", city: "ALL", ev: "ALL",
  repStatus: "ALL", repDup: "ALL", repSearch: ""
};

// Populate filters
const uniq = (arr) => [...new Set(arr.filter(Boolean))].sort();
const fillSelect = (id, vals) => {
  const el = document.getElementById(id);
  vals.forEach(v => {
    const o = document.createElement("option");
    o.value = v; o.textContent = v;
    el.appendChild(o);
  });
};
fillSelect("f-year", uniq(DATA.observations.map(d => String(d.y))));
fillSelect("f-season", ["Winter", "Summer", "Monsoon", "Post-Monsoon"]);
fillSelect("f-state", uniq(DATA.cities.map(c => c.state)));
fillSelect("f-city", uniq(DATA.cities.map(c => c.city)));
fillSelect("f-event", ["Flood", "Heavy Rainfall", "Storm", "Heatwave", "Other"]);

document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".page").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(btn.dataset.page).classList.add("active");
  });
});

["f-year","f-season","f-state","f-city","f-event","f-status","f-dup"].forEach(id => {
  document.getElementById(id).addEventListener("change", () => {
    state.year = document.getElementById("f-year").value;
    state.season = document.getElementById("f-season").value;
    state.st = document.getElementById("f-state").value;
    state.city = document.getElementById("f-city").value;
    state.ev = document.getElementById("f-event").value;
    state.repStatus = document.getElementById("f-status").value;
    state.repDup = document.getElementById("f-dup").value;
    render();
  });
});
document.getElementById("f-search").addEventListener("input", (e) => {
  state.repSearch = e.target.value.toLowerCase();
  renderReportsTable();
});
document.getElementById("btn-reset").addEventListener("click", () => {
  ["f-year","f-season","f-state","f-city","f-event","f-status","f-dup"].forEach(id => document.getElementById(id).value = "ALL");
  document.getElementById("f-search").value = "";
  Object.assign(state, { year:"ALL", season:"ALL", st:"ALL", city:"ALL", ev:"ALL", repStatus:"ALL", repDup:"ALL", repSearch:"" });
  render();
});

function filteredObs() {
  return DATA.observations.filter(d =>
    (state.year === "ALL" || String(d.y) === state.year) &&
    (state.season === "ALL" || d.s === state.season) &&
    (state.st === "ALL" || d.st === state.st) &&
    (state.city === "ALL" || d.c === state.city)
  );
}

function filteredReports(includePage3Filters = false) {
  return DATA.reports.filter(r => {
    const rYear = r.dt ? r.dt.slice(0, 4) : "";
    const rMonth = r.dt ? parseInt(r.dt.slice(5, 7), 10) : 0;
    const rSeason = [12,1,2].includes(rMonth) ? "Winter" : [3,4,5].includes(rMonth) ? "Summer" : [6,7,8,9].includes(rMonth) ? "Monsoon" : "Post-Monsoon";
    if (state.year !== "ALL" && rYear !== state.year) return false;
    if (state.season !== "ALL" && rSeason !== state.season) return false;
    if (state.st !== "ALL" && r.st !== state.st) return false;
    if (state.city !== "ALL" && r.c !== state.city) return false;
    if (state.ev !== "ALL" && r.ev !== state.ev) return false;
    if (includePage3Filters) {
      if (state.repStatus !== "ALL" && r.status !== state.repStatus) return false;
      if (state.repDup === "DUP" && !r.dup) return false;
      if (state.repSearch && !(`${r.c} ${r.desc} ${r.id}`.toLowerCase().includes(state.repSearch))) return false;
    }
    return true;
  });
}

function renderBars(containerId, items, formatter = v => v) {
  const el = document.getElementById(containerId);
  const max = Math.max(...items.map(i => i.val), 1);
  el.innerHTML = items.map(i => `
    <div class="bar-row">
      <div class="bar-label" title="${i.label}">${i.label}</div>
      <div class="bar-track"><div class="bar-fill" style="width:${(100 * i.val / max).toFixed(1)}%"></div></div>
      <div class="bar-val">${formatter(i.val)}</div>
    </div>
  `).join("") || `<p class="hint">No records match the current filters.</p>`;
}

function renderMonthlyChart(obs) {
  const svg = document.getElementById("chart-monthly");
  const byYm = {};
  obs.forEach(d => {
    if (!byYm[d.ym]) byYm[d.ym] = { rain: 0, temps: [] };
    byYm[d.ym].rain += d.rain;
    if (d.temp !== null) byYm[d.ym].temps.push(d.temp);
  });
  const keys = Object.keys(byYm).sort();
  if (!keys.length) { svg.innerHTML = ""; return; }
  const W = 640, H = 250, padL = 44, padR = 38, padT = 18, padB = 34;
  const cw = W - padL - padR, ch = H - padT - padB;
  const maxRain = Math.max(...keys.map(k => byYm[k].rain), 10);
  const temps = keys.map(k => byYm[k].temps.reduce((a,b)=>a+b,0) / Math.max(byYm[k].temps.length,1));
  const minT = Math.min(...temps) - 2, maxT = Math.max(...temps) + 2;
  const bw = Math.max(4, (cw / keys.length) * 0.62);
  let out = `<line x1="${padL}" y1="${padT+ch}" x2="${W-padR}" y2="${padT+ch}" stroke="#273b5e"/>`;
  let pts = [];
  keys.forEach((k, i) => {
    const x = padL + (i + 0.5) * (cw / keys.length);
    const bh = (byYm[k].rain / maxRain) * ch;
    const y = padT + ch - bh;
    out += `<rect x="${(x - bw/2).toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" rx="2" fill="#14b8a6" opacity="0.82"><title>${k}: ${byYm[k].rain.toFixed(1)} mm | Avg ${temps[i].toFixed(1)} °C</title></rect>`;
    const ty = padT + ch - ((temps[i] - minT) / Math.max(maxT - minT, 1)) * ch;
    pts.push(`${x.toFixed(1)},${ty.toFixed(1)}`);
    if (i % Math.ceil(keys.length / 8) === 0) {
      out += `<text x="${x.toFixed(1)}" y="${H-10}" font-size="10" fill="#93a8c7" text-anchor="middle">${k.slice(2)}</text>`;
    }
  });
  out += `<polyline fill="none" stroke="#f59e0b" stroke-width="2.2" points="${pts.join(" ")}"/>`;
  pts.forEach(p => { const [px,py]=p.split(","); out += `<circle cx="${px}" cy="${py}" r="2.8" fill="#fbbf24"/>`; });
  out += `<text x="6" y="${padT+8}" font-size="10" fill="#14b8a6">${maxRain.toFixed(0)}mm</text>`;
  out += `<text x="${W-4}" y="${padT+8}" font-size="10" fill="#fbbf24" text-anchor="end">${maxT.toFixed(0)}°C</text>`;
  svg.innerHTML = out;
}

function renderMap(obs) {
  const svg = document.getElementById("chart-map");
  const rainByCity = {}, anomByCity = {};
  obs.forEach(d => {
    rainByCity[d.c] = (rainByCity[d.c] || 0) + d.rain;
    if (d.anom) anomByCity[d.c] = (anomByCity[d.c] || 0) + 1;
  });
  const maxRain = Math.max(...Object.values(rainByCity), 1);
  // Simplified India bounding box projection: lon 68..97, lat 8..35
  const projX = lon => 55 + ((lon - 68) / (97 - 68)) * 450;
  const projY = lat => 265 - ((lat - 8) / (35 - 8)) * 240;
  // Subtle stylized India polygon outline
  const outline = "200,32 238,24 275,58 318,78 395,94 458,86 482,115 440,148 410,136 376,160 352,190 296,215 268,248 242,272 214,242 184,185 135,148 118,125 148,96 168,58";
  let out = `<polygon points="${outline}" fill="#101d30" stroke="#2d446c" stroke-width="1.5"/>`;
  DATA.cities.forEach(c => {
    const rain = rainByCity[c.city] || 0;
    const anom = anomByCity[c.city] || 0;
    const cx = projX(c.longitude), cy = projY(c.latitude);
    const r = rain > 0 ? 5 + 15 * Math.sqrt(rain / maxRain) : 4;
    const color = anom >= 15 ? "#ef4444" : "#38bdf8";
    out += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${r.toFixed(1)}" fill="${color}" fill-opacity="0.58" stroke="#e2e8f0" stroke-width="1" data-tip="${c.city} (${c.state}): ${rain.toFixed(1)} mm · ${anom} anomaly days"/>`;
    out += `<text x="${(cx+r+3).toFixed(1)}" y="${(cy+3).toFixed(1)}" font-size="10" fill="#cbd5e1">${c.city}</text>`;
  });
  svg.innerHTML = out;
  svg.querySelectorAll("circle[data-tip]").forEach(el => {
    el.addEventListener("mousemove", e => {
      tip.style.display = "block";
      tip.style.left = (e.clientX + 12) + "px";
      tip.style.top = (e.clientY + 12) + "px";
      tip.textContent = el.dataset.tip;
    });
    el.addEventListener("mouseleave", () => { tip.style.display = "none"; });
  });
}

function renderAnomalyTimeline(obs) {
  const svg = document.getElementById("chart-anomaly");
  const targetCity = state.city !== "ALL" ? state.city : "Bengaluru";
  const series = obs.filter(d => d.c === targetCity).slice(-180);
  if (!series.length) { svg.innerHTML = ""; return; }
  const W = 1120, H = 260, padL = 44, padR = 20, padT = 22, padB = 30;
  const cw = W - padL - padR, ch = H - padT - padB;
  const maxR = Math.max(...series.map(d => d.rain), 20);
  let out = `<text x="${padL}" y="14" font-size="11" fill="#93a8c7">Showing recent ${series.length} observations for <tspan fill="#38bdf8" font-weight="bold">${targetCity}</tspan> (red dots = anomaly days)</text>`;
  out += `<line x1="${padL}" y1="${padT+ch}" x2="${W-padR}" y2="${padT+ch}" stroke="#273b5e"/>`;
  const bw = Math.max(2, cw / series.length - 1);
  let basePts = [];
  series.forEach((d, i) => {
    const x = padL + i * (cw / series.length);
    const bh = (d.rain / maxR) * ch;
    const y = padT + ch - bh;
    out += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" fill="${d.anom ? "#ef4444" : "#38bdf8"}" opacity="${d.anom ? 0.92 : 0.65}"><title>${d.d} · Rain: ${d.rain} mm · Z=${d.z ?? "N/A"}</title></rect>`;
    if (d.rmean !== null) {
      const by = padT + ch - (d.rmean / maxR) * ch;
      basePts.push(`${(x+bw/2).toFixed(1)},${by.toFixed(1)}`);
    }
    if (d.anom) {
      out += `<circle cx="${(x+bw/2).toFixed(1)}" cy="${Math.max(padT+4, y-4).toFixed(1)}" r="3.2" fill="#f87171"/>`;
    }
    if (i % Math.ceil(series.length / 8) === 0) {
      out += `<text x="${x.toFixed(1)}" y="${H-8}" font-size="10" fill="#93a8c7">${d.d.slice(2)}</text>`;
    }
  });
  if (basePts.length > 1) {
    out += `<polyline fill="none" stroke="#fbbf24" stroke-width="1.8" points="${basePts.join(" ")}"/>`;
  }
  svg.innerHTML = out;
}

function renderReportsTable() {
  const reps = filteredReports(true);
  const tbody = document.getElementById("tbl-reports");
  tbody.innerHTML = reps.slice(0, 120).map(r => `
    <tr>
      <td><strong>${r.id}</strong></td>
      <td>${r.dt || "—"}</td>
      <td>${r.c}</td>
      <td>${r.ev}</td>
      <td>${r.src}</td>
      <td>${r.dup ? `<span class="tag Needs Review">${r.dupt} (${r.sim}%) → ${r.dupof}</span>` : "Unique"}</td>
      <td><span class="tag ${r.status}">${r.status}</span></td>
      <td><div style="color:#93a8c7;font-size:11px">${r.reason}</div><div>${r.desc || "<em>(missing description)</em>"}</div></td>
      <td style="white-space:nowrap">
        <button class="act-btn" onclick="setStatus('${r.id}','Verified')">Verify</button>
        <button class="act-btn" onclick="setStatus('${r.id}','Rejected')">Reject</button>
      </td>
    </tr>
  `).join("") || `<tr><td colspan="9">No reports match filters.</td></tr>`;
}

window.setStatus = (id, nextStatus) => {
  const item = DATA.reports.find(r => r.id === id);
  if (item) {
    item.status = nextStatus;
    item.reason = "manual_reviewer_override";
    render();
  }
};

function render() {
  const obs = filteredObs();
  const reps = filteredReports(false);
  const totalRain = obs.reduce((s, d) => s + d.rain, 0);
  const temps = obs.filter(d => d.temp !== null).map(d => d.temp);
  const avgTemp = temps.length ? temps.reduce((a,b)=>a+b,0) / temps.length : 0;
  const anomDays = obs.filter(d => d.anom).length;
  const pendingOrReview = reps.filter(r => r.status === "Pending" || r.status === "Needs Review").length;
  const locsCovered = new Set(obs.map(d => d.c)).size;

  document.getElementById("p1-kpis").innerHTML = [
    ["Filtered Observations", obs.length.toLocaleString(), `Total all sources: ${DATA.total_clean_all_sources.toLocaleString()}`],
    ["Locations Covered", locsCovered, "Indian cities across 10 states"],
    ["Total Rainfall", `${totalRain.toLocaleString(undefined,{maximumFractionDigits:0})} mm`, `Avg temp: ${avgTemp.toFixed(1)} °C`],
    ["Anomalies Flagged", anomDays.toLocaleString(), `Total system flags: ${DATA.total_flags.toLocaleString()}`],
    ["Reports Pending / Review", pendingOrReview, `Out of ${reps.length} filtered reports`],
  ].map(([l,v,s]) => `<div class="kpi"><div class="label">${l}</div><div class="val">${v}</div><div class="sub">${s}</div></div>`).join("");

  renderMonthlyChart(obs);
  renderMap(obs);

  const byEv = {};
  reps.forEach(r => byEv[r.ev] = (byEv[r.ev] || 0) + 1);
  renderBars("chart-events", Object.entries(byEv).sort((a,b)=>b[1]-a[1]).map(([label,val])=>({label,val})));

  const byState = {};
  obs.forEach(d => byState[d.st] = (byState[d.st] || 0) + d.rain);
  renderBars("chart-states", Object.entries(byState).sort((a,b)=>b[1]-a[1]).map(([label,val])=>({label,val})), v => `${v.toFixed(0)} mm`);

  const byCity = {};
  obs.forEach(d => byCity[d.c] = (byCity[d.c] || 0) + d.rain);
  renderBars("chart-cities", Object.entries(byCity).sort((a,b)=>b[1]-a[1]).map(([label,val])=>({label,val})), v => `${v.toFixed(0)} mm`);

  // Karnataka spotlight
  const kaCities = ["Bengaluru", "Mysuru", "Mangaluru"];
  document.getElementById("tbl-karnataka").innerHTML = kaCities.map(c => {
    const co = obs.filter(d => d.c === c);
    const cr = reps.filter(r => r.c === c);
    const tot = co.reduce((s,d)=>s+d.rain,0);
    const peak = co.length ? Math.max(...co.map(d=>d.rain)) : 0;
    const anom = co.filter(d=>d.anom).length;
    const dist = DATA.cities.find(x=>x.city===c)?.district || c;
    return `<tr><td><strong>${c}</strong></td><td>${dist}</td><td>${tot.toFixed(1)}</td><td>${peak.toFixed(1)}</td><td>${anom}</td><td>${cr.length}</td></tr>`;
  }).join("");

  renderAnomalyTimeline(obs);

  const spikes = obs.filter(d => d.anom).sort((a,b) => (b.z ?? 0) - (a.z ?? 0)).slice(0, 25);
  document.getElementById("tbl-spikes").innerHTML = spikes.map(d => `
    <tr><td>${d.d}</td><td><strong>${d.c}</strong></td><td>${d.st}</td><td>${d.rain.toFixed(1)}</td><td>${d.rmean ?? "—"}</td><td>${d.z ?? "—"}</td><td>${d.tmax ?? "—"}</td></tr>
  `).join("") || `<tr><td colspan="7">No anomaly spikes in current filter.</td></tr>`;

  // Page 3 KPIs
  const ver = reps.filter(r => r.status === "Verified").length;
  const pend = reps.filter(r => r.status === "Pending").length;
  const rev = reps.filter(r => r.status === "Needs Review").length;
  const rej = reps.filter(r => r.status === "Rejected").length;
  const dups = reps.filter(r => r.dup).length;
  const vRate = reps.length ? (100 * ver / reps.length).toFixed(1) : "0.0";
  document.getElementById("p3-kpis").innerHTML = [
    ["Total Reports", reps.length, "Synthetic demo records"],
    ["Verified", ver, `${vRate}% verification rate`],
    ["Needs Review", rev, "Uncorroborated or duplicate clusters"],
    ["Pending", pend, "Awaiting analyst triage"],
    ["Rejected / Duplicates", `${rej} / ${dups}`, "Incomplete or exact/fuzzy matches"],
  ].map(([l,v,s]) => `<div class="kpi"><div class="label">${l}</div><div class="val">${v}</div><div class="sub">${s}</div></div>`).join("");

  const bySrc = {};
  reps.forEach(r => bySrc[r.src] = (bySrc[r.src] || 0) + 1);
  renderBars("chart-sources", Object.entries(bySrc).sort((a,b)=>b[1]-a[1]).map(([label,val])=>({label,val})));

  const q = DATA.quality;
  document.getElementById("quality-summary").innerHTML =
    `Raw ingested: <strong>${q.raw_observations_total.toLocaleString()}</strong> · Clean valid: <strong>${q.valid_observations_clean.toLocaleString()}</strong> · Duplicates dropped: <strong>${q.duplicate_observations_removed}</strong> · Invalid quarantined: <strong>${q.invalid_observations_flagged}</strong> · Missing rainfall kept NULL: <strong>${q.missing_rainfall_retained_as_null}</strong>`;

  document.getElementById("tbl-invalid").innerHTML = DATA.invalid_rows.map(r => `
    <tr><td>${r.id}</td><td>${r.dt}</td><td>${r.city}</td><td>${r.rain ?? "NULL"}</td><td>${r.hum ?? "NULL"}</td><td><span class="tag Rejected">${r.issue}</span></td></tr>
  `).join("");

  renderReportsTable();
}

render();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    build_dashboard()
