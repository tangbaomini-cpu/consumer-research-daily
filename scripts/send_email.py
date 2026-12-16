"""
消费行业投研日报 · 机构研报级 HTML 邮件自动推送模块
- 默认收件人：lichuntao.97@163.com, tangbaomini@gmail.com（可通过 EMAIL_TO 环境变量覆盖）
- 发件配置（通过 GitHub Secrets 配置）：
  - SMTP_USER: 发件人邮箱（如 lichuntao.97@163.com 或 tangbaomini@gmail.com）
  - SMTP_PASS: 发件箱 SMTP 授权码（163邮箱为客户端授权密码，Gmail为应用专用密码）
  - SMTP_HOST: 可选，不填时按发件人域名自动识别（163 -> smtp.163.com, gmail -> smtp.gmail.com, qq -> smtp.qq.com）
  - SMTP_PORT: 可选，默认 465 (SSL)
"""

from __future__ import annotations

import html
import json
import logging
import os
import smtplib
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any

from config import DEFAULT_EMAIL_RECIPIENTS

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

REPORT_WEB_URL = os.getenv(
    "REPORT_WEB_URL",
    "https://tangbaomini-cpu.github.io/consumer-research-daily/",
)


def _fmt_pct(val: Any) -> str:
    if val is None:
        return "—"
    num = float(val)
    return f"{'+' if num > 0 else ''}{num:.2f}%"


def _pct_color(val: Any) -> str:
    if val is None:
        return "#475569"
    num = float(val)
    if num > 0:
        return "#c81e1e"
    if num < 0:
        return "#0e7c55"
    return "#475569"


def _infer_smtp_host(user: str) -> str:
    domain = user.split("@")[-1].lower() if "@" in user else ""
    mapping = {
        "163.com": "smtp.163.com",
        "126.com": "smtp.126.com",
        "gmail.com": "smtp.gmail.com",
        "qq.com": "smtp.qq.com",
        "outlook.com": "smtp.office365.com",
        "hotmail.com": "smtp.office365.com",
    }
    return mapping.get(domain, f"smtp.{domain}" if domain else "smtp.163.com")


def render_email_html(report: dict[str, Any]) -> str:
    meta = report.get("meta", {})
    analysis = report.get("analysis", {})
    cost = analysis.get("cost", {})
    secondary = report.get("secondary", {})
    primary = report.get("primary", {})
    news = report.get("industry_news", [])

    bullets_html = "".join(
        f'<li style="margin:6px 0;color:#334155;font-size:13.5px;line-height:1.6;">{html.escape(str(b))}</li>'
        for b in analysis.get("executive_bullets", [])
    )

    # 指数行
    idx_cells = ""
    for idx in secondary.get("indices", []):
        c = _pct_color(idx.get("pct"))
        idx_cells += f"""
        <td style="width:25%;padding:10px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;text-align:center;">
          <div style="font-size:12px;color:#64748b;">{html.escape(idx['name'])}</div>
          <div style="font-size:17px;font-weight:700;color:#0f172a;margin:4px 0;">{idx['price']:,.2f}</div>
          <div style="font-size:12px;font-weight:700;color:{c};">{_fmt_pct(idx.get('pct'))} <span style="color:#64748b;font-weight:400;">| YTD {_fmt_pct(idx.get('ytd_pct'))}</span></div>
        </td>"""

    # 消费板块前 6
    sec_rows = ""
    for s in secondary.get("sectors", [])[:6]:
        c = _pct_color(s.get("pct"))
        ac = _pct_color(s.get("alpha_pct"))
        sec_rows += f"""
        <tr>
          <td style="padding:7px 10px;border-bottom:1px solid #f1f5f9;font-weight:600;color:#0f172a;">{html.escape(s['name'])}</td>
          <td style="padding:7px 10px;border-bottom:1px solid #f1f5f9;text-align:right;font-weight:700;color:{c};">{_fmt_pct(s.get('pct'))}</td>
          <td style="padding:7px 10px;border-bottom:1px solid #f1f5f9;text-align:right;color:{ac};">{'+' if (s.get('alpha_pct') or 0) > 0 else ''}{float(s.get('alpha_pct') or 0):.2f} pct</td>
          <td style="padding:7px 10px;border-bottom:1px solid #f1f5f9;color:#64748b;font-size:12px;">{html.escape(str(s.get('lead_stock') or '—'))}</td>
        </tr>"""

    # 龙头前 8（领涨前4 + 领跌后4 或前8）
    leaders = secondary.get("leaders", [])
    show_leaders = leaders[:4] + leaders[-4:] if len(leaders) > 8 else leaders
    leader_rows = ""
    for s in show_leaders:
        c = _pct_color(s.get("pct"))
        yc = _pct_color(s.get("ytd_pct"))
        mkt = "港股" if s.get("market") == "HK" else "A股"
        leader_rows += f"""
        <tr>
          <td style="padding:7px 10px;border-bottom:1px solid #f1f5f9;font-weight:600;color:#0f172a;">{html.escape(s['name'])} <span style="color:#94a3b8;font-size:11px;">{html.escape(s.get('display_code',''))}</span></td>
          <td style="padding:7px 10px;border-bottom:1px solid #f1f5f9;color:#64748b;font-size:12px;">{mkt} · {html.escape(s.get('sector',''))}</td>
          <td style="padding:7px 10px;border-bottom:1px solid #f1f5f9;text-align:right;">{html.escape(s.get('currency',''))}{float(s.get('price',0)):.2f}</td>
          <td style="padding:7px 10px;border-bottom:1px solid #f1f5f9;text-align:right;font-weight:700;color:{c};">{_fmt_pct(s.get('pct'))}</td>
          <td style="padding:7px 10px;border-bottom:1px solid #f1f5f9;text-align:right;color:{yc};">{_fmt_pct(s.get('ytd_pct'))}</td>
        </tr>"""

    # 一级市场案例
    deals = primary.get("deals", [])
    deals_html = ""
    if deals:
        for d in deals[:6]:
            hl_li = "".join(f"<li style='margin:3px 0;color:#475569;font-size:12.5px;'>{html.escape(str(h))}</li>" for h in d.get("highlights", []))
            url = html.escape(d.get("url") or REPORT_WEB_URL)
            deals_html += f"""
            <div style="border:1px solid #e2e8f0;border-radius:8px;margin-bottom:12px;overflow:hidden;">
              <div style="background:#112240;color:#ffffff;padding:7px 14px;font-size:12px;font-weight:600;">
                <span style="color:#c59b5f;">{html.escape(d.get('case_id',''))}</span> · {html.escape(d.get('sector',''))}
              </div>
              <div style="padding:12px 14px;background:#ffffff;">
                <div style="font-size:15px;font-weight:700;color:#0f172a;">
                  {html.escape(d.get('company',''))}
                  <span style="display:inline-block;margin-left:8px;padding:2px 8px;background:#eef2ff;color:#3730a3;border-radius:4px;font-size:11.5px;">{html.escape(d.get('round',''))} · {html.escape(d.get('amount',''))}</span>
                </div>
                <div style="font-size:12px;color:#64748b;margin:6px 0;">投资方：{html.escape(d.get('investors',''))} ｜ 来源：{html.escape(d.get('source',''))}</div>
                <ul style="margin:6px 0 6px 16px;padding:0;">{hl_li}</ul>
                <a href="{url}" style="font-size:12px;color:#1d4ed8;text-decoration:none;">查看原文 ↗</a>
              </div>
            </div>"""
    else:
        deals_html = '<p style="color:#64748b;font-size:13px;">本统计窗口内暂未收录大额消费一级市场融资披露。</p>'

    # 重点要闻前 8
    news_html = ""
    for n in news[:8]:
        url = html.escape(n.get("url") or REPORT_WEB_URL)
        news_html += f"""
        <div style="padding:10px 0;border-bottom:1px dashed #e2e8f0;">
          <div style="font-size:11.5px;color:#64748b;margin-bottom:3px;">
            <span style="background:#eff6ff;color:#1c355e;padding:1px 6px;border-radius:3px;font-weight:600;">{html.escape(n.get('sector',''))}</span>
            &nbsp;{html.escape(n.get('source',''))} · {html.escape(n.get('published_at',''))}
          </div>
          <a href="{url}" style="font-size:14px;font-weight:700;color:#0f172a;text-decoration:none;">{html.escape(n.get('title',''))}</a>
          <div style="font-size:12px;color:#475569;margin-top:4px;padding-left:8px;border-left:2px solid #c59b5f;">{html.escape(n.get('takeaway',''))}</div>
        </div>"""

    daily_cost = float(cost.get("cost_cny") or 0.0)
    total_tokens = int(cost.get("total_tokens") or 0)
    model_name = str(cost.get("model") or "rule-engine")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8" /></head>
<body style="margin:0;padding:0;background:#f5f6f8;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;">
  <div style="max-width:720px;margin:20px auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
    <div style="background:#0b1629;color:#ffffff;padding:22px 26px;border-bottom:3px solid #c59b5f;">
      <div style="font-size:11px;letter-spacing:1.4px;color:#c59b5f;font-weight:600;">CONSUMER RESEARCH DAILY · {html.escape(meta.get('issue_code',''))}</div>
      <h1 style="margin:6px 0 8px;font-size:22px;">消费行业投研日报（{html.escape(meta.get('report_date_cn',''))} {html.escape(meta.get('weekday',''))}）</h1>
      <div style="font-size:12px;color:#cbd5e1;">
        {html.escape(meta.get('period_tag',''))} ｜ 覆盖区间：{html.escape(meta.get('window_label',''))}
      </div>
      <div style="font-size:11.5px;color:#a7f3d0;margin-top:6px;">
        本次 AI 刷新消耗：¥{daily_cost:.4f}（{total_tokens:,} tokens · {html.escape(model_name)}）
      </div>
    </div>

    <div style="padding:22px 26px;">
      <div style="background:#f8fafc;border-left:4px solid #112240;padding:14px 16px;border-radius:0 6px 6px 0;margin-bottom:20px;">
        <div style="font-size:11px;font-weight:700;color:#1c355e;letter-spacing:1px;">EXECUTIVE SUMMARY · 今日核心研判</div>
        <div style="font-size:16px;font-weight:700;color:#0f172a;margin:6px 0 8px;">{html.escape(analysis.get('executive_headline',''))}</div>
        <ul style="margin:0 0 0 18px;padding:0;">{bullets_html}</ul>
      </div>

      <h2 style="font-size:16px;color:#0b1629;border-bottom:2px solid #112240;padding-bottom:6px;margin:22px 0 12px;">01 二级市场行情与板块表现</h2>
      <table style="width:100%;border-collapse:separate;border-spacing:6px 0;margin-bottom:14px;"><tr>{idx_cells}</tr></table>

      <div style="font-size:13px;font-weight:700;color:#112240;margin:12px 0 6px;">核心消费细分板块（Top 6）</div>
      <table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:14px;">
        <thead>
          <tr style="background:#f8fafc;color:#64748b;font-size:12px;">
            <th style="text-align:left;padding:7px 10px;">板块</th>
            <th style="text-align:right;padding:7px 10px;">涨跌幅</th>
            <th style="text-align:right;padding:7px 10px;">相对深成指 Alpha</th>
            <th style="text-align:left;padding:7px 10px;">基准/领涨</th>
          </tr>
        </thead>
        <tbody>{sec_rows}</tbody>
      </table>

      <div style="font-size:13px;font-weight:700;color:#112240;margin:12px 0 6px;">代表性消费龙头涨跌速览（领涨 &amp; 领跌）</div>
      <table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:18px;">
        <thead>
          <tr style="background:#f8fafc;color:#64748b;font-size:12px;">
            <th style="text-align:left;padding:7px 10px;">标的</th>
            <th style="text-align:left;padding:7px 10px;">市场/赛道</th>
            <th style="text-align:right;padding:7px 10px;">最新价</th>
            <th style="text-align:right;padding:7px 10px;">当日涨跌</th>
            <th style="text-align:right;padding:7px 10px;">YTD</th>
          </tr>
        </thead>
        <tbody>{leader_rows}</tbody>
      </table>

      <h2 style="font-size:16px;color:#0b1629;border-bottom:2px solid #112240;padding-bottom:6px;margin:22px 0 12px;">02 一级市场投融资案例（共 {len(deals)} 起）</h2>
      {deals_html}

      <h2 style="font-size:16px;color:#0b1629;border-bottom:2px solid #112240;padding-bottom:6px;margin:22px 0 12px;">03 消费行业重点要闻（精选 {min(8, len(news))} / {len(news)} 条）</h2>
      {news_html}

      <div style="text-align:center;margin:26px 0 10px;">
        <a href="{REPORT_WEB_URL}" style="display:inline-block;background:#112240;color:#f3d5a5;padding:12px 28px;border-radius:6px;text-decoration:none;font-weight:700;font-size:14px;">查看完整交互式在线研报（含15日走势图与历史归档）↗</a>
      </div>
    </div>

    <div style="background:#f8fafc;padding:14px 26px;font-size:11.5px;color:#64748b;border-top:1px solid #e2e8f0;">
      生成时间：{html.escape(meta.get('generated_at',''))} ｜ 数据来源：腾讯财经、东方财富、36氪/投资界/FBIF/晚点等严选公开媒体。仅供投研参考，不构成投资建议。
    </div>
  </div>
</body>
</html>"""


def main() -> None:
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    if not smtp_user or not smtp_pass:
        logger.info("未配置 SMTP_USER / SMTP_PASS，跳过邮件推送（网页报告不受影响）。")
        return

    smtp_host = os.getenv("SMTP_HOST", "").strip() or _infer_smtp_host(smtp_user)
    smtp_port = int(os.getenv("SMTP_PORT", "465").strip() or "465")

    raw_to = os.getenv("EMAIL_TO", "").strip()
    recipients = [x.strip() for x in raw_to.split(",") if x.strip()] if raw_to else list(DEFAULT_EMAIL_RECIPIENTS)

    root = Path(__file__).resolve().parent.parent
    latest_path = root / "docs" / "data" / "latest.json"
    if not latest_path.exists():
        logger.warning("未找到 %s，取消发送邮件。", latest_path)
        return

    report = json.loads(latest_path.read_text(encoding="utf-8"))
    meta = report.get("meta", {})
    headline = (report.get("analysis") or {}).get("executive_headline", "消费行业投研日报")

    subject = f"【消费投研日报 {meta.get('report_date','')} {meta.get('weekday','')}】{headline[:38]}"
    html_body = render_email_html(report)

    msg = MIMEMultipart("alternative")
    msg["From"] = f"消费投研日报 <{smtp_user}>"
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = Header(subject, "utf-8")
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    logger.info("正在通过 %s:%d 发送日报邮件至 %s ...", smtp_host, smtp_port, ", ".join(recipients))
    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=25) as server:
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipients, msg.as_string())
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=25) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipients, msg.as_string())

    logger.info("邮件发送成功！共发送 %d 个收件人。", len(recipients))


if __name__ == "__main__":
    main()
