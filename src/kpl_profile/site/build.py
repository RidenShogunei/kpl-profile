"""Static site builder for kpl-profile v0.2 (4-Tab Plain-Chinese Interactive Lab)."""

from __future__ import annotations

import json
from pathlib import Path

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>KPL 选手画像与对局推演实验室</title>
<style>
  :root {
    --bg: #09090b;
    --surface: #111115;
    --surface-2: #18181f;
    --surface-3: #20202a;
    --card: #111115;
    --border: rgba(255, 255, 255, 0.08);
    --border-strong: rgba(255, 255, 255, 0.14);
    --text: #f4f4f5;
    --muted: #a1a1aa;
    --subtle: #71717a;
    --accent: #e5b84b;
    --accent-bright: #f5d37a;
    --accent-dim: rgba(229, 184, 75, 0.14);
    --accent-2: #c084fc;
    --blue: #60a5fa;
    --blue-deep: #2563eb;
    --red: #f43f5e;
    --red-deep: #be123c;
    --good: #34d399;
    --warn: #fbbf24;
    --bad: #fb7185;
    --t0: #e11d48;
    --t1: #d97706;
    --t2: #3b82f6;
    --t3: #52525b;
    --shadow-card: 0 10px 30px -12px rgba(0, 0, 0, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.04);
  }
  * { box-sizing: border-box; }
  html { scroll-behavior: smooth; }
  body {
    margin: 0;
    font-family: "Inter", -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    background:
      radial-gradient(ellipse 80% 45% at 50% -10%, rgba(229, 184, 75, 0.09), transparent 65%),
      radial-gradient(ellipse 50% 35% at 95% 15%, rgba(96, 165, 250, 0.05), transparent 60%),
      var(--bg);
    background-attachment: fixed;
    color: var(--text);
    line-height: 1.55;
    -webkit-font-smoothing: antialiased;
    font-feature-settings: "cv02", "cv03", "cv04", "cv11";
  }

  /* Tabular numerals across all data readouts */
  table, .kpi-val, .score-main, .fm-prob-big, .fm-mini-val, .mstat .v, .bar-head {
    font-variant-numeric: tabular-nums;
  }

  header {
    background: rgba(9, 9, 11, 0.78);
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
    border-bottom: 1px solid var(--border);
    padding: 14px 24px;
    position: sticky;
    top: 0;
    z-index: 50;
  }
  .header-inner {
    max-width: 1440px;
    margin: 0 auto;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
  }
  .brand h1 {
    margin: 0;
    font-size: 18px;
    font-weight: 700;
    letter-spacing: -0.02em;
    display: flex;
    align-items: center;
    gap: 9px;
    color: #fafafa;
  }
  .brand h1::before {
    content: "";
    width: 4px;
    height: 18px;
    border-radius: 99px;
    background: linear-gradient(180deg, var(--accent-bright), #b4831f);
    box-shadow: 0 0 12px rgba(229, 184, 75, 0.55);
  }
  .badge {
    display: inline-flex;
    align-items: center;
    padding: 2px 8px;
    border-radius: 6px;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.02em;
    background: var(--accent-dim);
    color: var(--accent-bright);
    border: 1px solid rgba(229, 184, 75, 0.28);
  }
  .badge-green { background: rgba(52, 211, 153, 0.1); color: #6ee7b7; border-color: rgba(52, 211, 153, 0.24); }
  .badge-warn { background: rgba(251, 191, 36, 0.1); color: #fcd34d; border-color: rgba(251, 191, 36, 0.24); }
  .badge-bad { background: rgba(244, 63, 94, 0.12); color: #fda4af; border-color: rgba(244, 63, 94, 0.28); }
  .badge-purple { background: rgba(192, 132, 252, 0.12); color: #d8b4fe; border-color: rgba(192, 132, 252, 0.26); }
  .meta-bar { font-size: 12px; color: var(--subtle); margin-top: 3px; }

  /* Segmented Control Navigation */
  .tabs {
    display: inline-flex;
    flex-wrap: wrap;
    gap: 4px;
    background: var(--surface);
    padding: 4px;
    border-radius: 12px;
    border: 1px solid var(--border);
  }
  .tab-btn {
    background: transparent;
    color: var(--muted);
    border: 1px solid transparent;
    padding: 7px 14px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.18s cubic-bezier(0.2, 0, 0, 1);
  }
  .tab-btn:hover { color: var(--text); background: rgba(255, 255, 255, 0.04); }
  .tab-btn.active {
    background: linear-gradient(180deg, #f3d078 0%, #d4a135 100%);
    color: #141006;
    border-color: rgba(255, 255, 255, 0.2);
    box-shadow: 0 2px 10px rgba(229, 184, 75, 0.28);
  }

  main { max-width: 1440px; margin: 22px auto 64px; padding: 0 24px; }

  /* KPI Strip - Editorial Metric Cards */
  .kpi-row {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(195px, 1fr));
    gap: 12px;
    margin-bottom: 18px;
  }
  .kpi {
    background: linear-gradient(180deg, rgba(24, 24, 31, 0.85) 0%, rgba(17, 17, 21, 0.92) 100%);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 14px 16px;
    box-shadow: var(--shadow-card);
    position: relative;
    overflow: hidden;
  }
  .kpi::after {
    content: "";
    position: absolute;
    top: 0; left: 16px; right: 16px; height: 1px;
    background: linear-gradient(90deg, transparent, rgba(229, 184, 75, 0.25), transparent);
  }
  .kpi-label { font-size: 11.5px; color: var(--muted); font-weight: 500; letter-spacing: 0.02em; }
  .kpi-val { font-size: 22px; font-weight: 800; margin-top: 4px; letter-spacing: -0.02em; color: #fafafa; }
  .kpi-sub { font-size: 11px; color: var(--subtle); margin-top: 3px; }

  details.method-tip {
    background: rgba(24, 24, 31, 0.55);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 9px 14px;
    font-size: 12.5px;
    color: var(--muted);
    margin-bottom: 16px;
  }
  details.method-tip summary {
    cursor: pointer; font-weight: 600; color: var(--accent-bright);
    list-style: none; display: flex; align-items: center; gap: 6px;
  }
  details.method-tip summary::before { content: "▸"; font-size: 11px; opacity: 0.8; }
  details.method-tip[open] summary::before { content: "▾"; }
  details.method-tip p { margin: 7px 0 2px; color: var(--muted); line-height: 1.6; }

  .controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 14px; }
  .pill {
    background: var(--surface); color: var(--muted); border: 1px solid var(--border);
    padding: 6px 14px; border-radius: 999px; font-size: 12.5px; font-weight: 500;
    cursor: pointer; transition: all 0.15s ease;
  }
  .pill:hover { color: var(--text); border-color: var(--border-strong); }
  .pill.active {
    background: var(--accent-dim); color: var(--accent-bright);
    border-color: rgba(229, 184, 75, 0.45); font-weight: 600;
  }
  input[type="search"], select {
    background: var(--surface); border: 1px solid var(--border-strong); color: var(--text);
    padding: 7px 12px; border-radius: 9px; font-size: 12.5px; outline: none;
    transition: border-color 0.15s, box-shadow 0.15s;
  }
  input[type="search"]:focus, select:focus {
    border-color: rgba(229, 184, 75, 0.55);
    box-shadow: 0 0 0 3px rgba(229, 184, 75, 0.12);
  }
  input[type="search"] { min-width: 220px; margin-left: auto; }

  .grid-main { display: grid; grid-template-columns: 1.3fr 1fr; gap: 18px; align-items: start; }
  .grid-equal { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; align-items: start; }
  @media (max-width: 1080px) { .grid-main, .grid-equal { grid-template-columns: 1fr; } }

  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 18px 20px;
    box-shadow: var(--shadow-card);
    overflow: hidden;
  }
  .card h2, .card h3 {
    margin: 0 0 12px; font-size: 15.5px; font-weight: 700; letter-spacing: -0.01em;
    display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
    color: #fafafa;
  }
  .table-wrap { overflow-x: auto; max-height: 700px; overflow-y: auto; }
  .table-wrap::-webkit-scrollbar { width: 6px; height: 6px; }
  .table-wrap::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.12); border-radius: 99px; }

  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th {
    text-align: left; color: var(--subtle); font-weight: 600; font-size: 11.5px;
    letter-spacing: 0.02em; padding: 9px 7px;
    border-bottom: 1px solid var(--border-strong); position: sticky; top: 0;
    background: var(--surface); z-index: 2; white-space: nowrap; user-select: none;
  }
  th.sortable { cursor: pointer; transition: color 0.15s; }
  th.sortable:hover { color: var(--text); }
  th.sort-active { color: var(--accent-bright); }
  .sort-arrow { font-size: 10px; margin-left: 3px; opacity: 0.75; }
  td { padding: 10px 7px; border-bottom: 1px solid rgba(255, 255, 255, 0.045); white-space: nowrap; }
  tbody tr { cursor: pointer; transition: background 0.14s ease; }
  tbody tr:hover { background: rgba(255, 255, 255, 0.035); }
  tbody tr.selected {
    background: linear-gradient(90deg, rgba(229, 184, 75, 0.14) 0%, rgba(229, 184, 75, 0.04) 100%);
    box-shadow: inset 3px 0 0 var(--accent);
  }

  .score-main { font-weight: 800; font-size: 14px; color: #fafafa; letter-spacing: -0.01em; }
  .sub-text { font-size: 11px; color: var(--subtle); display: block; margin-top: 1px; }
  .tier-tag { display: inline-block; padding: 2px 7px; border-radius: 5px; font-size: 11px; font-weight: 700; color: #fff; }
  .tier-T0 { background: linear-gradient(135deg, #e11d48, #be123c); }
  .tier-T1 { background: linear-gradient(135deg, #f59e0b, #d97706); color: #181002; }
  .tier-T2 { background: linear-gradient(135deg, #3b82f6, #2563eb); }
  .tier-T3 { background: #3f3f46; color: #d4d4d8; }

  .trend-tag { font-size: 11px; padding: 2px 8px; border-radius: 6px; background: var(--surface-2); color: var(--muted); font-weight: 600; }
  .trend-up { color: #6ee7b7; background: rgba(52, 211, 153, 0.12); }
  .trend-down { color: #fda4af; background: rgba(244, 63, 94, 0.12); }
  .trend-peak { color: var(--accent-bright); background: var(--accent-dim); }

  .scout-box {
    background: linear-gradient(180deg, rgba(24, 24, 31, 0.9), rgba(17, 17, 21, 0.95));
    border: 1px solid var(--border);
    border-left: 3px solid var(--accent);
    border-radius: 10px;
    padding: 12px 14px;
    font-size: 12.5px;
    color: #e4e4e7;
    margin: 12px 0 14px;
    line-height: 1.65;
  }
  .tag-row { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
  .viz-split { display: grid; grid-template-columns: 1fr 1.15fr; gap: 14px; align-items: stretch; margin: 12px 0 14px; }
  @media (max-width: 640px) { .viz-split { grid-template-columns: 1fr; } }
  .sub-panel {
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px 14px;
  }
  .sub-panel-title {
    font-size: 12px; font-weight: 600; color: var(--muted); margin-bottom: 8px;
    display: flex; align-items: center; justify-content: space-between;
  }

  .bar-row { margin-bottom: 9px; }
  .bar-head { display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 4px; color: #e4e4e7; }
  .bar-track { height: 6px; background: rgba(255, 255, 255, 0.06); border-radius: 999px; position: relative; overflow: hidden; }
  .bar-fill { height: 100%; border-radius: 999px; transition: width 0.3s ease; }
  .bar-avg-mark { position: absolute; top: -1px; bottom: -1px; width: 2px; background: #fafafa; opacity: 0.85; border-radius: 2px; }

  .mini-stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 12px 0 14px; }
  .mstat { background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 10px 8px; text-align: center; }
  .mstat .k { font-size: 11px; color: var(--subtle); }
  .mstat .v { font-size: 15px; font-weight: 700; margin-top: 3px; color: #fafafa; }

  .peer-row { display: flex; flex-wrap: wrap; gap: 8px; margin: 8px 0 14px; }
  .peer-chip {
    background: var(--surface-2); border: 1px solid var(--border); border-radius: 9px;
    padding: 7px 11px; font-size: 12px; cursor: pointer; transition: all 0.15s;
  }
  .peer-chip:hover { border-color: rgba(229, 184, 75, 0.5); background: rgba(229, 184, 75, 0.06); }

  .hero-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(145px, 1fr)); gap: 8px; margin-top: 10px; }
  .hero-card { background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px; font-size: 12px; }
  .hero-card-top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 5px; }
  .wr-bar { height: 4px; background: rgba(255,255,255,0.07); border-radius: 999px; overflow: hidden; margin-top: 5px; }
  .wr-fill { height: 100%; border-radius: 999px; }

  .t0-grid { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 16px; }
  .t0-card {
    background: linear-gradient(135deg, rgba(225, 29, 72, 0.14), rgba(17, 17, 21, 0.96));
    border: 1px solid rgba(225, 29, 72, 0.32); border-radius: 12px; padding: 11px 15px; min-width: 158px; cursor: pointer;
    transition: transform 0.15s, border-color 0.15s;
  }
  .t0-card:hover { transform: translateY(-1px); border-color: rgba(225, 29, 72, 0.6); }
  .t0-card .hname { font-weight: 700; font-size: 14px; color: #fafafa; }
  .t0-card .hmeta { font-size: 11.5px; color: var(--muted); margin-top: 3px; }

  .gamma-strip { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; margin-bottom: 16px; }
  .gamma-card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; font-size: 12px; }
  .cluster-legend { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
  .cluster-pill { background: var(--surface-2); border: 1px solid var(--border); border-radius: 9px; padding: 6px 11px; font-size: 12px; }
  .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; }
  .hidden { display: none !important; }

  .chart-shell { position: relative; background: #0c0c10; border: 1px solid var(--border); border-radius: 12px; overflow: hidden; }
  .chart-toolbar {
    position: absolute; top: 10px; right: 10px; z-index: 10;
    display: flex; gap: 4px; align-items: center;
    background: rgba(17, 17, 21, 0.88); backdrop-filter: blur(8px);
    padding: 4px 6px; border-radius: 9px; border: 1px solid var(--border-strong);
  }
  .chart-btn {
    background: var(--surface-2); color: var(--muted); border: 1px solid var(--border);
    border-radius: 6px; padding: 3px 9px; font-size: 11.5px; font-weight: 500; cursor: pointer; transition: all 0.15s;
  }
  .chart-btn:hover { border-color: var(--accent); color: var(--text); }
  .chart-btn.active { background: var(--accent-dim); color: var(--accent-bright); border-color: rgba(229,184,75,0.45); }
  .chart-hint { font-size: 11.5px; color: var(--subtle); margin-top: 8px; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 6px; }
  svg { width: 100%; height: auto; display: block; }
  footer {
    max-width: 1440px; margin: 32px auto 48px; padding: 18px 24px 0;
    border-top: 1px solid var(--border); color: var(--subtle); font-size: 12px;
  }

  /* === Match Simulator Styles (Broadcast Blue vs Red) === */
  .sim-btn {
    background: var(--surface-2); color: var(--muted); border: 1px solid var(--border-strong);
    padding: 8px 15px; border-radius: 9px; cursor: pointer; font-size: 13px; font-weight: 600;
    transition: all .16s ease;
  }
  .sim-btn:hover { border-color: rgba(229,184,75,0.5); color: var(--text); }
  .sim-btn.active {
    background: linear-gradient(180deg, #f3d078 0%, #d4a135 100%);
    color: #141006; border-color: rgba(255,255,255,0.2);
    box-shadow: 0 2px 10px rgba(229, 184, 75, 0.25);
  }
  .fm-mode-bar { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; align-items: center; }
  .fm-preset-bar { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; align-items: center; }
  .fm-preset-chip {
    background: var(--surface); color: var(--muted); border: 1px solid var(--border);
    padding: 6px 12px; border-radius: 999px; font-size: 12px; cursor: pointer; transition: all .15s;
  }
  .fm-preset-chip:hover { border-color: rgba(229,184,75,0.55); color: var(--accent-bright); background: var(--accent-dim); }
  .fm-arena { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-bottom: 18px; }
  @media (max-width: 900px) { .fm-arena { grid-template-columns: 1fr; } }
  .fm-side {
    background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
    padding: 18px 20px; box-shadow: var(--shadow-card); position: relative; overflow: hidden;
  }
  .fm-side.blue {
    border-top: 3px solid var(--blue);
    background: linear-gradient(180deg, rgba(96, 165, 250, 0.07) 0%, var(--surface) 28%);
  }
  .fm-side.red {
    border-top: 3px solid var(--red);
    background: linear-gradient(180deg, rgba(244, 63, 94, 0.07) 0%, var(--surface) 28%);
  }
  .fm-side-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
  .fm-side-title { font-weight: 700; font-size: 15px; display: flex; align-items: center; gap: 8px; color: #fafafa; }
  .fm-dot-blue { width: 9px; height: 9px; border-radius: 50%; background: var(--blue); box-shadow: 0 0 8px var(--blue); display: inline-block; }
  .fm-dot-red { width: 9px; height: 9px; border-radius: 50%; background: var(--red); box-shadow: 0 0 8px var(--red); display: inline-block; }
  .fm-slot-grid { display: grid; gap: 8px; }
  .fm-slot { display: grid; grid-template-columns: 56px 1fr 1fr; gap: 8px; align-items: center; }
  .fm-slot-pos { font-size: 12px; color: var(--subtle); font-weight: 600; }
  .fm-mini-stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 14px; }
  .fm-mini-box { background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px; }
  .fm-mini-label { font-size: 11px; color: var(--subtle); }
  .fm-mini-val { font-size: 15px; font-weight: 700; margin-top: 3px; color: #fafafa; }
  .fm-prob-bar-wrap { margin: 16px 0; }
  .fm-prob-labels { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 8px; }
  .fm-prob-big { font-size: 28px; font-weight: 800; letter-spacing: -0.02em; }
  .fm-prob-track { height: 18px; border-radius: 999px; overflow: hidden; display: flex; background: var(--surface-2); border: 1px solid var(--border-strong); }
  .fm-prob-blue { background: linear-gradient(90deg, #1d4ed8, #60a5fa); transition: width .32s cubic-bezier(0.2, 0, 0, 1); }
  .fm-prob-red { background: linear-gradient(90deg, #fb7185, #be123c); transition: width .32s cubic-bezier(0.2, 0, 0, 1); }
  .fm-score-bars { display: flex; align-items: flex-end; gap: 8px; height: 160px; padding: 14px 8px 6px; background: #0c0c10; border-radius: 12px; border: 1px solid var(--border); }
  .fm-score-col { flex: 1; display: flex; flex-direction: column; align-items: center; height: 100%; justify-content: flex-end; gap: 5px; }
  .fm-score-fill { width: 68%; border-radius: 6px 6px 0 0; min-height: 4px; transition: height .28s ease; }
  .fm-score-pct { font-size: 11px; color: var(--text); font-weight: 600; }
  .fm-score-lbl { font-size: 11px; color: var(--subtle); }
  .fm-factor-row { display: grid; grid-template-columns: 120px 1fr 72px; gap: 10px; align-items: center; margin-bottom: 9px; font-size: 12.5px; }
  .fm-factor-track { height: 9px; background: #0c0c10; border-radius: 999px; position: relative; overflow: hidden; border: 1px solid var(--border); }
  .fm-factor-mid { position: absolute; left: 50%; top: 0; bottom: 0; width: 1px; background: rgba(255,255,255,0.22); }
  .fm-factor-bar { position: absolute; top: 0; bottom: 0; border-radius: 999px; }
  .fm-chem-badge { display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; }
  .fm-chem-ok { background: rgba(52,211,153,.12); color: #6ee7b7; border: 1px solid rgba(52,211,153,.24); }
  .fm-chem-warn { background: rgba(251,191,36,.12); color: #fcd34d; border: 1px solid rgba(251,191,36,.24); }
  .fm-chem-bad { background: rgba(244,63,94,.14); color: #fda4af; border: 1px solid rgba(244,63,94,.28); }

  /* === Global Overflow & Touch Safety === */
  html, body { overflow-x: hidden; }
  select { max-width: 100%; min-width: 0; }
  .fm-result-grid { display: grid; grid-template-columns: 1.25fr 1fr; gap: 16px; margin-top: 16px; }
  .chart-shell svg { touch-action: none; }

  /* === Tablet & Narrow Desktop (<= 900px) === */
  @media (max-width: 900px) {
    header { padding: 11px 14px; }
    .header-inner { gap: 10px; }
    .tabs {
      width: 100%;
      flex-wrap: nowrap;
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      scrollbar-width: none;
    }
    .tabs::-webkit-scrollbar { display: none; }
    .tab-btn { white-space: nowrap; flex-shrink: 0; padding: 7px 12px; font-size: 12.5px; }
    main { margin: 14px auto 48px; padding: 0 14px; }
    .fm-result-grid { grid-template-columns: 1fr; gap: 18px; }
    .fm-mode-bar > div { margin-left: 0 !important; width: 100%; }
  }

  /* === Mobile Phones (<= 640px) === */
  @media (max-width: 640px) {
    .brand h1 { font-size: 16px; flex-wrap: wrap; }
    .meta-bar { font-size: 11px; line-height: 1.4; }
    .kpi-row { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-bottom: 12px; }
    .kpi { padding: 10px 12px; border-radius: 11px; }
    .kpi-val { font-size: 18px; }
    .kpi-sub { font-size: 10.5px; }

    .card { padding: 14px 12px; border-radius: 13px; }
    .card h2, .card h3 { font-size: 14.5px; }
    .controls { gap: 6px; }
    .pill { padding: 6px 11px; font-size: 12px; min-height: 34px; display: inline-flex; align-items: center; }
    input[type="search"] { width: 100%; min-width: 0; margin-left: 0; order: -1; font-size: 13.5px; padding: 8px 12px; }

    .table-wrap { max-height: 440px; -webkit-overflow-scrolling: touch; }
    table { font-size: 12px; }
    th, td { padding: 8px 6px; }

    .mini-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
    .hero-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
    .gamma-strip { grid-template-columns: 1fr; }
    .t0-card { flex: 1 1 calc(50% - 6px); min-width: 130px; padding: 9px 11px; }

    .chart-toolbar { top: 6px; right: 6px; padding: 3px 5px; gap: 3px; }
    .chart-btn { padding: 3px 7px; font-size: 11px; }

    /* Mobile Match Simulator */
    .fm-mode-bar { gap: 6px; }
    .sim-btn { padding: 7px 11px; font-size: 12px; flex: 1 1 auto; text-align: center; }
    .fm-preset-bar { flex-direction: column; align-items: flex-start; gap: 6px; }
    #fm-presets {
      width: 100%;
      flex-wrap: nowrap !important;
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      scrollbar-width: none;
      padding-bottom: 2px;
    }
    #fm-presets::-webkit-scrollbar { display: none; }
    .fm-preset-chip { white-space: nowrap; flex-shrink: 0; }

    .fm-side { padding: 14px 12px; border-radius: 13px; }
    .fm-side-head { flex-direction: column; align-items: stretch; gap: 8px; }
    .fm-side-head select { width: 100%; min-width: 0 !important; }
    .fm-slot {
      grid-template-columns: 48px minmax(0, 1fr);
      gap: 6px;
      padding: 6px 0;
      border-bottom: 1px solid rgba(255, 255, 255, 0.04);
    }
    .fm-slot:last-child { border-bottom: none; }
    .fm-slot > .fm-hero-sel { grid-column: 1 / -1; width: 100%; }
    .fm-mini-stats { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
    .fm-mini-box { padding: 7px 6px; }
    .fm-mini-label { font-size: 10px; }
    .fm-mini-val { font-size: 13px; }

    .fm-prob-labels { flex-wrap: wrap; gap: 6px; }
    .fm-prob-big { font-size: 20px; }
    .fm-score-bars { height: 130px; gap: 4px; padding: 10px 4px 4px; }
    .fm-score-pct { font-size: 10px; }
    .fm-score-lbl { font-size: 10px; }
    .fm-factor-row { grid-template-columns: 92px 1fr 56px; gap: 6px; font-size: 11.5px; }
  }
</style>
</head>
<body>
<header>
  <div class="header-inner">
    <div class="brand">
      <h1>
        KPL 选手画像与深度实验室
        <span class="badge">v0.3</span>
        <span class="badge badge-green" id="gate-badge">数据校验正常</span>
      </h1>
      <div class="meta-bar" id="meta-bar">加载中...</div>
    </div>
    <div class="tabs">
      <button class="tab-btn active" data-tab="players">选手画像榜</button>
      <button class="tab-btn" data-tab="style">风格星图 &amp; 院长榜</button>
      <button class="tab-btn" data-tab="transfers">2026 转会验货机</button>
      <button class="tab-btn" data-tab="versions">版本 &amp; 体系照妖镜</button>
      <button class="tab-btn" data-tab="fm">⚔️ 对局推演与组队模拟</button>
    </div>
  </div>
</header>

<main>
  <div class="kpi-row" id="kpi-row"></div>

  <!-- ================= TAB 1: PLAYERS ================= -->
  <section id="tab-players">
    <details class="method-tip">
      <summary>这个综合评分是怎么算的？（点击展开）</summary>
      <p>1. <strong>同位置横比</strong>：每个位置平均统一折算为 70 分，剔除了版本强弱、对局时长与对手强弱水分，出场不足 10 局暂不排榜。</p>
      <p>2. <strong>打法平替</strong>：右侧详情直接列出全联盟在局内习惯上最接近该选手的 3 个人，点击即可一键叠加 1v1 雷达对比。</p>
    </details>
    <div class="controls" id="player-controls">
      <button class="pill active" data-pos="ALL">全部位置</button>
      <button class="pill" data-pos="对抗路">对抗路</button>
      <button class="pill" data-pos="打野">打野</button>
      <button class="pill" data-pos="中路">中路</button>
      <button class="pill" data-pos="发育路">发育路</button>
      <button class="pill" data-pos="游走">游走</button>
      <input type="search" id="player-search" placeholder="搜索选手名或队伍（如 小胖 / 北京JDG）..." />
    </div>
    <div class="grid-main">
      <div class="card">
        <h2>
          <span>2026 选手综合表现榜 <span style="font-size:11.5px;color:var(--muted);font-weight:400;">（点击列头排序）</span></span>
          <span style="font-size:12px;color:var(--muted)" id="player-count-label"></span>
        </h2>
        <div class="table-wrap">
          <table>
            <thead>
              <tr id="player-thead-row">
                <th>#</th>
                <th>选手 / 队伍</th>
                <th>位置 / 流派</th>
                <th class="sortable" data-sort="rating">综合评分<span class="sort-arrow"></span></th>
                <th class="sortable" data-sort="win_rate">胜率<span class="sort-arrow"></span></th>
                <th class="sortable" data-sort="n_games">局数<span class="sort-arrow"></span></th>
                <th class="sortable" data-sort="version_adaptability">版本契合<span class="sort-arrow"></span></th>
                <th class="sortable" data-sort="avg_participation">参团率<span class="sort-arrow"></span></th>
                <th class="sortable" data-sort="avg_hurt_to_hero_pm">分均伤害<span class="sort-arrow"></span></th>
                <th class="sortable" data-sort="avg_gold_pm">分均经济<span class="sort-arrow"></span></th>
                <th>走势</th>
              </tr>
            </thead>
            <tbody id="player-tbody"></tbody>
          </table>
        </div>
      </div>

      <div class="card" id="player-detail-card">
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;">
          <h2 id="detail-title" style="margin:0;">点击左侧选手查看深度画像</h2>
          <select id="compare-select" style="font-size:12px;padding:4px 8px;max-width:190px;">
            <option value="">+ 选同位置选手 1v1 对比</option>
          </select>
        </div>
        <div id="detail-subtitle" style="font-size:12px;color:var(--muted);margin-top:4px;"></div>

        <div class="scout-box">
          <div class="tag-row" id="detail-tags"></div>
          <div id="detail-blurb"></div>
        </div>

        <div style="font-size:12px;font-weight:600;color:var(--muted);">打法最像的 3 名平替选手（点击一键 1v1 对比）</div>
        <div class="peer-row" id="detail-peers"></div>

        <div class="viz-split">
          <div class="sub-panel">
            <div class="sub-panel-title">
              <span>五维雷达（对比同位置均值）</span>
              <span id="radar-legend" style="font-size:10.5px;"></span>
            </div>
            <div id="detail-radar"></div>
          </div>
          <div class="sub-panel">
            <div class="sub-panel-title"><span>各项数据 vs 同位置均值</span><span style="font-size:10.5px;">白线=均值</span></div>
            <div id="detail-bars"></div>
          </div>
        </div>

        <div class="sub-panel" style="margin-bottom:12px;">
          <div class="sub-panel-title">
            <span>2026 各阶段状态走势（阴影为波动范围）</span>
            <span style="font-size:10.5px;">虚线 = 70分基准</span>
          </div>
          <div id="detail-chart"></div>
        </div>

        <div class="mini-stats" id="detail-mini"></div>

        <div style="font-size:13px;font-weight:600;margin-top:4px;display:flex;justify-content:space-between;">
          <span>2026 常用英雄池（附当前版本强度）</span>
          <span style="font-size:11.5px;color:var(--muted);font-weight:400;" id="detail-pool-meta"></span>
        </div>
        <div class="hero-grid" id="detail-heroes"></div>
      </div>
    </div>
  </section>

  <!-- ================= TAB 2: STYLE MAP & CARRY QUADRANT ================= -->
  <section id="tab-style" class="hidden">
    <details class="method-tip">
      <summary>风格星图 &amp; 院长榜怎么看？（点击展开）</summary>
      <p><strong>风格星图</strong>：把同一位置选手的局内风格（参团、火力、发育、生存、支援、抢手度、英雄池广度）压缩到二维平面，<strong>距离越近打法越像</strong>；紫色箭头标出了 2026 转会选手换队前后的打法位移。</p>
      <p><strong>孤胆院长 vs 体系红利</strong>：横轴是所在队伍的整体强弱，纵轴是选手剥离队友和英雄后的个人真实评分。左上角是“个人打穿但队伍拉胯”的<strong>孤胆院长</strong>，右下角是“战绩好看但离了强队数据打折”的<strong>体系受益者</strong>。</p>
    </details>

    <div class="grid-equal" style="margin-bottom:16px;">
      <div class="card">
        <h2>
          <span>2D 风格指纹星图</span>
          <div style="display:flex;gap:5px;flex-wrap:wrap;" id="style-pos-controls"></div>
        </h2>
        <div class="cluster-legend" id="style-cluster-legend"></div>
        <div class="chart-shell">
          <div class="chart-toolbar">
            <button class="chart-btn" id="sm-zoom-in" title="放大">+</button>
            <button class="chart-btn" id="sm-zoom-out" title="缩小">−</button>
            <button class="chart-btn" id="sm-reset" title="重置视图">重置</button>
          </div>
          <div id="style-map-svg" style="cursor:grab;"></div>
        </div>
        <div class="chart-hint"><span>支持滚轮缩放、左键拖拽平移 · 紫色箭头=2026转会打法位移</span><span id="sm-zoom-label">1.0x</span></div>
        <div id="style-selected-info" class="scout-box" style="margin-top:8px;">点击星图上任意选手点，查看他的风格归类、最像的 3 名平替及转会位移轨迹。</div>
      </div>

      <div class="card">
        <h2>
          <span>「孤胆院长 vs 体系红利」四象限图</span>
          <div style="display:flex;gap:5px;flex-wrap:wrap;" id="quad-filter-controls"></div>
        </h2>
        <div class="chart-shell">
          <div class="chart-toolbar">
            <button class="chart-btn" id="qd-toggle-labels" title="切换显示全部选手名">显示全名</button>
            <button class="chart-btn" id="qd-zoom-in" title="放大">+</button>
            <button class="chart-btn" id="qd-zoom-out" title="缩小">−</button>
            <button class="chart-btn" id="qd-reset" title="重置视图">重置</button>
          </div>
          <div id="quadrant-svg" style="cursor:grab;"></div>
        </div>
        <div class="chart-hint"><span>支持滚轮缩放（放大自动显全名）、拖拽平移、点击圆点或下方列表联动</span><span id="qd-zoom-label">1.0x</span></div>
        <div id="quad-selected-info" class="scout-box" style="margin-top:8px;">点击象限图圆点或下方榜单行，高亮定位该选手并查看个人与队伍战力差。</div>
      </div>
    </div>

    <div class="card">
      <h2>
        <span>全联盟「带队差值」榜单（个人真实评分 − 队伍战力，点击列头排序）</span>
        <span style="font-size:12px;color:var(--muted)" id="quad-count-label"></span>
      </h2>
      <div class="table-wrap" style="max-height:420px;">
        <table>
          <thead>
            <tr id="quad-thead-row">
              <th>#</th>
              <th>选手 / 队伍</th>
              <th>位置</th>
              <th>象限定位</th>
              <th class="sortable" data-qsort="carry_gap">带队差值<span class="sort-arrow"></span></th>
              <th class="sortable" data-qsort="player_rating">个人评分<span class="sort-arrow"></span></th>
              <th class="sortable" data-qsort="team_rating">队伍战力<span class="sort-arrow"></span></th>
              <th class="sortable" data-qsort="win_rate">胜率<span class="sort-arrow"></span></th>
              <th class="sortable" data-qsort="n_games">局数<span class="sort-arrow"></span></th>
            </tr>
          </thead>
          <tbody id="quad-tbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- ================= TAB 3: TRANSFER VERIFIER ================= -->
  <section id="tab-transfers" class="hidden">
    <details class="method-tip">
      <summary>转会验货机怎么排除“大环境/版本”干扰？（点击展开）</summary>
      <p>1. <strong>扣除大环境后的净变化</strong>：不是简单用“换队后评分 − 换队前评分”，而是减去<strong>同一时间段内、同位置未转会选手</strong>的平均涨跌，把版本更替的干扰扣掉。</p>
      <p>2. <strong>队友打法预测 vs 实测</strong>：我们先用严格赛前历史数据测出每项指标受队友风格的带动程度，再看新队友风格变了之后，预测他该怎么变、实际又怎么变。</p>
    </details>

    <div style="font-size:13px;font-weight:600;margin-bottom:8px;color:var(--muted);">全联盟实测：哪些局内数据最容易受队友打法影响？（已排除零和占比陷阱）</div>
    <div class="gamma-strip" id="gamma-strip"></div>

    <div class="grid-main">
      <div class="card">
        <h2>
          <span>2026 跨队转会验货总表（共 <span id="tr-count">0</span> 人，点击列头排序）</span>
          <span style="font-size:11.5px;color:var(--muted);font-weight:400;">点击任意一行看深度复盘</span>
        </h2>
        <div class="table-wrap">
          <table>
            <thead>
              <tr id="tr-thead-row">
                <th>选手 / 位置</th>
                <th>转会路径</th>
                <th>验货结论</th>
                <th class="sortable" data-trsort="did_effect">净变化(扣环境)<span class="sort-arrow"></span></th>
                <th class="sortable" data-trsort="rating_pre">换队前<span class="sort-arrow"></span></th>
                <th class="sortable" data-trsort="rating_post">换队后<span class="sort-arrow"></span></th>
                <th class="sortable" data-trsort="style_shift">打法变动度<span class="sort-arrow"></span></th>
                <th>局数(前/后)</th>
              </tr>
            </thead>
            <tbody id="tr-tbody"></tbody>
          </table>
        </div>
      </div>

      <div class="card" id="tr-detail-card">
        <h2 id="tr-detail-title">点击左侧转会选手查看复盘</h2>
        <div id="tr-detail-sub" style="font-size:12px;color:var(--muted);margin-bottom:8px;"></div>
        <div class="scout-box" id="tr-detail-verdict"></div>
        <div class="mini-stats" id="tr-detail-mini"></div>
        <div class="sub-panel" style="margin-bottom:12px;">
          <div class="sub-panel-title">
            <span>换队前后 5 项风格变动：新队环境预测（紫） vs 实测变化（蓝）</span>
          </div>
          <div id="tr-shift-bars"></div>
        </div>
        <div style="font-size:11.5px;color:var(--muted);" id="tr-caveat"></div>
      </div>
    </div>
  </section>

  <!-- ================= TAB 4: VERSIONS, MIRROR & SYNERGIES ================= -->
  <section id="tab-versions" class="hidden">
    <div class="controls" id="stage-controls"></div>
    <div style="font-size:13px;font-weight:600;margin-bottom:8px;color:var(--muted);">当前阶段版本答案（T0 级英雄，点击看全年走势）</div>
    <div class="t0-grid" id="t0-grid"></div>

    <div class="grid-main" style="margin-bottom:16px;">
      <div class="card">
        <h2>
          <span id="stage-table-title">阶段英雄强度榜</span>
          <div style="display:flex;gap:5px;flex-wrap:wrap;" id="hero-pos-filter"></div>
        </h2>
        <div class="table-wrap" style="max-height:460px;">
          <table>
            <thead>
              <tr id="hero-thead-row">
                <th class="sortable" data-hsort="meta_score">梯度<span class="sort-arrow"></span></th>
                <th>英雄</th>
                <th>主分路</th>
                <th class="sortable" data-hsort="bp_rate">BP 率<span class="sort-arrow"></span></th>
                <th class="sortable" data-hsort="picks">出场<span class="sort-arrow"></span></th>
                <th class="sortable" data-hsort="bans">禁用<span class="sort-arrow"></span></th>
                <th class="sortable" data-hsort="win_rate">胜率<span class="sort-arrow"></span></th>
                <th class="sortable" data-hsort="eta_gdpm">版本加分(金/分)<span class="sort-arrow"></span></th>
              </tr>
            </thead>
            <tbody id="hero-tbody"></tbody>
          </table>
        </div>
      </div>

      <div style="display:flex;flex-direction:column;gap:14px;">
        <div class="card">
          <h2 id="hero-curve-title">英雄全年强度走势</h2>
          <div id="hero-curve-sub" style="font-size:12px;color:var(--muted);margin-bottom:6px;">点击左侧任意英雄查看 2026 各阶段演变</div>
          <div id="hero-curve-chart"></div>
        </div>
        <div class="card">
          <h2>2026 队伍实时战力榜 <span style="font-size:11.5px;color:var(--muted);font-weight:400;">（点击排序）</span></h2>
          <div class="table-wrap" style="max-height:220px;">
            <table>
              <thead>
                <tr id="team-thead-row">
                  <th>#</th><th>队伍</th>
                  <th class="sortable" data-tsort="rating_100">战力分<span class="sort-arrow"></span></th>
                  <th class="sortable" data-tsort="theta_gdpm">净赚金/分<span class="sort-arrow"></span></th>
                  <th class="sortable" data-tsort="n_games">局数<span class="sort-arrow"></span></th>
                  <th class="sortable" data-tsort="win_rate">胜率<span class="sort-arrow"></span></th>
                </tr>
              </thead>
              <tbody id="team-tbody"></tbody>
            </table>
          </div>
        </div>
      </div>
    </div>

    <!-- True vs False Meta Mirror + Hero Pair Synergies -->
    <div class="grid-equal" style="margin-bottom:16px;">
      <div class="card">
        <h2>真假版本答案照妖镜 · <span style="color:var(--warn)">虚高英雄（强队抬出来的）</span></h2>
        <div style="font-size:12px;color:var(--muted);margin-bottom:8px;">裸胜率看着不错，但扣除队伍强弱差距后真实版本加分偏低（全年 ≥25 局）</div>
        <div class="table-wrap" style="max-height:290px;">
          <table>
            <thead><tr><th>英雄</th><th>分路</th><th>全年出场</th><th>裸胜率</th><th>真实版本加分</th></tr></thead>
            <tbody id="mirror-over-tbody"></tbody>
          </table>
        </div>
      </div>
      <div class="card">
        <h2>真假版本答案照妖镜 · <span style="color:var(--good)">隐藏强卡（被弱队拖累胜率）</span></h2>
        <div style="font-size:12px;color:var(--muted);margin-bottom:8px;">裸胜率吃亏，但扣除队伍强弱差距后实际带队赚金能力突出（全年 ≥25 局）</div>
        <div class="table-wrap" style="max-height:290px;">
          <table>
            <thead><tr><th>英雄</th><th>分路</th><th>全年出场</th><th>裸胜率</th><th>真实版本加分</th></tr></thead>
            <tbody id="mirror-under-tbody"></tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="card">
      <h2>
        <span>2026 高频双人体系超额胜率榜（严格门槛 ≥15 局，点击列头排序）</span>
        <span style="font-size:12px;color:var(--muted)" id="syn-count-label"></span>
      </h2>
      <div style="font-size:12px;color:var(--muted);margin-bottom:8px;">“超额胜率” = 该双人组合实测胜率相比两个英雄各自单走预期胜率多赢的部分（已做小样本平滑防虚高）。</div>
      <div class="table-wrap" style="max-height:360px;">
        <table>
          <thead>
            <tr id="syn-thead-row">
              <th>#</th>
              <th>双人组合</th>
              <th class="sortable" data-ssort="games">同队局数<span class="sort-arrow"></span></th>
              <th class="sortable" data-ssort="raw_wr">实测胜率<span class="sort-arrow"></span></th>
              <th class="sortable" data-ssort="expected_wr">单走预期胜率<span class="sort-arrow"></span></th>
              <th class="sortable" data-ssort="excess_wr">组合超额加成<span class="sort-arrow"></span></th>
            </tr>
          </thead>
          <tbody id="syn-tbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- ================= TAB 5: MATCH & ROSTER SIMULATOR ================= -->
  <section id="tab-fm" class="hidden">
    <details class="method-tip">
      <summary>这套赛前预测与模拟引擎是怎么算胜率的？（点击查看滚动样本外回测）</summary>
      <p>1. <strong>零穿越滚动验证</strong>：全部参数基于 2026 真实比赛按时间顺序滚动训练（仅用过去预测未来），在 <span id="fm-oof-n">-</span> 局未来对局上实测预测准度 <strong id="fm-oof-auc">-</strong>，Brier 分数 <strong id="fm-oof-brier">-</strong>。</p>
      <p>2. <strong>BO5/BO7 全局 BP 模拟</strong>：内置 KPL 败方选边机制、第 5–6 局英雄池深度衰减，以及第 7 局巅峰对决（盲选重置），每次点击即时跑 2,000 场蒙特卡洛模拟。</p>
      <div id="fm-cal-table" style="margin-top:8px;"></div>
    </details>

    <div class="fm-mode-bar">
      <button class="sim-btn active" id="fm-mode-team">🏆 真实战队对决（BO1 / BO5 / BO7）</button>
      <button class="sim-btn" id="fm-mode-custom">🧩 自由组队 / 银河战舰沙盒</button>
      <div style="margin-left:auto;display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
        <label style="font-size:12px;color:var(--muted);">赛制：</label>
        <select id="fm-bo-select" style="width:auto;">
          <option value="9">BO9 挑杯总决赛</option>
          <option value="7" selected>BO7 全局 BP（含巅峰对决）</option>
          <option value="5">BO5 全局 BP</option>
          <option value="1">BO1 单局决胜</option>
        </select>
        <button class="sim-btn" id="fm-swap-btn">⇄ 交换蓝红方</button>
        <button class="sim-btn active" id="fm-run-btn">🎲 重新模拟 2,000 场</button>
      </div>
    </div>

    <div id="fm-preset-wrap" class="fm-preset-bar">
      <span style="font-size:12px;color:var(--muted);">一键载入 2026 经典名局：</span>
      <div id="fm-presets" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
    </div>

    <div class="fm-arena">
      <!-- BLUE SIDE -->
      <div class="fm-side blue">
        <div class="fm-side-head">
          <div class="fm-side-title"><span class="fm-dot-blue"></span> 蓝方（先选边）</div>
          <div id="fm-blue-team-wrap">
            <select id="fm-blue-team" style="min-width:170px;"></select>
          </div>
          <div id="fm-blue-import-wrap" class="hidden" style="display:flex;gap:6px;align-items:center;">
            <span style="font-size:11px;color:var(--muted);">导入首发：</span>
            <select id="fm-blue-import" style="min-width:130px;"></select>
          </div>
        </div>
        <div id="fm-blue-meta" style="margin-bottom:10px;font-size:12px;color:var(--muted);"></div>
        <div class="fm-slot-grid" id="fm-blue-slots"></div>
        <div class="fm-mini-stats" id="fm-blue-stats"></div>
      </div>

      <!-- RED SIDE -->
      <div class="fm-side red">
        <div class="fm-side-head">
          <div class="fm-side-title"><span class="fm-dot-red"></span> 红方（后手康特）</div>
          <div id="fm-red-team-wrap">
            <select id="fm-red-team" style="min-width:170px;"></select>
          </div>
          <div id="fm-red-import-wrap" class="hidden" style="display:flex;gap:6px;align-items:center;">
            <span style="font-size:11px;color:var(--muted);">导入首发：</span>
            <select id="fm-red-import" style="min-width:130px;"></select>
          </div>
        </div>
        <div id="fm-red-meta" style="margin-bottom:10px;font-size:12px;color:var(--muted);"></div>
        <div class="fm-slot-grid" id="fm-red-slots"></div>
        <div class="fm-mini-stats" id="fm-red-stats"></div>
      </div>
    </div>

    <!-- SIMULATION RESULTS -->
    <div class="card" style="margin-bottom:16px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <h3 style="margin:0;">预测推演结果 <span id="fm-actual-badge" class="badge hidden" style="margin-left:8px;"></span></h3>
        <span id="fm-g7-badge" style="font-size:12px;color:var(--muted);"></span>
      </div>
      <div class="fm-prob-bar-wrap">
        <div class="fm-prob-labels">
          <div>
            <span id="fm-blue-name-out" style="font-weight:700;color:var(--blue);">蓝方</span>
            <span id="fm-blue-series-pct" class="fm-prob-big" style="color:var(--blue);margin-left:8px;">50.0%</span>
            <span id="fm-blue-g1-pct" style="font-size:12px;color:var(--muted);margin-left:6px;"></span>
          </div>
          <div style="text-align:right;">
            <span id="fm-red-g1-pct" style="font-size:12px;color:var(--muted);margin-right:6px;"></span>
            <span id="fm-red-series-pct" class="fm-prob-big" style="color:#fb7185;margin-right:8px;">50.0%</span>
            <span id="fm-red-name-out" style="font-weight:700;color:#fb7185;">红方</span>
          </div>
        </div>
        <div class="fm-prob-track">
          <div id="fm-prob-blue-bar" class="fm-prob-blue" style="width:50%;"></div>
          <div id="fm-prob-red-bar" class="fm-prob-red" style="width:50%;"></div>
        </div>
      </div>

      <div class="fm-result-grid">
        <div>
          <div style="font-size:13px;font-weight:600;margin-bottom:8px;">精确比分概率分布（2,000 场模拟）</div>
          <div class="fm-score-bars" id="fm-score-bars"></div>
        </div>
        <div>
          <div style="font-size:13px;font-weight:600;margin-bottom:8px;">胜负手透明拆解（左偏蓝方 · 右偏红方）</div>
          <div id="fm-factors"></div>
        </div>
      </div>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">控龙节奏与局内走势预测</h3>
      <div class="kpi-row" id="fm-tempo-row" style="margin-bottom:0;"></div>
    </div>
  </section>

</main>

<footer>
  <div>KPL 选手画像与对局推演实验室 v0.3 · 非商业开源研究项目 · 仅发布聚合统计与模型评分，不分发逐局原始数据。</div>
</footer>

<script>
const DATA = __DATA_PAYLOAD__;
const M = DATA.meta;
const V2 = DATA.v02;

document.getElementById("gate-badge").textContent = M.gate_passed ? "数据校验正常" : "数据待核查";
document.getElementById("meta-bar").textContent =
  `覆盖：${M.coverage}（${M.n_battles} 局） · 数据截至 ${M.data_latest_date} · 风格聚类稳定度 ${(M.style_mean_ari * 100).toFixed(1)}%`;

document.getElementById("kpi-row").innerHTML = [
  { l: "收录比赛规模", v: `${M.n_battles} 局`, s: "2026 全年 4 项顶级赛事" },
  { l: "赛前预测准度", v: `${(M.rolling_auc * 100).toFixed(1)}%`, s: "仅用历史数据预测未来对局" },
  { l: "与官方评分一致度", v: `${(M.mvp_spearman * 100).toFixed(1)}%`, s: "越高越贴近真实赛场观感" },
  { l: "2026 跨队转会案例", v: `${M.n_transfers} 人`, s: "双向均 ≥6 局，可做转会验货" },
  { l: "高频双人体系", v: `${M.n_synergy_pairs} 对`, s: "同队 ≥15 局，测 1+1>2 加成" },
].map(k => `<div class="kpi"><div class="kpi-label">${k.l}</div><div class="kpi-val">${k.v}</div><div class="kpi-sub">${k.s}</div></div>`).join("");

// Tabs
document.querySelectorAll(".tab-btn[data-tab]").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn[data-tab]").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    const t = btn.dataset.tab;
    ["players", "style", "transfers", "versions", "fm"].forEach(id => {
      document.getElementById(`tab-${id}`).classList.toggle("hidden", id !== t);
    });
  });
});

function trendClass(label) {
  if (label === "上升期") return "trend-tag trend-up";
  if (label === "下滑期") return "trend-tag trend-down";
  if (label === "巅峰稳定") return "trend-tag trend-peak";
  return "trend-tag";
}
function tierLabel(t) { return { T0: "T0 答案", T1: "T1 强势", T2: "T2 常规", T3: "T3 冷门" }[t] || t; }
function updateSortHeaders(rowSelector, attr, state) {
  document.querySelectorAll(`${rowSelector} th.sortable`).forEach(th => {
    const k = th.dataset[attr];
    const arrow = th.querySelector(".sort-arrow");
    if (k === state.key) {
      th.classList.add("sort-active");
      arrow.textContent = state.dir === "desc" ? "▼" : "▲";
    } else {
      th.classList.remove("sort-active");
      arrow.textContent = "⇅";
    }
  });
}

// ================= TAB 1: PLAYERS =================
let activePos = "ALL", searchQuery = "", selectedPlayerKey = null, comparePlayerKey = "";
let playerSort = { key: "rating", dir: "desc" };

function renderPlayers() {
  updateSortHeaders("#player-thead-row", "sort", playerSort);
  const q = searchQuery.trim().toLowerCase();
  const list = DATA.players.filter(p => {
    if (activePos !== "ALL" && p.position !== activePos) return false;
    if (q && !p.player_key.toLowerCase().includes(q) && !p.latest_team.toLowerCase().includes(q)) return false;
    return true;
  });
  const dirMul = playerSort.dir === "desc" ? -1 : 1;
  list.sort((a, b) => {
    if (playerSort.key === "rating" && a.insufficient_sample !== b.insufficient_sample) return a.insufficient_sample ? 1 : -1;
    return (Number(a[playerSort.key] ?? -1e9) - Number(b[playerSort.key] ?? -1e9)) * dirMul;
  });

  document.getElementById("player-count-label").textContent = `共 ${list.length} 人`;
  const tbody = document.getElementById("player-tbody");
  tbody.innerHTML = list.map((p, i) => {
    const id = `${p.player_key}||${p.position}`;
    const rankPct = Math.max(1, 100 - Math.min(99, Math.round(p.pos_percentile)));
    const scoreHtml = p.insufficient_sample
      ? `<span class="badge badge-warn">不足10局</span>`
      : `<span class="score-main">${p.rating.toFixed(1)}</span><span class="sub-text">前${rankPct}% · ${p.ci_low.toFixed(0)}–${p.ci_high.toFixed(0)}</span>`;
    const trBadge = p.teams_2026.length > 1 ? ` <span class="badge badge-purple">转会</span>` : "";
    return `<tr class="${selectedPlayerKey === id ? "selected" : ""}" data-id="${id}">
      <td>${i + 1}</td>
      <td><strong>${p.player_key}</strong>${trBadge}<span class="sub-text">${p.latest_team}</span></td>
      <td>${p.position}<span class="sub-text">${p.cluster_name || ""}</span></td>
      <td>${scoreHtml}</td>
      <td>${(p.win_rate * 100).toFixed(1)}%</td>
      <td>${p.n_games}</td>
      <td>${p.version_adaptability.toFixed(0)}</td>
      <td>${(p.avg_participation > 1.5 ? p.avg_participation : p.avg_participation * 100).toFixed(1)}%</td>
      <td>${Math.round(p.avg_hurt_to_hero_pm)}</td>
      <td>${Math.round(p.avg_gold_pm)}</td>
      <td><span class="${trendClass(p.trend_label)}">${p.trend_label}</span></td>
    </tr>`;
  }).join("");

  tbody.querySelectorAll("tr").forEach(tr => {
    tr.addEventListener("click", () => {
      selectedPlayerKey = tr.dataset.id;
      comparePlayerKey = "";
      renderPlayers();
      renderPlayerDetail(selectedPlayerKey);
    });
  });
  if (!selectedPlayerKey && list.length > 0) {
    selectedPlayerKey = `${list[0].player_key}||${list[0].position}`;
    renderPlayerDetail(selectedPlayerKey);
  }
}

document.querySelectorAll("#player-thead-row th.sortable").forEach(th => {
  th.addEventListener("click", () => {
    const k = th.dataset.sort;
    playerSort = playerSort.key === k ? { key: k, dir: playerSort.dir === "desc" ? "asc" : "desc" } : { key: k, dir: "desc" };
    renderPlayers();
  });
});

function renderRadarSVG(p, cmp) {
  const axes = ["参团", "火力", "发育", "生存", "支援"];
  const W = 220, H = 200, cx = 110, cy = 104, R = 70;
  const pt = (idx, val) => {
    const ang = -Math.PI / 2 + (idx * 2 * Math.PI) / axes.length;
    const r = (Math.max(10, Math.min(100, val)) / 100) * R;
    return [cx + r * Math.cos(ang), cy + r * Math.sin(ang)];
  };
  const poly = vals => vals.map((v, i) => pt(i, v).map(n => n.toFixed(1)).join(",")).join(" ");
  let svg = `<svg viewBox="0 0 ${W} ${H}">`;
  [25, 50, 75, 100].forEach(lvl => {
    svg += `<polygon points="${poly([lvl,lvl,lvl,lvl,lvl])}" fill="none" stroke="${lvl === 50 ? "#64748b" : "#1e293b"}" stroke-width="${lvl === 50 ? 1.3 : 1}" ${lvl === 50 ? 'stroke-dasharray="3 3"' : ""} />`;
  });
  axes.forEach((ax, i) => {
    const [x2, y2] = pt(i, 100), [lx, ly] = pt(i, 122);
    svg += `<line x1="${cx}" y1="${cy}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="#1e293b" />
      <text x="${lx.toFixed(1)}" y="${(ly+3).toFixed(1)}" fill="#cbd5e1" font-size="11" font-weight="600" text-anchor="middle">${ax}</text>`;
  });
  const pVals = axes.map(a => p.radar[a] ?? 50);
  svg += `<polygon points="${poly(pVals)}" fill="rgba(229,184,75,0.22)" stroke="#e5b84b" stroke-width="2" />`;
  if (cmp) {
    const cVals = axes.map(a => cmp.radar[a] ?? 50);
    svg += `<polygon points="${poly(cVals)}" fill="rgba(167,139,250,0.18)" stroke="#a78bfa" stroke-width="2" stroke-dasharray="4 2" />`;
  }
  svg += `</svg>`;
  return svg;
}

function renderPlayerDetail(id) {
  const p = DATA.players.find(x => `${x.player_key}||${x.position}` === id);
  if (!p) return;
  const cmpSel = document.getElementById("compare-select");
  const peersAll = DATA.players.filter(x => x.position === p.position && !x.insufficient_sample && `${x.player_key}||${x.position}` !== id);
  cmpSel.innerHTML = `<option value="">+ 选同位置选手 1v1 对比</option>` +
    peersAll.map(x => `<option value="${x.player_key}||${x.position}" ${comparePlayerKey === `${x.player_key}||${x.position}` ? "selected" : ""}>对比：${x.player_key}（${x.latest_team} · ${x.rating}分）</option>`).join("");
  const cmp = comparePlayerKey ? DATA.players.find(x => `${x.player_key}||${x.position}` === comparePlayerKey) : null;

  document.getElementById("detail-title").innerHTML =
    `${p.player_key} <span class="badge">${p.position}</span> <span class="badge badge-purple">${p.cluster_name || ""}</span>`;
  document.getElementById("detail-subtitle").textContent =
    `${p.latest_team}${p.teams_2026.length > 1 ? `（2026 换队：${p.teams_2026.join(" → ")}）` : ""} · 2026 累计 ${p.n_games} 局 · 胜率 ${(p.win_rate * 100).toFixed(1)}%`;

  document.getElementById("detail-tags").innerHTML = (p.tags || []).map(t => `<span class="badge">${t}</span>`).join("");
  document.getElementById("detail-blurb").textContent = (p.blurb || "").replace("超过 100%", "超过 99%");

  // Top 3 style peers (clickable to trigger 1v1 compare!)
  const peers = p.peers || [];
  document.getElementById("detail-peers").innerHTML = peers.length
    ? peers.map(pr => `<div class="peer-chip" data-pid="${pr.player_key}||${p.position}">
        <strong>${pr.player_key}</strong> <span style="color:var(--muted)">${pr.latest_team}</span>
        <span class="badge badge-green" style="margin-left:4px;">相似度 ${pr.similarity}%</span>
      </div>`).join("")
    : `<span style="font-size:12px;color:var(--muted);">样本不足 10 局，暂未匹配平替</span>`;
  document.querySelectorAll("#detail-peers .peer-chip").forEach(ch => {
    ch.addEventListener("click", () => {
      comparePlayerKey = ch.dataset.pid;
      renderPlayerDetail(selectedPlayerKey);
    });
  });

  document.getElementById("radar-legend").innerHTML = cmp
    ? `<span style="color:var(--accent)">■ ${p.player_key}</span> <span style="color:var(--accent-2)">■ ${cmp.player_key}</span>`
    : `<span style="color:var(--accent)">■ ${p.player_key}</span>`;
  document.getElementById("detail-radar").innerHTML = renderRadarSVG(p, cmp);

  const avg = (DATA.pos_averages && DATA.pos_averages[p.position]) || {};
  const barSpecs = [
    { label: "打架参团率", val: (p.avg_participation > 1.5 ? p.avg_participation : p.avg_participation * 100), avg: ((avg.participation || 65) > 1.5 ? (avg.participation || 65) : (avg.participation || 0.65) * 100), max: 95, fmt: v => v.toFixed(1) + "%", higherGood: true },
    { label: "分均对英雄伤害", val: p.avg_hurt_to_hero_pm, avg: avg.hurt_pm || 3500, max: Math.max(7000, p.avg_hurt_to_hero_pm * 1.15), fmt: v => Math.round(v), higherGood: true },
    { label: "分均经济", val: p.avg_gold_pm, avg: avg.gold_pm || 650, max: 950, fmt: v => Math.round(v), higherGood: true },
    { label: "分均阵亡（越低越好）", val: p.avg_death_pm, avg: avg.death_pm || 0.16, max: 0.35, fmt: v => v.toFixed(2), higherGood: false },
    { label: "场均官方评分", val: p.avg_mvp_score, avg: avg.mvp_score || 7.0, max: 11, fmt: v => v.toFixed(2), higherGood: true },
  ];
  document.getElementById("detail-bars").innerHTML = barSpecs.map(b => {
    const pct = Math.min(100, Math.max(4, (b.val / b.max) * 100));
    const avgPct = Math.min(98, Math.max(2, (b.avg / b.max) * 100));
    const isGood = b.higherGood ? (b.val >= b.avg) : (b.val <= b.avg);
    const diff = b.val - b.avg;
    const diffStr = (diff >= 0 ? "+" : "") + (b.label.includes("率") ? diff.toFixed(1) + "%" : b.label.includes("阵亡") || b.label.includes("官方") ? diff.toFixed(2) : Math.round(diff));
    return `<div class="bar-row"><div class="bar-head"><span>${b.label}</span><span><strong>${b.fmt(b.val)}</strong> <span style="font-size:11px;color:${isGood ? "var(--good)" : "var(--muted)"}">(${diffStr})</span></span></div>
      <div class="bar-track"><div class="bar-fill" style="width:${pct.toFixed(1)}%;background:${isGood ? "var(--good)" : "var(--accent)"}"></div><div class="bar-avg-mark" style="left:${avgPct.toFixed(1)}%"></div></div></div>`;
  }).join("");

  const tl = p.timeline || [];
  if (tl.length === 0) {
    document.getElementById("detail-chart").innerHTML = `<div style="color:var(--muted);font-size:12px;">暂无阶段走势数据</div>`;
  } else {
    const W = 480, H = 185, padL = 34, padR = 16, padT = 18, padB = 44;
    const minY = Math.min(45, ...tl.map(d => d.ci_low)) - 3, maxY = Math.max(95, ...tl.map(d => d.ci_high)) + 3;
    const xAt = i => tl.length === 1 ? (padL + W - padR) / 2 : padL + (i / (tl.length - 1)) * (W - padL - padR);
    const yAt = v => padT + (1 - (v - minY) / (maxY - minY)) * (H - padT - padB);
    const up = tl.map((d, i) => `${xAt(i).toFixed(1)},${yAt(d.ci_high).toFixed(1)}`).join(" ");
    const lo = tl.slice().reverse().map((d, i) => `${xAt(tl.length - 1 - i).toFixed(1)},${yAt(d.ci_low).toFixed(1)}`).join(" ");
    const ln = tl.map((d, i) => `${xAt(i).toFixed(1)},${yAt(d.rating).toFixed(1)}`).join(" ");
    const y70 = yAt(70);
    let svg = `<svg viewBox="0 0 ${W} ${H}"><line x1="${padL}" y1="${y70}" x2="${W-padR}" y2="${y70}" stroke="#475569" stroke-dasharray="4 4" />
      <text x="${padL-4}" y="${y70+3}" fill="#64748b" font-size="10" text-anchor="end">70</text>
      <polygon points="${up} ${lo}" fill="rgba(229,184,75,0.15)" /><polyline points="${ln}" fill="none" stroke="#e5b84b" stroke-width="2.5" />`;
    tl.forEach((d, i) => {
      const cx = xAt(i), cy = yAt(d.rating), changed = i > 0 && d.team_name !== tl[i - 1].team_name;
      if (changed) svg += `<line x1="${cx}" y1="${padT}" x2="${cx}" y2="${H-padB}" stroke="#a78bfa" stroke-dasharray="3 2" /><text x="${cx}" y="${padT-4}" fill="#a78bfa" font-size="9" text-anchor="middle">转会→${d.team_name}</text>`;
      svg += `<circle cx="${cx}" cy="${cy}" r="4" fill="${changed ? "#c084fc" : "#e5b84b"}" stroke="#09090b" stroke-width="1.5"><title>${d.version_stage}（${d.team_name}）：${d.rating}分，${d.n_games}局，胜率${(d.win_rate*100).toFixed(0)}%</title></circle>
        <text x="${cx}" y="${cy-8}" fill="#e6edf7" font-size="9.5" text-anchor="middle">${d.rating}</text>
        <text x="${cx}" y="${H-24}" fill="#8b9bb4" font-size="9" text-anchor="middle">${d.version_stage.replace("2026", "")}</text>
        <text x="${cx}" y="${H-11}" fill="#64748b" font-size="8.5" text-anchor="middle">${d.n_games}局·${(d.win_rate*100).toFixed(0)}%胜</text>`;
    });
    svg += `</svg>`;
    document.getElementById("detail-chart").innerHTML = svg;
  }

  document.getElementById("detail-mini").innerHTML = [
    { k: "综合评分", v: p.insufficient_sample ? "不足10局" : `${p.rating} 分` },
    { k: "胜方 / 败方 MVP", v: `${p.mvp_count || 0} / ${p.lose_mvp_count || 0} 次` },
    { k: "前两楼抢手率", v: `${((p.first_pick_rate || 0) * 100).toFixed(0)}%` },
    { k: "版本强势英雄占比", v: `${(p.t01_hero_share * 100).toFixed(0)}%` },
  ].map(s => `<div class="mstat"><div class="k">${s.k}</div><div class="v">${s.v}</div></div>`).join("");

  document.getElementById("detail-pool-meta").textContent = `2026 共使用 ${p.hero_pool_size} 个不同英雄`;
  document.getElementById("detail-heroes").innerHTML = p.top_heroes.map(h =>
    `<div class="hero-card"><div class="hero-card-top"><strong>${h.hero}</strong><span class="tier-tag tier-${h.tier}">${tierLabel(h.tier)}</span></div>
      <div style="font-size:11.5px;color:var(--muted);">${h.games} 局 · 胜率 ${(h.win_rate*100).toFixed(0)}%</div>
      <div class="wr-bar"><div class="wr-fill" style="width:${(h.win_rate*100).toFixed(0)}%;background:${h.win_rate>=0.5?"var(--good)":"var(--warn)"}"></div></div></div>`
  ).join("");
}

document.getElementById("compare-select").addEventListener("change", e => { comparePlayerKey = e.target.value; renderPlayerDetail(selectedPlayerKey); });
document.querySelectorAll("#player-controls .pill").forEach(pill => {
  pill.addEventListener("click", () => {
    document.querySelectorAll("#player-controls .pill").forEach(x => x.classList.remove("active"));
    pill.classList.add("active"); activePos = pill.dataset.pos; renderPlayers();
  });
});
document.getElementById("player-search").addEventListener("input", e => { searchQuery = e.target.value; renderPlayers(); });

// ================= TAB 2: STYLE MAP & QUADRANT =================
let stylePos = "打野";
let selectedStylePlayer = null;
let quadFilter = "ALL";
let quadShowAllLabels = false;
let selectedQuadKey = null;
let quadSort = { key: "carry_gap", dir: "desc" };
const CLUSTER_COLORS = ["#e5b84b", "#60a5fa", "#34d399", "#f43f5e"];

// Reusable Pan & Zoom controller for SVG viewBox
function attachPanZoom(containerId, baseW, baseH, zoomLabelId, onTransform) {
  const state = { scale: 1, tx: 0, ty: 0, dragging: false, sx: 0, sy: 0, moved: false };
  const container = document.getElementById(containerId);

  function apply() {
    const svg = container.querySelector("svg");
    if (!svg) return;
    const vw = baseW / state.scale;
    const vh = baseH / state.scale;
    // Clamp pan within reasonable bounds
    state.tx = Math.max(-baseW * 0.25, Math.min(baseW - vw * 0.75, state.tx));
    state.ty = Math.max(-baseH * 0.25, Math.min(baseH - vh * 0.75, state.ty));
    svg.setAttribute("viewBox", `${state.tx.toFixed(1)} ${state.ty.toFixed(1)} ${vw.toFixed(1)} ${vh.toFixed(1)}`);
    if (zoomLabelId) document.getElementById(zoomLabelId).textContent = `${state.scale.toFixed(1)}x`;
    if (onTransform) onTransform(state, svg);
  }

  function zoomBy(factor, cxRatio = 0.5, cyRatio = 0.5) {
    const oldScale = state.scale;
    const newScale = Math.max(1.0, Math.min(6.0, oldScale * factor));
    if (Math.abs(newScale - oldScale) < 1e-4) return;
    const oldVw = baseW / oldScale, oldVh = baseH / oldScale;
    const newVw = baseW / newScale, newVh = baseH / newScale;
    state.tx += (oldVw - newVw) * cxRatio;
    state.ty += (oldVh - newVh) * cyRatio;
    state.scale = newScale;
    if (newScale === 1.0) { state.tx = 0; state.ty = 0; }
    apply();
  }

  container.addEventListener("wheel", e => {
    e.preventDefault();
    const rect = container.getBoundingClientRect();
    const cxR = (e.clientX - rect.left) / rect.width;
    const cyR = (e.clientY - rect.top) / rect.height;
    zoomBy(e.deltaY < 0 ? 1.25 : 0.8, cxR, cyR);
  }, { passive: false });

  container.addEventListener("mousedown", e => {
    if (e.button !== 0) return;
    state.dragging = true;
    state.moved = false;
    state.sx = e.clientX;
    state.sy = e.clientY;
    container.style.cursor = "grabbing";
  });

  window.addEventListener("mousemove", e => {
    if (!state.dragging) return;
    const dx = e.clientX - state.sx;
    const dy = e.clientY - state.sy;
    if (Math.abs(dx) > 3 || Math.abs(dy) > 3) state.moved = true;
    state.sx = e.clientX;
    state.sy = e.clientY;
    const rect = container.getBoundingClientRect();
    const vw = baseW / state.scale, vh = baseH / state.scale;
    state.tx -= (dx / Math.max(rect.width, 1)) * vw;
    state.ty -= (dy / Math.max(rect.height, 1)) * vh;
    apply();
  });

  window.addEventListener("mouseup", () => {
    if (state.dragging) {
      state.dragging = false;
      container.style.cursor = "grab";
    }
  });

  container.addEventListener("touchstart", e => {
    if (e.touches.length !== 1) return;
    state.dragging = true;
    state.moved = false;
    state.sx = e.touches[0].clientX;
    state.sy = e.touches[0].clientY;
  }, { passive: true });

  container.addEventListener("touchmove", e => {
    if (!state.dragging || e.touches.length !== 1) return;
    e.preventDefault();
    const dx = e.touches[0].clientX - state.sx;
    const dy = e.touches[0].clientY - state.sy;
    if (Math.abs(dx) > 3 || Math.abs(dy) > 3) state.moved = true;
    state.sx = e.touches[0].clientX;
    state.sy = e.touches[0].clientY;
    const rect = container.getBoundingClientRect();
    const vw = baseW / state.scale, vh = baseH / state.scale;
    state.tx -= (dx / Math.max(rect.width, 1)) * vw;
    state.ty -= (dy / Math.max(rect.height, 1)) * vh;
    apply();
  }, { passive: false });

  container.addEventListener("touchend", () => {
    state.dragging = false;
  });

  return {
    state,
    apply,
    zoomIn: () => zoomBy(1.35),
    zoomOut: () => zoomBy(1 / 1.35),
    reset: () => { state.scale = 1; state.tx = 0; state.ty = 0; apply(); }
  };
}

const smCtrl = attachPanZoom("style-map-svg", 560, 360, "sm-zoom-label", (st, svg) => {
  const k = 1 / Math.sqrt(st.scale);
  svg.querySelectorAll(".sm-lbl").forEach(el => {
    el.setAttribute("font-size", (Number(el.dataset.basefs || 9.5) * k).toFixed(1));
  });
  svg.querySelectorAll(".sm-dot").forEach(el => {
    el.setAttribute("r", (Number(el.dataset.baser || 5) * Math.max(0.55, k)).toFixed(1));
  });
});
document.getElementById("sm-zoom-in").addEventListener("click", () => smCtrl.zoomIn());
document.getElementById("sm-zoom-out").addEventListener("click", () => smCtrl.zoomOut());
document.getElementById("sm-reset").addEventListener("click", () => smCtrl.reset());

const qdCtrl = attachPanZoom("quadrant-svg", 560, 360, "qd-zoom-label", (st, svg) => {
  const k = 1 / Math.sqrt(st.scale);
  const showAll = quadShowAllLabels || st.scale >= 1.45;
  svg.querySelectorAll(".qd-lbl").forEach(el => {
    const isPriority = el.dataset.prio === "1";
    el.style.display = (showAll || isPriority) ? "block" : "none";
    el.setAttribute("font-size", (Number(el.dataset.basefs || 9) * k).toFixed(1));
  });
  svg.querySelectorAll(".qd-dot").forEach(el => {
    el.setAttribute("r", (Number(el.dataset.baser || 4.8) * Math.max(0.5, k)).toFixed(1));
  });
});
document.getElementById("qd-zoom-in").addEventListener("click", () => qdCtrl.zoomIn());
document.getElementById("qd-zoom-out").addEventListener("click", () => qdCtrl.zoomOut());
document.getElementById("qd-reset").addEventListener("click", () => qdCtrl.reset());
document.getElementById("qd-toggle-labels").addEventListener("click", e => {
  quadShowAllLabels = !quadShowAllLabels;
  e.target.classList.toggle("active", quadShowAllLabels);
  qdCtrl.apply();
});

function renderStyleControls() {
  const wrap = document.getElementById("style-pos-controls");
  wrap.innerHTML = ["对抗路", "打野", "中路", "发育路", "游走"].map(pos =>
    `<button class="pill ${pos === stylePos ? "active" : ""}" style="padding:3px 9px;font-size:12px;" data-spos="${pos}">${pos}</button>`
  ).join("");
  wrap.querySelectorAll(".pill").forEach(b => {
    b.addEventListener("click", () => { stylePos = b.dataset.spos; selectedStylePlayer = null; smCtrl.reset(); renderStyleControls(); renderStyleMap(); });
  });
}

function renderStyleMap() {
  const clusters = V2.cluster_summaries[stylePos] || [];
  document.getElementById("style-cluster-legend").innerHTML = clusters.map(c =>
    `<div class="cluster-pill"><span class="dot" style="background:${CLUSTER_COLORS[c.cluster_id % 4]}"></span><strong>${c.name}</strong>（${c.count}人）<span style="color:var(--muted);font-size:11px;margin-left:4px;">${c.top_traits.join(" / ")}</span></div>`
  ).join("");

  const pts = V2.style_points.filter(p => p.position === stylePos);
  const W = 560, H = 360, padL = 46, padR = 22, padT = 24, padB = 42;
  const xs = pts.flatMap(p => p.trajectory ? [p.x, p.trajectory.x0, p.trajectory.x1] : [p.x]);
  const ys = pts.flatMap(p => p.trajectory ? [p.y, p.trajectory.y0, p.trajectory.y1] : [p.y]);
  const minX = Math.min(-2.5, ...xs) - 0.5, maxX = Math.max(2.5, ...xs) + 0.5;
  const minY = Math.min(-2.0, ...ys) - 0.5, maxY = Math.max(2.0, ...ys) + 0.5;
  const xAt = v => padL + ((v - minX) / (maxX - minX + 1e-6)) * (W - padL - padR);
  const yAt = v => H - padB - ((v - minY) / (maxY - minY + 1e-6)) * (H - padT - padB);

  let svg = `<svg viewBox="0 0 ${W} ${H}">
    <defs><marker id="arr" markerWidth="7" markerHeight="7" refX="5" refY="3.5" orient="auto"><polygon points="0 0, 7 3.5, 0 7" fill="#a78bfa" /></marker></defs>`;

  // Grid & Axes
  [-2, -1, 0, 1, 2].forEach(tick => {
    if (tick >= minX && tick <= maxX) {
      const gx = xAt(tick);
      svg += `<line x1="${gx.toFixed(1)}" y1="${padT}" x2="${gx.toFixed(1)}" y2="${H-padB}" stroke="${tick === 0 ? "#475569" : "#1a2336"}" ${tick === 0 ? 'stroke-dasharray="4 4"' : ""} />
        <text x="${gx.toFixed(1)}" y="${H-padB+13}" fill="#64748b" font-size="9.5" text-anchor="middle">${tick}</text>`;
    }
    if (tick >= minY && tick <= maxY) {
      const gy = yAt(tick);
      svg += `<line x1="${padL}" y1="${gy.toFixed(1)}" x2="${W-padR}" y2="${gy.toFixed(1)}" stroke="${tick === 0 ? "#475569" : "#1a2336"}" ${tick === 0 ? 'stroke-dasharray="4 4"' : ""} />
        <text x="${padL-6}" y="${(gy+3).toFixed(1)}" fill="#64748b" font-size="9.5" text-anchor="end">${tick}</text>`;
    }
  });
  // Axis frame & titles
  svg += `<line x1="${padL}" y1="${H-padB}" x2="${W-padR}" y2="${H-padB}" stroke="#475569" stroke-width="1.2" />
    <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${H-padB}" stroke="#475569" stroke-width="1.2" />
    <text x="${(padL+W-padR)/2}" y="${H-8}" fill="#94a3b8" font-size="10.5" text-anchor="middle">← 偏团队工具/功能型 · 风格主轴 1 · 偏吃资源/高输出核心 →</text>
    <text x="14" y="${(padT+H-padB)/2}" fill="#94a3b8" font-size="10.5" text-anchor="middle" transform="rotate(-90 14 ${(padT+H-padB)/2})">风格主轴 2（参团/生存差异）</text>`;

  const selObj = pts.find(p => p.player_key === selectedStylePlayer);
  if (selObj) {
    const pFull = DATA.players.find(x => x.player_key === selObj.player_key && x.position === stylePos);
    (pFull?.peers || []).forEach(pr => {
      const target = pts.find(t => t.player_key === pr.player_key);
      if (target) svg += `<line x1="${xAt(selObj.x)}" y1="${yAt(selObj.y)}" x2="${xAt(target.x)}" y2="${yAt(target.y)}" stroke="#38bdf8" stroke-width="1.5" stroke-dasharray="3 3" opacity="0.8" />`;
    });
    if (selObj.trajectory) {
      const t = selObj.trajectory;
      svg += `<line x1="${xAt(t.x0)}" y1="${yAt(t.y0)}" x2="${xAt(t.x1)}" y2="${yAt(t.y1)}" stroke="#a78bfa" stroke-width="2.2" marker-end="url(#arr)" />
        <circle cx="${xAt(t.x0)}" cy="${yAt(t.y0)}" r="4" fill="none" stroke="#a78bfa" stroke-width="1.8" />
        <text class="sm-lbl" data-basefs="9.5" x="${xAt(t.x0)}" y="${yAt(t.y0)-7}" fill="#a78bfa" font-size="9.5" text-anchor="middle">原:${t.from_team}</text>`;
    }
  } else {
    pts.filter(p => p.trajectory).forEach(p => {
      const t = p.trajectory;
      svg += `<line x1="${xAt(t.x0)}" y1="${yAt(t.y0)}" x2="${xAt(t.x1)}" y2="${yAt(t.y1)}" stroke="#a78bfa" stroke-width="1.2" opacity="0.45" marker-end="url(#arr)" />`;
    });
  }

  pts.forEach(p => {
    const cx = xAt(p.x), cy = yAt(p.y);
    const col = CLUSTER_COLORS[p.cluster_id % 4];
    const isSel = p.player_key === selectedStylePlayer;
    const r = isSel ? 7.5 : (p.rating >= 78 ? 5.6 : 4.4);
    const fs = isSel ? 11.5 : 9.2;
    svg += `<g class="sp-node" data-pk="${p.player_key}" style="cursor:pointer">
      <circle class="sm-dot" data-baser="${r}" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${r}" fill="${col}" stroke="${isSel ? "#fff" : "#0b0f19"}" stroke-width="${isSel ? 2.2 : 1.2}" opacity="${selObj && !isSel ? 0.65 : 0.95}">
        <title>${p.player_key}（${p.latest_team}）· ${p.cluster_name} · 评分 ${p.rating}</title>
      </circle>
      <text class="sm-lbl" data-basefs="${fs}" x="${cx.toFixed(1)}" y="${(cy - r - 3).toFixed(1)}" fill="${isSel ? "#fff" : "#cbd5e1"}" font-size="${fs}" font-weight="${isSel ? 700 : 400}" text-anchor="middle">${p.player_key}</text>
    </g>`;
  });
  svg += `</svg>`;
  document.getElementById("style-map-svg").innerHTML = svg;
  smCtrl.apply();

  document.querySelectorAll(".sp-node").forEach(g => {
    g.addEventListener("click", () => {
      if (smCtrl.state.moved) return;
      selectedStylePlayer = g.dataset.pk;
      renderStyleMap();
    });
  });

  if (selObj) {
    const pFull = DATA.players.find(x => x.player_key === selObj.player_key && x.position === stylePos);
    const peerTxt = (pFull?.peers || []).map(pr => `<strong>${pr.player_key}</strong>(${pr.latest_team}, 相似度 ${pr.similarity}%)`).join("、");
    const trTxt = selObj.trajectory ? `<br>🟣 <strong>2026 转会位移</strong>：从 ${selObj.trajectory.from_team} 转至 ${selObj.trajectory.to_team}（图中紫色箭头）` : "";
    document.getElementById("style-selected-info").innerHTML =
      `<strong>${selObj.player_key}</strong>（${selObj.latest_team} · ${stylePos} · 综合评分 ${selObj.rating}）属于 <strong>「${selObj.cluster_name}」</strong>（${selObj.cluster_desc}）。<br>最像他的 3 名同位置平替：${peerTxt}${trTxt}`;
  }
}

function renderQuadrant() {
  const qWrap = document.getElementById("quad-filter-controls");
  qWrap.innerHTML = ["ALL", "孤胆院长", "豪门真核", "体系受益", "低谷承压"].map(q =>
    `<button class="pill ${q === quadFilter ? "active" : ""}" style="padding:3px 8px;font-size:11.5px;" data-qf="${q}">${q === "ALL" ? "全部" : q}</button>`
  ).join("");
  qWrap.querySelectorAll(".pill").forEach(b => {
    b.addEventListener("click", () => { quadFilter = b.dataset.qf; renderQuadrant(); });
  });

  const allQ = V2.quadrant_players;
  const W = 560, H = 360, padL = 52, padR = 22, padT = 24, padB = 44;
  const minX = 46, maxX = 98, minY = 42, maxY = 98;
  const xAt = v => padL + ((Math.max(minX, Math.min(maxX, v)) - minX) / (maxX - minX)) * (W - padL - padR);
  const yAt = v => H - padB - ((Math.max(minY, Math.min(maxY, v)) - minY) / (maxY - minY)) * (H - padT - padB);
  const qColor = q => ({ "孤胆院长": "#f43f5e", "豪门真核": "#34d399", "体系受益": "#fbbf24", "低谷承压": "#64748b" }[q] || "#38bdf8");

  let svg = `<svg viewBox="0 0 ${W} ${H}">
    <rect x="${padL}" y="${padT}" width="${xAt(70)-padL}" height="${yAt(70)-padT}" fill="rgba(244,63,94,0.06)" />
    <rect x="${xAt(70)}" y="${padT}" width="${W-padR-xAt(70)}" height="${yAt(70)-padT}" fill="rgba(52,211,153,0.06)" />
    <rect x="${xAt(70)}" y="${yAt(70)}" width="${W-padR-xAt(70)}" height="${H-padB-yAt(70)}" fill="rgba(251,191,36,0.06)" />`;

  // Proper axis grid & ticks (50, 60, 70, 80, 90)
  [50, 60, 70, 80, 90].forEach(tick => {
    const gx = xAt(tick), gy = yAt(tick);
    const isCenter = tick === 70;
    svg += `<line x1="${gx.toFixed(1)}" y1="${padT}" x2="${gx.toFixed(1)}" y2="${H-padB}" stroke="${isCenter ? "#64748b" : "#1e293b"}" stroke-width="${isCenter ? 1.3 : 1}" ${isCenter ? 'stroke-dasharray="4 4"' : ""} />
      <text x="${gx.toFixed(1)}" y="${H-padB+14}" fill="${isCenter ? "#e2e8f0" : "#64748b"}" font-size="10" text-anchor="middle">${tick}${isCenter ? "(均值)" : ""}</text>
      <line x1="${padL}" y1="${gy.toFixed(1)}" x2="${W-padR}" y2="${gy.toFixed(1)}" stroke="${isCenter ? "#64748b" : "#1e293b"}" stroke-width="${isCenter ? 1.3 : 1}" ${isCenter ? 'stroke-dasharray="4 4"' : ""} />
      <text x="${padL-6}" y="${(gy+3.5).toFixed(1)}" fill="${isCenter ? "#e2e8f0" : "#64748b"}" font-size="10" text-anchor="end">${tick}</text>`;
  });

  // Diagonal reference line (Player Rating == Team Rating, carry_gap = 0)
  svg += `<line x1="${xAt(48)}" y1="${yAt(48)}" x2="${xAt(95)}" y2="${yAt(95)}" stroke="#334155" stroke-width="1" stroke-dasharray="2 3" />
    <line x1="${padL}" y1="${H-padB}" x2="${W-padR}" y2="${H-padB}" stroke="#475569" stroke-width="1.4" />
    <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${H-padB}" stroke="#475569" stroke-width="1.4" />
    <text x="${(padL+W-padR)/2}" y="${H-9}" fill="#cbd5e1" font-size="11" font-weight="600" text-anchor="middle">所在队伍整体战力（70 = 联盟均值） →</text>
    <text x="15" y="${(padT+H-padB)/2}" fill="#cbd5e1" font-size="11" font-weight="600" text-anchor="middle" transform="rotate(-90 15 ${(padT+H-padB)/2})">选手个人真实评分（70 = 同位置均值） →</text>
    <text x="${padL+8}" y="${padT+15}" fill="#f43f5e" font-size="11" font-weight="700">孤胆院长（个人C · 队伍弱）</text>
    <text x="${W-padR-8}" y="${padT+15}" fill="#34d399" font-size="11" font-weight="700" text-anchor="end">豪门真核（个人C · 队伍强）</text>
    <text x="${W-padR-8}" y="${H-padB-8}" fill="#fbbf24" font-size="11" font-weight="700" text-anchor="end">体系受益（队伍强 · 个人平）</text>
    <text x="${padL+8}" y="${H-padB-8}" fill="#64748b" font-size="11">低谷承压</text>`;

  // Simple greedy label de-overlap in default view so visible labels don't collide
  const placedBoxes = [];
  allQ.forEach(p => {
    const key = `${p.player_key}||${p.position}`;
    const show = quadFilter === "ALL" || p.quadrant === quadFilter;
    const isSel = selectedQuadKey === key;
    const cx = xAt(p.team_rating), cy = yAt(p.player_rating);
    const col = qColor(p.quadrant);
    const r = isSel ? 7.5 : (show ? 4.8 : 2.6);

    // Determine if this label should show in default 1.0x view (non-overlapping top extremes or selected)
    let prio = isSel;
    if (!prio && show && (Math.abs(p.carry_gap) >= 11 || p.player_rating >= 83 || p.player_rating <= 55 || quadFilter !== "ALL")) {
      const box = { x1: cx - 20, x2: cx + 20, y1: cy - 16, y2: cy - 3 };
      const collides = placedBoxes.some(b => !(box.x2 < b.x1 || box.x1 > b.x2 || box.y2 < b.y1 || box.y1 > b.y2));
      if (!collides) {
        prio = true;
        placedBoxes.push(box);
      }
    }

    svg += `<g class="qd-node" data-qkey="${key}" style="cursor:pointer">
      <circle class="qd-dot" data-baser="${r}" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${r}" fill="${col}" stroke="${isSel ? "#fff" : "#0b0f19"}" stroke-width="${isSel ? 2.2 : 1}" opacity="${show ? (isSel ? 1 : 0.9) : 0.14}">
        <title>${p.player_key}（${p.position} · ${p.latest_team}）：个人 ${p.player_rating} vs 队伍 ${p.team_rating}（差 ${p.carry_gap>=0?"+":""}${p.carry_gap}）</title>
      </circle>
      <text class="qd-lbl" data-prio="${prio ? "1" : "0"}" data-basefs="${isSel ? 11 : 8.8}" x="${cx.toFixed(1)}" y="${(cy - r - 2.5).toFixed(1)}" fill="${isSel ? "#fff" : "#e2e8f0"}" font-size="${isSel ? 11 : 8.8}" font-weight="${isSel ? 700 : 400}" text-anchor="middle">${p.player_key}</text>
    </g>`;
  });
  svg += `</svg>`;
  document.getElementById("quadrant-svg").innerHTML = svg;
  qdCtrl.apply();

  document.querySelectorAll(".qd-node").forEach(g => {
    g.addEventListener("click", () => {
      if (qdCtrl.state.moved) return;
      selectedQuadKey = g.dataset.qkey;
      renderQuadrant();
    });
  });

  if (selectedQuadKey) {
    const sel = allQ.find(x => `${x.player_key}||${x.position}` === selectedQuadKey);
    if (sel) {
      document.getElementById("quad-selected-info").innerHTML =
        `<strong>${sel.player_key}</strong>（${sel.position} · ${sel.latest_team}）· 象限定位：<strong>${sel.quadrant}</strong><br>个人真实评分 <strong>${sel.player_rating}</strong> vs 队伍整体战力 <strong>${sel.team_rating}</strong>，带队差值 <strong style="color:${sel.carry_gap>=0?"var(--good)":"var(--warn)"}">${sel.carry_gap>=0?"+":""}${sel.carry_gap}</strong> 分（胜率 ${(sel.win_rate*100).toFixed(1)}%，共 ${sel.n_games} 局）。`;
    }
  }

  // Table
  updateSortHeaders("#quad-thead-row", "qsort", quadSort);
  const filtered = allQ.filter(p => quadFilter === "ALL" || p.quadrant === quadFilter);
  const dm = quadSort.dir === "desc" ? -1 : 1;
  filtered.sort((a, b) => (Number(a[quadSort.key]) - Number(b[quadSort.key])) * dm);
  document.getElementById("quad-count-label").textContent = `共 ${filtered.length} 人`;
  document.getElementById("quad-tbody").innerHTML = filtered.map((p, i) => {
    const key = `${p.player_key}||${p.position}`;
    const qBadge = { "孤胆院长": "badge-bad", "豪门真核": "badge-green", "体系受益": "badge-warn", "低谷承压": "" }[p.quadrant] || "";
    return `<tr class="${selectedQuadKey === key ? "selected" : ""}" data-qkey="${key}">
      <td>${i + 1}</td>
      <td><strong>${p.player_key}</strong> <span style="color:var(--muted);font-size:11.5px;">${p.latest_team}</span></td>
      <td>${p.position}</td>
      <td><span class="badge ${qBadge}">${p.quadrant}</span></td>
      <td style="font-weight:700;color:${p.carry_gap>=0?"var(--good)":"var(--warn)"}">${p.carry_gap>=0?"+":""}${p.carry_gap.toFixed(1)}</td>
      <td>${p.player_rating.toFixed(1)}</td>
      <td>${p.team_rating.toFixed(1)}</td>
      <td>${(p.win_rate * 100).toFixed(1)}%</td>
      <td>${p.n_games}</td>
    </tr>`;
  }).join("");

  document.querySelectorAll("#quad-tbody tr").forEach(tr => {
    tr.addEventListener("click", () => {
      selectedQuadKey = tr.dataset.qkey;
      renderQuadrant();
    });
  });
}

document.querySelectorAll("#quad-thead-row th.sortable").forEach(th => {
  th.addEventListener("click", () => {
    const k = th.dataset.qsort;
    quadSort = quadSort.key === k ? { key: k, dir: quadSort.dir === "desc" ? "asc" : "desc" } : { key: k, dir: "desc" };
    renderQuadrant();
  });
});

// ================= TAB 3: TRANSFER VERIFIER =================
let trSort = { key: "did_effect", dir: "desc" };
let selectedTransfer = null;

function renderGammaStrip() {
  document.getElementById("gamma-strip").innerHTML = V2.gamma_effects.map(g =>
    `<div class="gamma-card">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong>${g.label}</strong>
        <span class="badge ${g.significant ? "badge-purple" : ""}">${g.significant ? "显著受队友影响" : "个人习惯主导"}</span>
      </div>
      <div style="font-size:16px;font-weight:700;margin:4px 0;color:${g.significant ? "var(--accent-2)" : "var(--muted)"}">带动系数 ${g.gamma >= 0 ? "+" : ""}${g.gamma.toFixed(2)}</div>
      <div style="font-size:11.5px;color:var(--muted);">${g.interpretation}</div>
    </div>`
  ).join("");
}

function verdictBadge(v) {
  if (v === "换队起飞") return "badge-green";
  if (v === "水土不服") return "badge-bad";
  if (v === "自带体系") return "badge-purple";
  if (v === "打法重塑") return "badge-warn";
  return "";
}

function renderTransfers() {
  updateSortHeaders("#tr-thead-row", "trsort", trSort);
  const list = V2.transfer_cases.slice();
  const dm = trSort.dir === "desc" ? -1 : 1;
  list.sort((a, b) => (Number(a[trSort.key]) - Number(b[trSort.key])) * dm);
  document.getElementById("tr-count").textContent = list.length;

  const tbody = document.getElementById("tr-tbody");
  tbody.innerHTML = list.map(t => {
    const id = `${t.player_key}||${t.position}`;
    return `<tr class="${selectedTransfer === id ? "selected" : ""}" data-tid="${id}">
      <td><strong>${t.player_key}</strong><span class="sub-text">${t.position}</span></td>
      <td>${t.from_team} → <strong>${t.to_team}</strong><span class="sub-text">${t.transfer_date} 首次代表新队</span></td>
      <td><span class="badge ${verdictBadge(t.verdict)}">${t.verdict}</span></td>
      <td style="font-weight:700;color:${t.did_effect>=0?"var(--good)":"var(--bad)"}">${t.did_effect>=0?"+":""}${t.did_effect.toFixed(1)}</td>
      <td>${t.rating_pre.toFixed(1)}</td>
      <td>${t.rating_post.toFixed(1)}</td>
      <td>${t.style_shift.toFixed(2)}</td>
      <td>${t.n_pre} / ${t.n_post}</td>
    </tr>`;
  }).join("");

  tbody.querySelectorAll("tr").forEach(tr => {
    tr.addEventListener("click", () => {
      selectedTransfer = tr.dataset.tid;
      renderTransfers();
      renderTransferDetail(selectedTransfer);
    });
  });
  if (!selectedTransfer && list.length > 0) {
    selectedTransfer = `${list[0].player_key}||${list[0].position}`;
    renderTransferDetail(selectedTransfer);
  }
}

function renderTransferDetail(id) {
  const t = V2.transfer_cases.find(x => `${x.player_key}||${x.position}` === id);
  if (!t) return;
  document.getElementById("tr-detail-title").innerHTML =
    `${t.player_key} <span class="badge">${t.position}</span> <span class="badge ${verdictBadge(t.verdict)}">${t.verdict}</span>`;
  document.getElementById("tr-detail-sub").textContent =
    `${t.from_team}（${t.n_pre} 局） → ${t.to_team}（${t.n_post} 局） · 首次换队出场：${t.transfer_date}`;
  document.getElementById("tr-detail-verdict").textContent = t.verdict_note;

  document.getElementById("tr-detail-mini").innerHTML = [
    { k: "扣除环境净变化", v: `${t.did_effect >= 0 ? "+" : ""}${t.did_effect} 分` },
    { k: "评分（前 → 后）", v: `${t.rating_pre} → ${t.rating_post}` },
    { k: "胜率（前 → 后）", v: `${(t.win_rate_pre*100).toFixed(0)}% → ${(t.win_rate_post*100).toFixed(0)}%` },
    { k: "打法重塑幅度", v: `${t.style_shift.toFixed(2)} 档` },
  ].map(s => `<div class="mstat"><div class="k">${s.k}</div><div class="v">${s.v}</div></div>`).join("");

  // Compare predicted shift (from teammate priors) vs actual shift
  document.getElementById("tr-shift-bars").innerHTML = t.metric_shifts.map(ms => {
    const maxS = 1.2;
    const actW = Math.min(100, (Math.abs(ms.actual_shift_sd) / maxS) * 100);
    const predW = Math.min(100, (Math.abs(ms.pred_shift_sd) / maxS) * 100);
    const rawStr = ms.metric === "participation_rate"
      ? `${(ms.raw_pre*100).toFixed(1)}% → ${(ms.raw_post*100).toFixed(1)}%`
      : `${ms.raw_pre} → ${ms.raw_post}`;
    return `<div class="bar-row">
      <div class="bar-head">
        <span><strong>${ms.label}</strong> <span style="color:var(--muted);font-size:11px;">(${rawStr})</span></span>
        <span style="font-size:11.5px;">实测 <strong style="color:${ms.actual_shift_sd>=0?"var(--accent)":"var(--warn)"}">${ms.actual_shift_sd>=0?"+":""}${ms.actual_shift_sd}档</strong> · 预测 <span style="color:var(--accent-2)">${ms.pred_shift_sd>=0?"+":""}${ms.pred_shift_sd}档</span></span>
      </div>
      <div style="display:flex;flex-direction:column;gap:3px;">
        <div class="bar-track" style="height:6px;"><div class="bar-fill" style="width:${actW.toFixed(1)}%;background:${ms.actual_shift_sd>=0?"var(--accent)":"var(--warn)"}"></div></div>
        <div class="bar-track" style="height:4px;"><div class="bar-fill" style="width:${predW.toFixed(1)}%;background:var(--accent-2)"></div></div>
      </div>
    </div>`;
  }).join("");

  document.getElementById("tr-caveat").textContent =
    `提示：该净变化估值的波动区间为 [${t.did_ci_low}, ${t.did_ci_high}] 分；` +
    (Math.min(t.n_pre, t.n_post) < 15 ? "转会前后有一侧样本少于 15 局，请将其作为趋势参考，不宜过度下因果定论。" : "转会前后双侧样本较充分，结论参考度较高。");
}

document.querySelectorAll("#tr-thead-row th.sortable").forEach(th => {
  th.addEventListener("click", () => {
    const k = th.dataset.trsort;
    trSort = trSort.key === k ? { key: k, dir: trSort.dir === "desc" ? "asc" : "desc" } : { key: k, dir: "desc" };
    renderTransfers();
  });
});

// ================= TAB 4: VERSIONS, MIRROR & SYNERGIES =================
let activeStage = DATA.stages[DATA.stages.length - 1].version_stage;
let activeHeroPos = "ALL", selectedHero = null;
let heroSort = { key: "meta_score", dir: "desc" };
let teamSort = { key: "rating_100", dir: "desc" };
let synSort = { key: "excess_wr", dir: "desc" };

function renderStageControls() {
  const wrap = document.getElementById("stage-controls");
  wrap.innerHTML = DATA.stages.map(s =>
    `<button class="pill ${s.version_stage === activeStage ? "active" : ""}" data-stage="${s.version_stage}">${s.version_stage} <span style="font-size:11px;opacity:.75">(${s.n_battles}局)</span></button>`
  ).join("");
  wrap.querySelectorAll(".pill").forEach(btn => {
    btn.addEventListener("click", () => { activeStage = btn.dataset.stage; renderStageControls(); renderVersionView(); });
  });
  const posWrap = document.getElementById("hero-pos-filter");
  posWrap.innerHTML = ["ALL", "对抗路", "打野", "中路", "发育路", "游走"].map(pos =>
    `<button class="pill ${pos === activeHeroPos ? "active" : ""}" style="padding:3px 8px;font-size:11.5px;" data-hpos="${pos}">${pos === "ALL" ? "全部" : pos}</button>`
  ).join("");
  posWrap.querySelectorAll(".pill").forEach(btn => {
    btn.addEventListener("click", () => { activeHeroPos = btn.dataset.hpos; renderStageControls(); renderVersionView(); });
  });
}

function renderVersionView() {
  updateSortHeaders("#hero-thead-row", "hsort", heroSort);
  document.getElementById("stage-table-title").textContent = `${activeStage} · 英雄强度榜`;
  const stageHeroes = DATA.hero_version.filter(h => h.version_stage === activeStage);
  const t0s = stageHeroes.filter(h => h.tier === "T0").slice(0, 8);
  document.getElementById("t0-grid").innerHTML = t0s.map(h =>
    `<div class="t0-card" data-hero="${h.hero_name}">
      <div class="hname"><span class="tier-tag tier-T0">T0 答案</span> ${h.hero_name} <span style="font-size:11px;color:var(--muted)">${h.main_pos}</span></div>
      <div class="hmeta">BP ${(h.bp_rate*100).toFixed(1)}% · 胜率 ${(h.win_rate*100).toFixed(1)}% · ${h.eta_gdpm>=0?"+":""}${h.eta_gdpm}金/分</div>
    </div>`
  ).join("");
  document.querySelectorAll(".t0-card").forEach(c => { c.addEventListener("click", () => { selectedHero = c.dataset.hero; renderHeroCurve(selectedHero); }); });

  const filtered = stageHeroes.filter(h => activeHeroPos === "ALL" || h.main_pos === activeHeroPos);
  const dm = heroSort.dir === "desc" ? -1 : 1;
  filtered.sort((a, b) => (Number(a[heroSort.key] ?? 0) - Number(b[heroSort.key] ?? 0)) * dm);
  const tbody = document.getElementById("hero-tbody");
  tbody.innerHTML = filtered.slice(0, 65).map(h =>
    `<tr class="${selectedHero === h.hero_name ? "selected" : ""}" data-hero="${h.hero_name}">
      <td><span class="tier-tag tier-${h.tier}">${tierLabel(h.tier)}</span></td>
      <td><strong>${h.hero_name}</strong></td><td>${h.main_pos}</td>
      <td>${(h.bp_rate*100).toFixed(1)}%</td><td>${h.picks}</td><td>${h.bans}</td>
      <td>${(h.win_rate*100).toFixed(1)}%</td>
      <td style="color:${h.eta_gdpm>=0?"var(--good)":"var(--bad)"};font-weight:600">${h.eta_gdpm>=0?"+":""}${h.eta_gdpm}</td>
    </tr>`
  ).join("");
  tbody.querySelectorAll("tr").forEach(tr => { tr.addEventListener("click", () => { selectedHero = tr.dataset.hero; renderVersionView(); renderHeroCurve(selectedHero); }); });
  if (!selectedHero && t0s.length > 0) { selectedHero = t0s[0].hero_name; renderHeroCurve(selectedHero); }
}

document.querySelectorAll("#hero-thead-row th.sortable").forEach(th => {
  th.addEventListener("click", () => {
    const k = th.dataset.hsort;
    heroSort = heroSort.key === k ? { key: k, dir: heroSort.dir === "desc" ? "asc" : "desc" } : { key: k, dir: "desc" };
    renderVersionView();
  });
});

function renderHeroCurve(heroName) {
  document.getElementById("hero-curve-title").textContent = `${heroName} · 2026 全年强度走势`;
  const pts = DATA.stages.map(st => {
    const rec = DATA.hero_version.find(h => h.hero_name === heroName && h.version_stage === st.version_stage);
    return { stage: st.version_stage, eta: rec ? rec.eta_gdpm : 0, bp: rec ? rec.bp_rate * 100 : 0, picks: rec ? rec.picks : 0 };
  });
  document.getElementById("hero-curve-sub").textContent = "蓝线：版本加分（场均多赚金/分）；黄虚线：BP 率 (%)";
  const W = 460, H = 185, padL = 38, padR = 24, padT = 18, padB = 36;
  const maxEta = Math.max(25, ...pts.map(p => Math.abs(p.eta))) * 1.15;
  const xAt = i => padL + (i / Math.max(pts.length - 1, 1)) * (W - padL - padR);
  const yEta = v => padT + (1 - (v + maxEta) / (2 * maxEta)) * (H - padT - padB);
  const yBp = v => padT + (1 - Math.min(v, 100) / 100) * (H - padT - padB);
  const etaLn = pts.map((p, i) => `${xAt(i).toFixed(1)},${yEta(p.eta).toFixed(1)}`).join(" ");
  const bpLn = pts.map((p, i) => `${xAt(i).toFixed(1)},${yBp(p.bp).toFixed(1)}`).join(" ");
  let svg = `<svg viewBox="0 0 ${W} ${H}"><line x1="${padL}" y1="${yEta(0)}" x2="${W-padR}" y2="${yEta(0)}" stroke="#334155" stroke-dasharray="4 4" />
    <polyline points="${bpLn}" fill="none" stroke="#f59e0b" stroke-width="1.8" stroke-dasharray="4 3" />
    <polyline points="${etaLn}" fill="none" stroke="#e5b84b" stroke-width="2.5" />`;
  pts.forEach((p, i) => {
    const cx = xAt(i), cy = yEta(p.eta);
    svg += `<circle cx="${cx}" cy="${cy}" r="3.8" fill="#e5b84b" /><text x="${cx}" y="${cy-7}" fill="#e6edf7" font-size="9.5" text-anchor="middle">${p.eta>=0?"+":""}${p.eta}</text>
      <text x="${cx}" y="${H-18}" fill="#8b9bb4" font-size="9" text-anchor="middle">${p.stage.replace("2026", "")}</text>
      <text x="${cx}" y="${H-6}" fill="#f59e0b" font-size="8.5" text-anchor="middle">BP ${p.bp.toFixed(0)}%</text>`;
  });
  svg += `</svg>`;
  document.getElementById("hero-curve-chart").innerHTML = svg;
}

function renderTeams() {
  updateSortHeaders("#team-thead-row", "tsort", teamSort);
  const teams = DATA.teams.slice(), dm = teamSort.dir === "desc" ? -1 : 1;
  teams.sort((a, b) => (Number(a[teamSort.key]) - Number(b[teamSort.key])) * dm);
  document.getElementById("team-tbody").innerHTML = teams.map((t, i) =>
    `<tr><td>${i+1}</td><td><strong>${t.team_name}</strong></td><td><strong>${t.rating_100.toFixed(1)}</strong></td>
      <td style="color:${t.theta_gdpm>=0?"var(--good)":"var(--bad)"};font-weight:600">${t.theta_gdpm>=0?"+":""}${t.theta_gdpm}</td>
      <td>${t.n_games}</td><td>${(t.win_rate*100).toFixed(1)}%</td></tr>`
  ).join("");
}
document.querySelectorAll("#team-thead-row th.sortable").forEach(th => {
  th.addEventListener("click", () => {
    const k = th.dataset.tsort;
    teamSort = teamSort.key === k ? { key: k, dir: teamSort.dir === "desc" ? "asc" : "desc" } : { key: k, dir: "desc" };
    renderTeams();
  });
});

function renderMirrorAndSynergies() {
  document.getElementById("mirror-over-tbody").innerHTML = V2.meta_mirror.overrated.map(h =>
    `<tr><td><strong>${h.hero_name}</strong></td><td>${h.main_pos}</td><td>${h.picks}</td><td>${(h.raw_wr*100).toFixed(1)}%</td>
      <td style="color:var(--bad);font-weight:600">${h.avg_eta>=0?"+":""}${h.avg_eta} 金/分</td></tr>`
  ).join("");
  document.getElementById("mirror-under-tbody").innerHTML = V2.meta_mirror.underrated.map(h =>
    `<tr><td><strong>${h.hero_name}</strong></td><td>${h.main_pos}</td><td>${h.picks}</td><td>${(h.raw_wr*100).toFixed(1)}%</td>
      <td style="color:var(--good);font-weight:600">${h.avg_eta>=0?"+":""}${h.avg_eta} 金/分</td></tr>`
  ).join("");

  updateSortHeaders("#syn-thead-row", "ssort", synSort);
  const syns = V2.hero_synergies.slice(), dm = synSort.dir === "desc" ? -1 : 1;
  syns.sort((a, b) => (Number(a[synSort.key]) - Number(b[synSort.key])) * dm);
  document.getElementById("syn-count-label").textContent = `共 ${syns.length} 对组合（展示前 40）`;
  document.getElementById("syn-tbody").innerHTML = syns.slice(0, 40).map((s, i) =>
    `<tr><td>${i+1}</td><td><strong>${s.hero1} + ${s.hero2}</strong></td><td>${s.games}</td>
      <td>${(s.raw_wr*100).toFixed(1)}%</td><td>${(s.expected_wr*100).toFixed(1)}%</td>
      <td style="font-weight:700;color:${s.excess_wr>=0?"var(--good)":"var(--bad)"}">${s.excess_wr>=0?"+":""}${(s.excess_wr*100).toFixed(1)}%</td></tr>`
  ).join("");
}
document.querySelectorAll("#syn-thead-row th.sortable").forEach(th => {
  th.addEventListener("click", () => {
    const k = th.dataset.ssort;
    synSort = synSort.key === k ? { key: k, dir: synSort.dir === "desc" ? "asc" : "desc" } : { key: k, dir: "desc" };
    renderMirrorAndSynergies();
  });
});


// ================= TAB 5: FM MATCH & ROSTER SIMULATOR =================
const FM = DATA.fm || null;
const FM_POS = ["对抗路", "打野", "中路", "发育路", "游走"];
let fmMode = "team"; // "team" | "custom"
let fmBlueTeamId = FM && FM.teams.length ? FM.teams[0].team_id : "";
let fmRedTeamId = FM && FM.teams.length > 1 ? FM.teams[1].team_id : "";
let fmBlueLineup = {};
let fmRedLineup = {};
let fmBlueHeroes = {};
let fmRedHeroes = {};
let fmActualNote = "";

const fmTeamMap = {};
const fmPlayerMap = {};
const fmPlayersByPos = { "对抗路": [], "打野": [], "中路": [], "发育路": [], "游走": [] };
const fmHeroMap = {};

if (FM) {
  FM.teams.forEach(t => { fmTeamMap[t.team_id] = t; });
  FM.players.forEach(p => {
    fmPlayerMap[`${p.player_key}||${p.position}`] = p;
    if (fmPlayersByPos[p.position]) fmPlayersByPos[p.position].push(p);
  });
  FM.heroes.forEach(h => { fmHeroMap[h.hero] = h; });
  if (fmTeamMap[fmBlueTeamId]) fmBlueLineup = { ...fmTeamMap[fmBlueTeamId].latest_lineup };
  if (fmTeamMap[fmRedTeamId]) fmRedLineup = { ...fmTeamMap[fmRedTeamId].latest_lineup };
}

function fmSigmoid(x) { return 1 / (1 + Math.exp(-Math.max(-10, Math.min(10, x)))); }

function fmGetPlayer(pk, pos) {
  if (!pk) return null;
  return fmPlayerMap[`${pk}||${pos}`] || FM.players.find(p => p.player_key === pk) || null;
}

function fmEvalSideRoster(lineup) {
  const pls = FM_POS.map(pos => fmGetPlayer(lineup[pos], pos)).filter(Boolean);
  if (!pls.length) return { avgRating: 65, avgZ: 0, goldSum: 1.0, avgPart: 65.0, poolDepth: 25, avgDur: 16.0, chemPenalty: 0, chemLabel: "均衡配置", chemClass: "fm-chem-ok" };
  const avgRating = pls.reduce((a, p) => a + p.rating, 0) / pls.length;
  const avgZ = pls.reduce((a, p) => a + p.process_z, 0) / pls.length;
  const goldSum = pls.reduce((a, p) => a + (p.gold_share || 0.2), 0);
  const avgPart = pls.reduce((a, p) => a + ((p.participation || 65) > 1.5 ? (p.participation || 65) : (p.participation || 0.65) * 100), 0) / pls.length;
  const poolDepth = pls.reduce((a, p) => a + (p.hero_pool || 5), 0);
  const avgDur = pls.reduce((a, p) => a + (p.avg_dur_min || 16), 0) / pls.length;

  // Resource conflict check: sum of 5 players' historical gold_share should be ~1.00
  const excessGold = Math.max(0, goldSum - 1.035);
  const starveGold = Math.max(0, 0.945 - goldSum);
  let chemPenalty = 0;
  let chemLabel = "经济分配健康";
  let chemClass = "fm-chem-ok";
  if (excessGold > 0.03) {
    chemPenalty = -excessGold * 2.2;
    chemLabel = `抢经济预警 (需求 ${(goldSum*100).toFixed(0)}%)`;
    chemClass = "fm-chem-bad";
  } else if (excessGold > 0) {
    chemPenalty = -excessGold * 1.4;
    chemLabel = `略偏吃钱 (需求 ${(goldSum*100).toFixed(0)}%)`;
    chemClass = "fm-chem-warn";
  } else if (starveGold > 0.02) {
    chemPenalty = -starveGold * 1.2;
    chemLabel = `缺大核收割 (需求 ${(goldSum*100).toFixed(0)}%)`;
    chemClass = "fm-chem-warn";
  }
  return { avgRating, avgZ, goldSum, avgPart, poolDepth, avgDur, chemPenalty, chemLabel, chemClass };
}

function fmEvalDraft(lineup, heroesObj) {
  let heroStr = 0, mastery = 0, syn = 0;
  const picked = [];
  FM_POS.forEach(pos => {
    const h = heroesObj[pos];
    if (!h) return;
    picked.push(h);
    const hInfo = fmHeroMap[h];
    if (hInfo) heroStr += (hInfo.wr_shrunk || 0) + (hInfo.strength || 0) * 0.25;
    const pl = fmGetPlayer(lineup[pos], pos);
    if (pl && pl.top_heroes) {
      const m = pl.top_heroes.find(x => x.hero === h);
      if (m) mastery += (m.mastery || 0);
    }
  });
  for (let i = 0; i < picked.length; i++) {
    for (let j = i + 1; j < picked.length; j++) {
      const pair = [picked[i], picked[j]].sort().join("||");
      if (FM.synergy_pairs[pair]) syn += FM.synergy_pairs[pair];
    }
  }
  return { heroStr, mastery, syn, nPicked: picked.length };
}

function fmComputeMatchup() {
  const W = FM.weights;
  const bR = fmEvalSideRoster(fmBlueLineup);
  const rR = fmEvalSideRoster(fmRedLineup);
  const bD = fmEvalDraft(fmBlueLineup, fmBlueHeroes);
  const rD = fmEvalDraft(fmRedLineup, fmRedHeroes);

  const bTeam = fmTeamMap[fmBlueTeamId];
  const rTeam = fmTeamMap[fmRedTeamId];

  // Logit components (positive favors Blue, negative favors Red)
  let cTeam = 0;
  let cRoster = W.w_roster * ((bR.avgRating - rR.avgRating) / 18.0);
  let cChem = (bR.chemPenalty - rR.chemPenalty);
  let poolDiff = (bR.poolDepth - rR.poolDepth) / 20.0;

  if (fmMode === "team" && bTeam && rTeam) {
    cTeam = W.w_team * ((bTeam.team_rating - rTeam.team_rating) / 18.0);
    poolDiff = (bTeam.hero_pool_depth - rTeam.hero_pool_depth) / 20.0;
  } else {
    cRoster = W.w_roster * ((bR.avgRating - rR.avgRating) / 10.0);
  }

  const cBlue = W.intercept_blue;
  const cHero = W.w_hero * (bD.heroStr - rD.heroStr) * 3.0;
  const cMastery = W.w_mastery * (bD.mastery - rD.mastery) * 3.5;
  const cSyn = W.w_synergy * (bD.syn - rD.syn) * 4.0;
  const cPoolDeep = W.w_pool_deep * poolDiff * 1.4;

  const baseNoSide = cTeam + cRoster + cChem + cHero + cMastery + cSyn;
  const pG1Blue = fmSigmoid(baseNoSide + cBlue);

  return {
    bR, rR, bTeam, rTeam,
    baseNoSide, cBlue, cPoolDeep, pG1Blue,
    factors: [
      { label: fmMode === "team" ? "战队近期战力" : "五人化学反应", val: fmMode === "team" ? cTeam : cChem },
      { label: "五人纸面实力", val: cRoster },
      { label: "蓝方先手加成", val: cBlue },
      { label: "英雄版本强度", val: cHero },
      { label: "选手绝活熟练度", val: cMastery },
      { label: "阵容双人羁绊", val: cSyn },
      { label: "深局英雄池优势", val: cPoolDeep },
    ]
  };
}

function fmSimulateSeries(bo, nTrials = 2000) {
  const m = fmComputeMatchup();
  const target = Math.floor(bo / 2) + 1;
  const scoreCounts = {};
  let blueSeriesWins = 0;
  let g7Count = 0;

  for (let t = 0; t < nTrials; t++) {
    let bw = 0, rw = 0, g = 1;
    let blueIsCamp1 = true; // Game 1: Blue starts on camp1
    while (bw < target && rw < target) {
      const sideTerm = blueIsCamp1 ? m.cBlue : -m.cBlue;
      // Global BP fatigue hits Games 5-6; Game 7 blind pick resets pool lock
      const deepTerm = (bo >= 5 && (g === 5 || g === 6)) ? m.cPoolDeep : 0;
      const pBlue = fmSigmoid(m.baseNoSide + sideTerm + deepTerm);
      const blueWon = Math.random() < pBlue;
      if (blueWon) {
        bw++;
        // KPL rule: loser picks side next game -> Red takes Blue side (camp1)
        blueIsCamp1 = false;
      } else {
        rw++;
        blueIsCamp1 = true;
      }
      g++;
    }
    if (bw === target) blueSeriesWins++;
    if (bo === 7 && (bw + rw === 7)) g7Count++;
    const key = `${bw}:${rw}`;
    scoreCounts[key] = (scoreCounts[key] || 0) + 1;
  }

  return {
    m,
    bo,
    target,
    blueSeriesPct: (blueSeriesWins / nTrials) * 100,
    g7Pct: (g7Count / nTrials) * 100,
    scoreCounts,
    nTrials,
  };
}

function fmBuildHeroOptions(pos, selectedHero, pl) {
  const topSet = new Set((pl && pl.top_heroes ? pl.top_heroes : []).map(x => x.hero));
  const posHeroes = FM.heroes.filter(h => h.pos === pos);
  const otherHeroes = FM.heroes.filter(h => h.pos !== pos);
  let html = `<option value="">默认 BP（按平均）</option>`;
  if (pl && pl.top_heroes && pl.top_heroes.length) {
    html += `<optgroup label="★ 选手高频绝活">`;
    pl.top_heroes.forEach(h => {
      const sel = h.hero === selectedHero ? "selected" : "";
      html += `<option value="${h.hero}" ${sel}>★ ${h.hero} (${h.games}局 ${h.wr}%)</option>`;
    });
    html += `</optgroup>`;
  }
  html += `<optgroup label="${pos}常规英雄">`;
  posHeroes.filter(h => !topSet.has(h.hero)).forEach(h => {
    const sel = h.hero === selectedHero ? "selected" : "";
    html += `<option value="${h.hero}" ${sel}>${h.hero} (${h.wr}%)</option>`;
  });
  html += `</optgroup><optgroup label="摇摆/跨位置英雄">`;
  otherHeroes.filter(h => !topSet.has(h.hero)).slice(0, 45).forEach(h => {
    const sel = h.hero === selectedHero ? "selected" : "";
    html += `<option value="${h.hero}" ${sel}>${h.hero}</option>`;
  });
  html += `</optgroup>`;
  return html;
}

function renderFmSlots() {
  if (!FM) return;
  const renderSide = (side) => {
    const isBlue = side === "blue";
    const lineup = isBlue ? fmBlueLineup : fmRedLineup;
    const heroes = isBlue ? fmBlueHeroes : fmRedHeroes;
    const team = fmTeamMap[isBlue ? fmBlueTeamId : fmRedTeamId];
    const rEval = fmEvalSideRoster(lineup);

    document.getElementById(`fm-${side}-team-wrap`).classList.toggle("hidden", fmMode !== "team");
    const impWrap = document.getElementById(`fm-${side}-import-wrap`);
    impWrap.classList.toggle("hidden", fmMode !== "custom");
    impWrap.style.display = fmMode === "custom" ? "flex" : "none";

    // Meta line
    if (fmMode === "team" && team) {
      document.getElementById(`fm-${side}-meta`).innerHTML =
        `综合战力 <strong>${team.team_rating}</strong> · 2026 胜率 ${team.win_rate}%（${team.games} 局） · <span class="fm-chem-badge fm-chem-ok">${team.tempo_tag}</span>`;
    } else {
      document.getElementById(`fm-${side}-meta`).innerHTML =
        `纸面均分 <strong>${rEval.avgRating.toFixed(1)}</strong> · 英雄池合计 ${rEval.poolDepth} 个 · <span class="fm-chem-badge ${rEval.chemClass}">${rEval.chemLabel}</span>`;
    }

    // 5 position slots
    const container = document.getElementById(`fm-${side}-slots`);
    container.innerHTML = FM_POS.map(pos => {
      const pk = lineup[pos] || "";
      const pl = fmGetPlayer(pk, pos);
      const hVal = heroes[pos] || "";
      let playerCell = "";
      if (fmMode === "team") {
        const rat = pl ? `${pl.rating}分` : "-";
        playerCell = `<div style="font-size:13px;font-weight:600;padding:6px 8px;background:var(--surface-2);border:1px solid var(--border);border-radius:9px;display:flex;justify-content:space-between;">
          <span>${pk || "待定"}</span><span style="color:var(--accent);font-weight:700;">${rat}</span>
        </div>`;
      } else {
        const opts = (fmPlayersByPos[pos] || []).map(p =>
          `<option value="${p.player_key}" ${p.player_key === pk ? "selected" : ""}>${p.player_key} (${p.latest_team} · ${p.rating})</option>`
        ).join("");
        playerCell = `<select class="fm-player-sel" data-side="${side}" data-pos="${pos}">${opts}</select>`;
      }
      const heroCell = `<select class="fm-hero-sel" data-side="${side}" data-pos="${pos}">${fmBuildHeroOptions(pos, hVal, pl)}</select>`;
      return `<div class="fm-slot"><div class="fm-slot-pos">${pos}</div>${playerCell}${heroCell}</div>`;
    }).join("");

    // Mini stats
    const statsEl = document.getElementById(`fm-${side}-stats`);
    if (fmMode === "team" && team) {
      statsEl.innerHTML = [
        { l: "前期控龙率", v: `${team.early_dragon_ctrl}%` },
        { l: "后期暗影双龙", v: `${team.late_dragon_ctrl}%` },
        { l: "风暴龙王局率", v: `${team.storm_dragon_rate}%` },
      ].map(x => `<div class="fm-mini-box"><div class="fm-mini-label">${x.l}</div><div class="fm-mini-val">${x.v}</div></div>`).join("");
    } else {
      statsEl.innerHTML = [
        { l: "五人经济需求", v: `${(rEval.goldSum * 100).toFixed(1)}%` },
        { l: "团队平均参团", v: `${rEval.avgPart.toFixed(1)}%` },
        { l: "有效英雄池", v: `${rEval.poolDepth} 个` },
      ].map(x => `<div class="fm-mini-box"><div class="fm-mini-label">${x.l}</div><div class="fm-mini-val">${x.v}</div></div>`).join("");
    }
  };

  renderSide("blue");
  renderSide("red");

  document.querySelectorAll(".fm-player-sel").forEach(sel => {
    sel.addEventListener("change", e => {
      const { side, pos } = e.target.dataset;
      if (side === "blue") { fmBlueLineup[pos] = e.target.value; fmBlueHeroes[pos] = ""; }
      else { fmRedLineup[pos] = e.target.value; fmRedHeroes[pos] = ""; }
      fmActualNote = "";
      renderFmSlots();
      renderFmSimulation();
    });
  });
  document.querySelectorAll(".fm-hero-sel").forEach(sel => {
    sel.addEventListener("change", e => {
      const { side, pos } = e.target.dataset;
      if (side === "blue") fmBlueHeroes[pos] = e.target.value;
      else fmRedHeroes[pos] = e.target.value;
      renderFmSimulation();
    });
  });
}

function renderFmSimulation() {
  if (!FM) return;
  const bo = Number(document.getElementById("fm-bo-select").value);
  const res = fmSimulateSeries(bo, 2000);
  const bPct = res.blueSeriesPct;
  const rPct = 100 - bPct;
  const bG1 = res.m.pG1Blue * 100;
  const rG1 = 100 - bG1;

  const bName = fmMode === "team" && res.m.bTeam ? res.m.bTeam.team_name : "蓝方银河战舰";
  const rName = fmMode === "team" && res.m.rTeam ? res.m.rTeam.team_name : "红方银河战舰";

  document.getElementById("fm-blue-name-out").textContent = bName;
  document.getElementById("fm-red-name-out").textContent = rName;
  document.getElementById("fm-blue-series-pct").textContent = `${bPct.toFixed(1)}%`;
  document.getElementById("fm-red-series-pct").textContent = `${rPct.toFixed(1)}%`;
  document.getElementById("fm-blue-g1-pct").textContent = bo > 1 ? `(首局 ${bG1.toFixed(1)}%)` : "";
  document.getElementById("fm-red-g1-pct").textContent = bo > 1 ? `(首局 ${rG1.toFixed(1)}%)` : "";
  document.getElementById("fm-prob-blue-bar").style.width = `${bPct.toFixed(1)}%`;
  document.getElementById("fm-prob-red-bar").style.width = `${rPct.toFixed(1)}%`;
  document.getElementById("fm-g7-badge").textContent = bo === 9 ? `打满第 9 局概率：${(((res.scoreCounts["5:4"]||0)+(res.scoreCounts["4:5"]||0))/res.nTrials*100).toFixed(1)}%` : (bo === 7 ? `拉满巅峰对决（4:3/3:4）概率：${res.g7Pct.toFixed(1)}%` : (bo === 5 ? `打满决胜局概率：${(((res.scoreCounts["3:2"]||0)+(res.scoreCounts["2:3"]||0))/res.nTrials*100).toFixed(1)}%` : "单局决胜"));

  const actBadge = document.getElementById("fm-actual-badge");
  if (fmActualNote) {
    actBadge.textContent = `真实赛果 ${fmActualNote}`;
    actBadge.classList.remove("hidden");
  } else {
    actBadge.classList.add("hidden");
  }

  // Score distribution bars
  const keys = [];
  for (let l = 0; l < res.target; l++) keys.push(`${res.target}:${l}`);
  for (let l = res.target - 1; l >= 0; l--) keys.push(`${l}:${res.target}`);
  const probs = keys.map(k => ({ k, pct: ((res.scoreCounts[k] || 0) / res.nTrials) * 100, isBlue: Number(k.split(":")[0]) > Number(k.split(":")[1]) }));
  const maxPct = Math.max(...probs.map(x => x.pct), 1);
  document.getElementById("fm-score-bars").innerHTML = probs.map(x => {
    const h = Math.max(4, (x.pct / maxPct) * 100);
    const col = x.isBlue ? "#60a5fa" : "#f43f5e";
    const isPeak = x.pct === maxPct;
    return `<div class="fm-score-col">
      <div class="fm-score-pct" style="${isPeak ? "color:var(--warn);" : ""}">${x.pct.toFixed(1)}%</div>
      <div class="fm-score-fill" style="height:${h}%;background:${col};opacity:${isPeak ? 1 : 0.72};"></div>
      <div class="fm-score-lbl">${x.k}</div>
    </div>`;
  }).join("");

  // Factor breakdown
  const maxAbs = Math.max(...res.m.factors.map(f => Math.abs(f.val)), 0.25);
  document.getElementById("fm-factors").innerHTML = res.m.factors.map(f => {
    const pct = Math.min(48, (Math.abs(f.val) / maxAbs) * 48);
    const isBlue = f.val >= 0;
    const left = isBlue ? (50 - pct) : 50;
    const color = isBlue ? "#60a5fa" : "#f43f5e";
    const deltaWin = (fmSigmoid(f.val) - 0.5) * 100;
    const txt = Math.abs(deltaWin) < 0.15 ? "持平" : `${isBlue ? "蓝" : "红"} +${Math.abs(deltaWin).toFixed(1)}%`;
    return `<div class="fm-factor-row">
      <div style="color:var(--muted);">${f.label}</div>
      <div class="fm-factor-track"><div class="fm-factor-mid"></div><div class="fm-factor-bar" style="left:${left}%;width:${pct}%;background:${color};"></div></div>
      <div style="text-align:right;font-weight:600;color:${Math.abs(deltaWin)<0.15 ? "var(--muted)" : color};">${txt}</div>
    </div>`;
  }).join("");

  // Tempo & objective prediction
  const bDur = fmMode === "team" && res.m.bTeam ? res.m.bTeam.avg_dur_min : res.m.bR.avgDur;
  const rDur = fmMode === "team" && res.m.rTeam ? res.m.rTeam.avg_dur_min : res.m.rR.avgDur;
  const expDur = ((bDur + rDur) / 2).toFixed(1);
  const bStorm = fmMode === "team" && res.m.bTeam ? res.m.bTeam.storm_dragon_rate : 8.5;
  const rStorm = fmMode === "team" && res.m.rTeam ? res.m.rTeam.storm_dragon_rate : 8.5;
  const expStorm = ((bStorm + rStorm) / 2).toFixed(1);
  const earlyAdv = fmMode === "team" && res.m.bTeam && res.m.rTeam
    ? (res.m.bTeam.early_dragon_ctrl >= res.m.rTeam.early_dragon_ctrl ? `${bName} 占优` : `${rName} 占优`)
    : (res.m.bR.avgRating >= res.m.rR.avgRating ? "蓝方更易起节奏" : "红方更易起节奏");
  const tempoDesc = Number(expDur) <= 15.8 ? "偏快节奏（前中期决胜）" : (Number(expDur) >= 16.6 ? "偏慢拉扯（易拖大后期）" : "标准运营节奏");

  document.getElementById("fm-tempo-row").innerHTML = [
    { l: "预计单局时长", v: `${expDur} 分钟`, s: tempoDesc },
    { l: "前期控龙占优方", v: earlyAdv, s: "基于暴君 + 先知主宰历史控制率" },
    { l: "拖入风暴龙王局概率", v: `${expStorm}%`, s: "20 分钟后龙王团决胜倾向" },
    { l: "全局 BP 深度占优", v: res.m.cPoolDeep >= 0.02 ? bName : (res.m.cPoolDeep <= -0.02 ? rName : "基本持平"), s: "BO7 第 5–6 局英雄池底蕴" },
  ].map(k => `<div class="kpi"><div class="kpi-label">${k.l}</div><div class="kpi-val" style="font-size:18px;">${k.v}</div><div class="kpi-sub">${k.s}</div></div>`).join("");
}

function initFmTab() {
  if (!FM) return;
  document.getElementById("fm-oof-n").textContent = FM.oof_n_eval;
  document.getElementById("fm-oof-auc").textContent = `${(FM.oof_auc * 100).toFixed(1)}%`;
  document.getElementById("fm-oof-brier").textContent = FM.oof_brier.toFixed(4);
  document.getElementById("fm-cal-table").innerHTML =
    `<table style="max-width:520px;font-size:12px;"><thead><tr><th>模型预测胜率区间</th><th>真实场次</th><th>平均预测</th><th>实际赢下</th></tr></thead><tbody>` +
    FM.calibration_bins.map(c => `<tr><td>${c.bucket}</td><td>${c.n} 局</td><td>${c.pred_avg}%</td><td><strong>${c.actual_wr}%</strong></td></tr>`).join("") +
    `</tbody></table>`;

  const teamOpts = FM.teams.map(t => `<option value="${t.team_id}">${t.team_name} (战力 ${t.team_rating})</option>`).join("");
  ["fm-blue-team", "fm-red-team", "fm-blue-import", "fm-red-import"].forEach(id => {
    document.getElementById(id).innerHTML = teamOpts;
  });
  document.getElementById("fm-blue-team").value = fmBlueTeamId;
  document.getElementById("fm-red-team").value = fmRedTeamId;
  document.getElementById("fm-blue-import").value = fmBlueTeamId;
  document.getElementById("fm-red-import").value = fmRedTeamId;

  // Landmark presets
  document.getElementById("fm-presets").innerHTML = (FM.landmark_series || []).map((s, idx) =>
    `<button class="fm-preset-chip" data-idx="${idx}">${s.label} (${s.actual_score})</button>`
  ).join("");
  document.querySelectorAll(".fm-preset-chip").forEach(btn => {
    btn.addEventListener("click", () => {
      const s = FM.landmark_series[Number(btn.dataset.idx)];
      fmMode = "team";
      document.getElementById("fm-mode-team").classList.add("active");
      document.getElementById("fm-mode-custom").classList.remove("active");
      document.getElementById("fm-preset-wrap").classList.remove("hidden");
      fmBlueTeamId = s.blue_team_id;
      fmRedTeamId = s.red_team_id;
      document.getElementById("fm-blue-team").value = fmBlueTeamId;
      document.getElementById("fm-red-team").value = fmRedTeamId;
      const sBo = Number(s.actual_score.split(":")[0]) >= 5 || Number(s.actual_score.split(":")[1]) >= 5 ? 9 : s.bo;
      document.getElementById("fm-bo-select").value = String(sBo);
      fmBlueLineup = { ...fmTeamMap[fmBlueTeamId].latest_lineup };
      fmRedLineup = { ...fmTeamMap[fmRedTeamId].latest_lineup };
      fmBlueHeroes = {}; fmRedHeroes = {};
      fmActualNote = s.actual_score;
      renderFmSlots();
      renderFmSimulation();
    });
  });

  document.getElementById("fm-blue-team").addEventListener("change", e => {
    fmBlueTeamId = e.target.value;
    fmBlueLineup = { ...fmTeamMap[fmBlueTeamId].latest_lineup };
    fmBlueHeroes = {}; fmActualNote = "";
    renderFmSlots(); renderFmSimulation();
  });
  document.getElementById("fm-red-team").addEventListener("change", e => {
    fmRedTeamId = e.target.value;
    fmRedLineup = { ...fmTeamMap[fmRedTeamId].latest_lineup };
    fmRedHeroes = {}; fmActualNote = "";
    renderFmSlots(); renderFmSimulation();
  });
  document.getElementById("fm-blue-import").addEventListener("change", e => {
    fmBlueLineup = { ...fmTeamMap[e.target.value].latest_lineup };
    fmBlueHeroes = {}; fmActualNote = "";
    renderFmSlots(); renderFmSimulation();
  });
  document.getElementById("fm-red-import").addEventListener("change", e => {
    fmRedLineup = { ...fmTeamMap[e.target.value].latest_lineup };
    fmRedHeroes = {}; fmActualNote = "";
    renderFmSlots(); renderFmSimulation();
  });
  document.getElementById("fm-mode-team").addEventListener("click", () => {
    fmMode = "team";
    document.getElementById("fm-mode-team").classList.add("active");
    document.getElementById("fm-mode-custom").classList.remove("active");
    document.getElementById("fm-preset-wrap").classList.remove("hidden");
    fmBlueLineup = { ...fmTeamMap[fmBlueTeamId].latest_lineup };
    fmRedLineup = { ...fmTeamMap[fmRedTeamId].latest_lineup };
    renderFmSlots(); renderFmSimulation();
  });
  document.getElementById("fm-mode-custom").addEventListener("click", () => {
    fmMode = "custom";
    document.getElementById("fm-mode-custom").classList.add("active");
    document.getElementById("fm-mode-team").classList.remove("active");
    document.getElementById("fm-preset-wrap").classList.add("hidden");
    fmActualNote = "";
    renderFmSlots(); renderFmSimulation();
  });
  document.getElementById("fm-bo-select").addEventListener("change", () => renderFmSimulation());
  document.getElementById("fm-run-btn").addEventListener("click", () => renderFmSimulation());
  document.getElementById("fm-swap-btn").addEventListener("click", () => {
    [fmBlueTeamId, fmRedTeamId] = [fmRedTeamId, fmBlueTeamId];
    [fmBlueLineup, fmRedLineup] = [fmRedLineup, fmBlueLineup];
    [fmBlueHeroes, fmRedHeroes] = [fmRedHeroes, fmBlueHeroes];
    document.getElementById("fm-blue-team").value = fmBlueTeamId;
    document.getElementById("fm-red-team").value = fmRedTeamId;
    fmActualNote = "";
    renderFmSlots(); renderFmSimulation();
  });

  renderFmSlots();
  renderFmSimulation();
}

// Initial render
renderPlayers();
renderStyleControls();
renderStyleMap();
renderQuadrant();
renderGammaStrip();
renderTransfers();
renderStageControls();
renderVersionView();
renderTeams();
renderMirrorAndSynergies();
initFmTab();
</script>
</body>
</html>
"""


def build_static_site(summary_json_path: Path, out_html_path: Path) -> Path:
    payload = json.loads(summary_json_path.read_text(encoding="utf-8"))
    html = HTML_TEMPLATE.replace("__DATA_PAYLOAD__", json.dumps(payload, ensure_ascii=False))
    out_html_path.parent.mkdir(parents=True, exist_ok=True)
    out_html_path.write_text(html, encoding="utf-8")
    return out_html_path


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[3]
    summary = root / "dist" / "data" / "v03_summary.json"
    out = root / "dist" / "site" / "index.html"
    build_static_site(summary, out)
    print(f"Built v0.3 static site: {out} ({out.stat().st_size / 1024:.1f} KB)")
