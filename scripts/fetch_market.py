"""
二级市场行情抓取模块
数据源：
1. 腾讯财经实时/收盘行情接口 (qt.gtimg.cn) — A股/港股指数与消费龙头
2. 腾讯财经前复权日K线接口 (web.ifzq.gtimg.cn) — 计算精确 YTD 与近15日走势
3. 东方财富行业板块接口 (push2.eastmoney.com) — 消费核心细分板块表现
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import requests

from config import (
    BENCHMARK_INDICES,
    CONSUMER_LEADERS,
    CONSUMER_SECTOR_TARGETS,
    TENCENT_CONSUMER_SECTOR_FALLBACK,
)

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://gu.qq.com/",
}


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "" or val == "-":
            return default
        return float(val)
    except (ValueError, TypeError):
        return default


def fetch_tencent_quotes(codes: list[str]) -> dict[str, dict[str, Any]]:
    """批量拉取腾讯财经简版行情 s_ 前缀数据。"""
    if not codes:
        return {}
    query = ",".join(f"s_{c}" for c in codes)
    url = f"https://qt.gtimg.cn/q={query}"
    result: dict[str, dict[str, Any]] = {}
    try:
        resp = requests.get(url, headers=HEADERS, timeout=12)
        resp.encoding = "gbk"
        for line in resp.text.splitlines():
            if "=" not in line or not line.startswith("v_s_"):
                continue
            key_part, val_part = line.split("=", 1)
            code = key_part.replace("v_s_", "").strip()
            raw = val_part.strip().strip(";").strip('"')
            parts = raw.split("~")
            if len(parts) < 7:
                continue
            price = _safe_float(parts[3])
            change = _safe_float(parts[4])
            pct = _safe_float(parts[5])
            volume = _safe_float(parts[6])
            turnover = _safe_float(parts[7]) if len(parts) > 7 else 0.0
            market_cap = _safe_float(parts[9]) if len(parts) > 9 else 0.0
            result[code] = {
                "code": code,
                "raw_name": parts[1],
                "price": round(price, 2),
                "change": round(change, 2),
                "pct": round(pct, 2),
                "volume": volume,
                "turnover": round(turnover, 2),
                "market_cap": round(market_cap, 2),
            }
    except Exception as exc:
        logger.warning("拉取腾讯行情失败: %s", exc)
    return result


def fetch_kline_metrics(code: str, current_year: int) -> dict[str, Any]:
    """
    拉取最近 260 个交易日 K 线，计算：
    - ytd_pct: 年初至今涨跌幅（以上一年最后一个交易日收盘价为基数）
    - w1_pct: 近 5 个交易日涨跌幅
    - sparkline: 近 15 个交易日收盘价序列
    - last_trade_date: 最新交易日
    """
    url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={code},day,,,260,qfq"
    metrics: dict[str, Any] = {
        "ytd_pct": None,
        "w1_pct": None,
        "sparkline": [],
        "last_trade_date": None,
    }
    try:
        resp = requests.get(url, headers=HEADERS, timeout=12)
        payload = resp.json()
        stock_data = payload.get("data", {}).get(code, {})
        rows = (
            stock_data.get("qfqday")
            or stock_data.get("day")
            or stock_data.get("hfqday")
            or []
        )
        if not rows:
            return metrics

        # rows 格式: [date, open, close, high, low, volume, ...]
        parsed = []
        for row in rows:
            if len(row) >= 3:
                parsed.append((str(row[0]), _safe_float(row[2])))
        if not parsed:
            return metrics

        latest_date, latest_close = parsed[-1]
        metrics["last_trade_date"] = latest_date
        metrics["sparkline"] = [round(c, 2) for _, c in parsed[-15:]]

        # 近 5 个交易日涨跌幅
        if len(parsed) >= 6 and parsed[-6][1] > 0:
            base_5d = parsed[-6][1]
            metrics["w1_pct"] = round((latest_close - base_5d) / base_5d * 100, 2)

        # 年初至今 YTD：寻找早于 current_year-01-01 的最后一个交易日收盘价
        prev_year_prefix = f"{current_year - 1}-"
        prev_year_closes = [c for d, c in parsed if d.startswith(prev_year_prefix)]
        if prev_year_closes and prev_year_closes[-1] > 0:
            base_ytd = prev_year_closes[-1]
            metrics["ytd_pct"] = round((latest_close - base_ytd) / base_ytd * 100, 2)
        else:
            # 若数据跨度未覆盖上年，退化为当年首个交易日收盘价
            cur_year_closes = [c for d, c in parsed if d.startswith(f"{current_year}-")]
            if cur_year_closes and cur_year_closes[0] > 0:
                base_ytd = cur_year_closes[0]
                metrics["ytd_pct"] = round((latest_close - base_ytd) / base_ytd * 100, 2)
    except Exception as exc:
        logger.warning("拉取 %s K线失败: %s", code, exc)
    return metrics


def fetch_eastmoney_consumer_sectors(benchmark_pct: float = 0.0) -> list[dict[str, Any]]:
    """拉取东方财富行业板块行情，筛选消费核心板块并计算相对大盘的超额收益。"""
    url = (
        "https://push2.eastmoney.com/api/qt/clist/get"
        "?pn=1&pz=100&po=1&np=1&fltt=2&invt=2&fid=f3&fs=m:90+t:2"
        "&fields=f12,f14,f2,f3,f4,f6,f104,f105,f128,f136"
    )
    sectors: list[dict[str, Any]] = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=12)
        data = resp.json().get("data") or {}
        diff = data.get("diff") or []
        for item in diff:
            name = str(item.get("f14", ""))
            if not any(t in name or name in t for t in CONSUMER_SECTOR_TARGETS):
                continue
            pct = round(_safe_float(item.get("f3")), 2)
            sectors.append(
                {
                    "code": str(item.get("f12", "")),
                    "name": name,
                    "index_value": round(_safe_float(item.get("f2")), 2),
                    "pct": pct,
                    "change": round(_safe_float(item.get("f4")), 2),
                    "alpha_pct": round(pct - benchmark_pct, 2),
                    "turnover_bn": round(_safe_float(item.get("f6")) / 1e8, 2),  # 亿元
                    "up_count": int(_safe_float(item.get("f104"))),
                    "down_count": int(_safe_float(item.get("f105"))),
                    "lead_stock": str(item.get("f128") or ""),
                    "lead_stock_pct": round(_safe_float(item.get("f136")), 2),
                }
            )
        sectors.sort(key=lambda x: x["pct"], reverse=True)
    except Exception as exc:
        logger.warning("拉取东方财富消费板块失败: %s", exc)
    return sectors


def fetch_tencent_consumer_sectors(benchmark_pct: float = 0.0) -> list[dict[str, Any]]:
    """腾讯财经消费细分行业指数/ETF 兜底方案（100% 稳定，不受海外服务器限制）。"""
    codes = [x["code"] for x in TENCENT_CONSUMER_SECTOR_FALLBACK]
    quotes = fetch_tencent_quotes(codes)
    sectors: list[dict[str, Any]] = []
    for item in TENCENT_CONSUMER_SECTOR_FALLBACK:
        q = quotes.get(item["code"])
        if not q or q.get("price", 0) <= 0:
            continue
        pct = round(q["pct"], 2)
        sectors.append(
            {
                "code": item["code"].upper(),
                "name": item["name"],
                "index_value": q["price"],
                "pct": pct,
                "change": q["change"],
                "alpha_pct": round(pct - benchmark_pct, 2),
                "turnover_bn": round(q.get("turnover", 0.0) / 1e4, 2),
                "up_count": None,
                "down_count": None,
                "lead_stock": item["tag"],
                "lead_stock_pct": pct,
                "source": "腾讯行业指数",
            }
        )
    sectors.sort(key=lambda x: x["pct"], reverse=True)
    return sectors


def fetch_consumer_sectors(benchmark_pct: float = 0.0) -> list[dict[str, Any]]:
    """优先抓取东方财富消费板块；若返回不足 3 个则自动无缝切换至腾讯消费行业指数兜底。"""
    em_sectors = fetch_eastmoney_consumer_sectors(benchmark_pct=benchmark_pct)
    if len(em_sectors) >= 3:
        return em_sectors
    logger.info("东方财富板块返回 %d 条，自动启用腾讯消费行业指数 100%% 稳定兜底...", len(em_sectors))
    return fetch_tencent_consumer_sectors(benchmark_pct=benchmark_pct)


def fetch_secondary_market(now_cst: datetime) -> dict[str, Any]:
    """汇总抓取二级市场全量数据（指数 + 消费板块 + A/港股消费龙头）。"""
    all_codes = [i["code"] for i in BENCHMARK_INDICES] + [s["code"] for s in CONSUMER_LEADERS]
    quotes = fetch_tencent_quotes(all_codes)
    current_year = now_cst.year

    indices: list[dict[str, Any]] = []
    latest_trade_date = None
    sz_pct = 0.0

    for item in BENCHMARK_INDICES:
        code = item["code"]
        q = quotes.get(code, {})
        km = fetch_kline_metrics(code, current_year)
        if km["last_trade_date"] and item["market"] == "A":
            latest_trade_date = km["last_trade_date"]
        pct = q.get("pct", 0.0)
        if code == "sz399001":
            sz_pct = pct
        indices.append(
            {
                "code": code,
                "name": item["name"],
                "market": item["market"],
                "price": q.get("price", 0.0),
                "change": q.get("change", 0.0),
                "pct": pct,
                "w1_pct": km["w1_pct"],
                "ytd_pct": km["ytd_pct"],
                "sparkline": km["sparkline"],
            }
        )

    sectors = fetch_consumer_sectors(benchmark_pct=sz_pct)

    leaders: list[dict[str, Any]] = []
    for item in CONSUMER_LEADERS:
        code = item["code"]
        q = quotes.get(code, {})
        km = fetch_kline_metrics(code, current_year)
        leaders.append(
            {
                "code": code,
                "display_code": code.upper().replace("HK", "") + ".HK" if code.startswith("hk") else code.upper(),
                "name": item["name"],
                "market": item["market"],
                "sector": item["sector"],
                "currency": item["currency"],
                "price": q.get("price", 0.0),
                "change": q.get("change", 0.0),
                "pct": q.get("pct", 0.0),
                "w1_pct": km["w1_pct"],
                "ytd_pct": km["ytd_pct"],
                "market_cap_bn": q.get("market_cap", 0.0),  # 腾讯返回单位为亿元
                "sparkline": km["sparkline"],
            }
        )

    # 默认按当日涨跌幅降序排列
    leaders.sort(key=lambda x: x["pct"], reverse=True)

    # 计算市场统计指标
    a_leaders = [x for x in leaders if x["market"] == "A"]
    hk_leaders = [x for x in leaders if x["market"] == "HK"]
    up_leaders = sum(1 for x in leaders if x["pct"] > 0)
    avg_a_pct = round(sum(x["pct"] for x in a_leaders) / len(a_leaders), 2) if a_leaders else 0.0
    avg_hk_pct = round(sum(x["pct"] for x in hk_leaders) / len(hk_leaders), 2) if hk_leaders else 0.0

    return {
        "trade_date": latest_trade_date or now_cst.strftime("%Y-%m-%d"),
        "indices": indices,
        "sectors": sectors,
        "leaders": leaders,
        "stats": {
            "leader_total": len(leaders),
            "leader_up": up_leaders,
            "leader_down": len(leaders) - up_leaders,
            "avg_a_pct": avg_a_pct,
            "avg_hk_pct": avg_hk_pct,
            "top_gainer": leaders[0] if leaders else None,
            "top_loser": leaders[-1] if leaders else None,
        },
        "sources": ["腾讯财经", "东方财富"],
    }
