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

# 申万二级行业指数（124 个在市），code -> (二级行业名, 所属申万一级行业)
SW_L2_CODES = {
    "801012.SI": ("农产品加工", "农林牧渔"),
    "801014.SI": ("饲料", "农林牧渔"),
    "801015.SI": ("渔业", "农林牧渔"),
    "801016.SI": ("种植业", "农林牧渔"),
    "801017.SI": ("养殖业", "农林牧渔"),
    "801018.SI": ("动物保健Ⅱ", "农林牧渔"),
    "801032.SI": ("化学纤维", "基础化工"),
    "801033.SI": ("化学原料", "基础化工"),
    "801034.SI": ("化学制品", "基础化工"),
    "801036.SI": ("塑料", "基础化工"),
    "801037.SI": ("橡胶", "基础化工"),
    "801038.SI": ("农化制品", "基础化工"),
    "801039.SI": ("非金属材料Ⅱ", "基础化工"),
    "801043.SI": ("冶钢原料", "钢铁"),
    "801044.SI": ("普钢", "钢铁"),
    "801045.SI": ("特钢Ⅱ", "钢铁"),
    "801051.SI": ("金属新材料", "有色金属"),
    "801053.SI": ("贵金属", "有色金属"),
    "801054.SI": ("小金属", "有色金属"),
    "801055.SI": ("工业金属", "有色金属"),
    "801056.SI": ("能源金属", "有色金属"),
    "801072.SI": ("通用设备", "机械设备"),
    "801074.SI": ("专用设备", "机械设备"),
    "801076.SI": ("轨交设备Ⅱ", "机械设备"),
    "801077.SI": ("工程机械", "机械设备"),
    "801078.SI": ("自动化设备", "机械设备"),
    "801081.SI": ("半导体", "电子"),
    "801082.SI": ("其他电子Ⅱ", "电子"),
    "801083.SI": ("元件", "电子"),
    "801084.SI": ("光学光电子", "电子"),
    "801085.SI": ("消费电子", "电子"),
    "801086.SI": ("电子化学品Ⅱ", "电子"),
    "801092.SI": ("汽车服务", "汽车"),
    "801093.SI": ("汽车零部件", "汽车"),
    "801095.SI": ("乘用车", "汽车"),
    "801096.SI": ("商用车", "汽车"),
    "801101.SI": ("计算机设备", "计算机"),
    "801102.SI": ("通信设备", "通信"),
    "801103.SI": ("IT服务Ⅱ", "计算机"),
    "801104.SI": ("软件开发", "计算机"),
    "801111.SI": ("白色家电", "家用电器"),
    "801112.SI": ("黑色家电", "家用电器"),
    "801113.SI": ("小家电", "家用电器"),
    "801114.SI": ("厨卫电器", "家用电器"),
    "801115.SI": ("照明设备Ⅱ", "家用电器"),
    "801116.SI": ("家电零部件Ⅱ", "家用电器"),
    "801124.SI": ("食品加工", "食品饮料"),
    "801125.SI": ("白酒Ⅱ", "食品饮料"),
    "801126.SI": ("非白酒", "食品饮料"),
    "801127.SI": ("饮料乳品", "食品饮料"),
    "801128.SI": ("休闲食品", "食品饮料"),
    "801129.SI": ("调味发酵品Ⅱ", "食品饮料"),
    "801131.SI": ("纺织制造", "纺织服饰"),
    "801132.SI": ("服装家纺", "纺织服饰"),
    "801133.SI": ("饰品", "纺织服饰"),
    "801141.SI": ("包装印刷", "轻工制造"),
    "801142.SI": ("家居用品", "轻工制造"),
    "801143.SI": ("造纸", "轻工制造"),
    "801145.SI": ("文娱用品", "轻工制造"),
    "801151.SI": ("化学制药", "医药生物"),
    "801152.SI": ("生物制品", "医药生物"),
    "801153.SI": ("医疗器械", "医药生物"),
    "801154.SI": ("医药商业", "医药生物"),
    "801155.SI": ("中药Ⅱ", "医药生物"),
    "801156.SI": ("医疗服务", "医药生物"),
    "801161.SI": ("电力", "公用事业"),
    "801163.SI": ("燃气Ⅱ", "公用事业"),
    "801178.SI": ("物流", "交通运输"),
    "801179.SI": ("铁路公路", "交通运输"),
    "801181.SI": ("房地产开发", "房地产"),
    "801183.SI": ("房地产服务", "房地产"),
    "801191.SI": ("多元金融", "非银金融"),
    "801193.SI": ("证券Ⅱ", "非银金融"),
    "801194.SI": ("保险Ⅱ", "非银金融"),
    "801202.SI": ("贸易Ⅱ", "商贸零售"),
    "801203.SI": ("一般零售", "商贸零售"),
    "801204.SI": ("专业连锁Ⅱ", "商贸零售"),
    "801206.SI": ("互联网电商", "商贸零售"),
    "801218.SI": ("专业服务", "社会服务"),
    "801219.SI": ("酒店餐饮", "社会服务"),
    "801223.SI": ("通信服务", "通信"),
    "801231.SI": ("综合Ⅱ", "综合"),
    "801711.SI": ("水泥", "建筑材料"),
    "801712.SI": ("玻璃玻纤", "建筑材料"),
    "801713.SI": ("装修建材", "建筑材料"),
    "801721.SI": ("房屋建设Ⅱ", "建筑装饰"),
    "801722.SI": ("装修装饰Ⅱ", "建筑装饰"),
    "801723.SI": ("基础建设", "建筑装饰"),
    "801724.SI": ("专业工程", "建筑装饰"),
    "801726.SI": ("工程咨询服务Ⅱ", "建筑装饰"),
    "801731.SI": ("电机Ⅱ", "电力设备"),
    "801733.SI": ("其他电源设备Ⅱ", "电力设备"),
    "801735.SI": ("光伏设备", "电力设备"),
    "801736.SI": ("风电设备", "电力设备"),
    "801737.SI": ("电池", "电力设备"),
    "801738.SI": ("电网设备", "电力设备"),
    "801741.SI": ("航天装备Ⅱ", "国防军工"),
    "801742.SI": ("航空装备Ⅱ", "国防军工"),
    "801743.SI": ("地面兵装Ⅱ", "国防军工"),
    "801744.SI": ("航海装备Ⅱ", "国防军工"),
    "801745.SI": ("军工电子Ⅱ", "国防军工"),
    "801764.SI": ("游戏Ⅱ", "传媒"),
    "801765.SI": ("广告营销", "传媒"),
    "801766.SI": ("影视院线", "传媒"),
    "801767.SI": ("数字媒体", "传媒"),
    "801769.SI": ("出版", "传媒"),
    "801782.SI": ("国有大型银行Ⅱ", "银行"),
    "801783.SI": ("股份制银行Ⅱ", "银行"),
    "801784.SI": ("城商行Ⅱ", "银行"),
    "801785.SI": ("农商行Ⅱ", "银行"),
    "801881.SI": ("摩托车及其他", "汽车"),
    "801951.SI": ("煤炭开采", "煤炭"),
    "801952.SI": ("焦炭Ⅱ", "煤炭"),
    "801962.SI": ("油服工程", "石油石化"),
    "801963.SI": ("炼化及贸易", "石油石化"),
    "801971.SI": ("环境治理", "环保"),
    "801972.SI": ("环保设备Ⅱ", "环保"),
    "801981.SI": ("个护用品", "美容护理"),
    "801982.SI": ("化妆品", "美容护理"),
    "801991.SI": ("航空机场", "交通运输"),
    "801992.SI": ("航运港口", "交通运输"),
    "801993.SI": ("旅游及景区", "社会服务"),
    "801994.SI": ("教育", "社会服务"),
    "801995.SI": ("电视广播Ⅱ", "传媒"),
}

UNIVERSE_LABEL = {"sw_l1": "SW L1", "sw_l2": "SW L2"}


def universe_codes(universe: str = "sw_l1") -> dict:
    """Map index code -> (sector name, parent L1 sector) for the requested universe."""
    if str(universe or "").lower() in ("sw_l2", "l2"):
        return dict(SW_L2_CODES)
    return {code: (name, name) for code, name in SW_INDEX_CODES.items()}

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


def _industry_rows(codes_map, minute, latest):
    out = []
    for code, info in codes_map.items():
        name_cn = info[0] if isinstance(info, tuple) else info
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
    return out


def _fetch_industries(client, universe="sw_l2"):
    """SW L1 display quotes plus the model universe (SW L2) quotes in one pass."""
    display = {code: (name, name) for code, name in SW_INDEX_CODES.items()}
    model = universe_codes(universe)
    codes = list(dict.fromkeys(list(display) + list(model)))
    rows = _cli_rows(client.call_tool("data_cli_external", {
        "entity": "index",
        "action": "quote",
        "params": {"index_codes": codes, "freq": "daily", "limit": 5},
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
        return [], [], None, None, "daily", None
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
    out = _industry_rows(display, minute, latest)
    model_out = _industry_rows(model, minute, latest)
    basis = "intraday" if minute else "daily"
    bar_time = max((r["time"] for r in out + model_out if r["time"]), default="")
    return out, model_out, minute_date or latest_date, bar_time, basis, None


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


def _history_codes(cfg: dict) -> list:
    """SW L1 codes for the tables plus the model universe (SW L2 by default)."""
    hx = cfg.get("huaxia_mcp") or {}
    codes = list(SW_INDEX_CODES)
    for code in universe_codes(hx.get("universe") or "sw_l2"):
        if code not in codes:
            codes.append(code)
    return codes


def fetch_history(cfg: dict) -> dict:
    """Fetch daily closes + market-cap/PE/PB for SW L1 display and model-universe indices."""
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
    codes = _history_codes(cfg)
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
        "model_industries": [],
        "model_universe": None,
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
                universe = hx.get("universe") or "sw_l2"
                inds, model_inds, latest_date, bar_time, basis, _ = _fetch_industries(client, universe)
                result["industries"] = inds
                result["model_industries"] = model_inds
                result["model_universe"] = str(universe).lower()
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
