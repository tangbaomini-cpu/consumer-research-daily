"""
消费行业投研日报 · 主控构建脚本
运行机制：
- 每天北京时间 09:00 由 GitHub Actions 自动触发。
- 周一：自动覆盖【上周五 09:00 至 本周一 09:00】（含周五 + 周末 72 小时全量信息）。
- 周二至周日：覆盖【昨日 09:00 至 今日 09:00】（过去 24 小时信息）。
- 输出结构化 JSON 至 docs/data/YYYY-MM-DD.json、docs/data/latest.json，并更新历史归档清单 docs/data/manifest.json。
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from analyzer import enrich_with_analysis
from fetch_market import fetch_secondary_market
from fetch_news_deals import fetch_news_and_deals

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

CST = timezone(timedelta(hours=8))
WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def compute_report_window(now_cst: datetime, force_monday: bool = False) -> dict[str, Any]:
    """计算统计时间窗口：周一自动回溯至上周五 09:00（覆盖周五与周末）。"""
    is_monday = force_monday or (now_cst.weekday() == 0)
    end_dt = now_cst.replace(hour=9, minute=0, second=0, microsecond=0)
    if now_cst.hour < 9:
        end_dt = now_cst

    if is_monday:
        lookback_days = 3
        start_dt = end_dt - timedelta(days=3)
        period_tag = "周一特别版 · 周五及周末汇总"
        window_label = f"{start_dt.strftime('%m月%d日')}（周五）— {end_dt.strftime('%m月%d日')}（周一 09:00）"
    else:
        lookback_days = 1
        start_dt = end_dt - timedelta(days=1)
        period_tag = f"{WEEKDAY_CN[now_cst.weekday()]}晨报 · 过去24小时"
        window_label = f"{start_dt.strftime('%m月%d日 %H:%M')} — {end_dt.strftime('%m月%d日 %H:%M')}"

    iso_year, iso_week, _ = now_cst.isocalendar()
    return {
        "report_date": now_cst.strftime("%Y-%m-%d"),
        "report_date_cn": now_cst.strftime("%Y年%m月%d日"),
        "weekday": WEEKDAY_CN[now_cst.weekday()],
        "issue_code": f"CR-{iso_year}W{iso_week:02d}-{now_cst.strftime('%m%d')}",
        "is_weekend_rollup": is_monday,
        "lookback_days": lookback_days,
        "period_tag": period_tag,
        "window_label": window_label,
        "start_dt": start_dt,
        "end_dt": end_dt,
        "generated_at": now_cst.strftime("%Y-%m-%d %H:%M:%S CST"),
    }


def update_manifest(data_dir: Path, report: dict[str, Any]) -> None:
    manifest_path = data_dir / "manifest.json"
    entries: list[dict[str, Any]] = []
    if manifest_path.exists():
        try:
            old = json.loads(manifest_path.read_text(encoding="utf-8"))
            entries = old.get("reports", [])
        except Exception:
            entries = []

    meta = report["meta"]
    cost_info = (report.get("analysis") or {}).get("cost") or {}
    new_entry = {
        "date": meta["report_date"],
        "date_cn": meta["report_date_cn"],
        "weekday": meta["weekday"],
        "issue_code": meta["issue_code"],
        "is_weekend_rollup": meta["is_weekend_rollup"],
        "period_tag": meta["period_tag"],
        "headline": report["analysis"]["executive_headline"],
        "deal_count": len(report["primary"]["deals"]),
        "news_count": len(report["industry_news"]),
        "cost_cny": float(cost_info.get("cost_cny") or 0.0),
        "total_tokens": int(cost_info.get("total_tokens") or 0),
        "model": str(cost_info.get("model") or "rule-engine"),
        "file": f"data/{meta['report_date']}.json",
    }

    # 去重并按日期降序，保留最近 90 期
    entries = [e for e in entries if e.get("date") != new_entry["date"]]
    entries.insert(0, new_entry)
    entries.sort(key=lambda x: x["date"], reverse=True)
    entries = entries[:90]

    total_cost = round(sum(float(e.get("cost_cny") or 0.0) for e in entries), 4)
    avg_cost = round(total_cost / len(entries), 4) if entries else 0.0

    manifest = {
        "updated_at": meta["generated_at"],
        "latest_date": entries[0]["date"],
        "total_issues": len(entries),
        "total_cost_cny": total_cost,
        "avg_daily_cost_cny": avg_cost,
        "reports": entries,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="生成消费行业投研日报数据")
    parser.add_argument("--date", type=str, default="", help="可选：指定日期 YYYY-MM-DD")
    parser.add_argument("--force-monday", action="store_true", help="强制按周一 72 小时窗口抓取")
    args = parser.parse_args()

    now_cst = datetime.now(CST)
    if args.date:
        dt = datetime.strptime(args.date, "%Y-%m-%d")
        now_cst = dt.replace(hour=9, minute=0, tzinfo=CST)

    win = compute_report_window(now_cst, force_monday=args.force_monday)
    logger.info("开始生成日报: %s (%s)", win["report_date"], win["period_tag"])

    logger.info("Step 1/3: 抓取二级市场 A/港股指数、消费板块及龙头行情...")
    secondary = fetch_secondary_market(now_cst)

    logger.info("Step 2/3: 抓取消费行业要闻与一级市场投融资/IPO 动态...")
    news_deals = fetch_news_and_deals(win["start_dt"], win["end_dt"], win["lookback_days"])

    meta_public = {k: v for k, v in win.items() if k not in ("start_dt", "end_dt")}

    logger.info("Step 3/3: 生成机构级投研点评与结构化报告...")
    analysis = enrich_with_analysis(meta_public, secondary, news_deals)

    report = {
        "meta": meta_public,
        "analysis": analysis,
        "secondary": secondary,
        "primary": {
            "headline": analysis["primary_headline"],
            "notes": analysis["primary_notes"],
            "deals": news_deals["primary_deals"],
            "ipo_ma_events": news_deals["ipo_ma_events"],
        },
        "industry_news": news_deals["industry_news"],
    }

    root = Path(__file__).resolve().parent.parent
    data_dir = root / "docs" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    daily_path = data_dir / f"{meta_public['report_date']}.json"
    latest_path = data_dir / "latest.json"

    serialized = json.dumps(report, ensure_ascii=False, indent=2)
    daily_path.write_text(serialized, encoding="utf-8")
    latest_path.write_text(serialized, encoding="utf-8")
    update_manifest(data_dir, report)

    logger.info(
        "日报生成完成 -> %s（龙头 %d 只 | 板块 %d 个 | 融资 %d 起 | IPO/并购 %d 条 | 行业要闻 %d 条）",
        daily_path,
        len(secondary["leaders"]),
        len(secondary["sectors"]),
        len(news_deals["primary_deals"]),
        len(news_deals["ipo_ma_events"]),
        len(news_deals["industry_news"]),
    )


if __name__ == "__main__":
    main()
