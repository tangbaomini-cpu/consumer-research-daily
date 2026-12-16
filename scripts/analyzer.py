"""
机构级投研分析引擎
- 当配置了 GEMINI_API_KEY 或 LLM_API_KEY（兼容 DeepSeek / OpenAI / 通义千问等）时，
  调用大模型生成顶级买方/卖方消费投研机构风格的深度点评与结构化案例亮点。
- 未配置任何 API Key 或请求异常时，自动优雅降级为基于量化指标的专业规则分析引擎。
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections import Counter
from typing import Any

import requests

logger = logging.getLogger(__name__)


def _fmt_pct(val: float | None) -> str:
    if val is None:
        return "N/A"
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.2f}%"


def _build_rule_based_analysis(
    meta: dict[str, Any],
    secondary: dict[str, Any],
    news_deals: dict[str, Any],
) -> dict[str, Any]:
    """无 API Key 时的量化规则分析引擎：基于真实行情与事件生成严谨的机构风格点评。"""
    indices = secondary.get("indices", [])
    sectors = secondary.get("sectors", [])
    leaders = secondary.get("leaders", [])
    stats = secondary.get("stats", {})

    deals = news_deals.get("primary_deals", [])
    ipos = news_deals.get("ipo_ma_events", [])
    news = news_deals.get("industry_news", [])

    # 1. 二级市场核心洞察
    secondary_insights: list[str] = []
    sz_idx = next((x for x in indices if x["code"] == "sz399001"), None)
    cyb_idx = next((x for x in indices if x["code"] == "sz399006"), None)
    hsi_idx = next((x for x in indices if x["code"] == "hkHSI"), None)

    if sectors:
        top_sec = sectors[0]
        bot_sec = sectors[-1]
        bench_note = ""
        if sz_idx:
            bench_note = f"，相对深证成指（{_fmt_pct(sz_idx['pct'])}）录得 {_fmt_pct(top_sec['alpha_pct'])} 超额收益"
        secondary_insights.append(
            f"细分板块轮动：{top_sec['name']}以 {_fmt_pct(top_sec['pct'])} 领涨消费板块{bench_note}；"
            f"{bot_sec['name']}表现偏弱（{_fmt_pct(bot_sec['pct'])}），板块内部结构分化显著。"
        )

    if leaders:
        up_cnt = stats.get("leader_up", 0)
        total_cnt = stats.get("leader_total", len(leaders))
        top_g = stats.get("top_gainer")
        top_l = stats.get("top_loser")
        tone = "整体走强" if up_cnt > total_cnt * 0.6 else ("震荡分化" if up_cnt >= total_cnt * 0.35 else "承压回调")
        msg = (
            f"龙头标的{tone}：追踪的 {total_cnt} 只 A/港股核心消费龙头中 {up_cnt} 只收涨（A股均值 {_fmt_pct(stats.get('avg_a_pct'))}，"
            f"港股均值 {_fmt_pct(stats.get('avg_hk_pct'))}）。"
        )
        if top_g and top_l:
            msg += f"{top_g['name']}（{_fmt_pct(top_g['pct'])}）领涨，{top_l['name']}（{_fmt_pct(top_l['pct'])}）垫底。"
        secondary_insights.append(msg)

        # YTD 分化
        ytd_valid = [x for x in leaders if x.get("ytd_pct") is not None]
        if len(ytd_valid) >= 2:
            ytd_sorted = sorted(ytd_valid, key=lambda x: x["ytd_pct"], reverse=True)
            best_ytd = ytd_sorted[0]
            worst_ytd = ytd_sorted[-1]
            secondary_insights.append(
                f"年内估值与趋势分化：YTD 维度 {best_ytd['name']}（{_fmt_pct(best_ytd['ytd_pct'])}）表现居前，"
                f"而 {worst_ytd['name']}（{_fmt_pct(worst_ytd['ytd_pct'])}）回撤较深，资金偏好高成长新消费及现金流稳健龙头。"
            )

    if hsi_idx:
        secondary_insights.append(
            f"港股锚点参考：恒生指数报 {hsi_idx['price']:.2f}（{_fmt_pct(hsi_idx['pct'])}，YTD {_fmt_pct(hsi_idx['ytd_pct'])}），"
            f"港股消费板块受流动性与出海预期双重驱动。"
        )

    # 2. 一级市场观察 & 案例亮点补齐
    sector_counter = Counter(d["sector"] for d in deals)
    if deals:
        top_deal_sectors = "、".join(f"{k}({v}起)" for k, v in sector_counter.most_common(3))
        primary_headline = f"本期收录 {len(deals)} 起消费投融资事件，资金集中于{top_deal_sectors}"
        primary_notes = [
            f"交易节奏：{meta['window_label']}内国内消费一级市场共披露 {len(deals)} 起投融资动态，主要分布在{top_deal_sectors}。",
        ]
    else:
        primary_headline = "本期消费一级市场披露偏平淡，未录得大额头部融资"
        primary_notes = [
            f"交易节奏：{meta['window_label']}内公开渠道未监测到新增大额消费一级市场融资披露，市场整体偏谨慎。",
        ]

    if ipos:
        primary_notes.append(
            f"退出端与并购动态：本期追踪到 {len(ipos)} 条消费企业 IPO/上市/并购相关进展，重点关注「{ipos[0]['title'][:36]}」。"
        )
    else:
        primary_notes.append("退出端动态：本期消费领域暂无新增 IPO 挂牌或重大并购公告，持续跟踪港股消费排队企业进展。")

    for d in deals:
        if not d.get("highlights"):
            pts = [
                f"赛道定位：切入「{d['sector']}」细分赛道，轮次为 {d['round']}，披露金额为 {d['amount']}。",
            ]
            if d.get("investors") and "未披露" not in d["investors"]:
                pts.append(f"资本背书：本轮投资方涉及 {d['investors']}，体现机构对该细分方向的持续布局。")
            if d.get("summary"):
                pts.append(f"事件要点：{d['summary'][:90]}")
            else:
                pts.append(f"信息来源：{d['source']}（{d['published_date']} 披露），建议结合工商与公开访谈进一步交叉验证。")
            d["highlights"] = pts[:3]

    for n in news:
        if not n.get("takeaway"):
            n["takeaway"] = f"所属赛道：{n['sector']} · 建议关注其对产业链上下游及渠道竞争格局的边际影响。"

    # 3. Executive Summary
    exec_headline = (
        f"{meta['period_tag']}消费投研简报："
        f"二级市场{stats.get('leader_up', 0)}/{stats.get('leader_total', 0)}龙头收涨，"
        f"一级市场录得{len(deals)}起融资与{len(ipos)}条IPO/并购动态"
    )
    exec_bullets = []
    if secondary_insights:
        exec_bullets.append(secondary_insights[0])
    if len(secondary_insights) > 1:
        exec_bullets.append(secondary_insights[1])
    exec_bullets.append(primary_notes[0])
    if news:
        top_news_sectors = "、".join(k for k, _ in Counter(n["sector"] for n in news).most_common(3))
        exec_bullets.append(f"行业要闻聚焦：本期共筛选 {len(news)} 条消费重点资讯，高频议题集中于{top_news_sectors}。")

    return {
        "mode": "rule_engine",
        "mode_label": "量化规则引擎（免费）",
        "cost": {
            "model": "rule-engine",
            "prompt_tokens": 0,
            "cache_hit_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "cost_cny": 0.0,
            "currency": "CNY",
            "pricing_note": "未使用大模型 API，成本为 ¥0",
        },
        "executive_headline": exec_headline,
        "executive_bullets": exec_bullets[:4],
        "primary_headline": primary_headline,
        "primary_notes": primary_notes,
        "secondary_insights": secondary_insights[:4],
    }


def _estimate_cost_cny(model: str, usage: dict[str, Any]) -> dict[str, Any]:
    """根据主流模型官方公开单价估算单次刷新成本（人民币 CNY）。"""
    m = (model or "").lower()
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    cache_hit = int(usage.get("prompt_cache_hit_tokens") or 0)
    cache_miss = int(usage.get("prompt_cache_miss_tokens") or max(0, prompt_tokens - cache_hit))
    total_tokens = int(usage.get("total_tokens") or (prompt_tokens + completion_tokens))

    if "deepseek-reasoner" in m or "r1" in m:
        cost = (cache_hit * 1.0 + cache_miss * 4.0 + completion_tokens * 16.0) / 1_000_000
        note = "DeepSeek-R1 口径（输入¥4/M，缓存¥1/M，输出¥16/M）"
    elif "deepseek" in m:
        cost = (cache_hit * 0.2 + cache_miss * 2.0 + completion_tokens * 8.0) / 1_000_000
        note = "DeepSeek-V3 口径（输入¥2/M，缓存¥0.2/M，输出¥8/M）"
    elif "gemini" in m:
        # Gemini 2.5 Flash 约 $0.15/$0.60 per 1M -> 折合人民币约 ¥1.1/¥4.4 per 1M
        cost = (prompt_tokens * 1.1 + completion_tokens * 4.4) / 1_000_000
        note = "Gemini Flash 估算口径（约输入¥1.1/M，输出¥4.4/M）"
    else:
        # 通用 OpenAI 兼容小模型估算
        cost = (prompt_tokens * 1.1 + completion_tokens * 4.4) / 1_000_000
        note = "通用大模型估算口径"

    return {
        "model": model,
        "prompt_tokens": prompt_tokens,
        "cache_hit_tokens": cache_hit,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "cost_cny": round(cost, 4),
        "currency": "CNY",
        "pricing_note": note,
    }


def _call_llm_json(prompt: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """支持 Gemini REST API 或任意 OpenAI 兼容 API（DeepSeek / OpenAI / Qwen），并返回 (parsed_json, cost_info)。"""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    llm_key = os.getenv("LLM_API_KEY", "").strip()
    llm_base = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip().rstrip("/")
    llm_model = os.getenv("LLM_MODEL", "").strip()

    raw_text = ""
    cost_info: dict[str, Any] | None = None
    try:
        if llm_key:
            model = llm_model or ("deepseek-chat" if "deepseek" in llm_base else "gpt-4o-mini")
            url = f"{llm_base}/chat/completions"
            headers = {
                "Authorization": f"Bearer {llm_key}",
                "Content-Type": "application/json",
            }
            body = {
                "model": model,
                "temperature": 0.25,
                "messages": [
                    {
                        "role": "system",
                        "content": "你是顶级买方消费行业首席分析师，擅长撰写专业、克制、数据驱动的机构投研晨报。必须严格返回合法 JSON。",
                    },
                    {"role": "user", "content": prompt},
                ],
                "response_format": {"type": "json_object"},
            }
            resp = requests.post(url, headers=headers, json=body, timeout=60)
            resp.raise_for_status()
            data = resp.json()
            raw_text = data["choices"][0]["message"]["content"]
            cost_info = _estimate_cost_cny(model, data.get("usage") or {})
        elif gemini_key:
            model = llm_model or "gemini-2.5-flash"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            body = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.25,
                    "responseMimeType": "application/json",
                },
            }
            resp = requests.post(url, json=body, timeout=60)
            resp.raise_for_status()
            data = resp.json()
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            um = data.get("usageMetadata") or {}
            cost_info = _estimate_cost_cny(
                model,
                {
                    "prompt_tokens": um.get("promptTokenCount", 0),
                    "completion_tokens": um.get("candidatesTokenCount", 0),
                    "total_tokens": um.get("totalTokenCount", 0),
                },
            )
        else:
            return None, None

        match = re.search(r"\{[\s\S]*\}", raw_text)
        if not match:
            return None, cost_info
        return json.loads(match.group(0)), cost_info
    except Exception as exc:
        logger.warning("大模型分析调用失败，自动降级为规则引擎: %s", exc)
        return None, None


def enrich_with_analysis(
    meta: dict[str, Any],
    secondary: dict[str, Any],
    news_deals: dict[str, Any],
) -> dict[str, Any]:
    """优先调用大模型生成机构级研报分析；未配置或失败时自动回退到规则引擎。"""
    fallback = _build_rule_based_analysis(meta, secondary, news_deals)

    if not (os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("LLM_API_KEY", "").strip()):
        return fallback

    compact_payload = {
        "window": meta["window_label"],
        "indices": [
            {"name": x["name"], "price": x["price"], "pct": x["pct"], "ytd_pct": x["ytd_pct"]}
            for x in secondary.get("indices", [])
        ],
        "top_sectors": [
            {"name": x["name"], "pct": x["pct"], "alpha_pct": x["alpha_pct"]}
            for x in secondary.get("sectors", [])[:6]
        ],
        "leaders": [
            {"name": x["name"], "market": x["market"], "sector": x["sector"], "pct": x["pct"], "ytd_pct": x["ytd_pct"]}
            for x in secondary.get("leaders", [])
        ],
        "primary_deals": [
            {
                "case_id": d["case_id"],
                "title": d["title"],
                "sector": d["sector"],
                "round": d["round"],
                "amount": d["amount"],
                "investors": d["investors"],
                "summary": d["summary"],
            }
            for d in news_deals.get("primary_deals", [])
        ],
        "ipo_ma_events": [{"title": x["title"], "sector": x["sector"]} for x in news_deals.get("ipo_ma_events", [])],
        "industry_news": [
            {"id": n["id"], "title": n["title"], "sector": n["sector"], "summary": n["summary"]}
            for n in news_deals.get("industry_news", [])[:12]
        ],
    }

    prompt = f"""请基于以下真实抓取的消费行业一二级市场数据，生成顶级投研机构（如中金/中信/红杉行研风格）的中文投研晨报分析。
要求：
1. 语言专业、克制、数据严谨，严禁编造输入中不存在的数字或公司。
2. 严格返回以下 JSON 结构：
{{
  "executive_headline": "一句话总领今日消费一二级市场核心主线（30字以内）",
  "executive_bullets": ["核心观点1（含具体数据）", "核心观点2", "核心观点3", "核心观点4"],
  "primary_headline": "一句话总结本期一级市场消费投融资热度与赛道偏好",
  "primary_notes": ["一级市场结构观察1", "退出端/IPO观察2"],
  "secondary_insights": ["板块轮动与超额收益归因", "A/港股龙头表现分化", "YTD估值与趋势特征", "资金面或催化观察"],
  "deal_enrichments": [
    {{
      "case_id": "CASE 01",
      "company": "精准提炼的公司简称",
      "round": "精准轮次",
      "amount": "精准金额",
      "investors": "精准投资方",
      "highlights": ["亮点解读1（商业模式/壁垒）", "亮点解读2（资本或渠道协同）", "亮点解读3（行业信号）"]
    }}
  ],
  "news_takeaways": {{
    "NEWS-01": "一句话机构投研点评（25-45字）"
  }}
}}

原始数据：
{json.dumps(compact_payload, ensure_ascii=False)}
"""
    llm_res, cost_info = _call_llm_json(prompt)
    if not llm_res:
        return fallback

    # 合并大模型对融资案例的深度解读
    deal_map = {item.get("case_id"): item for item in llm_res.get("deal_enrichments", []) if isinstance(item, dict)}
    for d in news_deals.get("primary_deals", []):
        enr = deal_map.get(d["case_id"])
        if enr:
            if enr.get("company"):
                d["company"] = str(enr["company"])
            if enr.get("round"):
                d["round"] = str(enr["round"])
            if enr.get("amount"):
                d["amount"] = str(enr["amount"])
            if enr.get("investors"):
                d["investors"] = str(enr["investors"])
            if isinstance(enr.get("highlights"), list) and enr["highlights"]:
                d["highlights"] = [str(h) for h in enr["highlights"][:3]]

    # 合并新闻投研点评
    takeaways = llm_res.get("news_takeaways") or {}
    if isinstance(takeaways, dict):
        for n in news_deals.get("industry_news", []):
            if takeaways.get(n["id"]):
                n["takeaway"] = str(takeaways[n["id"]])

    model_name = (cost_info or {}).get("model", "LLM")
    return {
        "mode": "llm",
        "mode_label": f"AI 机构研报引擎（{model_name}）",
        "cost": cost_info or fallback["cost"],
        "executive_headline": llm_res.get("executive_headline") or fallback["executive_headline"],
        "executive_bullets": llm_res.get("executive_bullets") or fallback["executive_bullets"],
        "primary_headline": llm_res.get("primary_headline") or fallback["primary_headline"],
        "primary_notes": llm_res.get("primary_notes") or fallback["primary_notes"],
        "secondary_insights": llm_res.get("secondary_insights") or fallback["secondary_insights"],
    }
