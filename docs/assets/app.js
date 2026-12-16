/* 消费行业投研日报 · 前端渲染与交互逻辑 */
(function () {
  "use strict";

  const state = {
    manifest: null,
    report: null,
    marketFilter: "ALL",
    sortField: "pct",
    newsSector: "全部",
  };

  const $ = (id) => document.getElementById(id);

  function fmtPct(val, showSign = true) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
    const num = Number(val);
    const sign = showSign && num > 0 ? "+" : "";
    return `${sign}${num.toFixed(2)}%`;
  }

  function pctClass(val) {
    if (val === null || val === undefined) return "flat";
    const num = Number(val);
    if (num > 0) return "up";
    if (num < 0) return "down";
    return "flat";
  }

  function escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderSparkline(values, pct) {
    if (!Array.isArray(values) || values.length < 2) {
      return '<span class="pct-flat">—</span>';
    }
    const w = 84;
    const h = 26;
    const pad = 2;
    const min = Math.min(...values);
    const max = Math.max(...values);
    const span = max - min || 1;

    const pts = values
      .map((v, i) => {
        const x = pad + (i / (values.length - 1)) * (w - pad * 2);
        const y = h - pad - ((v - min) / span) * (h - pad * 2);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");

    const color = pct > 0 ? "#c81e1e" : pct < 0 ? "#0e7c55" : "#64748b";
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">
      <polyline fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="${pts}" />
    </svg>`;
  }

  function showBanner(msg) {
    const el = $("statusBanner");
    if (!msg) {
      el.classList.add("hidden");
      return;
    }
    el.textContent = msg;
    el.classList.remove("hidden");
  }

  function renderHeader(report) {
    const meta = report.meta || {};
    const analysis = report.analysis || {};
    const cost = analysis.cost || {};

    $("issueCode").textContent = `ISSUE ${meta.issue_code || "—"}`;
    $("periodTag").textContent = meta.period_tag || "每日晨报";
    $("windowLabel").textContent = `覆盖区间：${meta.window_label || "—"}`;

    const costEl = $("costBadge");
    if (costEl) {
      const dailyCost = Number(cost.cost_cny || 0);
      const totalTokens = Number(cost.total_tokens || 0);
      const totalCost = state.manifest && state.manifest.total_cost_cny !== undefined
        ? Number(state.manifest.total_cost_cny)
        : dailyCost;
      const modelLabel = cost.model && cost.model !== "rule-engine" ? cost.model : "规则引擎";
      costEl.textContent = `本次刷新 ¥${dailyCost.toFixed(4)} (${totalTokens.toLocaleString("zh-CN")} tok · ${modelLabel}) ｜ 累计 ¥${totalCost.toFixed(4)}`;
      costEl.title = `模型：${modelLabel}\n输入：${(cost.prompt_tokens || 0).toLocaleString()} tokens（缓存命中：${(cost.cache_hit_tokens || 0).toLocaleString()}）\n输出：${(cost.completion_tokens || 0).toLocaleString()} tokens\n计价：${cost.pricing_note || "默认口径"}`;
    }

    $("footerMeta").textContent = `本期生成时间：${meta.generated_at || "—"} · 引擎：${analysis.mode_label || "规则引擎"} · 每日 09:00 CST 自动更新（周一自动覆盖上周五及周末）。`;
  }

  function renderSummary(report) {
    const analysis = report.analysis || {};
    const secondary = report.secondary || {};
    const stats = secondary.stats || {};
    const primary = report.primary || {};
    const news = report.industry_news || [];

    $("execHeadline").textContent = analysis.executive_headline || "消费行业投研日报";
    $("execBullets").innerHTML = (analysis.executive_bullets || [])
      .map((b) => `<li>${escapeHtml(b)}</li>`)
      .join("");

    const kpiA = $("kpiAPct");
    kpiA.textContent = fmtPct(stats.avg_a_pct);
    kpiA.className = `kpi-value ${pctClass(stats.avg_a_pct)}`;

    const kpiHk = $("kpiHkPct");
    kpiHk.textContent = fmtPct(stats.avg_hk_pct);
    kpiHk.className = `kpi-value ${pctClass(stats.avg_hk_pct)}`;

    $("kpiASub").textContent = `全部龙头 ${stats.leader_up ?? 0} 涨 / ${stats.leader_down ?? 0} 跌`;
    $("kpiHkSub").textContent = stats.top_gainer
      ? `领涨：${stats.top_gainer.name} (${fmtPct(stats.top_gainer.pct)})`
      : "港股核心消费标的";

    const dealCount = (primary.deals || []).length;
    const ipoCount = (primary.ipo_ma_events || []).length;
    $("kpiDeals").textContent = `${dealCount} 起`;
    $("kpiIpoSub").textContent = `IPO / 并购动态 ${ipoCount} 条`;

    $("kpiNews").textContent = `${news.length} 条`;
    $("kpiTradeDate").textContent = `行情截至 ${secondary.trade_date || "—"}`;
  }

  function renderSecondary(report) {
    const sec = report.secondary || {};
    const analysis = report.analysis || {};

    $("secondaryTradeNote").textContent = `行情截至 ${sec.trade_date || "—"} 收盘 · 涨红跌绿 · YTD 以上年末收盘价为基数`;

    // 1. 基准指数
    const indices = sec.indices || [];
    $("indicesGrid").innerHTML = indices
      .map((idx) => {
        const cls = pctClass(idx.pct);
        const ytdCls = pctClass(idx.ytd_pct);
        return `
          <div class="index-card">
            <div class="idx-top">
              <span class="idx-name">${escapeHtml(idx.name)}</span>
              <span class="mkt-tag ${idx.market === "HK" ? "hk" : ""}">${idx.market === "HK" ? "港股" : "A股"}</span>
            </div>
            <div class="idx-mid">
              <div class="idx-price">${Number(idx.price || 0).toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</div>
              ${renderSparkline(idx.sparkline, idx.pct)}
            </div>
            <div class="idx-stats">
              <span>当日 <strong class="pct-${cls}">${fmtPct(idx.pct)}</strong></span>
              <span>YTD <strong class="pct-${ytdCls}">${fmtPct(idx.ytd_pct)}</strong></span>
            </div>
          </div>
        `;
      })
      .join("");

    // 2. 消费板块
    const sectors = sec.sectors || [];
    $("sectorsGrid").innerHTML = sectors.length
      ? sectors
          .map((s) => {
            const cls = pctClass(s.pct);
            const alphaCls = pctClass(s.alpha_pct);
            const alphaSign = s.alpha_pct > 0 ? "+" : "";
            const breadthHtml =
              s.up_count !== null && s.up_count !== undefined
                ? `<span>${s.up_count}涨/${s.down_count ?? 0}跌</span>`
                : `<span>点位 ${Number(s.index_value || 0).toFixed(2)}</span>`;
            const leadHtml =
              s.source === "腾讯行业指数"
                ? `口径：${escapeHtml(s.lead_stock || "中证/ETF指数")} (${escapeHtml(s.code || "")})`
                : `领涨：${escapeHtml(s.lead_stock || "—")} ${s.lead_stock ? fmtPct(s.lead_stock_pct) : ""}`;
            return `
              <div class="sector-card ${cls}">
                <div class="sector-head">
                  <span class="sector-name">${escapeHtml(s.name)}</span>
                  <span class="sector-pct pct-${cls}">${fmtPct(s.pct)}</span>
                </div>
                <div class="sector-meta">
                  <span>Alpha <strong class="pct-${alphaCls}">${alphaSign}${Number(s.alpha_pct || 0).toFixed(2)}pct</strong></span>
                  ${breadthHtml}
                </div>
                <div class="sector-lead">${leadHtml}</div>
              </div>
            `;
          })
          .join("")
      : '<div class="empty-state">暂无消费细分板块行情数据</div>';

    // 3. 龙头表格
    renderLeadersTable();

    // 4. 二级核心发现
    $("secondaryInsights").innerHTML = (analysis.secondary_insights || [])
      .map((item) => `<li>${escapeHtml(item)}</li>`)
      .join("");
  }

  function renderLeadersTable() {
    if (!state.report) return;
    const allLeaders = (state.report.secondary && state.report.secondary.leaders) || [];
    let rows = allLeaders.filter((x) => state.marketFilter === "ALL" || x.market === state.marketFilter);

    const field = state.sortField;
    rows = [...rows].sort((a, b) => {
      const av = a[field] === null || a[field] === undefined ? -999999 : Number(a[field]);
      const bv = b[field] === null || b[field] === undefined ? -999999 : Number(b[field]);
      return bv - av;
    });

    const upCount = rows.filter((x) => x.pct > 0).length;
    $("leaderSummary").textContent = `当前展示 ${rows.length} 只标的（${upCount} 只收涨）`;

    $("leadersBody").innerHTML = rows
      .map((s, idx) => {
        const cls = pctClass(s.pct);
        const w1Cls = pctClass(s.w1_pct);
        const ytdCls = pctClass(s.ytd_pct);
        const star = idx === 0 && s.pct > 0 && field === "pct" ? '<span class="stock-star" title="当日领涨">★</span>' : "";
        return `
          <tr>
            <td>
              <span class="stock-name">${escapeHtml(s.name)}</span>${star}
              <span class="stock-code">${escapeHtml(s.display_code || s.code)}</span>
            </td>
            <td><span class="mkt-tag ${s.market === "HK" ? "hk" : ""}">${s.market === "HK" ? "港股" : "A股"}</span></td>
            <td><span class="sector-pill">${escapeHtml(s.sector)}</span></td>
            <td class="num">${escapeHtml(s.currency || "")}${Number(s.price || 0).toFixed(2)}</td>
            <td class="num"><span class="pct-badge ${cls}">${fmtPct(s.pct)}</span></td>
            <td class="num pct-${w1Cls}">${fmtPct(s.w1_pct)}</td>
            <td class="num pct-${ytdCls}">${fmtPct(s.ytd_pct)}</td>
            <td class="num">${s.market_cap_bn ? Number(s.market_cap_bn).toLocaleString("zh-CN", { maximumFractionDigits: 0 }) : "—"}</td>
            <td class="center">${renderSparkline(s.sparkline, s.pct)}</td>
          </tr>
        `;
      })
      .join("");
  }

  function renderPrimary(report) {
    const primary = report.primary || {};
    const deals = primary.deals || [];
    const ipos = primary.ipo_ma_events || [];

    $("primaryHeadlineBar").textContent = `📊 ${primary.headline || "本期消费一级市场动态"}`;

    $("dealsGrid").innerHTML = deals.length
      ? deals
          .map((d) => {
            const hl = (d.highlights || []).map((h) => `<li>${escapeHtml(h)}</li>`).join("");
            const linkHtml = d.url
              ? `<a class="source-link" href="${escapeHtml(d.url)}" target="_blank" rel="noopener noreferrer">查看原文 ↗</a>`
              : "";
            return `
              <article class="deal-card">
                <div class="deal-bar">
                  <span class="case-tag">${escapeHtml(d.case_id)}</span>
                  <span>${escapeHtml(d.sector)}</span>
                </div>
                <div class="deal-body">
                  <div class="deal-header">
                    <h3 class="deal-company">${escapeHtml(d.company)}</h3>
                    <span class="deal-round-pill">${escapeHtml(d.round)}</span>
                  </div>
                  <div class="deal-amount-row">
                    <span class="deal-amount">${escapeHtml(d.amount)}</span>
                    <span class="deal-title-sub">${escapeHtml(d.title)}</span>
                  </div>
                  <div class="deal-meta-grid">
                    <span class="deal-meta-label">投资方</span>
                    <span class="deal-meta-val">${escapeHtml(d.investors)}</span>
                    <span class="deal-meta-label">赛道</span>
                    <span class="deal-meta-val">${escapeHtml(d.sector)}</span>
                    <span class="deal-meta-label">披露时间</span>
                    <span class="deal-meta-val">${escapeHtml(d.published_at || d.published_date)}</span>
                  </div>
                  <div class="deal-highlights-title">亮点解读</div>
                  <ul class="deal-highlights">${hl}</ul>
                  <div class="deal-footer">
                    <span>来源：${escapeHtml(d.source)}</span>
                    ${linkHtml}
                  </div>
                </div>
              </article>
            `;
          })
          .join("")
      : '<div class="empty-state">本统计窗口内暂未收录公开披露的消费一级市场大额融资案例，请查看下方一级市场观察与退出端动态。</div>';

    $("primaryNotes").innerHTML = (primary.notes || []).map((n) => `<li>${escapeHtml(n)}</li>`).join("");

    $("ipoList").innerHTML = ipos.length
      ? ipos
          .map(
            (e) => `
          <div class="ipo-item">
            <a class="ipo-title" href="${escapeHtml(e.url || "#")}" target="_blank" rel="noopener noreferrer">${escapeHtml(e.title)}</a>
            <div class="ipo-meta">
              <span class="news-sector-tag">${escapeHtml(e.sector)}</span>
              <span>${escapeHtml(e.source)}</span>
              <span>${escapeHtml(e.published_at)}</span>
            </div>
          </div>
        `
          )
          .join("")
      : '<p class="section-note">本统计窗口内暂无新增消费企业 IPO 挂牌或重大并购公告。</p>';
  }

  function renderNews(report) {
    const items = report.industry_news || [];
    const sectors = ["全部", ...Array.from(new Set(items.map((x) => x.sector)))];

    if (!sectors.includes(state.newsSector)) {
      state.newsSector = "全部";
    }

    $("newsSectorTabs").innerHTML = sectors
      .map(
        (sec) =>
          `<button type="button" class="chip-btn ${sec === state.newsSector ? "active" : ""}" data-sector="${escapeHtml(sec)}">${escapeHtml(sec)}</button>`
      )
      .join("");

    const filtered = state.newsSector === "全部" ? items : items.filter((x) => x.sector === state.newsSector);
    $("newsGrid").innerHTML = filtered.length
      ? filtered
          .map(
            (n) => `
          <article class="news-card">
            <div class="news-meta">
              <span class="news-sector-tag">${escapeHtml(n.sector)}</span>
              <span>${escapeHtml(n.source)} · ${escapeHtml(n.published_at)}</span>
            </div>
            <a class="news-title" href="${escapeHtml(n.url || "#")}" target="_blank" rel="noopener noreferrer">${escapeHtml(n.title)}</a>
            ${n.summary ? `<p class="news-summary">${escapeHtml(n.summary)}</p>` : ""}
            ${n.takeaway ? `<div class="news-takeaway"><strong>投研视角：</strong>${escapeHtml(n.takeaway)}</div>` : ""}
          </article>
        `
          )
          .join("")
      : '<div class="empty-state">该细分赛道本期暂无重点新闻。</div>';
  }

  function renderAll(report) {
    state.report = report;
    renderHeader(report);
    renderSummary(report);
    renderSecondary(report);
    renderPrimary(report);
    renderNews(report);
  }

  async function loadReport(path) {
    try {
      showBanner("");
      const resp = await fetch(`${path}?t=${Date.now()}`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      renderAll(data);
    } catch (err) {
      showBanner(`加载报告数据失败（${err.message}）。如为本地直接双击打开，请通过本地 HTTP 服务或 GitHub Pages 访问。`);
    }
  }

  async function init() {
    // 绑定控件事件
    $("printBtn").addEventListener("click", () => window.print());

    $("marketFilter").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn) return;
      document.querySelectorAll("#marketFilter .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.marketFilter = btn.dataset.market;
      renderLeadersTable();
    });

    $("sortSelect").addEventListener("change", (e) => {
      state.sortField = e.target.value;
      renderLeadersTable();
    });

    $("newsSectorTabs").addEventListener("click", (e) => {
      const btn = e.target.closest(".chip-btn");
      if (!btn) return;
      state.newsSector = btn.dataset.sector;
      renderNews(state.report);
    });

    $("dateSelect").addEventListener("change", (e) => {
      const val = e.target.value;
      loadReport(val === "latest" ? "data/latest.json" : val);
    });

    // 导航点击与滚动自动高亮
    const navLinks = document.querySelectorAll(".nav-link");
    navLinks.forEach((link) => {
      link.addEventListener("click", () => {
        navLinks.forEach((l) => l.classList.remove("active"));
        link.classList.add("active");
      });
    });

    if ("IntersectionObserver" in window) {
      const sections = document.querySelectorAll(".report-section[id]");
      const observer = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              const id = entry.target.getAttribute("id");
              navLinks.forEach((l) => {
                l.classList.toggle("active", l.getAttribute("href") === `#${id}`);
              });
            }
          });
        },
        { rootMargin: "-25% 0px -65% 0px", threshold: 0 }
      );
      sections.forEach((sec) => observer.observe(sec));
    }

    // 加载历史归档清单
    try {
      const mResp = await fetch(`data/manifest.json?t=${Date.now()}`);
      if (mResp.ok) {
        const manifest = await mResp.json();
        state.manifest = manifest;
        const select = $("dateSelect");
        select.innerHTML = (manifest.reports || [])
          .map((r, i) => {
            const tag = r.is_weekend_rollup ? " [周一汇总]" : "";
            const latestLabel = i === 0 ? " (最新)" : "";
            return `<option value="${escapeHtml(r.file)}">${escapeHtml(r.date)} ${escapeHtml(r.weekday)}${tag}${latestLabel}</option>`;
          })
          .join("");
      }
    } catch (_) {
      // manifest 不存在时直接读取 latest.json
    }

    await loadReport("data/latest.json");
  }

  document.addEventListener("DOMContentLoaded", init);
})();
