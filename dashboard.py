# -*- coding: utf-8 -*-
"""Industry dashboard: 申万一级行业 涨跌幅 + Barra 风险模型 + 邮件/文本输出."""
import json
import os
import smtplib
import textwrap
import time
import unicodedata
from datetime import date, datetime
from email.header import Header
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate
from html import escape
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd

import barra
from chinaamc import fetch_history, fetch_intraday, SW_INDEX_CODES

BASE = Path(__file__).resolve().parent
CONFIG_PATH = BASE / "config.json"
CONFIG_LOCAL_PATH = BASE / "config.local.json"
OUT_DIR = BASE / "out"
STATE_PATH = BASE / "state.json"
CLAIM_TTL = 900.0  # a send claim older than this is treated as abandoned
SEND_ATTEMPTS = 5
SEND_RETRY_DELAY = 20.0  # seconds between attempts; the NIC can lag a resume by a few seconds
EMAIL_SUBJECT = "Movers, my lord."
SENDER_NAME = "Movers"
REPORT_TITLE = "Movers"

SECTOR_EN = {
    "交通运输": "Transportation",
    "传媒": "Media",
    "公用事业": "Utilities",
    "农林牧渔": "Agriculture",
    "医药生物": "Health Care",
    "商贸零售": "Retail",
    "国防军工": "Defense",
    "基础化工": "Basic Chemicals",
    "家用电器": "Home Appliances",
    "建筑材料": "Building Materials",
    "建筑装饰": "Construction",
    "房地产": "Real Estate",
    "有色金属": "Nonferrous Metals",
    "机械设备": "Machinery",
    "汽车": "Automobiles",
    "煤炭": "Coal",
    "环保": "Environmental Services",
    "电力设备": "Power Equipment",
    "电子": "Electronics",
    "石油石化": "Oil & Petrochemicals",
    "社会服务": "Consumer Services",
    "纺织服饰": "Textiles & Apparel",
    "综合": "Conglomerates",
    "美容护理": "Beauty & Personal Care",
    "计算机": "Computers",
    "轻工制造": "Light Manufacturing",
    "通信": "Telecommunications",
    "钢铁": "Steel",
    "银行": "Banks",
    "非银金融": "Financials",
    "食品饮料": "Food & Beverage",
}


def sector_label(cn: str) -> str:
    en = SECTOR_EN.get(cn)
    return f"{en} ({cn})" if en else cn


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config() -> dict:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if CONFIG_LOCAL_PATH.exists():
        cfg = _deep_merge(cfg, json.loads(CONFIG_LOCAL_PATH.read_text(encoding="utf-8")))
    return cfg


def email_times(cfg: dict) -> list[str]:
    sched = cfg.get("schedule") or {}
    times = sched.get("email_times") or ([sched["email_time"]] if sched.get("email_time") else [])
    return sorted(str(t) for t in times)


def current_slot(now: datetime, times: list[str], window_end: str | None = None) -> str | None:
    """Latest scheduled slot (HH:MM) that has been reached, or None outside the window."""
    hhmm = now.strftime("%H:%M")
    if window_end and hhmm > window_end:
        return None
    passed = [t for t in times if t <= hhmm]
    return passed[-1] if passed else None


def slot_key(now: datetime, times: list[str], window_end: str | None = None) -> str | None:
    slot = current_slot(now, times, window_end)
    return f"{now.date().isoformat()} {slot}" if slot else None


def _fmt_date(ymd) -> str:
    s = str(ymd or "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 else s


def flash_payload(intraday: dict) -> dict | None:
    """Model-universe quote-bar returns (fraction) for the flash attribution."""
    intr = intraday or {}
    rows = intr.get("model_industries") or []
    returns = {}
    for q in rows:
        pct = q.get("pct_chg")
        if pct is None or not q.get("code"):
            continue
        returns[q["code"]] = float(pct) / 100.0
    if not returns:
        return None
    trade_date = next((str(q.get("trade_date") or "") for q in rows if q.get("trade_date")), "")
    minute_based = any(q.get("basis") == "intraday" for q in rows)
    return {
        "date": _fmt_date(trade_date),
        "time": next((q.get("time") for q in rows if q.get("time")), "") if minute_based else "",
        "basis": "intraday" if minute_based else "daily quote bar",
        "returns": returns,
    }


def build_snapshot(cfg: dict) -> dict:
    offsets = [int(o) for o in cfg["query"]["offsets"]]
    hist = fetch_history(cfg)
    rows = hist.get("rows") or []
    if not rows:
        raise RuntimeError(f"ChinaAMC MCP history unavailable: {hist.get('error') or 'no rows'}")
    display_rows = [r for r in rows if str(r.get("index_code") or "") in SW_INDEX_CODES]
    panels = barra.build_panels(display_rows, "sw_l1")
    close = panels["close"]
    dates_all = [int(d.strftime("%Y%m%d")) for d in close.index][::-1]  # newest first: offset 0 = T
    missing = [o for o in offsets if o >= len(dates_all)]
    if missing:
        raise RuntimeError(f"not enough trading days for offsets {missing}")
    dates = [dates_all[o] for o in offsets]
    matrix = close.iloc[[dates_all.index(d) for d in dates]].T
    matrix.columns = dates
    matrix = matrix.dropna(how="all")

    cap = panels["market_cap"]
    last_cap = cap.iloc[-1]
    matrix["mcap"] = (last_cap / 1e8).reindex(matrix.index)
    matrix = matrix.sort_values(by=dates[0], ascending=False, na_position="last")

    intraday = fetch_intraday(cfg)
    universe = (cfg.get("huaxia_mcp") or {}).get("universe") or "sw_l2"
    try:
        risk = barra.build_risk_model(
            rows,
            cfg.get("lookbacks") or [14, 21, 62, 128, 252],
            universe=universe,
            flash=flash_payload(intraday),
        )
    except Exception as exc:
        risk = {"error": f"{type(exc).__name__}: {exc}", "lookbacks": {}, "factors": []}
    if hist.get("partial_error") and not intraday.get("partial_error"):
        intraday = {**intraday, "partial_error": hist["partial_error"]}

    return {
        "t": dates[0],
        "dates": dates,
        "offsets": offsets,
        "matrix": matrix,
        "industries": int(len(matrix)),
        "indices": int(close.shape[1]),
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "intraday": intraday,
        "risk": risk,
        "source": "ChinaAMC MCP",
        "history_period": hist.get("period"),
    }


def _w(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def _pad(text: str, width: int, align: str) -> str:
    gap = width - _w(text)
    if gap <= 0:
        return text
    return text + " " * gap if align == "left" else " " * gap + text


def _render(headers, rows, aligns):
    widths = []
    for i, h in enumerate(headers):
        widths.append(max([_w(h)] + [_w(r[i]) for r in rows]))
    line = lambda cells: "  ".join(_pad(c, widths[i], aligns[i]) for i, c in enumerate(cells)).rstrip()
    out = [line(headers), "  ".join("-" * w for w in widths).rstrip()]
    out.extend(line(r) for r in rows)
    return "\n".join(out)


def _offset_label(snap, date):
    idx = snap["dates"].index(date)
    off = snap["offsets"][idx]
    return "T" if off == 0 else f"T-{off}"


def _mcap_text(snap, name) -> str:
    v = snap["matrix"].loc[name, "mcap"] if "mcap" in snap["matrix"].columns else np.nan
    return "-" if pd.isna(v) else f"{float(v):,.0f}亿"


def price_rows(snap):
    dates = snap["dates"]
    rows = []
    for name, row in snap["matrix"].iterrows():
        cells = [sector_label(name)]
        for d in dates:
            v = row.get(d)
            cells.append("-" if pd.isna(v) else f"{v:,.2f}")
        cells.append(_mcap_text(snap, name))
        rows.append(cells)
    headers = ["Sector"] + [str(d) for d in dates] + ["Mkt cap"]
    aligns = ["left"] + ["right"] * len(dates) + ["right"]
    return headers, rows, aligns


def index_rows(snap):
    dates = snap["dates"]
    base = dates[-1]
    rows = []
    for name, row in snap["matrix"].iterrows():
        prices = [row.get(d) for d in dates]
        b = row.get(base)
        if pd.isna(b) or b == 0:
            b = next((p for p in reversed(prices) if not pd.isna(p) and p > 0), None)
        cells = [sector_label(name)]
        for p in prices:
            if b is None or pd.isna(p):
                cells.append("-")
            else:
                cells.append(f"{p / b * 100:,.1f}")
        rows.append(cells)
    headers = ["Sector"] + [str(d) for d in dates]
    aligns = ["left"] + ["right"] * len(dates)
    return headers, rows, aligns


def returns_frame(snap) -> pd.DataFrame:
    """涨跌幅(%)。偏移 0 = 当日 T（T 对前一交易日），其余 = 该交易日收盘 → T。"""
    dates = snap["dates"]
    prices = snap["matrix"][dates]
    base = prices[dates[0]]
    cols = {0: (base / prices[dates[1]] - 1) * 100}
    for off, d in zip(snap["offsets"][1:], dates[1:]):
        cols[int(off)] = (base / prices[d] - 1) * 100
    return pd.DataFrame(cols)


def _return_label(off: int) -> str:
    return "T" if int(off) == 0 else f"T-{int(off)}"


def day_return_rows(snap):
    """当日涨跌幅表：行业降序，cell = 收盘(T)/收盘(前一交易日)-1。"""
    series = returns_frame(snap)[0].dropna().sort_values(ascending=False)
    rows = [
        [sector_label(name), f"{float(v):+.2f}%", _mcap_text(snap, name)]
        for name, v in series.items()
    ]
    return ["Sector", "1-day", "Mkt cap"], rows, ["left", "right", "right"]


def return_rows(snap):
    """区间累计涨跌幅矩阵：行=行业（按当日降序），列=T / T-1 / ... / T-128。"""
    rf = returns_frame(snap)
    rf = rf.reindex(rf[0].sort_values(ascending=False).index)
    rows = []
    for name, row in rf.iterrows():
        cells = [sector_label(name)]
        for off in rf.columns:
            v = row.get(off)
            cells.append("-" if pd.isna(v) else f"{float(v):+.2f}%")
        rows.append(cells)
    headers = ["Sector"] + [_return_label(o) for o in rf.columns]
    return headers, rows, ["left"] + ["right"] * len(rf.columns)


def movers(snap, n: int = 10):
    rf = returns_frame(snap)
    blocks = []
    for off in rf.columns:
        series = rf[off].dropna().sort_values(ascending=False)
        if series.empty:
            continue
        top = [(k, float(v)) for k, v in series.head(n).items()]
        bottom = [(k, float(v)) for k, v in series.tail(n).items()][::-1]
        blocks.append((int(off), int(len(series)), top, bottom))
    return blocks


def _fmt_yi(value) -> str:
    if value is None:
        return "-"
    return f"{float(value) / 1e8:,.1f}亿"


def intraday_rows(snap):
    intr = snap.get("intraday") or {}
    rows = []
    for q in intr.get("indices", []):
        price = "-" if q.get("price") is None else f"{float(q['price']):,.2f}"
        pct = "-" if q.get("change_pct") is None else f"{float(q['change_pct']):+.2f}%"
        up, down, flat = q.get("up"), q.get("down"), q.get("flat")
        if up is None or down is None:
            breadth = "-"
        elif flat is None:
            breadth = f"{int(up)}/{int(down)}"
        else:
            breadth = f"{int(up)}/{int(down)}/{int(flat)}"
        stamp = str(q.get("trading_time") or "")
        hhmm = stamp[11:16] if len(stamp) >= 16 else stamp
        status = " ".join(x for x in [q.get("market_tip") or "", hhmm] if x) or "-"
        rows.append([
            q.get("label") or q.get("code") or "-",
            price,
            pct,
            breadth,
            _fmt_yi(q.get("amount")),
            _fmt_yi(q.get("net_inflow")),
            status,
        ])
    headers = ["Index", "Last", "Chg", "Up/Down/Flat", "Turnover", "Net inflow", "Status"]
    return headers, rows, ["left"] + ["right"] * 5 + ["left"]


def intraday_industry_rows(snap):
    intr = snap.get("intraday") or {}
    rows = []
    for q in intr.get("industries", []):
        close = "-" if q.get("close") is None else f"{float(q['close']):,.2f}"
        pct = "-" if q.get("pct_chg") is None else f"{float(q['pct_chg']):+.2f}%"
        when = q.get("time") or _fmt_date(q.get("trade_date")) or "-"
        rows.append([sector_label(q.get("sector") or ""), close, pct, when])
    headers = ["Sector", "Index", "Intraday", "Bar"]
    return headers, rows, ["left", "right", "right", "left"]


def intraday_title(snap) -> str:
    intr = snap.get("intraday") or {}
    as_of = intr.get("as_of") or intr.get("fetched_at") or "-"
    return f"INTRADAY · ChinaAMC MCP · {as_of}"


def intraday_industry_title(snap) -> str:
    intr = snap.get("intraday") or {}
    date = _fmt_date(intr.get("industry_date"))
    ts = intr.get("industry_time") or ""
    basis = "minute" if intr.get("industry_basis") == "intraday" else "daily"
    return " · ".join(x for x in ["SW INDUSTRY INTRADAY", date, ts, basis] if x)


def intraday_text(snap) -> list:
    intr = snap.get("intraday") or {}
    if intr.get("error") and not intr.get("indices") and not intr.get("industries"):
        return ["", f"INTRADAY · unavailable ({intr['error']})"]
    out = ["", intraday_title(snap), ""]
    h, r, a = intraday_rows(snap)
    out.append(_render(h, r, a) if r else "-")
    if intr.get("industries"):
        out += ["", intraday_industry_title(snap), ""]
        hi, ri, ai = intraday_industry_rows(snap)
        out.append(_render(hi, ri, ai))
    if intr.get("partial_error"):
        out += ["", f"[intraday partial: {intr['partial_error']}]"]
    return out


def _universe_label(risk) -> str:
    return risk.get("universe_label") or "SW L1"


def _signed_pct(value, nd=2) -> str:
    return "-" if value is None else f"{value * 100:+.{nd}f}%"


def flash_summary_line(risk) -> str:
    fl = risk.get("flash") or {}
    if not fl or fl.get("error"):
        return f"FLASH ATTRIBUTION · unavailable ({fl.get('error') or 'no intraday quote bar'})"
    label = _universe_label(risk)
    stamp = " · ".join(
        x for x in [str(fl.get("date") or ""), str(fl.get("time") or ""), str(fl.get("basis") or "")] if x
    )
    return (
        f"FLASH ATTRIBUTION · {stamp} · {fl.get('industries')} {label} industries · "
        f"exposures as of {fl.get('asof')}\n"
        f"Cap-weighted industry return {_signed_pct(fl.get('total_return'))} · "
        f"factor {_signed_pct(fl.get('factor_total'))} · specific {_signed_pct(fl.get('specific_return'))}"
    )


def flash_factor_rows(risk):
    fl = risk.get("flash") or {}
    headers = ["Factor", "Exposure", "Bar", "Contribution", "% of move"]
    aligns = ["left", "right", "right", "right", "right"]
    if not fl or fl.get("error") or not fl.get("factor_return"):
        return headers, [], aligns
    labels = risk.get("factor_label_en") or {}
    order = sorted(
        fl["factor_return"],
        key=lambda f: -abs(fl["contribution"].get(f) or 0),
    )

    def pct(v):
        return "-" if v is None else f"{v * 100:+.2f}%"

    def share(v):
        return "-" if v is None else f"{v * 100:+.1f}%"

    rows = []
    for fac in order:
        exp = (fl.get("exposure") or {}).get(fac)
        rows.append([
            f"{labels.get(fac, fac)} ({fac})",
            "-" if exp is None else f"{exp:+.3f}",
            pct(fl["factor_return"].get(fac)),
            pct(fl["contribution"].get(fac)),
            share((fl.get("share") or {}).get(fac)),
        ])
    rows.append(["Specific (residual)", "-", "-", pct(fl.get("specific_return")), share(fl.get("specific_share"))])
    rows.append(["Total", "-", "-", pct(fl.get("total_return")), "-" if fl.get("total_return") is None else "+100.0%"])
    return headers, rows, aligns


def flash_text(snap) -> list:
    risk = snap.get("risk") or {}
    out = ["", flash_summary_line(risk)]
    if not (risk.get("flash") or {}).get("error"):
        h, r, a = flash_factor_rows(risk)
        if r:
            out += ["", _render(h, r, a)]
        out += [
            "",
            "Flash = one cross-sectional WLS of the latest quote-bar industry returns on the prior-close exposure matrix; "
            "Contribution = exposure x factor return; % of move = contribution / cap-weighted industry return.",
        ]
    return out


def barra_summary_line(risk, lb: str) -> str:
    m = (risk.get("lookbacks") or {}).get(str(lb)) or {}
    if not m:
        return f"BARRA RISK MODEL · unavailable ({risk.get('error') or 'no model'})"
    total = m.get("total_vol_annual")
    fac = m.get("pct_factor_risk")
    spec = m.get("pct_specific_risk")
    return (
        f"BARRA RISK MODEL · {lb}d · {risk.get('symbols')} {_universe_label(risk)} industries · "
        f"{len(risk.get('factors') or [])} factors · {risk.get('periods')} periods\n"
        f"Cap-weighted portfolio annualised vol {total * 100:.2f}% · "
        f"factor {fac * 100:.1f}% · specific {spec * 100:.1f}%"
    )


def barra_factor_rows(risk, lb: str):
    m = (risk.get("lookbacks") or {}).get(str(lb)) or {}
    if not m:
        return ["Factor", "Ann ret", "Ann vol", "Exposure", "%var"], [], ["left", "right", "right", "right", "right"]
    rows = []
    for fac, info in sorted((m.get("factor_table") or {}).items(),
                            key=lambda kv: -(kv[1].get("pct_of_total_var") or 0)):
        label = (risk.get("factor_label") or {}).get(fac, fac)
        ret = (m.get("ret_annual") or {}).get(fac)
        vol = (m.get("vol_annual") or {}).get(fac)
        rows.append([
            f"{label} ({fac})",
            "-" if ret is None else f"{ret * 100:+.2f}%",
            "-" if vol is None else f"{vol * 100:.2f}%",
            "-" if info.get("exposure") is None else f"{info['exposure']:+.3f}",
            "-" if info.get("pct_of_total_var") is None else f"{info['pct_of_total_var'] * 100:.1f}%",
        ])
    return ["Factor", "Ann ret", "Ann vol", "Exposure", "%var"], rows, ["left", "right", "right", "right", "right"]


def barra_lookbacks(risk) -> list[str]:
    lbs = risk.get("lookbacks") or {}
    return sorted((str(k) for k in lbs), key=lambda x: int(x))


def barra_text(snap) -> list:
    risk = snap.get("risk") or {}
    if risk.get("error") and not risk.get("lookbacks"):
        return ["", f"BARRA RISK MODEL · unavailable ({risk['error']})"]
    out = ["", "BARRA RISK MODEL · charts for all lookbacks in the HTML email"]
    for lb in barra_lookbacks(risk):
        out += ["", barra_summary_line(risk, lb), ""]
        h, r, a = barra_factor_rows(risk, lb)
        if r:
            out.append(_render(h, r, a))
    return out


def _note_order(risk) -> list[str]:
    notes = risk.get("factor_notes") or barra.FACTOR_NOTES
    order = [f for f in (risk.get("factors") or []) if f in notes]
    return order or list(notes)


def barra_notes_text(snap) -> list:
    risk = snap.get("risk") or {}
    notes = risk.get("factor_notes") or barra.FACTOR_NOTES
    labels = risk.get("factor_label_en") or {}
    out = ["", "FACTOR NOTES", ""]
    for fac in _note_order(risk):
        head = f"{fac:<12} {labels.get(fac, fac):<14} "
        wrapped = textwrap.wrap(notes[fac], width=64) or [""]
        out.append(head + wrapped[0])
        out += [" " * len(head) + line for line in wrapped[1:]]
    out += [
        "",
        "Style factor return = cross-sectional WLS coefficient on the standardised exposure "
        "(z-scored each day): the return earned per 1 SD of exposure, compounded in the cumulative curves.",
        "Industry-chain factor return = coefficient on the chain dummy: the chain's return relative to the rest.",
        "Ann ret = mean daily factor return x 252; Ann vol = EWMA factor volatility x sqrt(252); "
        "Exposure = cap-weighted portfolio loading; %var = Euler share of total variance (sums to factor-risk share).",
    ]
    return out


def _name_col_width(snap) -> int:
    return max([_w(sector_label(n)) for n in snap["matrix"].index] + [10])


def _mover_cell(rank: int, name: str, pct: float, width: int) -> str:
    return f"{rank:>2}  {_pad(sector_label(name), width, 'left')} {pct:+7.2f}%"


def render_text(snap) -> str:
    legend = "  ".join(f"{_offset_label(snap, d)}={d}" for d in snap["dates"])
    rh, rr, ra = return_rows(snap)
    ph, pr, pa = price_rows(snap)
    ih, irr, ia = index_rows(snap)
    width = _name_col_width(snap)
    cell_w = width + 13
    risk = snap.get("risk") or {}
    model_note = f" · Barra {risk.get('symbols')} {_universe_label(risk)} industries" if risk.get("symbols") else ""
    parts = [
        REPORT_TITLE,
        f"T={snap['t']} · {snap['industries']} SW L1 sectors · source {snap['source']}{model_note}",
        f"{snap['generated']} CST",
        "",
        "TOP 10 / BOTTOM 10",
    ]
    for off, count, top, bottom in movers(snap):
        span = "1 day" if off <= 1 else f"{off} days"
        parts += [
            "",
            f"{_return_label(off)}  {span} · {count} sectors",
            f"{'':8}{_pad('TOP 10', cell_w, 'left')}    BOTTOM 10 (weakest first)",
        ]
        for i in range(len(top)):
            left = _mover_cell(i + 1, top[i][0], top[i][1], width)
            right = _mover_cell(i + 1, bottom[i][0], bottom[i][1], width)
            parts.append(f"{'':8}{left}    {right}")
    parts += intraday_text(snap)
    parts += flash_text(snap)
    parts += barra_text(snap)
    parts += [
        "",
        "CUMULATIVE RETURN (each base date → T)",
        "",
        _render(rh, rr, ra),
        "",
        "SW L1 INDEX CLOSE",
        legend,
        "",
        _render(ph, pr, pa),
        "",
        "NORMALISED (earliest=100)",
        "",
        _render(ih, irr, ia),
    ]
    parts += barra_notes_text(snap)
    return "\n".join(parts)


def _html_table(headers, rows, aligns):
    head = "".join(
        f'<th style="padding:6px 10px;border-bottom:1px solid #d8dee8;'
        f'text-align:{a};font-weight:600;white-space:nowrap">{h}</th>'
        for h, a in zip(headers, aligns)
    )
    body = []
    for i, r in enumerate(rows):
        bg = "#f7f9fc" if i % 2 else "#ffffff"
        tds = "".join(
            f'<td style="padding:5px 10px;text-align:{a};border-bottom:1px solid #eef1f6;'
            f'font-variant-numeric:tabular-nums;white-space:nowrap">{c}</td>'
            for c, a in zip(r, aligns)
        )
        body.append(f'<tr style="background:{bg}">{tds}</tr>')
    return (
        '<table style="border-collapse:collapse;font:13px/1.5 -apple-system,'
        "BlinkMacSystemFont,'Segoe UI','Microsoft YaHei',sans-serif;color:#1d2433;min-width:520px\">"
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"
    )


def movers_html(snap) -> str:
    def side(items):
        out = []
        for name, pct in items:
            color = "#e5484d" if pct > 0 else "#12a594"
            out.append(
                f"<div><span style='display:inline-block;min-width:212px'>{sector_label(name)}</span>"
                f"<span style='color:{color};font-variant-numeric:tabular-nums'>{pct:+.2f}%</span></div>"
            )
        return "".join(out)

    rows = []
    for off, count, top, bottom in movers(snap):
        span = "1 day" if off <= 1 else f"{off} days"
        rows.append(
            "<tr>"
            f"<td style='padding:8px 12px;border-bottom:1px solid #eef1f6;color:#475569;white-space:nowrap;vertical-align:top'>{_return_label(off)}"
            f"<div style='color:#94a3b8;font-size:11px'>{span} · {count} sectors</div></td>"
            f"<td style='padding:8px 12px;border-bottom:1px solid #eef1f6'>{side(top)}</td>"
            f"<td style='padding:8px 12px;border-bottom:1px solid #eef1f6'>{side(bottom)}</td>"
            "</tr>"
        )
    head = (
        "<tr><th style='padding:6px 12px;text-align:left;border-bottom:1px solid #d8dee8;color:#64748b;font-weight:600'>Window</th>"
        "<th style='padding:6px 12px;text-align:left;border-bottom:1px solid #d8dee8;color:#64748b;font-weight:600'>Top 10</th>"
        "<th style='padding:6px 12px;text-align:left;border-bottom:1px solid #d8dee8;color:#64748b;font-weight:600'>Bottom 10</th></tr>"
    )
    return (
        '<table style="border-collapse:collapse;font:13px/1.6 -apple-system,'
        "BlinkMacSystemFont,'Segoe UI','Microsoft YaHei',sans-serif;color:#1d2433\">"
        f"<thead>{head}</thead><tbody>{''.join(rows)}</tbody></table>"
    )


def intraday_html(snap) -> str:
    intr = snap.get("intraday") or {}
    h = "font:600 14px/1.4 'Microsoft YaHei',sans-serif;color:#0f172a;margin:22px 0 8px"
    if intr.get("error") and not intr.get("indices") and not intr.get("industries"):
        return f'<div style="{h}">Intraday · unavailable ({escape(str(intr["error"]))})</div>'
    parts = [f'<div style="{h}">{escape(intraday_title(snap))}</div>']
    h1, r1, a1 = intraday_rows(snap)
    if r1:
        parts.append(_html_table(h1, r1, a1))
    if intr.get("industries"):
        parts.append(f'<div style="{h}">{escape(intraday_industry_title(snap))}</div>')
        h2, r2, a2 = intraday_industry_rows(snap)
        parts.append(_html_table(h2, r2, a2))
    if intr.get("partial_error"):
        parts.append(f'<div style="font:12px/1.6 \'Microsoft YaHei\',sans-serif;color:#64748b;margin-top:6px">intraday partial: {escape(str(intr["partial_error"]))}</div>')
    return "\n  ".join(parts)


def flash_html(snap) -> str:
    risk = snap.get("risk") or {}
    fl = risk.get("flash") or {}
    h = "font:600 14px/1.4 'Microsoft YaHei',sans-serif;color:#0f172a;margin:22px 0 8px"
    if not fl or fl.get("error"):
        reason = fl.get("error") or "no intraday quote bar"
        return f'<div style="{h}">Flash attribution · unavailable ({escape(str(reason))})</div>'
    lines = flash_summary_line(risk).splitlines()
    parts = [f'<div style="{h}">{escape(lines[0])}</div>']
    if len(lines) > 1:
        parts.append(
            '<div style="font:13px/1.6 \'Microsoft YaHei\',sans-serif;color:#334155;margin:0 0 8px">'
            f'{escape(lines[1])}</div>'
        )
    headers, rows, aligns = flash_factor_rows(risk)
    if rows:
        parts.append(_html_table(headers, rows, aligns))
    parts.append(
        '<div style="font:12px/1.6 \'Microsoft YaHei\',sans-serif;color:#64748b;margin-top:8px">'
        'Flash = one cross-sectional WLS of the latest quote-bar industry returns on the prior-close exposure matrix. '
        'Contribution = exposure &times; factor return; % of move = contribution &divide; cap-weighted industry return; '
        'Specific is the residual (unexplained) part.'
        '</div>'
    )
    return "\n  ".join(parts)


_STYLE_COLORS = ["#2E63FF", "#8E95A2", "#E5484D", "#12A594", "#B4823A", "#7C65FF", "#4C8C8A"]
_INDUSTRY_COLORS = ["#2E63FF", "#B4823A", "#12A594", "#7C65FF", "#E5484D", "#8E95A2"]


def barra_chart_png(snap, lb: str, kind: str = "style"):
    """Static matplotlib chart for the email: style / industry / vol."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.ticker import PercentFormatter
    except Exception:
        return None
    risk = snap.get("risk") or {}
    m = (risk.get("lookbacks") or {}).get(str(lb)) or {}
    if not m:
        return None
    labels = risk.get("factor_label_en") or {}
    fig, ax = plt.subplots(figsize=(7.6, 2.9), dpi=110)
    if kind == "vol":
        vol = m.get("vol_annual") or {}
        facs = sorted(vol, key=lambda f: -(vol.get(f) or 0))
        ax.bar([labels.get(f, f) for f in facs], [vol[f] or 0 for f in facs], color="#2E63FF", width=0.62)
        ax.yaxis.set_major_formatter(PercentFormatter(1.0))
        ax.set_title(f"Barra factor annualised volatility ({lb}d)", fontsize=10, loc="left", color="#1d2433")
        ax.tick_params(axis="x", labelsize=7, colors="#64748b", rotation=35)
        ax.grid(axis="y", color="#eef1f6", linewidth=0.7)
        ax.set_axisbelow(True)
        for label in ax.get_xticklabels():
            label.set_horizontalalignment("right")
    else:
        dates = [pd.Timestamp(d) for d in m.get("dates") or []]
        factors = risk.get("style_factors" if kind == "style" else "industry_factors") or []
        colors = _STYLE_COLORS if kind == "style" else _INDUSTRY_COLORS
        for i, fac in enumerate(factors):
            series = (m.get("cum") or {}).get(fac) or []
            if len(series) != len(dates):
                continue
            ax.plot(dates, [v * 100 if v is not None else np.nan for v in series],
                    label=labels.get(fac, fac), color=colors[i % len(colors)], linewidth=1.4)
        ax.axhline(0, color="#d8dee8", linewidth=0.8)
        title = "style factor" if kind == "style" else "industry-chain factor"
        ax.set_title(f"Barra {title} cumulative return ({lb}d)", fontsize=10, loc="left", color="#1d2433")
        ax.tick_params(labelsize=7, colors="#64748b")
        ax.grid(axis="y", color="#eef1f6", linewidth=0.7)
        ax.legend(fontsize=7, ncol=4 if kind == "style" else 3, frameon=False, loc="upper left")
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    if kind != "vol":
        fig.autofmt_xdate(rotation=0)
    fig.tight_layout()
    buf = BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


BARRA_CHART_SPECS = (
    ("style", "Style factor cumulative return"),
    ("industry", "Industry-chain factor cumulative return"),
    ("vol", "Factor annualised volatility"),
)


def barra_html(snap) -> str:
    risk = snap.get("risk") or {}
    h = "font:600 14px/1.4 'Microsoft YaHei',sans-serif;color:#0f172a;margin:22px 0 8px"
    if risk.get("error") and not risk.get("lookbacks"):
        return f'<div style="{h}">Barra risk model · unavailable ({escape(str(risk["error"]))})</div>'
    lookbacks = barra_lookbacks(risk)
    nav = " &nbsp;·&nbsp; ".join(
        f'<a href="#barra-{lb}" style="color:#2E63FF;text-decoration:none">{lb}D</a>' for lb in lookbacks
    )
    parts = [
        f'<div style="{h}">Barra risk model · lookback: {nav}</div>',
        '<div style="font:12px/1.6 \'Microsoft YaHei\',sans-serif;color:#64748b;margin:0 0 8px">'
        f'{risk.get("symbols")} {_universe_label(risk)} industries · {len(risk.get("factors") or [])} factors · '
        f'{risk.get("periods")} regression periods · cap-weighted portfolio</div>',
    ]
    for lb in lookbacks:
        lines = barra_summary_line(risk, lb).splitlines()
        parts.append(f'<div id="barra-{lb}" style="margin-top:20px">')
        parts.append(f'<div style="{h}">{escape(lines[0])}</div>')
        parts.append(
            '<div style="font:13px/1.6 \'Microsoft YaHei\',sans-serif;color:#334155;margin:0 0 8px">'
            f'{escape(lines[1])}</div>'
        )
        for kind, alt in BARRA_CHART_SPECS:
            parts.append(
                f'<img src="cid:barra_{lb}_{kind}" alt="{alt} ({lb}d)" '
                'style="display:block;max-width:760px;width:100%;border:1px solid #eef1f6;'
                'border-radius:8px;margin:8px 0">'
            )
        hh, rr, aa = barra_factor_rows(risk, lb)
        if rr:
            parts.append(_html_table(hh, rr, aa))
        parts.append("</div>")
    return "\n  ".join(parts)


def barra_notes_html(snap) -> str:
    risk = snap.get("risk") or {}
    notes = risk.get("factor_notes") or barra.FACTOR_NOTES
    labels = risk.get("factor_label_en") or {}
    h = "font:600 14px/1.4 'Microsoft YaHei',sans-serif;color:#0f172a;margin:28px 0 8px"
    rows = "".join(
        '<tr>'
        f'<td style="padding:6px 10px;border-bottom:1px solid #eef1f6;vertical-align:top;'
        f'white-space:nowrap;font-weight:600;color:#1d2433">{escape(f)} '
        f'<span style="font-weight:400;color:#64748b">{escape(labels.get(f, f))}</span></td>'
        f'<td style="padding:6px 10px;border-bottom:1px solid #eef1f6;color:#334155;'
        f'line-height:1.5">{escape(notes[f])}</td>'
        '</tr>'
        for f in _note_order(risk)
    )
    head = (
        '<tr><th style="padding:6px 10px;text-align:left;border-bottom:1px solid #d8dee8;'
        'color:#64748b;font-weight:600;white-space:nowrap">Factor</th>'
        '<th style="padding:6px 10px;text-align:left;border-bottom:1px solid #d8dee8;'
        'color:#64748b;font-weight:600">Meaning</th></tr>'
    )
    foot = (
        '<div style="font:12px/1.6 \'Microsoft YaHei\',sans-serif;color:#64748b;margin-top:8px">'
        'Style factor return = cross-sectional WLS coefficient on the standardised exposure '
        '(z-scored each day): the return earned per 1 SD of exposure, compounded in the cumulative curves. '
        'Industry-chain factor return = coefficient on the chain dummy: the chain&rsquo;s return relative to the rest. '
        'Ann ret = mean daily factor return &times; 252; Ann vol = EWMA factor volatility &times; &radic;252; '
        'Exposure = cap-weighted portfolio loading; %var = Euler share of total variance (sums to factor-risk share).'
        '</div>'
    )
    return (
        f'<div style="{h}">Factor notes</div>'
        '<table style="border-collapse:collapse;width:100%;font:13px/1.5 -apple-system,'
        "BlinkMacSystemFont,'Segoe UI','Microsoft YaHei',sans-serif;color:#1d2433\">"
        f'<thead>{head}</thead><tbody>{rows}</tbody></table>'
        f'{foot}'
    )


def render_html(snap) -> str:
    legend = " &nbsp; ".join(f"{_offset_label(snap, d)}={d}" for d in snap["dates"])
    rh, rr, ra = return_rows(snap)
    ph, pr, pa = price_rows(snap)
    ih, irr, ia = index_rows(snap)
    h = "font:600 14px/1.4 'Microsoft YaHei',sans-serif;color:#0f172a;margin:22px 0 8px"
    risk = snap.get("risk") or {}
    model_note = (
        f" &nbsp;·&nbsp; Barra {risk.get('symbols')} {_universe_label(risk)} industries"
        if risk.get("symbols") else ""
    )
    return f"""<html><body style="margin:0;padding:24px;background:#ffffff">
<div style="max-width:980px;margin:0 auto">
  <div style="font:600 18px/1.4 'Microsoft YaHei',sans-serif;color:#0f172a">{REPORT_TITLE}</div>
  <div style="font:12px/1.6 'Microsoft YaHei',sans-serif;color:#64748b;margin-top:4px">
    T={snap['t']} &nbsp;·&nbsp; {snap['industries']} SW L1 sectors &nbsp;·&nbsp; source {snap['source']}{model_note} &nbsp;·&nbsp; {snap['generated']} CST
  </div>
  <div style="{h.replace('margin:22px 0 8px', 'margin:20px 0 8px')}">Top 10 / Bottom 10</div>
  {movers_html(snap)}
  {intraday_html(snap)}
  {flash_html(snap)}
  {barra_html(snap)}
  <div style="{h}">Cumulative return · each base date → T</div>
  {_html_table(rh, rr, ra)}
  <div style="{h}">SW L1 index close</div>
  <div style="font:12px/1.6 'Microsoft YaHei',sans-serif;color:#64748b;margin:0 0 8px">{legend}</div>
  {_html_table(ph, pr, pa)}
  <div style="{h}">Normalised · earliest available = 100</div>
  {_html_table(ih, irr, ia)}
  {barra_notes_html(snap)}
</div></body></html>"""


def read_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def send_email(cfg: dict, subject: str, text: str, html: str, images=None) -> None:
    s = cfg["smtp"]
    msg = MIMEMultipart("related")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = formataddr((SENDER_NAME, s["from"]))
    msg["To"] = ", ".join(s["to"])
    msg["Date"] = formatdate(localtime=True)
    alt = MIMEMultipart("alternative")
    alt.attach(MIMEText(text, "plain", "utf-8"))
    alt.attach(MIMEText(html, "html", "utf-8"))
    msg.attach(alt)
    for cid, data in images or []:
        img = MIMEImage(data, "png")
        img.add_header("Content-ID", f"<{cid}>")
        img.add_header("Content-Disposition", "inline", filename=f"{cid}.png")
        msg.attach(img)

    password = os.environ.get("SMTP_PASSWORD", s["password"])
    if s.get("ssl", True):
        server = smtplib.SMTP_SSL(s["host"], s["port"], timeout=40)
    else:
        server = smtplib.SMTP(s["host"], s["port"], timeout=40)
        server.starttls()
    try:
        server.login(s["user"], password)
        server.sendmail(s["from"], s["to"], msg.as_string())
    finally:
        try:
            server.quit()
        except Exception:
            pass


def build_report(cfg: dict):
    snap = build_snapshot(cfg)
    text = render_text(snap)
    html = render_html(snap)
    images = []
    risk = snap.get("risk") or {}
    for lb in barra_lookbacks(risk):
        for kind, _ in BARRA_CHART_SPECS:
            png = barra_chart_png(snap, lb, kind)
            if png:
                images.append((f"barra_{lb}_{kind}", png))
    return snap, EMAIL_SUBJECT, text, html, images


def save_artifacts(snap, text, html, images=None) -> Path:
    OUT_DIR.mkdir(exist_ok=True)
    stamp = f"{snap['t']}"
    (OUT_DIR / f"table_{stamp}.txt").write_text(text, encoding="utf-8")
    (OUT_DIR / f"table_{stamp}.html").write_text(html, encoding="utf-8")
    (OUT_DIR / "latest.txt").write_text(text, encoding="utf-8")
    (OUT_DIR / "latest.html").write_text(html, encoding="utf-8")
    for cid, data in images or []:
        (OUT_DIR / f"{cid}.png").write_bytes(data)
    return OUT_DIR / f"table_{stamp}.txt"


def _emit(message: str) -> None:
    try:
        print(message, flush=True)
    except Exception:
        pass  # pythonw without a console


def send_if_due(cfg: dict) -> int:
    """Scheduled-task entry point: deliver at most once per time slot.

    A claim is written before the report is built, so a retry from the task
    scheduler or the service thread cannot double-send; the claim expires
    after CLAIM_TTL so a crashed run can be retried."""
    now = datetime.now()
    today = now.date().isoformat()
    times = email_times(cfg)
    key = slot_key(now, times, (cfg.get("schedule") or {}).get("window_end"))
    if key is None:
        _emit(f"[skip] outside the send window ({', '.join(times)})")
        return 0
    state = read_state()
    if state.get("last_sent_slot") == key:
        _emit(f"[skip] slot {key} already sent at {state.get('last_sent_at', '?')}")
        return 0
    claim_at = float(state.get("claim_at") or 0)
    if state.get("claim_slot") == key and time.time() - claim_at < CLAIM_TTL:
        _emit(f"[skip] slot {key} is already in flight")
        return 0

    state.update(claim_date=today, claim_at=time.time(), claim_slot=key)
    write_state(state)
    last_exc = None
    for attempt in range(1, SEND_ATTEMPTS + 1):
        try:
            snap, subject, text, html, images = build_report(cfg)
            save_artifacts(snap, text, html, images)
            send_email(cfg, subject, text, html, images)
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            if attempt < SEND_ATTEMPTS:
                _emit(f"[retry {attempt}/{SEND_ATTEMPTS}] {exc}")
                time.sleep(SEND_RETRY_DELAY)
    if last_exc is not None:
        state = read_state()
        state.update(
            claim_date=None,
            claim_at=None,
            claim_slot=None,
            last_error=f"{datetime.now():%Y-%m-%d %H:%M:%S} {last_exc}",
        )
        write_state(state)
        _emit(f"[failed] {last_exc}")
        return 1

    state = read_state()
    state.update(
        claim_date=None,
        claim_at=None,
        claim_slot=None,
        last_sent_date=today,
        last_sent_slot=key,
        last_sent_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        last_sent_basis=int(snap["t"]),
        last_error=None,
    )
    write_state(state)
    _emit(f"[sent] {', '.join(cfg['smtp']['to'])} slot {key} basis T={snap['t']}")
    return 0


if __name__ == "__main__":
    import sys

    cfg = load_config()
    if "--if-due" in sys.argv:
        sys.exit(send_if_due(cfg))
    snap, subject, text, html, images = build_report(cfg)
    path = save_artifacts(snap, text, html, images)
    print(text)
    print(f"\n[saved] {path}")
    if "--send" in sys.argv:
        send_email(cfg, subject, text, html, images)
        print(f"[sent] {', '.join(cfg['smtp']['to'])}")
