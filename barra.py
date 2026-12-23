# -*- coding: utf-8 -*-
"""A-share Barra-style structural risk model over the SW industry indices.

Cross-section: the 124 SW L2 industries (or the 31 SW L1 industries).
Style factors: SIZE, VALUE, MOMENTUM, SHORT_REV, VOLATILITY, BETA, LIQUIDITY.
Industry factors: six macro chains (financials, cyclicals, manufacturing,
consumer, technology, utilities).  Estimation uses the cross-sectional WLS,
EWMA covariance and Euler risk-attribution routines from skill-risk-model.
Flash attribution re-runs the cross-sectional WLS on the latest quote bar
against the prior-close exposure matrix.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from chinaamc import UNIVERSE_LABEL, universe_codes

SKILL_DIR = Path.home() / ".agents" / "skills" / "skill-risk-model" / "scripts"
if SKILL_DIR.exists() and str(SKILL_DIR) not in sys.path:
    sys.path.append(str(SKILL_DIR))

from cross_section_reg import _wls
from exposures import compute_exposures, industry_dummies
from factor_cov import factor_covariance, specific_risk
from risk_attribution import decompose_risk

SW_CHAIN = {
    "银行": "FIN", "非银金融": "FIN", "房地产": "FIN",
    "煤炭": "CYC", "石油石化": "CYC", "有色金属": "CYC", "钢铁": "CYC",
    "基础化工": "CYC", "建筑材料": "CYC",
    "电力设备": "MFG", "机械设备": "MFG", "国防军工": "MFG", "汽车": "MFG",
    "建筑装饰": "MFG",
    "食品饮料": "CONS", "家用电器": "CONS", "纺织服饰": "CONS", "商贸零售": "CONS",
    "社会服务": "CONS", "美容护理": "CONS", "农林牧渔": "CONS", "轻工制造": "CONS",
    "医药生物": "CONS",
    "电子": "TECH", "计算机": "TECH", "通信": "TECH", "传媒": "TECH",
    "公用事业": "UTIL", "交通运输": "UTIL", "环保": "UTIL", "综合": "UTIL",
}

GROUP_LABEL = {
    "IND_FIN": "金融地产", "IND_CYC": "周期资源", "IND_MFG": "中游制造",
    "IND_CONS": "大消费", "IND_TECH": "科技", "IND_UTIL": "公用事业",
}
STYLE = ["SIZE", "VALUE", "MOMENTUM", "SHORT_REV", "VOLATILITY", "BETA", "LIQUIDITY"]
FACTOR_LABEL = {
    "SIZE": "规模", "VALUE": "价值(BP)", "MOMENTUM": "动量", "SHORT_REV": "短期反转",
    "VOLATILITY": "波动率", "BETA": "Beta", "LIQUIDITY": "流动性", **GROUP_LABEL,
}
FACTOR_LABEL_EN = {
    "SIZE": "Size", "VALUE": "Value (BP)", "MOMENTUM": "Momentum", "SHORT_REV": "Short rev",
    "VOLATILITY": "Volatility", "BETA": "Beta", "LIQUIDITY": "Liquidity",
    "IND_FIN": "Financials", "IND_CYC": "Cyclicals", "IND_MFG": "Manufacturing",
    "IND_CONS": "Consumer", "IND_TECH": "Technology", "IND_UTIL": "Utilities",
}
FACTOR_NOTES = {
    "SIZE": "ln(total market cap); high exposure = larger-cap sector. Factor return is the large-cap vs small-cap spread.",
    "VALUE": "Book-to-price (1/PB); high exposure = cheaper sector. Factor return is the cheap vs expensive spread.",
    "MOMENTUM": "Trailing 12-1 month cumulative return (t-252 to t-21); high exposure = prior winner.",
    "SHORT_REV": "Trailing 21-day return; high exposure = recent winner, which tends to give back (reversal).",
    "VOLATILITY": "Trailing 60-day annualised return volatility; high exposure = more volatile sector.",
    "BETA": "120-day rolling beta to the cap-weighted market; high exposure = more market-sensitive sector.",
    "LIQUIDITY": "20-day mean turnover (amount / float market cap); high exposure = more liquid sector.",
    "IND_FIN": "Industry-chain dummy: banks, non-bank financials and real estate (金融地产).",
    "IND_CYC": "Industry-chain dummy: coal, oil & petrochemicals, nonferrous metals, steel, basic chemicals, building materials (周期资源).",
    "IND_MFG": "Industry-chain dummy: power equipment, machinery, defense, automobiles, construction decoration (中游制造).",
    "IND_CONS": "Industry-chain dummy: food & beverage, home appliances, textiles, retail, consumer services, beauty care, agriculture, light manufacturing, health care (大消费).",
    "IND_TECH": "Industry-chain dummy: electronics, computers, telecommunications, media (科技).",
    "IND_UTIL": "Industry-chain dummy: utilities, transportation, environmental services, conglomerates (公用事业).",
}


def _num(v):
    try:
        x = float(v)
        return x if np.isfinite(x) else np.nan
    except (TypeError, ValueError):
        return np.nan


def universe_table(universe="sw_l1"):
    """code -> (sector name, chain code) for the requested industry universe."""
    out = {}
    for code, (name, l1) in universe_codes(universe).items():
        out[code] = (name, SW_CHAIN.get(l1, "OTHER"))
    return out


def build_panels(rows, universe="sw_l1"):
    """rows from chinaamc.fetch_history -> aligned close / cap / pb / turnover."""
    table = universe_table(universe)
    close, cap, pb, turnover, chain = {}, {}, {}, {}, {}
    for r in rows:
        info = table.get(str(r.get("index_code") or ""))
        if not info:
            continue
        sector, ch = info
        chain[sector] = ch
        ts = pd.Timestamp(str(r.get("trade_date")))
        c = _num(r.get("close"))
        if not np.isfinite(c) or c <= 0:
            continue
        close.setdefault(sector, {})[ts] = c
        mcap = _num(r.get("total_market_cap"))
        if not np.isfinite(mcap):
            mcap = _num(r.get("float_market_cap"))
        cap.setdefault(sector, {})[ts] = mcap
        pb.setdefault(sector, {})[ts] = _num(r.get("pb"))
        fmc = _num(r.get("float_market_cap"))
        amount = _num(r.get("amount"))
        turnover.setdefault(sector, {})[ts] = (amount / fmc) if (fmc and np.isfinite(amount)) else np.nan

    close = pd.DataFrame(close).sort_index().dropna(axis=0, how="all")
    close = close.loc[:, close.notna().sum() > 0]
    cap = pd.DataFrame(cap).reindex(index=close.index, columns=close.columns)
    pb = pd.DataFrame(pb).reindex(index=close.index, columns=close.columns)
    turnover = pd.DataFrame(turnover).reindex(index=close.index, columns=close.columns)
    return {
        "close": close,
        "returns": close.pct_change().iloc[1:],
        "market_cap": cap,
        "bp": 1.0 / pb.where(pb > 0),
        "liquidity": turnover.rolling(20, min_periods=5).mean(),
        "chain": chain,
    }


def _trim_incomplete(panels):
    """Drop trailing dates whose valuation fields are not yet published (today's live bar)."""
    bp = panels["bp"]
    cap = panels["market_cap"]
    if bp.empty:
        return panels
    complete = bp.notna().any(axis=1) & cap.notna().any(axis=1)
    if not complete.any() or complete.iloc[-1]:
        return panels
    idx = panels["close"].index[complete.to_numpy()]
    close = panels["close"].loc[idx]
    return {
        "close": close,
        "returns": close.pct_change().iloc[1:],
        "market_cap": panels["market_cap"].loc[idx],
        "bp": bp.loc[idx],
        "liquidity": panels["liquidity"].loc[idx],
        "chain": panels["chain"],
    }


def _exposures_at(panels, asof):
    """Style + industry-chain exposure matrix as of one close date."""
    returns = panels["returns"]
    cap = panels["market_cap"]
    symbols = list(returns.columns)
    chain = panels.get("chain") or {}
    industry = pd.Series([chain.get(s, "OTHER") for s in symbols], index=symbols)
    ind_dum = industry_dummies(industry, symbols)
    extra = {"VALUE": panels["bp"].loc[asof], "LIQUIDITY": panels["liquidity"].loc[asof]}
    styles = compute_exposures(returns, cap, asof=asof, extra_exposures=extra)
    styles = styles.reindex(symbols)
    return pd.concat([styles, ind_dum], axis=1).dropna(how="any")


def _estimate_factor_returns(panels, min_history=130):
    """Roll the cross-sectional WLS forward, injecting VALUE and LIQUIDITY."""
    returns = panels["returns"]
    cap = panels["market_cap"]
    fac_rows, spec_rows, dates_used = [], [], []
    last_exposures = None
    for t in range(min_history, len(returns.index) - 1):
        asof = returns.index[t]
        try:
            X = _exposures_at(panels, asof)
        except ValueError:
            continue
        if X.shape[0] < X.shape[1] + 2:
            continue
        fwd = returns.iloc[t + 1].reindex(X.index)
        c = cap.loc[:asof].iloc[-1].reindex(X.index).fillna(0.0)
        valid = fwd.notna() & (c > 0)
        if valid.sum() < X.shape[1] + 2:
            continue
        beta, resid = _wls(
            fwd[valid].to_numpy(float),
            X[valid].to_numpy(float),
            np.sqrt(c[valid].to_numpy(float)),
        )
        fac_rows.append(pd.Series(beta, index=X.columns, name=asof))
        spec_rows.append(pd.Series(resid, index=X.index[valid], name=asof))
        dates_used.append(asof)
        last_exposures = X
    return {
        "factor_returns": pd.DataFrame(fac_rows),
        "specific_returns": pd.DataFrame(spec_rows),
        "last_exposures": last_exposures,
        "n_periods": len(dates_used),
    }


def _clean_float(v, nd=6):
    try:
        x = float(v)
        if not np.isfinite(x):
            return None
        return round(x, nd)
    except (TypeError, ValueError):
        return None


def _flash_attribution(panels, table, weights, flash):
    """One-shot WLS of the latest quote-bar returns on the prior-close exposures."""
    raw = flash.get("returns") or {}
    y = pd.Series(
        {table[c][0]: v for c, v in raw.items() if c in table and v is not None},
        dtype=float,
    )
    returns = panels["returns"]
    if y.empty or returns.empty:
        return {"error": "no intraday returns for the model universe"}
    last_close = returns.index[-1]
    flash_date = pd.Timestamp(flash["date"]) if flash.get("date") else None
    asof = last_close if (flash_date is None or flash_date > last_close) else returns.index[max(len(returns.index) - 2, 0)]
    try:
        X = _exposures_at(panels, asof)
    except ValueError:
        return {"error": f"exposures unavailable at {asof.date()}"}
    cap = panels["market_cap"].loc[asof].reindex(X.index)
    sub = X.index.intersection(y.index)
    ok = cap.reindex(sub).notna() & (cap.reindex(sub) > 0) & y.reindex(sub).notna()
    sub = sub[ok]
    if len(sub) < X.shape[1] + 2:
        return {"error": f"only {len(sub)} industries with returns and exposures"}
    Xs = X.loc[sub]
    ys = y.reindex(sub)
    c = cap.reindex(sub).astype(float)
    beta, resid = _wls(ys.to_numpy(float), Xs.to_numpy(float), np.sqrt(c.to_numpy(float)))
    f = pd.Series(beta, index=X.columns)
    resid = pd.Series(resid, index=sub)
    w = weights.reindex(sub).fillna(0.0)
    if w.sum() <= 0:
        w = c.copy()
    w = w / w.sum()
    exposure = pd.Series((Xs.mul(w, axis=0)).sum(axis=0), index=X.columns)
    contrib = exposure * f
    total = float((ys * w).sum())
    specific = float((resid * w).sum())

    def share(v):
        return None if abs(total) < 1e-12 else float(v) / total

    return {
        "date": flash.get("date"),
        "time": flash.get("time") or "",
        "basis": flash.get("basis") or "",
        "asof": asof.strftime("%Y-%m-%d"),
        "industries": int(len(sub)),
        "universe": int(len(y)),
        "total_return": _clean_float(total),
        "factor_return": {k: _clean_float(f[k]) for k in f.index},
        "exposure": {k: _clean_float(exposure[k], 4) for k in f.index},
        "contribution": {k: _clean_float(contrib[k]) for k in f.index},
        "share": {k: _clean_float(share(contrib[k]), 4) for k in f.index},
        "factor_total": _clean_float(contrib.sum()),
        "specific_return": _clean_float(specific),
        "specific_share": _clean_float(share(specific), 4),
        "error": None,
    }


def build_risk_model(rows, lookbacks, weights=None, universe="sw_l1", flash=None):
    """Return a JSON-ready risk-model payload for every lookback window."""
    panels = _trim_incomplete(build_panels(rows, universe))
    if panels["close"].shape[1] < 20:
        raise ValueError("not enough industries for a cross-section")
    est = _estimate_factor_returns(panels)
    fr = est["factor_returns"]
    sr = est["specific_returns"]
    exposures = est["last_exposures"]
    if fr.empty or exposures is None:
        raise ValueError("factor return estimation produced no periods")
    if weights is None:
        last_cap = panels["market_cap"].iloc[-1].reindex(exposures.index).fillna(0.0)
        if last_cap.sum() > 0:
            weights = last_cap / last_cap.sum()
        else:
            weights = pd.Series(1.0 / len(exposures.index), index=exposures.index)
    else:
        weights = weights.reindex(exposures.index).fillna(0.0)

    out = {
        "source": "ChinaAMC MCP + skill-risk-model",
        "periods": int(est["n_periods"]),
        "symbols": int(len(panels["close"].columns)),
        "universe": str(universe).lower(),
        "universe_label": UNIVERSE_LABEL.get(str(universe).lower(), str(universe).upper()),
        "factors": list(fr.columns),
        "style_factors": [f for f in fr.columns if f in STYLE],
        "industry_factors": [f for f in fr.columns if f.startswith("IND_")],
        "factor_label": FACTOR_LABEL,
        "factor_label_en": FACTOR_LABEL_EN,
        "factor_notes": FACTOR_NOTES,
        "lookbacks": {},
        "error": None,
    }

    if flash:
        try:
            out["flash"] = _flash_attribution(
                panels, universe_table(universe), weights, flash
            )
        except Exception as exc:
            out["flash"] = {"error": f"{type(exc).__name__}: {exc}"}
    for lb in lookbacks:
        lb = int(lb)
        n = min(lb, len(fr))
        f = fr.iloc[-n:]
        s = sr.iloc[-n:]
        F = factor_covariance(f)
        D = specific_risk(s)
        attr = decompose_risk(weights, exposures, F, D)
        cum = (1.0 + f).cumprod() - 1.0
        cum.loc[f.index.min() - pd.Timedelta(days=1)] = 0.0
        cum = cum.sort_index()
        tbl = attr["factor_table"]
        out["lookbacks"][str(lb)] = {
            "days": int(n),
            "dates": [d.strftime("%Y-%m-%d") for d in cum.index],
            "cum": {c: [_clean_float(v, 5) for v in cum[c]] for c in cum.columns},
            "vol_annual": {c: _clean_float(np.sqrt(F.loc[c, c]), 6) for c in F.columns},
            "ret_annual": {c: _clean_float(f[c].mean() * 252, 6) for c in f.columns},
            "total_vol_annual": _clean_float(attr["total_vol_annual"], 6),
            "pct_factor_risk": _clean_float(attr["pct_factor_risk"], 4),
            "pct_specific_risk": _clean_float(attr["pct_specific_risk"], 4),
            "factor_table": {
                k: {
                    "exposure": _clean_float(r["exposure"], 4),
                    "pct_of_total_var": _clean_float(r["pct_of_total_var"], 4),
                }
                for k, r in tbl.iterrows()
            },
        }
    return out
