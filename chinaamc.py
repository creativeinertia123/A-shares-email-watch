# -*- coding: utf-8 -*-
"""ChinaAMC (华夏基金) MCP client + market data for the Movers dashboard."""
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, time as dtime, timedelta

import requests

# 申万一级行业指数代码（801xxx.SI），中国基金 MCP index/quote 可直接取分钟线
SW_INDEX_CODES = {
    "801010.SI": "农林牧渔",
    "801030.SI": "基础化工",
    "801040.SI": "钢铁",
    "801050.SI": "有色金属",
    "801080.SI": "电子",
    "801110.SI": "家用电器",
    "801120.SI": "食品饮料",
    "801130.SI": "纺织服饰",
    "801140.SI": "轻工制造",
    "801150.SI": "医药生物",
    "801160.SI": "公用事业",
    "801170.SI": "交通运输",
    "801180.SI": "房地产",
    "801200.SI": "商贸零售",
    "801210.SI": "社会服务",
    "801230.SI": "综合",
    "801710.SI": "建筑材料",
    "801720.SI": "建筑装饰",
    "801730.SI": "电力设备",
    "801740.SI": "国防军工",
    "801750.SI": "计算机",
    "801760.SI": "传媒",
    "801770.SI": "通信",
    "801780.SI": "银行",
    "801790.SI": "非银金融",
    "801880.SI": "汽车",
    "801890.SI": "机械设备",
    "801950.SI": "煤炭",
    "801960.SI": "石油石化",
    "801970.SI": "环保",
    "801980.SI": "美容护理",
}

MARKET_TIP_EN = {
    "已收盘": "Closed",
    "交易中": "Trading",
    "盘前": "Pre-open",
    "集合竞价": "Auction",
    "休市": "Closed",
}


class ChinaAMCClient:
    """Minimal MCP Streamable-HTTP client for https://mcp.chinaamc.com/mcp."""

    def __init__(self, url, timeout=15.0):
        self.url = url
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        })
        self._id = 0

    def _post(self, payload):
        resp = self.session.post(self.url, json=payload, timeout=self.timeout)
        sid = resp.headers.get("mcp-session-id")
        if sid:
            self.session.headers["Mcp-Session-Id"] = sid
        return resp

    @staticmethod
    def _parse(resp):
        msgs = []
        ctype = resp.headers.get("content-type", "")
        if "text/event-stream" in ctype:
            text = resp.content.decode("utf-8", "replace").replace("\r\n", "\n")
            for block in text.split("\n\n"):
                data = [ln[5:].lstrip() for ln in block.split("\n") if ln.startswith("data:")]
                if data:
                    try:
                        msgs.append(json.loads("\n".join(data)))
                    except Exception:
                        pass
        else:
            try:
                msgs.append(resp.json())
            except Exception:
                pass
        return msgs

    def connect(self):
        self._id += 1
        resp = self._post({
            "jsonrpc": "2.0",
            "id": self._id,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "industry-dashboard", "version": "1.0"},
            },
        })
        resp.raise_for_status()
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return self

    def call_tool(self, name, arguments=None):
        self._id += 1
        req_id = self._id
        resp = self._post({
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        })
        resp.raise_for_status()
        for msg in self._parse(resp):
            if msg.get("id") != req_id:
                continue
            if msg.get("error"):
                raise RuntimeError(f"{name}: {msg['error'].get('message', msg['error'])}")
            result = msg.get("result", {})
            texts = [c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"]
            for text in texts:
                try:
                    return json.loads(text)
                except Exception:
                    continue
            if texts:
                return {"text": "\n".join(texts)}
            return result
        raise RuntimeError(f"ChinaAMC MCP returned no response for {name}")

    def close(self):
        try:
            self.session.close()
        except Exception:
            pass


def _num(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _cli_rows(payload) -> list:
    item = payload[0] if isinstance(payload, list) and payload else payload
    if not isinstance(item, dict):
        return []
    if item.get("status") == "error" or item.get("error"):
        err = item.get("error") or {}
        raise RuntimeError(err.get("message") or str(err))
    data = item.get("data") or []
    if data and isinstance(data[0], dict):
        return data[0].get("rows", [])
    return []


def _quote_data(payload) -> dict:
    item = payload[0] if isinstance(payload, list) and payload else payload
    if isinstance(item, dict) and isinstance(item.get("data"), dict):
        return item["data"]
    return {}


def _minute_window(trade_date: str):
    """Return (trade_date YYYY-MM-DD, start HH:MM, end HH:MM) for a <=3min window."""
    now = datetime.now()
    ymd = f"{trade_date[:4]}-{trade_date[4:6]}-{trade_date[6:8]}"
    if ymd != now.strftime("%Y-%m-%d"):
        return ymd, "14:57", "15:00"
    t = now.time()
    if dtime(11, 30) < t < dtime(13, 0):
        end = dtime(11, 30)
        session_start = dtime(9, 30)
    elif t > dtime(15, 0):
        end = dtime(15, 0)
        session_start = dtime(13, 0)
    elif t < dtime(9, 30):
        end = dtime(15, 0)
        session_start = dtime(13, 0)
    elif t < dtime(13, 0):
        end = t.replace(second=0, microsecond=0)
        session_start = dtime(9, 30)
    else:
        end = t.replace(second=0, microsecond=0)
        session_start = dtime(13, 0)
    end_min = end.hour * 60 + end.minute
    start_min = max(session_start.hour * 60 + session_start.minute, end_min - 3)
    start = dtime(start_min // 60, start_min % 60)
    return ymd, start.strftime("%H:%M"), end.strftime("%H:%M")


def _fetch_indices(client, cfg):
    out = []
    errors = []
    for item in cfg.get("indices", []):
        code = item.get("code")
        if not code:
            continue
        try:
            d = _quote_data(client.call_tool("security_quote", {"security_code": code}))
            if not d:
                raise RuntimeError("empty quote")
            tip = d.get("marketTip") or ""
            out.append({
                "code": code,
                "label": item.get("label") or d.get("securityName") or code,
                "name_cn": d.get("securityName") or item.get("label") or code,
                "price": _num(d.get("price")),
                "change_pct": _num(d.get("changePercent")),
                "up": _num(d.get("up")),
                "down": _num(d.get("down")),
                "flat": _num(d.get("equality")),
                "amount": _num(d.get("amount")),
                "net_inflow": _num(d.get("netCapitalFlow")),
                "market_tip": MARKET_TIP_EN.get(tip, tip),
                "market_type": d.get("marketType"),
                "trading_time": d.get("tradingTime"),
            })
        except Exception as exc:
            errors.append(f"{code}: {exc}")
    return out, errors


def _fetch_industries(client):
    codes = list(SW_INDEX_CODES)
    rows = _cli_rows(client.call_tool("data_cli_external", {
        "entity": "index",
        "action": "quote",
        "params": {"index_codes": codes, "freq": "daily", "limit": 1},
    }))
    latest = {}
    for row in rows:
        code = row.get("index_code")
        if not code:
            continue
        prev = latest.get(code)
        if prev is None or str(row.get("trade_date")) >= str(prev.get("trade_date")):
            latest[code] = row
    if not latest:
        return [], None, None, "daily", None
    latest_date = max(str(r.get("trade_date")) for r in latest.values())
    minute = {}
    minute_date = None
    for source_date in [datetime.now().strftime("%Y%m%d"), latest_date]:
        ymd, start, end = _minute_window(source_date)
        try:
            min_rows = _cli_rows(client.call_tool("data_cli_external", {
                "entity": "index",
                "action": "quote",
                "params": {
                    "index_codes": codes,
                    "freq": "minute",
                    "trade_date": ymd,
                    "start_time": start,
                    "end_time": end,
                    "limit": 10,
                },
            }))
        except Exception:
            min_rows = []
        if min_rows:
            for row in min_rows:
                code = row.get("index_code")
                if not code:
                    continue
                prev = minute.get(code)
                if prev is None or str(row.get("trade_time")) >= str(prev.get("trade_time")):
                    minute[code] = row
                    minute_date = str(row.get("trade_date") or ymd.replace("-", ""))
            break
    out = []
    for code, name_cn in SW_INDEX_CODES.items():
        if code in minute:
            row = minute[code]
            basis = "intraday"
        elif code in latest:
            row = latest[code]
            basis = "daily"
        else:
            continue
        close = _num(row.get("close"))
        pre_close = _num(row.get("pre_close"))
        if close is not None and pre_close:
            pct_chg = (close / pre_close - 1) * 100
        else:
            pct_chg = _num(row.get("pct_chg"))
        out.append({
            "code": code,
            "sector": name_cn,
            "close": close,
            "pct_chg": pct_chg,
            "trade_date": str(row.get("trade_date") or ""),
            "time": str(row.get("trade_time") or "") if basis == "intraday" else "",
            "basis": basis,
        })
    out.sort(key=lambda r: (r["pct_chg"] is None, -(r["pct_chg"] or 0)))
    basis = "intraday" if minute else "daily"
    bar_time = max((r["time"] for r in out if r["time"]), default="")
    return out, minute_date or latest_date, bar_time, basis, None


def _fetch_daily_chunk(url, timeout, codes, start, end):
    client = ChinaAMCClient(url, timeout=timeout).connect()
    try:
        payload = client.call_tool("data_cli_external", {
            "entity": "index",
            "action": "quote",
            "params": {
                "index_codes": codes,
                "freq": "daily",
                "start_dt": start.isoformat(),
                "end_dt": end.isoformat(),
                "limit": 1000,
            },
        })
        return _cli_rows(payload)
    finally:
        client.close()


def fetch_history(cfg: dict) -> dict:
    """Fetch daily closes + market-cap/PE/PB for the 31 SW L1 indices via MCP."""
    hx = cfg.get("huaxia_mcp") or {}
    result = {
        "source": "ChinaAMC MCP",
        "rows": [],
        "period": None,
        "error": None,
    }
    if not hx.get("enabled", True):
        result["error"] = "disabled"
        return result
    url = hx.get("url") or "https://mcp.chinaamc.com/mcp"
    timeout = float(hx.get("timeout", 15))
    days = int(hx.get("history_days", 780))
    end = date.today()
    start = end - timedelta(days=days)
    result["period"] = f"{start.isoformat()}..{end.isoformat()}"
    codes = list(SW_INDEX_CODES)
    chunks = [codes[i:i + 6] for i in range(0, len(codes), 6)]
    rows, errors = [], []
    with ThreadPoolExecutor(max_workers=min(6, len(chunks))) as pool:
        futures = {pool.submit(_fetch_daily_chunk, url, timeout, ch, start, end): ch for ch in chunks}
        for fut in as_completed(futures):
            try:
                rows.extend(fut.result())
            except Exception as exc:
                errors.append(f"{futures[fut][0]}+: {exc}")
    rows.sort(key=lambda r: (str(r.get("trade_date")), str(r.get("index_code"))))
    result["rows"] = rows
    if not rows:
        result["error"] = "; ".join(errors) or "no daily rows"
    elif errors:
        result["partial_error"] = "; ".join(errors)
    return result


def fetch_intraday(cfg: dict) -> dict:
    """Fetch intraday snapshot from ChinaAMC MCP; never raises."""
    hx = cfg.get("huaxia_mcp") or {}
    result = {
        "source": "ChinaAMC MCP",
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "indices": [],
        "industries": [],
        "as_of": None,
        "industry_date": None,
        "industry_time": None,
        "industry_basis": None,
        "error": None,
    }
    if not hx.get("enabled", True):
        result["error"] = "disabled"
        return result
    url = hx.get("url") or "https://mcp.chinaamc.com/mcp"
    timeout = float(hx.get("timeout", 15))
    budget = float(hx.get("budget_sec", 30))
    deadline = time.time() + budget
    client = ChinaAMCClient(url, timeout=timeout)
    errors = []
    try:
        client.connect()
        indices, idx_errors = _fetch_indices(client, hx)
        result["indices"] = indices
        errors.extend(idx_errors)
        if hx.get("industry_quotes", True) and time.time() < deadline:
            try:
                inds, latest_date, bar_time, basis, _ = _fetch_industries(client)
                result["industries"] = inds
                result["industry_date"] = latest_date
                result["industry_time"] = bar_time
                result["industry_basis"] = basis
            except Exception as exc:
                errors.append(f"industries: {exc}")
        elif time.time() >= deadline:
            errors.append("budget exceeded")
        times = [i.get("trading_time") for i in result["indices"] if i.get("trading_time")]
        result["as_of"] = max(times) if times else None
        if not result["indices"] and not result["industries"]:
            result["error"] = "; ".join(errors) or "no data"
        elif errors:
            result["partial_error"] = "; ".join(errors)
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        client.close()
    return result
