# -*- coding: utf-8 -*-
"""Server-rendered dashboard page (de-ai-ui dark neutral theme + Plotly)."""
import json
from html import escape

import pandas as pd

import dashboard as core

CSS = """
:root{
  --bg:#0B0B0C; --surface:#141415; --elev:#1D1D20; --line:rgba(255,255,255,.06);
  --text:#F4F4F5; --muted:#A1A1AA; --faint:#71717A;
  --accent:#5B8DEF; --up:#E5484D; --down:#2F9E77;
  --sans:"Inter","Plus Jakarta Sans","MiSans","PingFang SC","Microsoft YaHei",system-ui,sans-serif;
  --mono:"JetBrains Mono","Geist Mono",ui-monospace,monospace;
}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--text);font-family:var(--sans);
  -webkit-font-smoothing:antialiased;font-size:14px;line-height:1.5}
.wrap{max-width:1200px;margin:0 auto;padding:24px}
header{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;margin-bottom:24px}
h1{font-size:26px;font-weight:600;letter-spacing:-.02em;margin:0}
.meta{color:var(--muted);font-size:12px;margin-top:6px}
.meta b{color:var(--text);font-weight:500}
.actions{display:flex;gap:8px}
.actions a{display:inline-flex;align-items:center;height:32px;padding:0 12px;border-radius:8px;
  background:var(--surface);color:var(--muted);text-decoration:none;font-size:12px;
  transition:background .15s,color .15s}
.actions a:hover{background:var(--elev);color:var(--text)}
.actions a.primary{background:var(--accent);color:#fff}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:16px}
.kpi{background:var(--surface);border-radius:16px;padding:16px 20px;min-width:0}
.kpi .label{color:var(--faint);font-size:11px;font-weight:500;letter-spacing:.06em;text-transform:uppercase}
.kpi .value{font-size:30px;font-weight:600;letter-spacing:-.02em;margin-top:8px;
  font-variant-numeric:tabular-nums;line-height:1.1}
.kpi .sub{color:var(--muted);font-size:12px;margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.up{color:var(--up)} .down{color:var(--down)} .muted{color:var(--muted)} .faint{color:var(--faint)}
.card{background:var(--surface);border-radius:16px;padding:20px;margin-bottom:16px}
.card-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:16px}
.card-head h2{font-size:15px;font-weight:500;margin:0}
.card-head .hint{color:var(--faint);font-size:12px}
.grid-2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.table-scroll{overflow:auto;max-height:520px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:13px}
th{padding:8px 12px;text-align:right;font-size:11px;font-weight:500;color:var(--faint);
  letter-spacing:.04em;border-bottom:1px solid var(--line);white-space:nowrap;position:sticky;top:0;
  background:var(--surface);z-index:1}
th:first-child,td:first-child{text-align:left}
td{padding:8px 12px;text-align:right;border-bottom:1px solid rgba(255,255,255,.04);white-space:nowrap}
tbody tr:hover{background:rgba(255,255,255,.03)}
td.name{color:#D4D4D8}
.mv td{vertical-align:top;text-align:left;padding:10px 12px}
.mv .win{color:var(--muted);white-space:nowrap}
.mv .sub{color:var(--faint);font-size:11px;margin-top:2px}
.mv .side div{display:flex;justify-content:space-between;gap:16px;padding:2px 0}
.mv .side .pct{font-variant-numeric:tabular-nums}
.chips{display:inline-flex;gap:4px;padding:4px;background:var(--elev);border-radius:999px}
.chips button{height:28px;padding:0 12px;border:0;border-radius:999px;background:transparent;
  color:var(--muted);font:500 12px var(--sans);cursor:pointer;transition:background .15s,color .15s}
.chips button:hover{color:var(--text)}
.chips button.active{background:var(--surface);color:var(--text)}
.barra-stats{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-bottom:16px}
.barra-stat{background:var(--elev);border-radius:12px;padding:12px 16px}
.barra-stat .label{color:var(--faint);font-size:11px}
.barra-stat .value{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums;margin-top:4px}
.chart{width:100%;height:300px}
.chart.tall{height:320px}
.tabs{display:flex;gap:4px;margin-bottom:12px}
.tabs button{height:32px;padding:0 14px;border:0;border-radius:8px;background:transparent;
  color:var(--muted);font:500 13px var(--sans);cursor:pointer}
.tabs button:hover{background:var(--elev);color:var(--text)}
.tabs button.active{background:var(--elev);color:var(--text)}
.tab-panel{display:none}
.tab-panel.active{display:block}
.err{color:var(--up);font-size:13px}
footer{color:var(--faint);font-size:11px;margin:24px 0 8px;display:flex;justify-content:space-between}
@media (max-width:900px){
  .kpis{grid-template-columns:repeat(2,1fr)}
  .grid-2{grid-template-columns:1fr}
  .barra-stats{grid-template-columns:1fr}
}
"""


def _pct_class(v):
    try:
        return "up" if float(v) > 0 else ("down" if float(v) < 0 else "muted")
    except (TypeError, ValueError):
        return "muted"


def _movers_card(snap):
    rows = []
    for off, count, top, bottom in core.movers(snap):
        span = "当日" if off == 0 else f"{off} 个交易日"
        def side(items):
            return "".join(
                f"<div><span class='name'>{escape(core.sector_label(n))}</span>"
                f"<span class='pct {_pct_class(p)}'>{p:+.2f}%</span></div>"
                for n, p in items
            )
        rows.append(
            "<tr>"
            f"<td class='win'>{core._return_label(off)}<div class='sub'>{span} · {count} 个行业</div></td>"
            f"<td><div class='side'>{side(top)}</div></td>"
            f"<td><div class='side'>{side(bottom)}</div></td>"
            "</tr>"
        )
    return (
        "<div class='card'><div class='card-head'><h2>行业涨跌 · 前 10 / 后 10</h2>"
        "<span class='hint'>申万一级行业指数 · 收盘涨跌幅</span></div>"
        "<div class='table-scroll'><table class='mv'><thead><tr><th>窗口</th><th>前 10</th>"
        f"<th>后 10</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div></div>"
    )


def _table_card(title, hint, headers, rows, aligns, table_id=None):
    head = "".join(f"<th>{escape(str(h))}</th>" for h in headers)
    body = []
    for r in rows:
        tds = []
        for i, c in enumerate(r):
            cls = "name" if i == 0 else ""
            cell = str(c)
            if i > 0 and cell.endswith("%"):
                cls += " " + _pct_class(cell.replace("%", "").replace("+", ""))
            tds.append(f"<td class='{cls.strip()}'>{escape(cell)}</td>")
        body.append("<tr>" + "".join(tds) + "</tr>")
    id_attr = f" id='{table_id}'" if table_id else ""
    return (
        f"<div class='card'><div class='card-head'><h2>{escape(title)}</h2>"
        f"<span class='hint'>{escape(hint)}</span></div>"
        f"<div class='table-scroll'><table{id_attr}><thead><tr>{head}</tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table></div></div>"
    )


def _intraday_card(snap):
    intr = snap.get("intraday") or {}
    if intr.get("error") and not intr.get("indices") and not intr.get("industries"):
        return (
            "<div class='card'><div class='card-head'><h2>盘中行情</h2></div>"
            f"<div class='err'>数据不可用：{escape(str(intr['error']))}</div></div>"
        )
    parts = []
    h1, r1, a1 = core.intraday_rows(snap)
    parts.append(
        _table_card("盘中指数", core.intraday_title(snap), h1, r1, a1)
    )
    if intr.get("industries"):
        h2, r2, a2 = core.intraday_industry_rows(snap)
        parts.append(
            _table_card("行业中观", core.intraday_industry_title(snap), h2, r2, a2)
        )
    if intr.get("partial_error"):
        parts.append(f"<div class='faint' style='margin:-8px 0 16px'>partial: {escape(str(intr['partial_error']))}</div>")
    return "".join(parts)


def _flash_card(snap):
    risk = snap.get("risk") or {}
    fl = risk.get("flash") or {}
    if not fl or fl.get("error"):
        reason = fl.get("error") or "no intraday quote bar"
        return (
            "<div class='card'><div class='card-head'><h2>盘中因子归因</h2></div>"
            f"<div class='err'>不可用：{escape(str(reason))}</div></div>"
        )
    lines = core.flash_summary_line(risk).splitlines()
    h, r, a = core.flash_factor_rows(risk)
    if not r:
        return ""
    detail = lines[1] if len(lines) > 1 else ""
    return _table_card("盘中因子归因", f"{lines[0]} · {detail}", h, r, a)


def _kpis(snap):
    rf = core.returns_frame(snap)
    day = rf[0].dropna().sort_values(ascending=False)
    top = day.index[0] if len(day) else None
    bot = day.index[-1] if len(day) else None
    adv = int((day > 0).sum())
    dec = int((day < 0).sum())
    risk = snap.get("risk") or {}
    lb = "252"
    m = (risk.get("lookbacks") or {}).get(lb) or {}
    vol = m.get("total_vol_annual")
    vol_txt = "-" if vol is None else f"{vol * 100:.2f}%"
    vol_sub = "-" if not m else f"因子 {m.get('pct_factor_risk', 0) * 100:.0f}% · 特异 {m.get('pct_specific_risk', 0) * 100:.0f}%"
    cards = [
        ("当日领涨", "-" if top is None else f"{day[top]:+.2f}%", "" if top is None else core.sector_label(top),
         _pct_class(day[top] if top is not None else 0)),
        ("当日领跌", "-" if bot is None else f"{day[bot]:+.2f}%", "" if bot is None else core.sector_label(bot),
         _pct_class(day[bot] if bot is not None else 0)),
        ("行业涨跌", f"{adv} / {dec}", f"{len(day)} 个申万一级行业", "muted"),
        ("组合年化波动", vol_txt, vol_sub, "muted"),
    ]
    html = []
    for label, value, sub, cls in cards:
        html.append(
            f"<div class='kpi'><div class='label'>{escape(label)}</div>"
            f"<div class='value {cls}'>{escape(value)}</div>"
            f"<div class='sub'>{escape(sub)}</div></div>"
        )
    return "<div class='kpis'>" + "".join(html) + "</div>"


def _barra_card(snap):
    risk = snap.get("risk") or {}
    if risk.get("error") and not risk.get("lookbacks"):
        return (
            "<div class='card'><div class='card-head'><h2>Barra 风险模型</h2></div>"
            f"<div class='err'>模型不可用：{escape(str(risk['error']))}</div></div>"
        )
    lookbacks = sorted((int(k) for k in (risk.get("lookbacks") or {})), key=int)
    chips = "".join(
        f"<button data-lb='{lb}' class='{'active' if lb == 252 or (252 not in lookbacks and lb == lookbacks[-1]) else ''}'>{lb}D</button>"
        for lb in lookbacks
    )
    default_lb = 252 if 252 in lookbacks else lookbacks[-1]
    payload = json.dumps(risk, ensure_ascii=False).replace("</", "<\\/")
    return (
        "<div class='card' id='barra-card'>"
        "<div class='card-head'><h2>Barra 风险模型</h2>"
        "<div class='chips' id='lb-chips'>" + chips + "</div></div>"
        f"<div class='faint' style='margin:-8px 0 16px'>{escape(str(risk.get('universe_label') or 'SW L1'))} · "
        f"{risk.get('symbols')} 个行业 · "
        f"{len(risk.get('factors') or [])} 因子 · 截面 WLS / EWMA · 回归期数 {risk.get('periods')}</div>"
        "<div class='barra-stats'>"
        "<div class='barra-stat'><div class='label'>市值加权组合年化波动</div><div class='value' id='b-vol'>-</div></div>"
        "<div class='barra-stat'><div class='label'>因子风险占比</div><div class='value' id='b-fac'>-</div></div>"
        "<div class='barra-stat'><div class='label'>特异风险占比</div><div class='value' id='b-spec'>-</div></div>"
        "</div>"
        "<div class='grid-2'>"
        "<div><div class='card-head' style='margin:0 0 4px'><h2>风格因子累计收益</h2></div>"
        "<div id='chart-style' class='chart'></div></div>"
        "<div><div class='card-head' style='margin:0 0 4px'><h2>行业链因子累计收益</h2></div>"
        "<div id='chart-ind' class='chart'></div></div>"
        "</div>"
        "<div class='grid-2' style='margin-top:16px'>"
        "<div><div class='card-head' style='margin:0 0 4px'><h2>因子的年化波动</h2></div>"
        "<div id='chart-vol' class='chart'></div></div>"
        "<div><div class='card-head' style='margin:0 0 4px'><h2>风险贡献</h2></div>"
        "<div class='table-scroll' style='max-height:300px'><table id='b-table'>"
        "<thead><tr><th>因子</th><th>年化收益</th><th>年化波动</th><th>暴露</th><th>方差贡献</th></tr></thead>"
        "<tbody></tbody></table></div></div>"
        "</div>"
        f"<script>window.__RISK__ = {payload}; window.__DEFAULT_LB__ = {default_lb};</script>"
        "</div>"
    )


def _matrix_card(snap):
    dh, dr, da = core.day_return_rows(snap)
    rh, rr, ra = core.return_rows(snap)
    ph, pr, pa = core.price_rows(snap)
    ih, irr, ia = core.index_rows(snap)
    prev = snap["dates"][1]
    tabs = [
        ("day", "当日涨跌幅", f"{prev} → {snap['t']}", dh, dr, da),
        ("cum", "区间累计", "各基准日 → T", rh, rr, ra),
        ("close", "收盘价", "申万一级行业指数", ph, pr, pa),
        ("norm", "归一走势", "最早可得日 = 100", ih, irr, ia),
    ]
    buttons, panels = [], []
    for i, (key, label, hint, h, r, a) in enumerate(tabs):
        active = " active" if i == 0 else ""
        buttons.append(f"<button data-tab='{key}' class='{active.strip()}'>{escape(label)}</button>")
        head = "".join(f"<th>{escape(str(x))}</th>" for x in h)
        body = []
        for row in r:
            tds = []
            for j, c in enumerate(row):
                cell = str(c)
                cls = "name" if j == 0 else ""
                if j > 0 and cell.endswith("%"):
                    cls += " " + _pct_class(cell.replace("%", "").replace("+", ""))
                tds.append(f"<td class='{cls.strip()}'>{escape(cell)}</td>")
            body.append("<tr>" + "".join(tds) + "</tr>")
        panels.append(
            f"<div class='tab-panel{active}' data-panel='{key}'>"
            f"<div class='faint' style='margin-bottom:8px'>{escape(hint)}</div>"
            f"<div class='table-scroll'><table><thead><tr>{head}</tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table></div></div>"
        )
    return (
        "<div class='card'><div class='card-head'><h2>行业矩阵</h2></div>"
        "<div class='tabs' id='matrix-tabs'>" + "".join(buttons) + "</div>"
        + "".join(panels) + "</div>"
    )


SCRIPT = """
(function(){
  var risk = window.__RISK__ || {lookbacks:{}};
  var defaultLb = String(window.__DEFAULT_LB__ || '252');
  var labels = risk.factor_label || {};
  var CREAM = ['#5B8DEF','#8A8F98','#E5484D','#4FA383','#C08A4C','#9D8DF0','#4E9FA3'];
  var BASE = {
    paper_bgcolor:'rgba(0,0,0,0)', plot_bgcolor:'rgba(0,0,0,0)',
    font:{family:'Inter, MiSans, Microsoft YaHei, sans-serif', size:11, color:'#A1A1AA'},
    margin:{l:44,r:16,t:12,b:36},
    xaxis:{gridcolor:'rgba(255,255,255,.05)', zeroline:false, linecolor:'rgba(255,255,255,.08)'},
    yaxis:{gridcolor:'rgba(255,255,255,.05)', zeroline:true, zerolinecolor:'rgba(255,255,255,.12)',
           tickformat:'.0%', linecolor:'rgba(255,255,255,.08)'},
    legend:{orientation:'h', y:-0.18, x:0, font:{size:10, color:'#A1A1AA'}},
    hovermode:'x unified', hoverlabel:{bgcolor:'#1D1D20', bordercolor:'rgba(255,255,255,.08)',
      font:{family:'Inter, Microsoft YaHei, sans-serif', size:11, color:'#E4E4E7'}},
    showlegend:true
  };
  function cfg(){ return {displayModeBar:false, responsive:true}; }
  function lineTraces(m, factors, colors){
    return factors.map(function(f, i){
      var y = (m.cum || {})[f] || [];
      return {name: labels[f] || f, x: m.dates, y: y, type:'scatter', mode:'lines',
        line:{color: colors[i % colors.length], width:1.6, shape:'spline', smoothing:0.6},
        hovertemplate:'%{y:.2%}<extra>' + (labels[f] || f) + '</extra>'};
    });
  }
  function render(lb){
    var m = (risk.lookbacks || {})[lb];
    if(!m) return;
    document.getElementById('b-vol').textContent = m.total_vol_annual == null ? '-' : (m.total_vol_annual*100).toFixed(2) + '%';
    document.getElementById('b-fac').textContent = m.pct_factor_risk == null ? '-' : (m.pct_factor_risk*100).toFixed(1) + '%';
    document.getElementById('b-spec').textContent = m.pct_specific_risk == null ? '-' : (m.pct_specific_risk*100).toFixed(1) + '%';

    var style = risk.style_factors || [];
    var inds = risk.industry_factors || [];
    Plotly.react('chart-style', lineTraces(m, style, CREAM), Object.assign({}, BASE, {showlegend:true}), cfg());
    Plotly.react('chart-ind', lineTraces(m, inds, ['#5B8DEF','#C08A4C','#4FA383','#9D8DF0','#E5484D','#8A8F98']), Object.assign({}, BASE, {showlegend:true}), cfg());

    var facs = Object.keys(m.vol_annual || {}).sort(function(a,b){ return (m.vol_annual[b]||0)-(m.vol_annual[a]||0); });
    Plotly.react('chart-vol', [{
      x: facs.map(function(f){ return labels[f] || f; }),
      y: facs.map(function(f){ return m.vol_annual[f]; }),
      type:'bar', marker:{color:'#5B8DEF', line:{color:'rgba(91,141,239,.9)', width:0}},
      hovertemplate:'%{y:.2%}<extra>%{x}</extra>'
    }], Object.assign({}, BASE, {showlegend:false, xaxis:{tickangle:-35, gridcolor:'rgba(0,0,0,0)', linecolor:'rgba(255,255,255,.08)'}, margin:{l:44,r:8,t:8,b:70}}), cfg());

    var rows = Object.keys(m.factor_table || {}).sort(function(a,b){
      return (m.factor_table[b].pct_of_total_var||0) - (m.factor_table[a].pct_of_total_var||0);
    });
    var body = rows.map(function(f){
      var t = m.factor_table[f] || {};
      var r = (m.ret_annual || {})[f];
      var v = (m.vol_annual || {})[f];
      function pct(x){ return x == null ? '-' : (x*100).toFixed(2) + '%'; }
      function spct(x){ return x == null ? '-' : (x>=0?'+':'') + (x*100).toFixed(2) + '%'; }
      var cls = r == null ? '' : (r > 0 ? 'up' : 'down');
      return '<tr><td class="name">' + (labels[f] || f) + ' <span class="faint">' + f + '</span></td>' +
        '<td class="' + cls + '">' + spct(r) + '</td><td>' + pct(v) + '</td>' +
        '<td>' + (t.exposure == null ? '-' : (t.exposure>=0?'+':'') + t.exposure.toFixed(3)) + '</td>' +
        '<td>' + pct(t.pct_of_total_var) + '</td></tr>';
    }).join('');
    document.querySelector('#b-table tbody').innerHTML = body;
  }
  var chips = document.querySelectorAll('#lb-chips button');
  chips.forEach(function(btn){
    btn.addEventListener('click', function(){
      chips.forEach(function(b){ b.classList.remove('active'); });
      btn.classList.add('active');
      render(btn.dataset.lb);
    });
  });
  render(defaultLb);

  var tabs = document.querySelectorAll('#matrix-tabs button');
  tabs.forEach(function(btn){
    btn.addEventListener('click', function(){
      tabs.forEach(function(b){ b.classList.remove('active'); });
      btn.classList.add('active');
      document.querySelectorAll('.tab-panel').forEach(function(p){
        p.classList.toggle('active', p.dataset.panel === btn.dataset.tab);
      });
    });
  });
})();
"""


def render(snap, state):
    intr = snap.get("intraday") or {}
    meta = (
        f"T=<b>{snap['t']}</b> · {snap['industries']} 个申万一级行业 · "
        f"数据源 {escape(snap['source'])} · 生成 {snap['generated']} · "
        f"上次发送 {escape(str(state.get('last_sent_at') or '—'))}"
    )
    intraday_ok = bool(intr.get("indices") or intr.get("industries"))
    parts = [
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<title>Movers</title>",
        "<link rel='preconnect' href='https://fonts.googleapis.com'>",
        "<link href='https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap' rel='stylesheet'>",
        "<style>" + CSS + "</style>",
        "</head><body><div class='wrap'>",
        "<header><div><h1>Movers</h1><div class='meta'>" + meta + "</div></div>",
        "<div class='actions'><a href='/table.txt'>纯文本</a><a href='/refresh'>刷新</a>"
        "<a class='primary' href='/send'>立即发送</a></div></header>",
        _kpis(snap),
        _movers_card(snap),
        _intraday_card(snap) if intraday_ok else "",
        _flash_card(snap),
        _barra_card(snap),
        _matrix_card(snap),
        f"<footer><span>ChinaAMC MCP · MySQL 已移除</span><span>更新于 {snap['generated']}</span></footer>",
        "</div>",
        "<script src='/plotly.min.js'></script>",
        "<script>" + SCRIPT + "</script>",
        "</body></html>",
    ]
    return "".join(parts)
