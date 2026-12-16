"""
消费行业要闻 & 一级市场投融资/IPO 抓取模块
数据源：
1. Google News 中文 RSS（针对消费投融资、消费 IPO/并购、消费行业要闻，按时间窗口自动切换 when:1d / when:3d）
2. 新浪财经滚动新闻 API（实时中文财经快讯补充）
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote

import feedparser
import requests
from bs4 import BeautifulSoup

from config import (
    DEAL_KEYWORDS,
    GOOGLE_NEWS_DEAL_QUERIES,
    GOOGLE_NEWS_INDUSTRY_QUERIES,
    IPO_KEYWORDS,
    PREMIUM_SOURCES,
    SECTOR_KEYWORDS,
)

logger = logging.getLogger(__name__)

CST = timezone(timedelta(hours=8))

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
}

ROUND_PATTERNS = [
    r"(Pre-[A-Z]\+?轮)",
    r"([A-F]\+?轮)",
    r"(天使\+?\s*轮|种子轮)",
    r"(战略投资|战略融资|股权融资|定向增发|并购重组|收购)",
]

AMOUNT_PATTERNS = [
    r"(超?\s*数[千万亿]+元(?:人民币|美元|港元)?)",
    r"(近?\s*\d+(?:\.\d+)?\s*[千万亿]+元(?:人民币|美元|港元)?)",
    r"(\d+(?:\.\d+)?\s*(?:亿元|万元|亿美元|万美元|亿港元))",
]


def _clean_html(text: str) -> str:
    if not text:
        return ""
    soup = BeautifulSoup(text, "html.parser")
    cleaned = soup.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", cleaned).strip()


def _normalize_title(title: str) -> str:
    """去除来源后缀和标点用于去重。"""
    base = re.split(r"\s+[-—|]\s+", title)[0]
    return re.sub(r"[^\w\u4e00-\u9fff]", "", base).lower()


def _split_title_source(raw_title: str, default_source: str = "财经媒体") -> tuple[str, str]:
    parts = raw_title.rsplit(" - ", 1) if " - " in raw_title else [raw_title]
    if len(parts) == 2 and len(parts[1]) <= 24:
        return parts[0].strip(), parts[1].strip()
    return raw_title.strip(), default_source


def classify_sector(text: str) -> str:
    for sector, keywords in SECTOR_KEYWORDS.items():
        if any(kw in text for kw in keywords):
            return sector
    return "综合消费"


EXCLUDE_NOISE_KEYWORDS = [
    "核聚变", "半导体", "存储芯片", "光刻机", "晶圆", "港股收评", "A股收评", "午评",
    "踩雷", "私募基金", "涨停复盘", "龙虎榜", "ETF", "主力资金",
]


def _is_consumer_related(text: str) -> bool:
    if any(bad in text for bad in EXCLUDE_NOISE_KEYWORDS):
        return False
    for keywords in SECTOR_KEYWORDS.values():
        if any(kw in text for kw in keywords):
            return True
    extra = ["消费", "品牌", "门店", "零售", "出海", "连锁", "食品", "饮品", "美妆", "服饰", "鞋履", "家电", "文旅"]
    return any(kw in text for kw in extra)


def _extract_deal_fields(title: str, summary: str) -> dict[str, Any]:
    """从标题与摘要中结构化提取融资轮次、金额、公司名、投资方线索。"""
    combined = f"{title} {summary}"

    round_name = "未披露"
    for pat in ROUND_PATTERNS:
        m = re.search(pat, combined, re.IGNORECASE)
        if m:
            round_name = m.group(1).replace(" ", "")
            break

    amount = "金额未透露"
    for pat in AMOUNT_PATTERNS:
        m = re.search(pat, combined)
        if m:
            amount = m.group(1).replace(" ", "")
            break

    # 粗提取公司名（通常在“完成/获/宣布/获投”之前）
    company = title
    m_comp = re.search(r"^[「“【\[《]?([^「」“”【】\[\]《》，,：:]{2,18}?)(?:完成|获|宣布|斩获|获得|拿下|拟|递表|登陆)", title)
    if m_comp:
        company = m_comp.group(1).strip()
    else:
        company = title[:16] + ("..." if len(title) > 16 else "")

    # 提取投资方线索
    investors = "未披露 / 详见原文"
    m_inv = re.search(r"(?:由|投资方为|领投方为|获得)([^，。；;]{2,36}?)(?:领投|独家投资|战略投资|跟投|投资|加码)", combined)
    if m_inv:
        investors = m_inv.group(1).strip()

    return {
        "company": company,
        "round": round_name,
        "amount": amount,
        "investors": investors,
    }


def _fetch_google_news(queries: list[str], lookback_days: int, start_dt: datetime) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    when_tag = f"when:{max(1, lookback_days)}d"
    for q in queries:
        full_q = quote(f"{q} {when_tag}")
        url = f"https://news.google.com/rss/search?q={full_q}&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            feed = feedparser.parse(resp.content)
            for entry in feed.entries[:20]:
                raw_title = _clean_html(entry.get("title", ""))
                if not raw_title:
                    continue
                title, source = _split_title_source(raw_title)
                if entry.get("source") and isinstance(entry.source, dict) and entry.source.get("title"):
                    source = entry.source["title"]

                pub_dt = None
                if entry.get("published"):
                    try:
                        pub_dt = parsedate_to_datetime(entry.published).astimezone(CST)
                    except Exception:
                        pub_dt = None
                if pub_dt and pub_dt < start_dt - timedelta(hours=6):
                    continue

                summary = _clean_html(entry.get("summary", ""))
                if summary == title or summary.startswith(title[:12]):
                    summary = ""

                items.append(
                    {
                        "title": title,
                        "summary": summary[:220],
                        "source": source,
                        "url": entry.get("link", ""),
                        "published_at": pub_dt.strftime("%Y-%m-%d %H:%M") if pub_dt else "",
                        "published_date": pub_dt.strftime("%Y-%m-%d") if pub_dt else "",
                        "ts": pub_dt.timestamp() if pub_dt else 0.0,
                    }
                )
        except Exception as exc:
            logger.warning("抓取 Google News 失败 (%s): %s", q[:20], exc)
    return items


def _fetch_sina_finance(start_dt: datetime) -> list[dict[str, Any]]:
    """从新浪财经滚动接口补充消费类中文快讯。"""
    items: list[dict[str, Any]] = []
    url = "https://feed.mix.sina.com.cn/api/roll/get?pageid=153&lid=2509&num=50&page=1"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=12)
        rows = resp.json().get("result", {}).get("data", []) or []
        for row in rows:
            title = _clean_html(row.get("title", ""))
            intro = _clean_html(row.get("intro", ""))
            if not title or not _is_consumer_related(f"{title} {intro}"):
                continue
            ctime = int(row.get("ctime") or 0)
            pub_dt = datetime.fromtimestamp(ctime, tz=CST) if ctime else None
            if pub_dt and pub_dt < start_dt - timedelta(hours=6):
                continue
            items.append(
                {
                    "title": title,
                    "summary": intro[:220],
                    "source": row.get("media_name") or "新浪财经",
                    "url": row.get("url") or row.get("wapurl") or "",
                    "published_at": pub_dt.strftime("%Y-%m-%d %H:%M") if pub_dt else "",
                    "published_date": pub_dt.strftime("%Y-%m-%d") if pub_dt else "",
                    "ts": pub_dt.timestamp() if pub_dt else 0.0,
                }
            )
    except Exception as exc:
        logger.warning("抓取新浪财经滚动新闻失败: %s", exc)
    return items


def _is_premium_source(source: str, title: str = "") -> bool:
    combined = f"{source} {title}"
    return any(ps.lower() in combined.lower() for ps in PREMIUM_SOURCES)


def _dedupe(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按标题去重，并在同时间窗口内优先保留严选优质创投/消费媒体信源。"""
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    # 严选信源优先，其次按发布时间降序
    ranked = sorted(
        items,
        key=lambda x: (1 if _is_premium_source(x.get("source", ""), x.get("title", "")) else 0, x.get("ts", 0.0)),
        reverse=True,
    )
    for item in ranked:
        key = _normalize_title(item["title"])[:26]
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def fetch_news_and_deals(start_dt: datetime, end_dt: datetime, lookback_days: int) -> dict[str, Any]:
    """
    抓取并分类：
    - primary_deals: 一级市场投融资案例
    - ipo_ma_events: IPO / 港股挂牌 / 重大并购退出动态
    - industry_news: 消费行业重点要闻
    """
    raw_deal_pool = _fetch_google_news(GOOGLE_NEWS_DEAL_QUERIES, lookback_days, start_dt)
    raw_news_pool = _fetch_google_news(GOOGLE_NEWS_INDUSTRY_QUERIES, lookback_days, start_dt)
    sina_pool = _fetch_sina_finance(start_dt)

    all_items = _dedupe(raw_deal_pool + raw_news_pool + sina_pool)

    primary_deals: list[dict[str, Any]] = []
    ipo_ma_events: list[dict[str, Any]] = []
    industry_news: list[dict[str, Any]] = []

    for idx, item in enumerate(all_items):
        text = f"{item['title']} {item['summary']}"
        if not _is_consumer_related(text):
            continue

        sector = classify_sector(text)
        has_deal = any(kw in text for kw in DEAL_KEYWORDS)
        has_ipo = any(kw in text for kw in IPO_KEYWORDS)

        if has_ipo and ("IPO" in text or "递表" in text or "挂牌" in text or "招股书" in text or "聆讯" in text or "上市" in text):
            ipo_ma_events.append(
                {
                    "title": item["title"],
                    "sector": sector,
                    "summary": item["summary"],
                    "source": item["source"],
                    "url": item["url"],
                    "published_at": item["published_at"] or end_dt.strftime("%Y-%m-%d"),
                }
            )
        elif has_deal and ("融资" in text or "轮" in text or "领投" in text or "战略投资" in text or "并购" in text or "收购" in text):
            fields = _extract_deal_fields(item["title"], item["summary"])
            primary_deals.append(
                {
                    "case_id": f"CASE {len(primary_deals) + 1:02d}",
                    "company": fields["company"],
                    "title": item["title"],
                    "sector": sector,
                    "round": fields["round"],
                    "amount": fields["amount"],
                    "investors": fields["investors"],
                    "summary": item["summary"],
                    "highlights": [],  # 由 analyzer 填充机构风格亮点解读
                    "source": item["source"],
                    "url": item["url"],
                    "published_at": item["published_at"] or end_dt.strftime("%Y-%m-%d"),
                    "published_date": item["published_date"] or end_dt.strftime("%Y-%m-%d"),
                }
            )
        else:
            industry_news.append(
                {
                    "id": f"NEWS-{idx + 1:02d}",
                    "title": item["title"],
                    "sector": sector,
                    "summary": item["summary"],
                    "takeaway": "",  # 由 analyzer 填充简短投研点评
                    "source": item["source"],
                    "url": item["url"],
                    "published_at": item["published_at"] or end_dt.strftime("%Y-%m-%d"),
                }
            )

    # 限制合理数量，保持研报精炼高质量
    primary_deals = primary_deals[:10]
    for i, d in enumerate(primary_deals, 1):
        d["case_id"] = f"CASE {i:02d}"

    ipo_ma_events = ipo_ma_events[:6]
    industry_news = industry_news[:18]

    return {
        "primary_deals": primary_deals,
        "ipo_ma_events": ipo_ma_events,
        "industry_news": industry_news,
    }
