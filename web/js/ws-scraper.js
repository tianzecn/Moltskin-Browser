/* Moltskin Scraper Hub & 14-Platform CLI Acquisition Marketplace.
 * Split from web/js/workspaces.js for clean vertical workspace isolation.
 */
(function () {
  "use strict";

  /* ---------------- 5. 数据采集工作台（网址/关键词搜索/子链接深挖/AI提取/结果导出） ---------------- */
  let scraperDash = null;
  let sjSourceMode = "urls"; // 'urls' | 'search' | 'sublinks'
  let sjActiveFields = ["handle", "display_name", "platform", "followers", "email", "bio_summary"];

  const SCRAPER_TPL_FIELDS = {
    ai_prompt: ["title", "email", "phone", "price", "summary"],
    kol_contact: ["handle", "display_name", "platform", "followers", "email", "bio_summary"],
    b2b_lead_directory: ["company_name", "website", "email", "phone", "social_links", "summary"],
    ecommerce_product_reviews: ["product_title", "price", "rating", "review_count", "pain_points"],
    article_markdown: ["title", "published_date", "word_count", "summary", "markdown_body"],
    list_table_items: ["page_title", "item_count", "items_list", "sublinks", "prices"],
    social_pain_points: ["topic_title", "author_handle", "pain_points", "high_intent_quotes", "views_or_votes"],
    job_listing: ["role_or_title", "company_or_poster", "salary_or_budget", "location", "email", "summary"],
    custom_schema: ["title", "price", "email", "phone", "summary"],
  };

  const SCRAPER_SCENARIO_PRESETS = [
    {
      id: "kw_search",
      tpl: "b2b_lead_directory",
      srcMode: "search",
      chipLabel: "关键词搜客户/达人",
      icon: "search",
      color: "#2563eb",
      defaultName: "Google 关键词搜索获客",
    },
    {
      id: "ai_free",
      tpl: "ai_prompt",
      srcMode: "urls",
      chipLabel: "AI 自由提取网页",
      icon: "bolt",
      color: "#7c3aed",
      defaultName: "AI 自定义提取任务",
      urlPlaceholder: "https://example.com/pricing\nhttps://competitor.io/features",
    },
    {
      id: "kol",
      tpl: "kol_contact",
      srcMode: "urls",
      chipLabel: "TikTok / IG 找达人",
      icon: "tiktok",
      color: "#09090b",
      defaultName: "社媒达人合作邮箱采集",
      urlPlaceholder: "https://www.tiktok.com/@creator_one\nhttps://www.tiktok.com/@creator_two",
    },
    {
      id: "b2b",
      tpl: "b2b_lead_directory",
      srcMode: "sublinks",
      chipLabel: "官网 / 黄页找邮箱",
      icon: "web",
      color: "#0284c7",
      defaultName: "企业官网与目录深挖联系方式",
      urlPlaceholder: "https://directory-example.com/suppliers?page={1..3}",
    },
    {
      id: "amz",
      tpl: "ecommerce_product_reviews",
      srcMode: "urls",
      chipLabel: "Amazon 抓价格差评",
      icon: "amazon",
      color: "#232F3E",
      defaultName: "电商商品价格与差评采集",
      urlPlaceholder: "https://www.amazon.com/dp/B0CX92M8LP\nhttps://www.amazon.com/dp/B09V3KXJPB",
    },
    {
      id: "md",
      tpl: "article_markdown",
      srcMode: "urls",
      chipLabel: "文章正文转 Markdown",
      icon: "doc",
      color: "#0f766e",
      defaultName: "行业文章转存 Markdown",
      urlPlaceholder: "https://blog.example.com/post-1\nhttps://news.ycombinator.com/...",
    },
  ];

  const FIELD_LABELS_ZH = {
    handle: "达人账号",
    author_handle: "作者账号",
    display_name: "昵称",
    company_name: "公司/站点",
    platform: "平台",
    followers: "粉丝数",
    email: "邮箱",
    phone: "电话",
    website: "网址",
    social_links: "社媒主页",
    bio_summary: "主页简介",
    summary: "正文摘要",
    topic_title: "帖子标题",
    pain_points: "差评/痛点",
    high_intent_quotes: "求推荐原话",
    views_or_votes: "互动热度",
    product_title: "商品名称",
    price: "价格",
    prices: "价格列表",
    rating: "星级评分",
    review_count: "评论数",
    title: "文章标题",
    published_date: "发布日期",
    word_count: "正文字数",
    markdown_body: "Markdown 全文",
    page_title: "页面标题",
    item_count: "列表条数",
    items_list: "列表内容",
    sublinks: "子链接",
    role_or_title: "岗位/标题",
    company_or_poster: "公司/发布方",
    salary_or_budget: "薪资/预算",
    location: "地区",
  };

  function scraperJobStatusBadge(st) {
    const map = {
      ready: ["待开始", ""],
      running: ["采集中", "accent"],
      completed: ["已完成", "ok"],
      paused_cooldown: ["遇验证已暂停", "warn"],
      failed: ["执行异常", "danger"],
    };
    const [label, cls] = map[st] || [st || "待开始", ""];
    return `<span class="ops-badge ${cls}">${esc(label)}</span>`;
  }

  async function downloadAuthedFile(urlPath, filename, okMsg) {
    try {
      const res = await fetch(urlPath, { headers: { Authorization: "Bearer " + TOKEN } });
      if (!res.ok) throw new Error("导出失败");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
      if (okMsg) toast(okMsg);
    } catch (err) {
      toast(err.message, true);
    }
  }

  function syncSjSourceModeUi(mode) {
    sjSourceMode = ["urls", "search", "sublinks"].includes(mode) ? mode : "urls";
    document.querySelectorAll("#sjSourceModeTabs [data-sj-src]").forEach((b) => {
      b.classList.toggle("active", b.dataset.sjSrc === sjSourceMode);
    });
    if ($("sjUrlsPane")) $("sjUrlsPane").hidden = sjSourceMode === "search";
    if ($("sjSearchPane")) $("sjSearchPane").hidden = sjSourceMode !== "search";
    if ($("sjUrlsLabel")) {
      $("sjUrlsLabel").textContent = sjSourceMode === "sublinks"
        ? "目录页 / 列表页网址（将自动打开页面并点进里面的子链接抓取详情）"
        : "要抓取的网页链接（每行 1 个，支持 {1..5} 自动翻页）";
    }
    if ($("sjOptSublinks")) {
      if (sjSourceMode === "sublinks" || sjSourceMode === "search") $("sjOptSublinks").checked = true;
    }
  }

  function renderSjFieldChips() {
    const tpl = $("sjTemplate")?.value || "kol_contact";
    const isAi = tpl === "ai_prompt";
    if ($("sjAiPromptWrap")) $("sjAiPromptWrap").hidden = !isAi;
    if ($("sjFieldChipsWrap")) $("sjFieldChipsWrap").hidden = isAi;
    if ($("sjFields")) $("sjFields").value = sjActiveFields.join(", ");
    const listEl = $("sjFieldChipsList");
    if (!listEl || isAi) return;
    const baseCandidates = [...new Set([...(SCRAPER_TPL_FIELDS[tpl] || []), ...sjActiveFields])];
    listEl.innerHTML = baseCandidates.map((f) => {
      const on = sjActiveFields.includes(f);
      const lbl = FIELD_LABELS_ZH[f] || f;
      return `<button type="button" class="sj-field-chip${on ? " is-on" : ""}" data-sj-toggle-field="${esc(f)}">
        <span>${on ? "✓" : "+"}</span><span>${esc(lbl)}</span>
      </button>`;
    }).join("");
  }

  function syncSjTemplateUi(tpl) {
    sjActiveFields = [...(SCRAPER_TPL_FIELDS[tpl] || SCRAPER_TPL_FIELDS.custom_schema)];
    if ($("sjOptMarkdown")) $("sjOptMarkdown").checked = tpl === "article_markdown";
    renderSjFieldChips();
  }

  function openScraperJobModal(presetIdOrTpl = "kol_contact") {
    $("scraperJobForm")?.reset();
    const preset = SCRAPER_SCENARIO_PRESETS.find((p) => p.id === presetIdOrTpl || p.tpl === presetIdOrTpl);
    const tpl = preset ? preset.tpl : (SCRAPER_TPL_FIELDS[presetIdOrTpl] ? presetIdOrTpl : "kol_contact");
    const srcMode = preset?.srcMode || "urls";
    if ($("sjTemplate")) $("sjTemplate").value = tpl;
    syncSjSourceModeUi(srcMode);
    syncSjTemplateUi(tpl);
    if ($("sjName") && preset) $("sjName").placeholder = `留空自动命名，如：${preset.defaultName}`;
    if ($("sjUrls") && preset?.urlPlaceholder) $("sjUrls").placeholder = preset.urlPlaceholder;
    if ($("sjSubmitBtn")) $("sjSubmitBtn").textContent = "开始抓取";

    const eligibleIds = new Set((scraperDash?.eligible_profiles || []).map((x) => x.id));
    const sorted = [...(state.profiles || [])]
      .filter((p) => Boolean(p.store_guard_enabled) || !eligibleIds.size || eligibleIds.has(p.id))
      .sort((a, b) => profileSeq(a.id) - profileSeq(b.id));
    if ($("sjPoolGrid")) {
      $("sjPoolGrid").innerHTML = sorted.map((p) => {
        const guarded = Boolean(p.store_guard_enabled);
        return `<label class="pool-check-item${guarded ? " guarded" : ""}">
          <input type="checkbox" name="sjPoolPid" value="${esc(p.id)}" ${guarded ? "disabled" : ""}>
          <span>#${profileSeq(p.id)} ${esc(p.name)}${guarded ? " · 跨境店铺已排除" : ""}</span>
        </label>`;
      }).join("") || `<div class="muted" style="font-size:12px">暂无可用小号窗口</div>`;
    }
    openModal("scraperJobMask");
  }

  function renderLiveOpenWindowBar() {
    const bar = $("scraperLiveOpenBar");
    const btnWrap = $("slRunningWinButtons");
    if (!bar || !btnWrap || !scraperDash) return;
    const running = (scraperDash.eligible_profiles || []).filter((p) => Boolean(p.is_running) || p.status === "running");
    if (!running.length) {
      bar.hidden = true;
      return;
    }
    bar.hidden = false;
    btnWrap.innerHTML = running.map((p) => {
      const seq = profileSeq(p.id);
      return `<button class="btn small primary" type="button" data-sl-capture="${esc(p.id)}">抓取 #${seq} ${esc(p.name)}</button>`;
    }).join("");
  }

  function renderScraperResultsPage() {
    if (!scraperDash) return;
    const jobs = scraperDash.jobs || [];
    const curFilter = $("scraperRecJobFilter")?.value || "all";
    if ($("scraperRecJobFilter")) {
      $("scraperRecJobFilter").innerHTML = `<option value="all">全部任务结果</option>` +
        jobs.map((j) => `<option value="${esc(j.id)}"${j.id === curFilter ? " selected" : ""}>${esc(j.name)} (${j.record_count || 0})</option>`).join("");
    }

    const q = ($("scraperRecSearch")?.value || "").trim().toLowerCase();
    let recs = scraperDash.records || [];
    if (q) {
      recs = recs.filter((r) => {
        const hay = `${r.source_url || ""} ${r.job_name || ""} ${JSON.stringify(r.data || {})}`.toLowerCase();
        return hay.includes(q);
      });
    }

    if ($("scraperRecordsCount")) $("scraperRecordsCount").textContent = `共 ${recs.length} 条结果`;
    if ($("scraperSelectAllRecs")) $("scraperSelectAllRecs").checked = false;
    const tbody = $("scraperRecordsRows");
    if (!tbody) return;

    if (!recs.length) {
      tbody.innerHTML = `<tr><td colspan="5">
        <div class="panel-empty-clean" style="padding:36px 20px">
          <span class="empty-badge"><svg class="i"><use href="#i-export"/></svg></span>
          <strong>当前暂无采集结果</strong>
          <span>在「网页数据采集」中按网址、按关键词搜索或 AI 提取后，所有结果都会汇总在这里支持导出 Excel 与 Markdown</span>
        </div>
      </td></tr>`;
      return;
    }

    tbody.innerHTML = recs.map((r) => {
      const d = r.data || {};
      const emailVal = String(d.email || d["邮箱"] || "").trim();
      const shotFile = String(d.screenshot_file || "").trim();
      const hasMd = Boolean(d.markdown_body);
      const kvPairs = Object.entries(d)
        .filter(([k, v]) => k !== "markdown_body" && k !== "screenshot_file" && v !== null && v !== undefined && String(v).trim() !== "" && String(v).trim() !== "—")
        .slice(0, 5)
        .map(([k, v]) => {
          const lbl = FIELD_LABELS_ZH[k] || k;
          return `<span style="margin-right:10px;display:inline-block"><strong style="color:var(--text);font-weight:580">${esc(lbl)}：</strong>${esc(String(v).slice(0, 72))}</span>`;
        })
        .join("");
      const extraPills = [
        hasMd ? '<span class="ops-badge accent" style="margin-right:6px">含 Markdown 全文</span>' : "",
      ].join("");
      return `<tr>
        <td><input type="checkbox" class="scr-rec-cb" value="${esc(r.id)}" ${r.exported_to_social ? "" : "checked"}></td>
        <td>
          <div style="font-weight:560;white-space:nowrap;overflow:hidden;text-overflow:ellipsis"><a href="${esc(r.source_url)}" target="_blank" rel="noopener" style="color:var(--text);text-decoration:none" title="${esc(r.source_url)}">${esc(r.source_url)}</a></div>
          <div class="muted" style="font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(r.job_name || "")}${r.profile_name ? ` · ${esc(r.profile_name)}` : ""}</div>
        </td>
        <td style="font-size:12px;color:var(--muted);line-height:1.55;word-break:break-word">${extraPills}${kvPairs || "—"}</td>
        <td class="nowrap">
          ${r.exported_to_social ? '<span class="ops-badge ok">已转跟进</span>' : '<span class="ops-badge">未跟进</span>'}
        </td>
        <td style="text-align:right;white-space:nowrap"><div class="action-cell" style="justify-content:flex-end;gap:4px">
          ${shotFile ? `<button class="btn small" type="button" data-scr-shot="${esc(shotFile)}">看截图</button>` : ""}
          ${emailVal ? `<button class="btn small" type="button" data-scr-copy-email="${esc(emailVal)}" title="复制邮箱 ${esc(emailVal)}">复制邮箱</button>` : ""}
          ${!r.exported_to_social ? `<button class="btn small" type="button" data-scr-push-one="${esc(r.id)}">去跟进</button>` : ""}
          <button class="icon-btn danger" type="button" data-scr-del-rec="${esc(r.id)}" title="删除此条记录" aria-label="删除记录">${icon("trash")}</button>
        </div></td>
      </tr>`;
    }).join("");
  }

  function renderPresetChipIcon(iconKey) {
    if (iconKey === "search") return `<svg class="ln" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>`;
    if (iconKey === "bolt") return `<svg class="ln" viewBox="0 0 24 24" aria-hidden="true"><path d="M9.937 15.5A2 2 0 0 0 8.5 14.063l-6.135-1.582a.5.5 0 0 1 0-.962L8.5 9.936A2 2 0 0 0 9.937 8.5l1.582-6.135a.5.5 0 0 1 .963 0L14.063 8.5A2 2 0 0 0 15.5 9.937l6.135 1.581a.5.5 0 0 1 0 .964L15.5 14.063a2 2 0 0 0-1.437 1.437l-1.582 6.135a.5.5 0 0 1-.963 0z"/></svg>`;
    if (iconKey === "web") return `<svg class="ln" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/></svg>`;
    if (iconKey === "doc") return `<svg class="ln" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M8 13h8M8 17h5"/></svg>`;
    return brandIcon(iconKey);
  }

  function renderScraperHub() {
    if (!scraperDash) return;
    const s = scraperDash.summary || {};
    setNavBadge("navScraperJobs", s.total_jobs || 0);
    setNavBadge("navScraperRecs", s.total_records || 0);

    // 1. 6-Scenario Quick-Create Strip
    const scenGrid = $("scraperScenarioGrid");
    if (scenGrid) {
      scenGrid.innerHTML = SCRAPER_SCENARIO_PRESETS.map((sc) => {
        return `<button class="aiw-plat-btn" type="button" data-scr-preset="${esc(sc.id)}" title="快速新建：${esc(sc.defaultName)}">
          <span class="aiw-plat-ico" style="background:${sc.color}">${renderPresetChipIcon(sc.icon)}</span>
          <span>${esc(sc.chipLabel)}</span>
          <svg class="i aiw-plat-plus" aria-hidden="true"><use href="#i-plus"/></svg>
        </button>`;
      }).join("");
    }

    // 2. Live Running-Window Quick Bar + Results Page
    renderLiveOpenWindowBar();
    renderScraperResultsPage();

    const quickRecBtn = $("scraperQuickViewRecsBtn");
    if (quickRecBtn) {
      if ((s.total_records || 0) > 0) {
        quickRecBtn.hidden = false;
        quickRecBtn.textContent = `已抓 ${s.total_records} 条结果${s.email_records_count ? `（${s.email_records_count} 个邮箱）` : ""} · 查看导出 →`;
      } else {
        quickRecBtn.hidden = true;
      }
    }

    // 3. Jobs Table
    const tplFilter = $("scraperJobTplFilter")?.value || "all";
    let jobs = scraperDash.jobs || [];
    if (tplFilter !== "all") {
      jobs = jobs.filter((j) => j.template_key === tplFilter);
    }
    if ($("scraperJobsCount")) $("scraperJobsCount").textContent = `共 ${jobs.length} 个任务`;

    const jobsBody = $("scraperJobsRows");
    if (!jobsBody) return;
    if (!jobs.length) {
      jobsBody.innerHTML = `<tr><td colspan="5">
        <div class="panel-empty-clean" style="padding:36px 20px">
          <span class="empty-badge"><svg class="i"><use href="#i-bolt"/></svg></span>
          <strong>暂无网页采集任务</strong>
          <span>点击上方快捷场景（支持关键词自动搜索、目录深挖子链接、文章转 Markdown、AI 自由提取）或点击右上角「新建采集」</span>
        </div>
      </td></tr>`;
      return;
    }

    jobsBody.innerHTML = jobs.map((j) => {
      const pct = j.progress_total ? Math.round((j.progress_done / j.progress_total) * 100) : 0;
      const poolCnt = (j.pool_profile_ids || []).length || s.eligible_pool_windows || 0;
      const opts = j.options || {};
      const featTags = [
        opts.source_mode === "search" ? "关键词搜索" : "",
        opts.follow_sublinks ? "深挖子页" : "",
        opts.save_markdown ? "转MD" : "",
        opts.save_screenshot ? "存截图" : "",
      ].filter(Boolean).join(" · ");
      return `<tr>
        <td>
          <div style="font-weight:580;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(j.name)}">${esc(j.name)}</div>
          <div class="muted" style="font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(j.template_label)}${featTags ? ` · ${esc(featTags)}` : ""}</div>
        </td>
        <td class="muted" style="font-size:12px">
          <div>${poolCnt} 个窗口轮流抓 · 每 ${j.rotate_every_n_urls} 页换号</div>
          <div style="font-size:11px">${j.swap_out_after ? "抓完自动休眠省内存" : "保持窗口打开"}</div>
        </td>
        <td style="font-variant-numeric:tabular-nums">
          <strong>${j.progress_done} / ${j.progress_total}</strong>
          <div class="muted" style="font-size:11px">${pct}% · <span>已存 ${j.record_count || 0} 条</span></div>
        </td>
        <td>
          <div style="margin-bottom:2px">${scraperJobStatusBadge(j.status)}</div>
          <div class="muted" style="font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(j.cooldown_reason || "")}">${esc(j.cooldown_reason || "可随时开始采集")}</div>
        </td>
        <td style="text-align:right;white-space:nowrap"><div class="action-cell" style="justify-content:flex-end;gap:4px">
          <button class="btn small primary" type="button" data-scr-run="${esc(j.id)}">开始采集</button>
          <button class="btn small" type="button" data-scr-view-recs="${esc(j.id)}">看结果</button>
          <button class="icon-btn danger" type="button" data-scr-del-job="${esc(j.id)}" title="删除任务" aria-label="删除任务">${icon("trash")}</button>
        </div></td>
      </tr>`;
    }).join("");
  }

  window.loadScraperHub = async function loadScraperHub() {
    try {
      if (!state.profiles?.length && typeof refresh === "function") {
        await refresh({ silent: true }).catch(() => {});
      }
      const jf = $("scraperRecJobFilter")?.value || "all";
      const qs = jf && jf !== "all" ? `?job_id=${encodeURIComponent(jf)}` : "";
      scraperDash = await api(`/scraper-ops/dashboard${qs}`);
      renderScraperHub();
    } catch (err) {
      toast(err.message, true);
    }
  };

  $("scraperJobTplFilter")?.addEventListener("change", renderScraperHub);
  $("scraperRefreshBtn")?.addEventListener("click", () => window.loadScraperHub());
  $("scraperRecJobFilter")?.addEventListener("change", () => window.loadScraperHub());
  $("scraperRecSearch")?.addEventListener("input", renderScraperResultsPage);
  $("scraperSelectAllRecs")?.addEventListener("change", (e) => {
    const checked = e.target.checked;
    document.querySelectorAll("#scraperRecordsRows .scr-rec-cb").forEach((cb) => { cb.checked = checked; });
  });

  // Rich Modal Interactions
  $("sjSourceModeTabs")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-sj-src]");
    if (btn) syncSjSourceModeUi(btn.dataset.sjSrc);
  });
  $("sjTemplate")?.addEventListener("change", () => syncSjTemplateUi($("sjTemplate").value));
  $("sjInsertPageRangeBtn")?.addEventListener("click", () => {
    const ta = $("sjUrls");
    if (!ta) return;
    const cur = ta.value.trim();
    ta.value = cur ? `${cur}\nhttps://example.com/list?page={1..5}` : "https://example.com/list?page={1..5}";
    ta.focus();
  });
  $("scraperJobForm")?.addEventListener("click", (e) => {
    const aiEx = e.target.closest("[data-sj-ai-ex]");
    if (aiEx && $("sjAiPrompt")) {
      $("sjAiPrompt").value = aiEx.dataset.sjAiEx;
      $("sjAiPrompt").focus();
      return;
    }
    const chip = e.target.closest("[data-sj-toggle-field]");
    if (chip) {
      const f = chip.dataset.sjToggleField;
      if (sjActiveFields.includes(f)) {
        if (sjActiveFields.length > 1) sjActiveFields = sjActiveFields.filter((x) => x !== f);
      } else {
        sjActiveFields.push(f);
      }
      renderSjFieldChips();
    }
  });
  function appendCustomSjField() {
    const inp = $("sjAddCustomFieldInput");
    const val = (inp?.value || "").trim();
    if (!val) return;
    if (!sjActiveFields.includes(val)) sjActiveFields.push(val);
    inp.value = "";
    renderSjFieldChips();
  }
  $("sjAddCustomFieldBtn")?.addEventListener("click", appendCustomSjField);
  $("sjAddCustomFieldInput")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); appendCustomSjField(); }
  });

  $("scraperNewJobBtn")?.addEventListener("click", () => openScraperJobModal("kol_contact"));
  $("scraperQuickViewRecsBtn")?.addEventListener("click", () => go("scraper-results"));
  $("scraperGoCliBtn")?.addEventListener("click", () => go("scraper-cli"));
  $("sjAutoStart")?.addEventListener("change", () => {
    if ($("sjSubmitBtn")) $("sjSubmitBtn").textContent = $("sjAutoStart").checked ? "开始抓取" : "保存任务";
  });

  $("scraperJobForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const submitBtn = $("sjSubmitBtn");
    if (submitBtn) submitBtn.disabled = true;
    try {
      const poolIds = [...document.querySelectorAll('input[name="sjPoolPid"]:checked')].map((el) => el.value);
      const autoStart = Boolean($("sjAutoStart")?.checked);
      const searchMaxSub = Number($("sjMaxSublinks")?.value ?? 5);
      const followSub = sjSourceMode === "search"
        ? (searchMaxSub > 0 || Boolean($("sjOptSublinks")?.checked))
        : (sjSourceMode === "sublinks" || Boolean($("sjOptSublinks")?.checked));
      const created = await api("/scraper-ops/jobs", {
        method: "POST",
        body: JSON.stringify({
          name: $("sjName").value.trim(),
          template_key: $("sjTemplate").value,
          source_mode: sjSourceMode,
          search_platform: $("sjSearchPlatform")?.value || "google",
          keywords: $("sjKeywords")?.value?.trim() || "",
          target_urls: $("sjUrls")?.value?.trim() || "",
          ai_prompt: $("sjAiPrompt")?.value?.trim() || "",
          schema_fields: sjActiveFields,
          follow_sublinks: followSub,
          max_sublinks: searchMaxSub > 0 ? searchMaxSub : 5,
          extract_contacts: Boolean($("sjOptContacts")?.checked),
          save_markdown: Boolean($("sjOptMarkdown")?.checked),
          save_screenshot: Boolean($("sjOptScreenshot")?.checked),
          pool_profile_ids: poolIds,
          rotate_every_n_urls: Number($("sjRotateN").value) || 5,
          scroll_rounds: Number($("sjScrollRounds")?.value ?? 2),
          swap_out_after: $("sjSwapAfter").value === "1",
          webhook_url: $("sjWebhook")?.value?.trim() || "",
        }),
      });
      closeModal("scraperJobMask");
      if (autoStart && created?.id) {
        toast("已开始网页采集任务（自动轮换小号，抓完休眠释放内存）…");
        await api(`/scraper-ops/jobs/${created.id}/run`, {
          method: "POST",
          body: JSON.stringify({ async_run: true, reset_progress: true }),
        });
        setTimeout(() => { if (state.page === "scraper-hub") window.loadScraperHub(); }, 1600);
      } else {
        toast("已保存采集任务");
      }
      window.loadScraperHub();
    } catch (err) {
      toast(err.message, true);
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  });

  async function pushSelectedScraperRecords(ids) {
    if (!ids.length) {
      toast("请先勾选要转去跟进的记录", true);
      return;
    }
    try {
      const res = await api("/scraper-ops/records/push-to-social", {
        method: "POST",
        body: JSON.stringify({ record_ids: ids }),
      });
      toast(`已将 ${res.pushed_count} 条线索转去社媒跟进，并生成联系草稿`);
      window.loadScraperHub();
    } catch (err) { toast(err.message, true); }
  }

  $("scraperPushSocialBtn")?.addEventListener("click", () => {
    const ids = [...document.querySelectorAll("#scraperRecordsRows .scr-rec-cb:checked")].map((el) => el.value);
    pushSelectedScraperRecords(ids);
  });

  $("srCopyEmailsBtn")?.addEventListener("click", async () => {
    const emails = [...new Set(
      (scraperDash?.records || [])
        .flatMap((r) => String(r.data?.email || r.data?.["邮箱"] || "").split(","))
        .map((x) => x.trim())
        .filter(Boolean)
    )];
    if (!emails.length) return toast("当前结果中还没有提取到邮箱地址", true);
    await navigator.clipboard.writeText(emails.join("\n")).catch(() => {});
    toast(`已复制全部 ${emails.length} 个去重邮箱到剪贴板`);
  });

  $("scraperExportCsvBtn")?.addEventListener("click", () => {
    const jf = $("scraperRecJobFilter")?.value || "all";
    const qs = jf !== "all" ? `?job_id=${encodeURIComponent(jf)}` : "";
    downloadAuthedFile(`/api/v1/scraper-ops/records/export.csv${qs}`, `moltskin-scraper-${new Date().toISOString().slice(0, 10)}.csv`, "已导出 Excel (CSV) 文件");
  });
  $("scraperExportJsonlBtn")?.addEventListener("click", () => {
    const jf = $("scraperRecJobFilter")?.value || "all";
    const qs = jf !== "all" ? `?job_id=${encodeURIComponent(jf)}` : "";
    downloadAuthedFile(`/api/v1/scraper-ops/records/export.jsonl${qs}`, `moltskin-scraper-${new Date().toISOString().slice(0, 10)}.jsonl`, "已导出 JSONL 文件");
  });
  $("scraperExportMdBtn")?.addEventListener("click", () => {
    const jf = $("scraperRecJobFilter")?.value || "all";
    const qs = jf !== "all" ? `?job_id=${encodeURIComponent(jf)}` : "";
    downloadAuthedFile(`/api/v1/scraper-ops/records/export.md${qs}`, `moltskin-scraper-${new Date().toISOString().slice(0, 10)}.md`, "已导出 Markdown 文档");
  });

  $("page-scraper-hub")?.addEventListener("click", async (e) => {
    const capBtn = e.target.closest("[data-sl-capture]");
    if (capBtn) {
      const pid = capBtn.dataset.slCapture;
      const tpl = $("slLiveTemplate")?.value || "kol_contact";
      capBtn.disabled = true;
      try {
        toast("正在从已打开窗口提取当前页面…");
        const res = await api("/scraper-ops/capture-live", {
          method: "POST",
          body: JSON.stringify({ profile_id: pid, template_key: tpl, save_record: true }),
        });
        const banner = $("slLiveResultBanner");
        if (res.blocked_by_verification) {
          toast(res.warning || "当前页面正在显示人机验证，已自动停下", true);
        } else {
          const emails = res.emails || [];
          if (banner) {
            banner.hidden = false;
            banner.innerHTML = `<div class="ecom-probe-box" style="flex-direction:row;align-items:center;justify-content:space-between;flex-wrap:wrap;padding:9px 12px">
              <span style="font-size:12.5px"><strong>✓ 已抓取入库：</strong>${esc(res.page_title || res.page_url)}${emails.length ? ` · 邮箱 <strong>${esc(emails[0])}</strong>` : ""}</span>
              <div style="display:flex;gap:6px">
                ${emails.length ? `<button class="btn small" type="button" data-sl-copy-em="${esc(emails.join(", "))}">复制邮箱</button>` : ""}
                <button class="btn small primary" type="button" data-scr-goto="scraper-results">查看结果 →</button>
              </div>
            </div>`;
          }
          toast(`抓取成功${emails.length ? `（提取到邮箱：${emails[0]}）` : ""}`);
          await window.loadScraperHub();
        }
      } catch (err) {
        toast(err.message, true);
      } finally {
        capBtn.disabled = false;
      }
      return;
    }
    const copyEmBtn = e.target.closest("[data-sl-copy-em]");
    if (copyEmBtn) {
      await navigator.clipboard.writeText(copyEmBtn.dataset.slCopyEm || "").catch(() => {});
      toast(`已复制邮箱：${copyEmBtn.dataset.slCopyEm}`);
      return;
    }
    const presetBtn = e.target.closest("[data-scr-preset]");
    if (presetBtn) {
      openScraperJobModal(presetBtn.dataset.scrPreset);
      return;
    }
    if (e.target.closest("[data-scr-new-job]")) {
      openScraperJobModal("kol_contact");
      return;
    }
    const gotoBtn = e.target.closest("[data-scr-goto]");
    if (gotoBtn) {
      go(gotoBtn.dataset.scrGoto);
      return;
    }
    const runBtn = e.target.closest("[data-scr-run]");
    if (runBtn) {
      try {
        toast("已开始采集（多窗口自动轮换，抓完自动休眠省内存）…");
        await api(`/scraper-ops/jobs/${runBtn.dataset.scrRun}/run`, {
          method: "POST",
          body: JSON.stringify({ async_run: true, reset_progress: true }),
        });
        setTimeout(() => { if (state.page === "scraper-hub") window.loadScraperHub(); }, 1500);
      } catch (err) { toast(err.message, true); }
      return;
    }
    const viewBtn = e.target.closest("[data-scr-view-recs]");
    if (viewBtn) {
      if ($("scraperRecJobFilter")) $("scraperRecJobFilter").value = viewBtn.dataset.scrViewRecs;
      go("scraper-results");
      return;
    }
    const delJob = e.target.closest("[data-scr-del-job]");
    if (delJob) {
      try {
        await api(`/scraper-ops/jobs/${delJob.dataset.scrDelJob}`, { method: "DELETE" });
        toast("已删除采集任务");
        window.loadScraperHub();
      } catch (err) { toast(err.message, true); }
    }
  });

  $("page-scraper-results")?.addEventListener("click", async (e) => {
    const shotBtn = e.target.closest("[data-scr-shot]");
    if (shotBtn) {
      try {
        const res = await fetch(`/api/v1/scraper-ops/screenshots/${encodeURIComponent(shotBtn.dataset.scrShot)}`, {
          headers: { Authorization: "Bearer " + TOKEN },
        });
        if (!res.ok) throw new Error("截图读取失败");
        const blob = await res.blob();
        if ($("scraperShotImg")) $("scraperShotImg").src = URL.createObjectURL(blob);
        openModal("scraperShotMask");
      } catch (err) { toast(err.message, true); }
      return;
    }
    const copyBtn = e.target.closest("[data-scr-copy-email]");
    if (copyBtn) {
      await navigator.clipboard.writeText(copyBtn.dataset.scrCopyEmail || "").catch(() => {});
      toast(`已复制邮箱：${copyBtn.dataset.scrCopyEmail}`);
      return;
    }
    const pushOne = e.target.closest("[data-scr-push-one]");
    if (pushOne) {
      await pushSelectedScraperRecords([pushOne.dataset.scrPushOne]);
      return;
    }
    const delRec = e.target.closest("[data-scr-del-rec]");
    if (delRec) {
      try {
        await api(`/scraper-ops/records/${delRec.dataset.scrDelRec}`, { method: "DELETE" });
        window.loadScraperHub();
      } catch (err) { toast(err.message, true); }
    }
  });

  /* ---------------- 5.5 多平台 CLI 极速采集工作台（14 平台 · 211 动作） ---------------- */
  const SCLI_PLATFORM_STYLE = {
    youtube: {
      bg: "#ffffff", fg: "#FF0000", svg: "b-youtube", sizeCls: "wide-glyph",
      desc: "支持关键词搜索、热榜、频道作品与订阅数、双语字幕提取与热门评论",
    },
    tiktok: {
      bg: "#000000", fg: "#ffffff", svg: "b-tiktok-color",
      desc: "支持短视频搜索、趋势热榜、达人主页粉丝量与近期作品提取",
    },
    x: {
      bg: "#000000", fg: "#ffffff", svg: "b-x",
      desc: "支持实时推文搜索、全球趋势榜、大 V 主页推文与完整回复串",
    },
    instagram: {
      bg: "radial-gradient(circle at 30% 107%, #fdf497 0%, #fdf497 5%, #fd5949 45%, #d6249f 60%, #285AEB 90%)",
      fg: "#ffffff", svg: "b-instagram",
      desc: "支持达人主页粉丝/帖子数与简介、单帖详情及话题探索",
    },
    xhs: {
      bg: "#FF2442", fg: "#ffffff", svg: "b-xiaohongshu", sizeCls: "wide-glyph",
      desc: "支持种草笔记搜索、发现页热榜、博主主页粉丝与笔记详情提取",
    },
    douyin: {
      bg: "#000000", fg: "#ffffff", svg: "b-tiktok-color",
      desc: "支持抖音视频搜索、实时热榜、达人主页粉丝获赞与作品列表",
    },
    bilibili: {
      bg: "#00AEEC", fg: "#ffffff", svg: "b-bilibili",
      desc: "支持视频搜索、全站热门、UP 主主页粉丝投稿、单视频数据与热评",
    },
    amazon: {
      bg: "#232F3E", fg: "#ffffff", svg: "b-amazon-color",
      desc: "支持选品关键词搜索（价格/星级/评论数）与 ASIN 商品详情抓取",
    },
    linkedin: {
      bg: "#ffffff", fg: "#0A66C2", svg: "b-linkedin", sizeCls: "full-bleed",
      desc: "支持 B2B 行业动态搜索、全球职位搜索与人物/企业主页提取",
    },
    reddit: {
      bg: "#ffffff", fg: "#FF4500", svg: "b-reddit", sizeCls: "wide-glyph",
      desc: "支持社区口碑痛点搜索与指定 Subreddit 热门讨论抓取",
    },
    github: {
      bg: "#181717", fg: "#ffffff", svg: "b-github",
      desc: "支持开源仓库 Star/Fork 详情、关键词搜索与 Trending 趋势榜",
    },
    threads: {
      bg: "#000000", fg: "#ffffff", svg: "b-threads",
      desc: "支持 Threads 用户主页与帖子、回复转发、关键词搜索与账号发现",
    },
    facebook: {
      bg: "#1877F2", fg: "#ffffff", svg: "b-facebook", sizeCls: "full-bleed",
      desc: "支持公共主页动态、视频与 Reels、帖子搜索、小组发现与 Marketplace 商品",
    },
    hn: {
      bg: "#FF6600", fg: "#ffffff", svg: "b-ycombinator", sizeCls: "full-bleed",
      desc: "支持 Hacker News 首页技术热榜与历史高赞讨论极速检索",
    },
  };

  const SCLI_QUICK_EXAMPLES = {
    youtube: [
      { action: "search", query: "AI agent", label: "搜视频：AI agent" },
      { action: "channel", query: "@JeffSu", label: "查频道作品：@JeffSu" },
      { action: "transcript", query: "FwOTs4UxQS4", label: "提字幕：FwOTs4UxQS4" },
    ],
    tiktok: [
      { action: "search", query: "desk setup", label: "搜视频：desk setup" },
      { action: "profile", query: "@tiktok", label: "查达人：@tiktok" },
      { action: "trending", query: "", label: "看 TikTok 热榜" },
    ],
    x: [
      { action: "search", query: "AI browser agent", label: "搜推文：AI browser agent" },
      { action: "profile", query: "@OpenAI", label: "查主页：@OpenAI" },
    ],
    instagram: [
      { action: "profile", query: "@instagram", label: "查主页：@instagram" },
      { action: "search", query: "minimalistdesk", label: "探话题：#minimalistdesk" },
    ],
    xhs: [
      { action: "search", query: "桌面好物", label: "搜笔记：桌面好物" },
      { action: "hot", query: "", label: "看发现页热榜" },
    ],
    douyin: [
      { action: "hot", query: "", label: "看抖音实时热榜" },
      { action: "search", query: "效率工具", label: "搜视频：效率工具" },
    ],
    bilibili: [
      { action: "hot", query: "", label: "看 B 站全站热门" },
      { action: "user", query: "946974", label: "查 UP 主投稿：946974" },
      { action: "video", query: "BV1ypkyzWEus", label: "查视频：BV1ypkyzWEus" },
    ],
    amazon: [
      { action: "search", query: "usb c hub", label: "搜商品：usb c hub" },
      { action: "product", query: "B09B8V1LZ3", label: "查 ASIN：B09B8V1LZ3" },
    ],
    linkedin: [
      { action: "jobs", query: "AI Engineer", label: "搜职位：AI Engineer" },
      { action: "search", query: "B2B SaaS growth", label: "搜动态：B2B SaaS" },
    ],
    reddit: [
      { action: "hot", query: "LocalLLaMA", label: "看热帖：r/LocalLLaMA" },
      { action: "search", query: "anti detect browser", label: "搜讨论：anti detect browser" },
    ],
    github: [
      { action: "repo", query: "yushui2022/Moltskin-Browser", label: "查本仓库：Moltskin-Browser" },
      { action: "trending", query: "", label: "看 GitHub Trending" },
    ],
    threads: [
      { action: "profile", query: "@zuck", label: "查主页：@zuck" },
      { action: "search", query: "AI agent", label: "搜帖子：AI agent" },
    ],
    facebook: [
      { action: "page", query: "nasa", label: "查主页：nasa" },
      { action: "search", query: "ai tools", label: "搜帖子：ai tools" },
    ],
    hn: [
      { action: "top", query: "", label: "看 HN 首页热榜" },
      { action: "search", query: "chromium", label: "搜技术帖：chromium" },
    ],
  };

  const SCLI_STORE_KEY = "moltskin.scli.state.v3";
  const SCLI_HISTORY_KEY = "moltskin.scli.history.v1";
  const SCLI_PLAT_ORDER = ["youtube", "tiktok", "douyin", "xhs", "bilibili", "x", "instagram", "amazon", "linkedin", "reddit", "threads", "facebook", "github", "hn"];
  const SCLI_CAT_ICON = { search: "search", trending: "bolt", user_info: "at", post: "window", comment: "send", transcript: "list", shop: "tag", jobs: "folder", hashtag: "at", discover: "globe", media: "window", live: "bolt", ads: "tag", utility: "list", relation: "at" };
  const SCLI_LOGIN_TEXT = { none: "免登录", recommended: "建议登录", required: "需登录" };
  const SCLI_ITEM_METRICS = [
    ["views", "播放"], ["play", "播放"], ["likes", "赞"], ["points", "热度"], ["stars", "Stars"],
    ["stars_today", "今日"], ["comments", "评论"], ["danmaku", "弹幕"], ["price", "价格"], ["rating", "评分"],
    ["reviews", "评价"], ["location", "地点"], ["published", "时间"], ["duration", "时长"],
  ];
  const SCLI_META_LABELS = {
    name: "账号名称", handle: "账号标识", subscribers: "订阅 / 粉丝", followers: "粉丝数", following: "关注数",
    likes: "获赞总数", videos: "作品数", posts: "帖子数", notes: "笔记数", bio: "主页简介", description: "简介",
  };

  function scliLoadJson(key, fallback) {
    try { return JSON.parse(localStorage.getItem(key) || "") || fallback; } catch (_) { return fallback; }
  }
  const scliPrefs = Object.assign(
    {
      filters: { plat: "all", cat: "all", route: "all", login: "all" },
      queryByKey: {}, profileByPlat: {}, lastMsByKey: {}, limit: 8, swap: false, fmt: "table", view: "table", tab: "result",
    },
    scliLoadJson(SCLI_STORE_KEY, {}),
  );
  let scliHistory = scliLoadJson(SCLI_HISTORY_KEY, []);
  const scliSavePrefs = () => { try { localStorage.setItem(SCLI_STORE_KEY, JSON.stringify(scliPrefs)); } catch (_) { /* quota */ } };

  let scliDirectory = null;
  let scliEndpoints = [];
  let scliSearch = "";
  let scliPlatform = "youtube";
  let scliAction = "search";
  let scliViewMode = scliPrefs.view || "table";
  let scliTab = scliPrefs.tab === "result" ? "result" : (scliPrefs.tab || "result");
  const scliRuns = new Map();
  let scliTicker = null;

  const scliKey = (p = scliPlatform, a = scliAction) => `${p}:${a}`;
  const scliCurrentRun = () => scliRuns.get(scliKey()) || null;
  const scliCurrentResult = () => { const r = scliCurrentRun(); return r && r.status === "ok" ? r.result : null; };
  const scliEndpoint = (p = scliPlatform, a = scliAction) => scliEndpoints.find((e) => e.platform === p && e.key === a) || null;

  function renderScliPlatIcon(p, extraCls = "") {
    const st = SCLI_PLATFORM_STYLE[p] || { bg: "#475569", fg: "#ffffff", short: (p || "?").slice(0, 1).toUpperCase() };
    const cls = ["scli-plat-ico", st.sizeCls, extraCls].filter(Boolean).join(" ");
    const style = `background:${st.bg || "#475569"};color:${st.fg || "#fff"}`;
    return st.svg
      ? `<span class="${cls}" style="${style}"><svg aria-hidden="true"><use href="#${st.svg}"/></svg></span>`
      : `<span class="${cls}" style="${style}">${esc(st.short || "S")}</span>`;
  }

  /* ---------- 粘贴链接识别 ---------- */
  function scliDetectFromInput(raw) {
    const v = String(raw || "").trim();
    if (!v) return null;
    if (/^BV[0-9A-Za-z]{10}$/.test(v)) return { platform: "bilibili", action: "video" };
    if (/^B0[0-9A-Z]{8}$/.test(v)) return { platform: "amazon", action: "product" };
    let u;
    try { u = new URL(/^https?:\/\//i.test(v) ? v : `https://${v}`); } catch (_) { return null; }
    if (!/\.[a-z]{2,}$/i.test(u.hostname)) return null;
    const h = u.hostname.replace(/^www\.|^m\./, "");
    const path = u.pathname;
    if (h === "youtu.be" || (h.endsWith("youtube.com") && (path.startsWith("/watch") || path.startsWith("/shorts/")))) return { platform: "youtube", action: "transcript" };
    if (h.endsWith("youtube.com") && /^\/(@|c\/|channel\/)/.test(path)) return { platform: "youtube", action: "channel" };
    if (h === "x.com" || h === "twitter.com") {
      if (/\/status\/\d+/.test(path)) return { platform: "x", action: "thread" };
      if (/^\/[A-Za-z0-9_]{1,15}\/?$/.test(path)) return { platform: "x", action: "profile" };
    }
    if (h.endsWith("tiktok.com")) {
      if (/\/video\/\d+/.test(path)) return { platform: "tiktok", action: "video" };
      if (path.startsWith("/@")) return { platform: "tiktok", action: "profile" };
    }
    if (h.endsWith("instagram.com")) {
      if (/^\/(p|reel)\//.test(path)) return { platform: "instagram", action: "post" };
      if (/^\/[A-Za-z0-9_.]+\/?$/.test(path)) return { platform: "instagram", action: "profile" };
    }
    if (h.endsWith("xiaohongshu.com")) {
      if (/\/(explore|discovery\/item)\//.test(path)) return { platform: "xhs", action: "note" };
      if (path.startsWith("/user/profile")) return { platform: "xhs", action: "user" };
    }
    if (h.endsWith("douyin.com")) {
      if (path.startsWith("/video/")) return { platform: "douyin", action: "video" };
      if (path.startsWith("/user/")) return { platform: "douyin", action: "profile" };
    }
    if (h === "space.bilibili.com") return { platform: "bilibili", action: "user" };
    if (h.endsWith("bilibili.com") && /\/video\/BV/.test(path)) return { platform: "bilibili", action: "video" };
    if (/(^|\.)amazon\./.test(h) && /\/(dp|gp\/product)\//.test(path)) return { platform: "amazon", action: "product" };
    if (h.endsWith("linkedin.com") && /^\/(in|company)\//.test(path)) return { platform: "linkedin", action: "profile" };
    if (h.endsWith("reddit.com") && /^\/r\/[^/]+/.test(path)) return { platform: "reddit", action: "hot", query: path.split("/")[2] };
    if (h === "github.com" && /^\/[^/]+\/[^/]+/.test(path)) return { platform: "github", action: "repo", query: path.split("/").slice(1, 3).join("/") };
    if (h === "threads.com" || h === "threads.net") {
      if (/\/post\//.test(path)) return { platform: "threads", action: "post" };
      if (path.startsWith("/@")) return { platform: "threads", action: "profile" };
    }
    if (h === "facebook.com" || h === "fb.com" || h === "fb.watch") {
      if (/\/(posts|videos|reel|permalink)/.test(path)) return { platform: "facebook", action: "post" };
      if (/^\/[A-Za-z0-9.]+\/?$/.test(path)) return { platform: "facebook", action: "page" };
    }
    if (h === "news.ycombinator.com") return { platform: "hn", action: "top", query: "" };
    return null;
  }

  /* ---------- 市场：筛选与卡片 ---------- */
  function scliMatches(ep, f = scliPrefs.filters, q = scliSearch) {
    if (f.plat !== "all" && ep.platform !== f.plat) return false;
    if (f.cat !== "all" && ep.category !== f.cat) return false;
    if (f.route !== "all" && ep.route !== f.route) return false;
    if (f.login === "none" && ep.login !== "none") return false;
    if (f.login === "login" && ep.login === "none") return false;
    if (q) {
      const shown = [ep.siteLabel, ep.title, ep.label, ep.description, ep.category_label];
      const translated = window.MoltskinI18n ? shown.map((text) => window.MoltskinI18n.t(text || "")) : [];
      const hay = [ep.platform, ep.key, ep.endpoint, ...shown, ...translated, ...(ep.fields || [])].join(" ").toLowerCase();
      return q.toLowerCase().split(/\s+/).filter(Boolean).every((t) => hay.includes(t));
    }
    return true;
  }

  function scliPill({ attr, value, active, label, count, iconHtml }) {
    return `<button type="button" class="smk-pill${active ? " active" : ""}" ${attr}="${esc(value)}" role="tab" aria-selected="${active}">
      ${iconHtml || ""}<span>${esc(label)}</span>${typeof count === "number" ? `<em>${count}</em>` : ""}
    </button>`;
  }

  function renderScliStats() {
    const el = $("scliStats");
    if (!el) return;
    const api = scliEndpoints.filter((e) => e.route === "api").length;
    const free = scliEndpoints.filter((e) => e.login === "none").length;
    const plats = new Set(scliEndpoints.map((e) => e.platform)).size;
    el.innerHTML = [
      `${plats} 平台`,
      `${api} 公共直连`,
      `${free} 免登录`,
    ].map((t) => `<span>${esc(t)}</span>`).join(`<i aria-hidden="true">·</i>`);
  }

  function renderScliFilters() {
    const f = scliPrefs.filters;
    const base = (key) => scliEndpoints.filter((e) => scliMatches(e, { ...f, [key]: "all" }));
    const platPool = base("plat");
    const catPool = base("cat");
    const sites = [...(scliDirectory?.sites || [])].sort((a, b) => SCLI_PLAT_ORDER.indexOf(a.platform) - SCLI_PLAT_ORDER.indexOf(b.platform));

    const platRow = $("scliPlatformGrid");
    if (platRow) {
      platRow.innerHTML = scliPill({ attr: "data-scli-plat", value: "all", active: f.plat === "all", label: "全部", count: platPool.length,
        iconHtml: `<svg class="i" aria-hidden="true"><use href="#i-layers"/></svg>` })
        + sites.map((s) => scliPill({
          attr: "data-scli-plat", value: s.platform, active: f.plat === s.platform, label: s.label.replace(/\s*\(.*\)$/, ""),
          count: platPool.filter((e) => e.platform === s.platform).length, iconHtml: renderScliPlatIcon(s.platform, "xs"),
        })).join("");
    }
    const catRow = $("scliCategoryRow");
    if (catRow) {
      catRow.innerHTML = scliPill({ attr: "data-scli-cat", value: "all", active: f.cat === "all", label: "全部", count: catPool.length,
        iconHtml: `<svg class="i" aria-hidden="true"><use href="#i-grid2"/></svg>` })
        + (scliDirectory?.categories || []).map((c) => {
          const n = catPool.filter((e) => e.category === c.key).length;
          return scliPill({ attr: "data-scli-cat", value: c.key, active: f.cat === c.key, label: c.label, count: n,
            iconHtml: `<svg class="i" aria-hidden="true"><use href="#i-${SCLI_CAT_ICON[c.key] || "tag"}"/></svg>` });
        }).join("");
    }
    document.querySelectorAll("#page-scraper-cli [data-scli-toggle]").forEach((g) => {
      const cur = f[g.dataset.scliToggle];
      g.querySelectorAll("button[data-v]").forEach((b) => b.classList.toggle("active", b.dataset.v === cur));
    });
    const dirty = f.plat !== "all" || f.cat !== "all" || f.route !== "all" || f.login !== "all" || scliSearch;
    if ($("scliResetFilters")) $("scliResetFilters").hidden = !dirty;
  }

  function scliCardHtml(ep) {
    const key = scliKey(ep.platform, ep.key);
    const run = scliRuns.get(key);
    const lastMs = scliPrefs.lastMsByKey[key];
    const latency = typeof lastMs === "number"
      ? `<span class="smk-lat" title="本机上次实测耗时">${lastMs} ms</span>`
      : (ep.benchmark_ms ? `<span class="smk-lat" title="真机实测参考耗时">${ep.benchmark_ms} ms</span>` : "");
    const state = run?.status === "running" ? `<span class="smk-state busy">运行中</span>`
      : run?.status === "ok" ? `<span class="smk-state ok">已有结果</span>`
      : run?.status === "error" ? `<span class="smk-state err">失败</span>`
      : `<span class="smk-card-cta">调试 <span aria-hidden="true">→</span></span>`;
    const epAction = ep.action || ep.cmd || String(ep.endpoint || "").split("/").filter(Boolean).pop() || "";
    return `<button type="button" class="smk-card" draggable="true" data-scli-open="${esc(key)}" data-ep-platform="${esc(ep.platform)}" data-ep-action="${esc(epAction)}" data-ep-endpoint="${esc(ep.endpoint)}" data-ep-title="${esc(ep.title)}" title="点击调试，或拖入右侧 AI 对话直接调用">
      <div class="smk-card-top">
        ${renderScliPlatIcon(ep.platform, "sm")}
        <span class="smk-card-plat">${esc(ep.siteLabel.replace(/\s*\(.*\)$/, ""))}</span>
        <span class="smk-route ${ep.route}">${ep.route === "api" ? "公共直连" : "指纹窗口"}</span>
      </div>
      <div class="smk-card-head">
        <div class="smk-card-title">${esc(ep.title)}</div>
        <code class="smk-card-path">${esc(ep.endpoint)}</code>
      </div>
      <div class="smk-card-desc">${esc(ep.description)}</div>
      <div class="smk-card-foot">
        <div class="smk-card-meta">
          <span class="smk-login ${ep.login}">${esc(SCLI_LOGIN_TEXT[ep.login] || "")}</span>
          ${latency}
        </div>
        ${state}
      </div>
    </button>`;
  }

  function renderScliGrid() {
    const grid = $("scliEndpointGrid");
    if (!grid) return;
    const list = scliEndpoints.filter((e) => scliMatches(e));
    if ($("scliResultCount")) $("scliResultCount").textContent = `共 ${list.length} 个接口${list.length !== scliEndpoints.length ? ` / ${scliEndpoints.length}` : ""}`;
    grid.innerHTML = list.length
      ? list.map(scliCardHtml).join("")
      : `<div class="smk-empty">
          <strong>没有匹配的接口</strong>
          <span>换个关键词，或者<button type="button" class="smk-link" data-scli-reset="1">清除全部筛选</button></span>
        </div>`;
    if (!grid.dataset.dragBound) {
      grid.dataset.dragBound = "1";
      grid.addEventListener("dragstart", (e) => {
        const card = e.target.closest(".smk-card[data-ep-platform]");
        if (!card || !e.dataTransfer) return;
        const payload = JSON.stringify({
          type: "endpoint",
          platform: card.dataset.epPlatform || "",
          action: card.dataset.epAction || "",
          endpoint: card.dataset.epEndpoint || "",
          title: card.dataset.epTitle || "",
        });
        e.dataTransfer.effectAllowed = "copy";
        e.dataTransfer.setData("application/x-moltskin-agent-drop", payload);
        e.dataTransfer.setData("text/plain", payload);
      });
    }
  }

  function renderScliHistory() {
    const row = $("scliHistoryRow");
    if (!row) return;
    const items = scliHistory.slice(0, 8);
    row.hidden = !items.length;
    if (!items.length) { row.innerHTML = ""; return; }
    row.innerHTML = `<span class="smk-recent-label">最近调用</span>` + items.map((h, idx) => {
      const ep = scliEndpoint(h.p, h.a);
      return `<button type="button" class="smk-recent-chip" data-scli-hist="${idx}" title="${esc(ep?.title || h.a)}${h.q ? ` · ${esc(h.q)}` : ""}">
        ${renderScliPlatIcon(h.p, "xs")}<span>${esc(ep?.title || h.a)}${h.q ? ` · ${esc(h.q)}` : ""}</span>${typeof h.count === "number" ? `<em>${h.count}</em>` : ""}
      </button>`;
    }).join("") + `<button type="button" class="smk-link" id="scliHistoryClearBtn">清空</button>`;
  }

  function renderScliMarket() {
    renderScliStats();
    renderScliFilters();
    renderScliHistory();
    renderScliGrid();
    if ($("navScraperCliSites")) $("navScraperCliSites").textContent = String(scliEndpoints.length || 211);
  }

  /* ---------- 调试抽屉 ---------- */
  function scliOpenDrawer(platform, action, { query } = {}) {
    const ep = scliEndpoint(platform, action);
    if (!ep) return;
    const qi = $("scliQueryInput");
    if (qi && $("scliDrawer")?.open) scliPrefs.queryByKey[scliKey()] = qi.value;
    scliPlatform = platform;
    scliAction = action;
    if (qi) qi.value = ep.accepts_query ? (query !== undefined ? query : (scliPrefs.queryByKey[scliKey()] || "")) : "";
    renderScliDrawer();
    const dlg = $("scliDrawer");
    if (dlg && !dlg.open) dlg.showModal();
    if (qi && ep.accepts_query) setTimeout(() => qi.focus(), 30);
  }

  function renderScliDrawer() {
    const ep = scliEndpoint();
    if (!ep) return;
    if ($("scliDrawerIco")) $("scliDrawerIco").innerHTML = renderScliPlatIcon(ep.platform, "lg");
    if ($("scliDrawerPlat")) $("scliDrawerPlat").textContent = `${ep.siteLabel} · ${ep.category_label}`;
    if ($("scliDrawerTitle")) $("scliDrawerTitle").textContent = ep.title;
    if ($("scliDrawerEndpoint")) $("scliDrawerEndpoint").textContent = ep.endpoint;
    if ($("scliDrawerDesc")) $("scliDrawerDesc").textContent = ep.description;
    if ($("scliDrawerBadges")) {
      $("scliDrawerBadges").innerHTML = [
        `<span class="smk-route ${ep.route}">${ep.route === "api" ? "公共直连" : "指纹窗口"}</span>`,
        `<span class="smk-login ${ep.login}">${esc(SCLI_LOGIN_TEXT[ep.login])}</span>`,
        ep.benchmark_ms ? `<span class="smk-lat">实测 ${ep.benchmark_ms} ms</span>` : "",
      ].join("");
    }
    if ($("scliDrawerFields")) {
      $("scliDrawerFields").innerHTML = (ep.fields || []).length
        ? `<span class="smk-fields-label">返回字段</span>` + ep.fields.map((f) => `<code>${esc(f)}</code>`).join("")
        : "";
    }
    const qi = $("scliQueryInput");
    if (qi) {
      qi.disabled = !ep.accepts_query;
      qi.placeholder = ep.accepts_query ? (ep.placeholder || "输入参数…") : "该接口无需参数，直接点击「运行」";
      qi.setAttribute("aria-invalid", "false");
    }
    if ($("scliQueryLabel")) $("scliQueryLabel").textContent = ep.accepts_query ? "query 参数" : "query 参数（无需填写）";
    if ($("scliQueryReq")) {
      $("scliQueryReq").hidden = !ep.accepts_query;
      $("scliQueryReq").textContent = ep.requires_query ? "必填" : "可选";
      $("scliQueryReq").classList.toggle("opt", !ep.requires_query);
    }
    const exRow = $("scliExamplesRow");
    if (exRow) {
      const exs = (SCLI_QUICK_EXAMPLES[ep.platform] || []).filter((x) => x.action === ep.key && x.query);
      exRow.innerHTML = exs.length
        ? `<span class="scli-row-label">示例</span>` + exs.map((x) => `<button type="button" class="scli-ex-chip" data-scli-exq="${esc(x.query)}">${esc(x.query)}</button>`).join("")
        : "";
      exRow.hidden = !exs.length;
    }
    const site = (scliDirectory?.sites || []).find((s) => s.platform === ep.platform);
    const profSel = $("scliProfileSelect");
    if (profSel) {
      const profs = scliDirectory?.eligible_profiles || [];
      const opt = (p) => `<option value="${esc(p.name)}">${esc(p.name)}${p.proxy_id ? " · 已绑代理" : ""}</option>`;
      const running = profs.filter((p) => p.is_running);
      const idle = profs.filter((p) => !p.is_running);
      const collectName = scliDirectory?.collect_window || "";
      profSel.innerHTML = `<option value="">${collectName ? `采集窗口（${esc(collectName)}）` : "未指定（运行时选择）"}</option>`
        + (running.length ? `<optgroup label="运行中 · 秒级复用">${running.map(opt).join("")}</optgroup>` : "")
        + (idle.length ? `<optgroup label="待命窗口">${idle.map(opt).join("")}</optgroup>` : "");
      const want = scliPrefs.profileByPlat[ep.platform] || "";
      profSel.value = [...profSel.options].some((o) => o.value === want) ? want : "";
      profSel.disabled = ep.route === "api" && !want;
      profSel.title = ep.route === "api" ? "该接口默认走公共接口直连；若默认窗口绑定了代理会自动改走窗口以防 IP 泄露" : "";
    }
    if ($("scliLimitSelect")) $("scliLimitSelect").value = String(scliPrefs.limit || 8);
    if ($("scliSwapOutCheck")) $("scliSwapOutCheck").checked = Boolean(scliPrefs.swap);
    if ($("scliCmdFmtSelect")) $("scliCmdFmtSelect").value = scliPrefs.fmt || "table";
    scliSetTab(scliTab);
    updateScliRunButton();
    renderScliResult();
  }

  function scliCurrentParams() {
    const ep = scliEndpoint();
    return {
      platform: scliPlatform,
      action: scliAction,
      query: ep?.accepts_query ? ($("scliQueryInput")?.value || "").trim() : "",
      profile: $("scliProfileSelect")?.value || (scliEndpoint()?.route !== "api" ? (scliDirectory?.collect_window || "") : ""),
      limit: Number($("scliLimitSelect")?.value || 8),
      swap_out_after: Boolean($("scliSwapOutCheck")?.checked),
    };
  }

  function scliBuildCode(kind) {
    const ep = scliEndpoint();
    const p = scliCurrentParams();
    const q = p.query || (ep?.requires_query ? "<关键词/链接>" : "");
    if (kind === "cli") {
      const quote = (s) => (/[\s@/"'&|;<>()$]/.test(s) ? `"${s.replace(/(["\\$`])/g, "\\$1")}"` : s);
      const parts = ["moltskin-browser", "site", p.platform, p.action];
      if (q) parts.push(quote(q));
      if (p.profile) parts.push("--profile", quote(p.profile));
      if (p.limit !== 8) parts.push("--limit", String(p.limit));
      const fmt = $("scliCmdFmtSelect")?.value || "table";
      if (fmt !== "json") parts.push("--format", fmt);
      return parts.join(" ");
    }
    const body = { platform: p.platform, action: p.action };
    if (q) body.query = q;
    if (p.profile) body.profile = p.profile;
    body.limit = p.limit;
    if (p.swap_out_after) body.swap_out_after = true;
    const url = `${location.origin}${scliDirectory?.run_endpoint || "/api/v1/scraper-ops/site-cli/run"}`;
    if (kind === "curl") {
      const json = JSON.stringify(body).replace(/'/g, "'\\''");
      return `curl -s -X POST ${url} \\\n  -H "Authorization: Bearer $MOLTSKIN_TOKEN" \\\n  -H "Content-Type: application/json" \\\n  -d '${json}'`;
    }
    const pyVal = (v) => (typeof v === "boolean" ? (v ? "True" : "False") : JSON.stringify(v));
    const pyBody = Object.entries(body).map(([k, v]) => `        "${k}": ${pyVal(v)},`).join("\n");
    return `import os\nimport httpx\n\nresp = httpx.post(\n    "${url}",\n    headers={"Authorization": f"Bearer {os.environ['MOLTSKIN_TOKEN']}"},\n    json={\n${pyBody}\n    },\n    timeout=60,\n)\ndata = resp.json()["data"]\nprint(data.get("count"), data.get("items", [])[:3])`;
  }

  function scliSetTab(tab) {
    scliTab = tab;
    scliPrefs.tab = tab;
    document.querySelectorAll("#scliDrawer [data-scli-tab]").forEach((b) => b.classList.toggle("active", b.dataset.scliTab === tab));
    const isResult = tab === "result";
    if ($("scliTabResult")) $("scliTabResult").hidden = !isResult;
    if ($("scliTabCode")) $("scliTabCode").hidden = isResult;
    if (!isResult) updateScliCode();
  }

  function updateScliCode() {
    if (scliTab === "result") return;
    if ($("scliCmdPreview")) $("scliCmdPreview").textContent = scliBuildCode(scliTab);
    if ($("scliCmdFmtSelect")) $("scliCmdFmtSelect").hidden = scliTab !== "cli";
    if ($("scliCodeHint")) {
      $("scliCodeHint").textContent = scliTab === "cli"
        ? "在终端运行（需本机 Moltskin 服务已启动）"
        : "本机 HTTP 接口 · 将 $MOLTSKIN_TOKEN 替换为面板访问 Token";
    }
  }

  function updateScliRunButton() {
    const ep = scliEndpoint();
    const runBtn = $("scliRunBtn");
    const runLbl = $("scliRunBtnLabel");
    const qi = $("scliQueryInput");
    const run = scliCurrentRun();
    const q = (qi?.value || "").trim();
    if ($("scliClearQueryBtn")) $("scliClearQueryBtn").hidden = !q || Boolean(qi?.disabled);
    if (!runBtn || !runLbl) return;
    if (run?.status === "running") {
      runBtn.disabled = true;
      runLbl.textContent = `运行中 ${((Date.now() - run.startedAt) / 1000).toFixed(1)}s`;
      return;
    }
    const missing = Boolean(ep?.requires_query) && !q;
    runBtn.disabled = missing;
    runBtn.title = missing ? "请先填写 query 参数" : "回车也可运行";
    runLbl.textContent = run?.status === "ok" ? "重新运行" : "运行";
  }

  function scliSyncTicker() {
    const anyRunning = [...scliRuns.values()].some((r) => r.status === "running");
    if (anyRunning && !scliTicker) {
      scliTicker = setInterval(() => {
        if ($("scliDrawer")?.open) updateScliRunButton();
        const run = scliCurrentRun();
        const el = $("scliRunningElapsed");
        if (run?.status === "running" && el) el.textContent = ((Date.now() - run.startedAt) / 1000).toFixed(1);
      }, 100);
    } else if (!anyRunning && scliTicker) {
      clearInterval(scliTicker);
      scliTicker = null;
    }
  }

  /* ---------- 结果渲染 ---------- */
  function scliEmptyHtml(iconName, title, sub, extra = "") {
    return `<div class="panel-empty-clean" style="padding:36px 20px">
      <span class="empty-badge"><svg class="i"><use href="#i-${iconName}"/></svg></span>
      <strong>${title}</strong><span>${sub}</span>${extra}
    </div>`;
  }

  function renderScliResult() {
    const toolbar = $("scliResultToolbar");
    const body = $("scliResultBody");
    if (!body) return;
    const ep = scliEndpoint();
    const run = scliCurrentRun();
    const res = scliCurrentResult();
    if (toolbar) toolbar.hidden = !res;
    if ($("scliSaveRecordsBtn")) $("scliSaveRecordsBtn").disabled = !res || Boolean(run?.saved);

    if (!run) {
      body.innerHTML = scliEmptyHtml("play", "还没有运行",
        ep?.requires_query ? "填写 query 参数后按回车或点击「运行」，响应会显示在这里" : "该接口无需参数，直接点击「运行」");
      return;
    }
    if (run.status === "running") {
      body.innerHTML = `<div class="scli-loading">
        <div class="scli-spinner" aria-hidden="true"></div>
        <strong>正在调用 ${esc(ep?.endpoint || "")}${run.query ? ` · ${esc(run.query)}` : ""}</strong>
        <span>已用时 <b id="scliRunningElapsed">0.0</b>s · ${ep?.route === "api" ? "优先走公共接口直连" : "复用隔离指纹窗口提取页面数据"}</span>
        <span class="muted" style="font-size:11.5px">可以关闭抽屉继续浏览其他接口，完成后会提示</span>
      </div>`;
      return;
    }
    if (run.status === "error") {
      body.innerHTML = scliEmptyHtml("x", "调用失败", esc(run.error || "未知错误"),
        `<div style="display:flex;gap:8px;margin-top:12px"><button type="button" class="btn small primary" data-scli-retry="1">重试</button><button type="button" class="btn small" data-scli-goto-windows="1">检查指纹窗口</button></div>`);
      return;
    }

    toolbar?.querySelectorAll("[data-scli-view]").forEach((b) => b.classList.toggle("active", b.dataset.scliView === scliViewMode));
    const items = Array.isArray(res.items) ? res.items : [];
    if ($("scliCopyLinksBtn")) $("scliCopyLinksBtn").hidden = !items.some((it) => it && it.url);
    const badges = $("scliTelemetryBadges");
    if (badges) {
      badges.innerHTML = [
        res.mode === "fast_api"
          ? `<span class="ops-badge ok">API 直连</span>`
          : res.mode === "window_fetch"
            ? `<span class="ops-badge ok" title="隔离世界白名单 fetch 直连（走窗口代理与 Cookie，零页面渲染）">⚡ 窗口直连 · ${esc(res.profile || "isolated")}</span>`
            : res.mode === "network_intercept"
              ? `<span class="ops-badge ok" title="CDP Network 旁路截获原始 JSON（零逆向、零 DOM 解析）">⚡ 旁路 JSON · ${esc(res.profile || "isolated")}</span>`
              : `<span class="ops-badge ok" title="隔离指纹窗口 DOM 提取">窗口 · ${esc(res.profile || "isolated")}</span>`,
        `<span class="ops-badge">${Number(res.elapsed_ms || 0)} ms</span>`,
        typeof res.count === "number" ? `<span class="ops-badge">${res.count} 条</span>` : "",
        res.hibernated_after ? `<span class="ops-badge warn">已休眠</span>` : "",
        res.login_required ? `<span class="ops-badge danger">需登录验证</span>` : "",
        run.saved ? `<span class="ops-badge ok">已存入</span>` : "",
      ].filter(Boolean).join("");
    }
    if (scliViewMode === "md") { body.innerHTML = `<pre class="scli-code-view">${esc(res.markdown_preview || "")}</pre>`; return; }
    if (scliViewMode === "json") {
      const clone = { ...res };
      delete clone.markdown_preview;
      body.innerHTML = `<pre class="scli-code-view">${esc(JSON.stringify(clone, null, 2))}</pre>`;
      return;
    }

    const sections = [];
    if (res.login_required) {
      // One text node, so translations can place the window name where their grammar needs it.
      sections.push(`<div class="scli-warn-bar">${esc(`该平台触发了登录墙或验证。请到「管理指纹窗口」打开「${res.profile || ""}」手动登录一次，之后即可免登录复用。`)}</div>`);
    }
    const pm = res.profile_meta;
    if (pm && typeof pm === "object" && Object.values(pm).some(Boolean)) {
      const cards = Object.entries(pm).filter(([, v]) => v).map(([k, v]) => `<div class="scli-stat-box${["bio", "description"].includes(k) ? " wide" : ""}">
        <div class="k">${esc(SCLI_META_LABELS[k] || k)}</div><div class="v">${esc(String(v).slice(0, 240))}</div></div>`);
      if (cards.length) sections.push(`<div class="scli-meta-banner">${cards.join("")}</div>`);
    }
    const detailObj = res.product || res.video || res.note;
    if (detailObj && typeof detailObj === "object") {
      const cards = Object.entries(detailObj)
        .filter(([, v]) => v !== null && v !== undefined && v !== "" && !(Array.isArray(v) && !v.length))
        .map(([k, v]) => {
          const val = Array.isArray(v) ? v.join(" · ") : (typeof v === "object" ? JSON.stringify(v) : String(v));
          return `<div class="scli-stat-box${val.length > 60 ? " wide" : ""}"><div class="k">${esc(k)}</div><div class="v" style="font-size:12.5px;font-weight:500">${esc(val.slice(0, 320))}</div></div>`;
        });
      if (cards.length) sections.push(`<div class="scli-meta-banner">${cards.join("")}</div>`);
    }
    if (res.transcript_text) {
      sections.push(`<div style="padding:12px 16px;border-bottom:1px solid var(--border-soft)">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;gap:8px">
          <strong style="font-size:12.5px">字幕 · ${Number(res.segment_count || 0)} 段 · ${esc(res.language || "auto")}</strong>
          <button type="button" class="btn small" data-scli-copy-transcript="1">复制全部字幕</button>
        </div>
        <pre class="scli-code-view" style="border-radius:8px;border:1px solid var(--border-soft);max-height:260px">${esc(res.transcript_text)}</pre>
      </div>`);
    }
    if (items.length) {
      const rows = items.map((it, i) => {
        const title = String(it.title || it.text || it.name || it.repo || `条目 #${i + 1}`).slice(0, 200);
        const url = it.url || "";
        const author = String(it.author || it.channel || it.owner || it.company || "").slice(0, 60);
        const metrics = SCLI_ITEM_METRICS.filter(([k]) => it[k] !== undefined && it[k] !== null && it[k] !== "")
          .map(([k, l]) => `<span class="scli-metric"><i>${l}</i>${esc(String(it[k]))}</span>`).join("");
        const desc = it.description || it.snippet;
        return `<tr>
          <td class="scli-td-idx">${i + 1}</td>
          <td>
            <div class="scli-item-title">${url ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(title)}</a>` : esc(title)}</div>
            ${author ? `<div class="muted scli-item-desc">${esc(author)}</div>` : ""}
            ${desc ? `<div class="muted scli-item-desc">${esc(String(desc).slice(0, 160))}</div>` : ""}
          </td>
          <td class="scli-td-metrics">${metrics || `<span class="muted">—</span>`}</td>
          <td class="scli-td-act">${url ? `<button type="button" class="icon-btn" data-scli-copy-url="${esc(url)}" title="复制链接" aria-label="复制链接">${icon("copy")}</button>` : ""}</td>
        </tr>`;
      }).join("");
      sections.push(`<table class="grid aiw-table scli-items-table" aria-label="接口响应结果">
        <thead><tr><th class="scli-td-idx">#</th><th>标题 / 作者</th><th class="scli-td-metrics">核心指标</th><th class="scli-td-act"></th></tr></thead>
        <tbody>${rows}</tbody></table>`);
    }
    if (!sections.length) {
      sections.push(scliEmptyHtml("search", "没有提取到数据", "换个参数，或先在对应指纹窗口登录 / 预热该平台后再试",
        `<div style="margin-top:12px"><button type="button" class="btn small" data-scli-retry="1">重试</button></div>`));
    }
    body.innerHTML = sections.join("");
  }

  /* ---------- 执行 ---------- */
  async function runScliActionNow() {
    const ep = scliEndpoint();
    if (!ep) return;
    const key = scliKey();
    if (scliRuns.get(key)?.status === "running") return;
    const params = scliCurrentParams();
    if (ep.requires_query && !params.query) {
      $("scliQueryInput")?.setAttribute("aria-invalid", "true");
      $("scliQueryInput")?.focus();
      return;
    }
    if (ep.route !== "api" && !params.profile) {
      toast("这个接口需要在浏览器窗口里运行：请先在左侧「采集窗口」里指定窗口，或在下方「执行窗口」里选择一个", true);
      return;
    }
    scliPrefs.queryByKey[key] = params.query;
    scliSavePrefs();
    scliRuns.set(key, { status: "running", startedAt: Date.now(), query: params.query });
    scliSyncTicker();
    renderScliResult();
    updateScliRunButton();
    renderScliGrid();
    if (scliTab !== "result") scliSetTab("result");

    try {
      const result = await api("/scraper-ops/site-cli/run", { method: "POST", body: JSON.stringify(params) });
      scliRuns.set(key, { status: "ok", result, query: params.query });
      if (typeof result?.elapsed_ms === "number") scliPrefs.lastMsByKey[key] = result.elapsed_ms;
      scliSavePrefs();
      scliHistory = [{ p: ep.platform, a: ep.key, q: params.query, count: typeof result?.count === "number" ? result.count : undefined, ts: Date.now() },
        ...scliHistory.filter((h) => !(h.p === ep.platform && h.a === ep.key && h.q === params.query))].slice(0, 12);
      try { localStorage.setItem(SCLI_HISTORY_KEY, JSON.stringify(scliHistory)); } catch (_) { /* quota */ }
      toast(`${ep.title} 完成：${typeof result?.count === "number" ? `${result.count} 条 · ` : ""}${result?.elapsed_ms || 0} ms`);
    } catch (err) {
      scliRuns.set(key, { status: "error", error: err.message || "调用失败", query: params.query });
      if (key !== scliKey() || !$("scliDrawer")?.open) toast(`${ep.title} 失败：${err.message || ""}`, true);
    } finally {
      scliSyncTicker();
      renderScliHistory();
      renderScliGrid();
      if (key === scliKey()) { renderScliResult(); updateScliRunButton(); }
    }
  }

  async function scliSaveCurrent() {
    const run = scliCurrentRun();
    if (!run || run.status !== "ok" || run.saved) return;
    if ($("scliSaveRecordsBtn")) $("scliSaveRecordsBtn").disabled = true;
    try {
      const saved = await api("/scraper-ops/site-cli/save-records", { method: "POST", body: JSON.stringify(run.result) });
      run.saved = true;
      toast(`已存入「${saved.job_name}」${saved.saved_count} 条，可在结果库导出 CSV / Markdown`);
      scliRefreshRecCount(true);
      renderScliResult();
    } catch (err) {
      if ($("scliSaveRecordsBtn")) $("scliSaveRecordsBtn").disabled = false;
      toast(err.message || "存入结果库失败", true);
    }
  }

  async function scliRefreshRecCount(reloadHub = false) {
    try {
      if (reloadHub && typeof window.loadScraperHub === "function") await window.loadScraperHub();
      const dash = await api("/scraper-ops/dashboard");
      const total = Number(dash?.summary?.total_records || 0);
      const el = $("scliRecCount");
      if (el) { el.textContent = String(total); el.hidden = total <= 0; }
    } catch (_) { /* ignore */ }
  }

  function scliDownloadCurrent() {
    const res = scliCurrentResult();
    if (!res) return;
    const asMd = scliViewMode === "md";
    const clone = { ...res };
    delete clone.markdown_preview;
    const blob = asMd
      ? new Blob([res.markdown_preview || ""], { type: "text/markdown;charset=utf-8" })
      : new Blob([JSON.stringify(clone, null, 2)], { type: "application/json;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `moltskin-${res.platform}-${res.action}-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "")}.${asMd ? "md" : "json"}`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  window.loadScraperCliHub = async function loadScraperCliHub() {
    try {
      scliDirectory = await api("/scraper-ops/site-cli/directory");
      scliEndpoints = [];
      const sites = [...(scliDirectory.sites || [])].sort((a, b) => SCLI_PLAT_ORDER.indexOf(a.platform) - SCLI_PLAT_ORDER.indexOf(b.platform));
      for (const s of sites) {
        for (const m of s.actions_meta || []) scliEndpoints.push({ ...m, platform: s.platform, siteLabel: s.label });
      }
      const f = scliPrefs.filters;
      if (f.plat !== "all" && !sites.some((s) => s.platform === f.plat)) f.plat = "all";
      renderScliMarket();
      if ($("scliDrawer")?.open) renderScliDrawer();
      scliRefreshRecCount();
    } catch (err) {
      toast(err.message || "加载采集接口目录失败", true);
    }
  };

  /* ---------- 事件 ---------- */
  function scliSetFilter(key, value) {
    scliPrefs.filters[key] = value;
    scliSavePrefs();
    renderScliFilters();
    renderScliGrid();
  }

  $("scliSearchInput")?.addEventListener("input", (e) => {
    scliSearch = e.target.value.trim();
    renderScliFilters();
    renderScliGrid();
  });
  $("scliSearchInput")?.addEventListener("paste", () => {
    setTimeout(() => {
      const inp = $("scliSearchInput");
      const det = scliDetectFromInput(inp?.value || "");
      if (!det || !scliEndpoint(det.platform, det.action)) return;
      const raw = inp.value.trim();
      inp.value = "";
      scliSearch = "";
      renderScliFilters();
      renderScliGrid();
      scliOpenDrawer(det.platform, det.action, { query: det.query !== undefined ? det.query : raw });
      toast(`已识别链接 → ${scliEndpoint(det.platform, det.action)?.title}`);
    }, 0);
  });
  $("scliResetFilters")?.addEventListener("click", () => {
    scliPrefs.filters = { plat: "all", cat: "all", route: "all", login: "all" };
    scliSearch = "";
    if ($("scliSearchInput")) $("scliSearchInput").value = "";
    scliSavePrefs();
    renderScliFilters();
    renderScliGrid();
  });
  $("scliGotoResultsBtn")?.addEventListener("click", () => go("scraper-results"));

  $("page-scraper-cli")?.addEventListener("click", (e) => {
    const plat = e.target.closest("[data-scli-plat]");
    if (plat) { scliSetFilter("plat", plat.dataset.scliPlat); return; }
    const cat = e.target.closest("[data-scli-cat]");
    if (cat) { scliSetFilter("cat", cat.dataset.scliCat); return; }
    const tog = e.target.closest("[data-scli-toggle] button[data-v]");
    if (tog) { scliSetFilter(tog.closest("[data-scli-toggle]").dataset.scliToggle, tog.dataset.v); return; }
    const card = e.target.closest("[data-scli-open]");
    if (card) { const [p, a] = card.dataset.scliOpen.split(":"); scliOpenDrawer(p, a); return; }
    const hist = e.target.closest("[data-scli-hist]");
    if (hist) { const h = scliHistory[Number(hist.dataset.scliHist)]; if (h) scliOpenDrawer(h.p, h.a, { query: h.q || "" }); return; }
    if (e.target.closest("#scliHistoryClearBtn")) {
      scliHistory = [];
      try { localStorage.removeItem(SCLI_HISTORY_KEY); } catch (_) { /* ignore */ }
      renderScliHistory();
      return;
    }
    if (e.target.closest("[data-scli-reset]")) $("scliResetFilters")?.click();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key !== "/" || state.page !== "scraper-cli" || $("scliDrawer")?.open) return;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "")) return;
    e.preventDefault();
    $("scliSearchInput")?.focus();
  });

  // 抽屉
  const scliDrawer = $("scliDrawer");
  scliDrawer?.addEventListener("click", (e) => {
    if (e.target === scliDrawer) { scliDrawer.close(); return; }
    if (e.target.closest("#scliDrawerClose")) { scliDrawer.close(); return; }
    const tab = e.target.closest("[data-scli-tab]");
    if (tab) { scliSetTab(tab.dataset.scliTab); scliSavePrefs(); return; }
    const exq = e.target.closest("[data-scli-exq]");
    if (exq) {
      $("scliQueryInput").value = exq.dataset.scliExq;
      $("scliQueryInput").setAttribute("aria-invalid", "false");
      updateScliRunButton();
      updateScliCode();
      return;
    }
    const view = e.target.closest("[data-scli-view]");
    if (view) { scliViewMode = view.dataset.scliView; scliPrefs.view = scliViewMode; scliSavePrefs(); renderScliResult(); return; }
    if (e.target.closest("[data-scli-retry]")) { runScliActionNow(); return; }
    if (e.target.closest("[data-scli-goto-windows]")) { scliDrawer.close(); go("windows"); return; }
    const copyUrl = e.target.closest("[data-scli-copy-url]");
    if (copyUrl) { navigator.clipboard.writeText(copyUrl.dataset.scliCopyUrl || "").catch(() => {}); toast("已复制链接"); return; }
    if (e.target.closest("[data-scli-copy-transcript]")) {
      const t = scliCurrentResult()?.transcript_text;
      if (t) { navigator.clipboard.writeText(t).catch(() => {}); toast("已复制完整字幕"); }
    }
  });
  scliDrawer?.addEventListener("close", () => {
    if ($("scliQueryInput")) scliPrefs.queryByKey[scliKey()] = $("scliQueryInput").value;
    scliSavePrefs();
  });
  $("scliForm")?.addEventListener("submit", (e) => { e.preventDefault(); runScliActionNow(); });
  $("scliQueryInput")?.addEventListener("input", () => {
    $("scliQueryInput").setAttribute("aria-invalid", "false");
    updateScliRunButton();
    updateScliCode();
  });
  $("scliQueryInput")?.addEventListener("paste", () => {
    setTimeout(() => {
      const raw = $("scliQueryInput")?.value || "";
      const det = scliDetectFromInput(raw);
      if (!det || (det.platform === scliPlatform && det.action === scliAction && det.query === undefined)) return;
      if (det.platform === scliPlatform && det.query === undefined) return; // 同平台链接，保留用户当前选择的接口
      if (!scliEndpoint(det.platform, det.action)) return;
      scliOpenDrawer(det.platform, det.action, { query: det.query !== undefined ? det.query : raw.trim() });
      toast(`已识别链接 → ${scliEndpoint()?.title}`);
    }, 0);
  });
  $("scliClearQueryBtn")?.addEventListener("click", () => {
    $("scliQueryInput").value = "";
    $("scliQueryInput").focus();
    updateScliRunButton();
    updateScliCode();
  });
  $("scliProfileSelect")?.addEventListener("change", (e) => { scliPrefs.profileByPlat[scliPlatform] = e.target.value; scliSavePrefs(); updateScliCode(); });
  $("scliLimitSelect")?.addEventListener("change", (e) => { scliPrefs.limit = Number(e.target.value) || 8; scliSavePrefs(); updateScliCode(); });
  $("scliSwapOutCheck")?.addEventListener("change", (e) => { scliPrefs.swap = e.target.checked; scliSavePrefs(); updateScliCode(); });
  $("scliCmdFmtSelect")?.addEventListener("change", (e) => { scliPrefs.fmt = e.target.value; scliSavePrefs(); updateScliCode(); });
  $("scliCopyCmdBtn")?.addEventListener("click", () => {
    navigator.clipboard.writeText(scliBuildCode(scliTab === "result" ? "cli" : scliTab)).catch(() => {});
    toast("已复制调用代码");
  });
  $("scliSaveRecordsBtn")?.addEventListener("click", scliSaveCurrent);
  $("scliDownloadBtn")?.addEventListener("click", scliDownloadCurrent);
  $("scliCopyLinksBtn")?.addEventListener("click", () => {
    const links = (scliCurrentResult()?.items || []).map((it) => it?.url).filter(Boolean);
    if (!links.length) return;
    navigator.clipboard.writeText(links.join("\n")).catch(() => {});
    toast(`已复制 ${links.length} 条链接`);
  });


  window.downloadAuthedFile = downloadAuthedFile;
})();
