/* ---------------- 日志 ---------------- */
const LOG_TOOL_LABELS = {
  snapshot_page: "页面快照",
  navigate_page: "打开网页",
  list_profiles: "读取窗口列表",
  launch_profile: "启动窗口",
  stop_profile: "关闭窗口",
  click_element: "点击元素",
  fill_input: "填写表单",
  arrange_windows: "排列窗口",
  check_proxies: "检测代理",
};
const LOG_LAYOUT_LABELS = {
  grid: "网格平铺",
  cascade: "层叠排列",
  horizontal: "横向平铺",
  vertical: "纵向平铺",
};

function resolveLogTarget(targetId) {
  if (!targetId) return '<span class="log-target-id">—</span>';
  const prof = (state.profiles || []).find((p) => p.id === targetId);
  if (prof) {
    return `<span class="log-target" title="${esc(targetId)}"><span class="log-target-name">${esc(prof.name)}</span></span>`;
  }
  const px = (state.proxies || []).find((p) => p.id === targetId);
  if (px) {
    return `<span class="log-target" title="${esc(targetId)}"><span class="log-target-name">${esc(px.name || px.host)}</span></span>`;
  }
  const grp = (state.groups || []).find((g) => g.id === targetId);
  if (grp) {
    return `<span class="log-target" title="${esc(targetId)}"><span class="log-target-name">${esc(grp.name)}</span></span>`;
  }
  if (targetId.startsWith("vt_")) {
    return `<span class="log-target" title="${esc(targetId)}"><span class="log-target-id">凭证 #${esc(targetId.slice(3, 9))}</span></span>`;
  }
  return `<span class="log-target-id" title="${esc(targetId)}">${esc(targetId)}</span>`;
}

function logDotClass(action, parsed) {
  if (parsed && parsed.ok === false) return "err";
  if (/(delete|purge|trash|crashed|error|fail)/i.test(action)) return "err";
  if (/(create|launch|start|restore|install|warmup)/i.test(action)) return "ok";
  if (/(reveal|assign|reset|stop|reap)/i.test(action)) return "warn";
  return "";
}

function formatLogDetailChips(rawDetail) {
  if (!rawDetail) return '<span class="log-target-id">—</span>';
  let parsed = null;
  try {
    parsed = JSON.parse(rawDetail);
  } catch (_) {
    return `<div class="log-chips"><span class="log-chip">${esc(rawDetail)}</span></div>`;
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return `<div class="log-chips"><span class="log-chip">${esc(String(parsed ?? ""))}</span></div>`;
  }
  const chips = [];
  if (typeof parsed.ok === "boolean") {
    chips.push(`<span class="log-chip ${parsed.ok ? "ok" : "err"}">${parsed.ok ? "成功" : "失败"}</span>`);
  }
  if (parsed.title) {
    chips.push(`<span class="log-chip strong" title="${esc(parsed.title)}">${esc(parsed.title)}</span>`);
  }
  if (parsed.name) {
    chips.push(`<span class="log-chip strong" title="${esc(parsed.name)}">${esc(parsed.name)}</span>`);
  }
  if (parsed.tool) {
    const tl = LOG_TOOL_LABELS[parsed.tool] || parsed.tool;
    chips.push(`<span class="log-chip" title="${esc(parsed.tool)}">${esc(tl)}</span>`);
  }
  if (parsed.layout) {
    chips.push(`<span class="log-chip">${esc(LOG_LAYOUT_LABELS[parsed.layout] || parsed.layout)}</span>`);
  }
  if (parsed.count != null) {
    chips.push(`<span class="log-chip">${esc(parsed.count)} 项</span>`);
  }
  if (parsed.mode) {
    chips.push(`<span class="log-chip">${esc(parsed.mode === "pool" ? "代理池分配" : parsed.mode)}</span>`);
  }
  if (parsed.proxy_id) {
    const px = (state.proxies || []).find((p) => p.id === parsed.proxy_id);
    chips.push(`<span class="log-chip">${esc(px ? (px.name || px.host) : `#${String(parsed.proxy_id).slice(3, 9)}`)}</span>`);
  }
  if (parsed.session_id) {
    chips.push(`<span class="log-chip mono" title="${esc(parsed.session_id)}">会话 #${esc(String(parsed.session_id).slice(3, 9))}</span>`);
  }
  const handled = new Set(["ok", "title", "name", "tool", "layout", "count", "mode", "proxy_id", "session_id"]);
  Object.entries(parsed).forEach(([k, v]) => {
    if (handled.has(k)) return;
    const str = Array.isArray(v) ? v.filter(Boolean).join(", ") : (v == null ? "" : String(v).trim());
    if (!str) return;
    chips.push(`<span class="log-chip" title="${esc(k + ": " + str)}">${esc(k)}: ${esc(str)}</span>`);
  });
  return chips.length ? `<div class="log-chips">${chips.join("")}</div>` : '<span class="log-target-id">—</span>';
}

async function loadLogs() {
  try {
    const params = new URLSearchParams({ page: state.logs.page, page_size: state.logs.pageSize });
    if (state.logs.action) params.set("action", state.logs.action);
    const res = await fetch(`/api/v1/logs?${params}`, { headers: { Authorization: "Bearer " + TOKEN } });
    const body = await res.json();
    state.logs.total = Number(res.headers.get("X-Total-Count") || 0);
    const rows = body?.data || [];
    $("logEmpty").style.display = rows.length ? "none" : "block";
    $("logRows").innerHTML = rows.map((l) => `<tr>
        <td class="log-time">${fmtTime(l.created_at)}</td>
        <td><span class="log-act" title="${esc(l.action)}"><span class="log-act-txt">${esc(actionLabel(l.action))}</span></span></td>
        <td>${resolveLogTarget(l.target_id)}</td>
        <td>${formatLogDetailChips(l.detail)}</td>
      </tr>`).join("");
    const totalPages = Math.max(1, Math.ceil(state.logs.total / state.logs.pageSize));
    $("logTotal").textContent = `共 ${state.logs.total} 条`;
    $("logPager").innerHTML = pagerHtml(state.logs.page, totalPages, "data-logpage", state.logs.pageSize);
  } catch (err) {
    toast(err.message, true);
  }
}
$("logPager").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-logpage]");
  if (!btn || btn.disabled) return;
  state.logs.page = Number(btn.dataset.logpage);
  loadLogs();
});
$("refreshLogs").onclick = loadLogs;
$("logAction").addEventListener("change", (e) => {
  state.logs.action = e.target.value;
  state.logs.page = 1;
  loadLogs();
});
$("logFilterPills")?.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-log-filter]");
  if (!btn) return;
  const val = btn.getAttribute("data-log-filter") || "";
  state.logs.action = val;
  state.logs.page = 1;
  if ($("logAction")) $("logAction").value = val;
  document.querySelectorAll("#logFilterPills [data-log-filter]").forEach((b) => {
    b.classList.toggle("active", b === btn);
  });
  loadLogs();
});

/* ---------------- 设置 ---------------- */
let settingsCache = null;
function syncSettingSwitches() {
  document.querySelectorAll(".st-switch[data-bind-select]").forEach((btn) => {
    const sel = $(btn.getAttribute("data-bind-select"));
    if (sel) btn.setAttribute("aria-checked", sel.value === "true" ? "true" : "false");
  });
}
document.addEventListener("click", (ev) => {
  const sw = ev.target && ev.target.closest && ev.target.closest(".st-switch[data-bind-select]");
  if (sw) {
    const sel = $(sw.getAttribute("data-bind-select"));
    if (!sel) return;
    const next = sel.value !== "true";
    sel.value = next ? "true" : "false";
    sw.setAttribute("aria-checked", next ? "true" : "false");
    return;
  }
  const modeCard = ev.target && ev.target.closest && ev.target.closest("#sAgentModeCards .ai-mode-card[data-ai-mode]");
  if (modeCard) {
    const val = modeCard.getAttribute("data-ai-mode");
    const sel = $("sAgentDefaultMode");
    if (sel && val) sel.value = val;
    document.querySelectorAll("#sAgentModeCards .ai-mode-card").forEach((c) => {
      const on = c === modeCard;
      c.classList.toggle("active", on);
      c.setAttribute("aria-checked", on ? "true" : "false");
    });
    return;
  }
  const eyeBtn = ev.target && ev.target.closest && ev.target.closest("#sDeepseekKeyToggle");
  if (eyeBtn) {
    const inp = $("sDeepseekKey");
    if (inp) inp.type = inp.type === "password" ? "text" : "password";
  }
});

async function loadSettings() {
  try {
    const [s, engine] = await Promise.all([api("/settings"), api("/engine")]);
    state.engine = engine;
    settingsCache = s;
    $("sMax").value = s.max_concurrent;
    $("sHeadless").value = String(s.headless);
    $("sManager").value = String(s.open_manager_on_launch);
    $("sProfileLimit").value = s.profile_limit ?? 200;
    $("sDailyLimit").value = s.daily_open_limit ?? 20000;
    $("sProxyUrl").value = s.proxy_check_url;
    $("sProxyHealth").value = s.proxy_health_check_minutes ?? 30;
    $("sRequireProxy").value = String(s.require_proxy_ok ?? false);
    $("sPortScan").value = String(s.port_scan_protection ?? true);
    $("sPortScanAllow").value = s.port_scan_allowlist ?? "";
    $("dataDir").textContent = s.data_dir || "data/";
    syncSettingSwitches();
    renderEngine(engine);
    loadUpdateStatus();
    loadKernels();
    loadAgentSkills();
    loadCloudAccount();
  } catch (err) {
    toast(err.message, true);
  }
}

let kernelsPollTimer = null;

function renderKernelsList(data) {
  const box = $("kernelsList");
  if (!box) return;
  const items = Array.isArray(data?.kernels) ? data.kernels : [];
  if (!items.length) {
    box.innerHTML = `<div class="st-row-desc">暂无可用内核信息</div>`;
    return;
  }
  let hasBusy = false;
  box.innerHTML = items.map(k => {
    const task = k.task || null;
    const busy = task && ["downloading", "verifying", "extracting"].includes(task.state);
    if (busy) hasBusy = true;
    // The Chinese source text goes through the UI dictionaries like the rest of the panel.
    const label = k.channel_label_zh || k.channel_label;
    const desc = k.description_zh || k.description || "";

    const dotClass = busy ? "busy" : (task && task.state === "failed" ? "err" : (k.installed ? "ok" : ""));
    const defaultTag = k.is_default ? `<span class="st-rec-pill">默认</span>` : "";

    const metaParts = [];
    if (desc) metaParts.push(esc(desc));
    if (k.installed && k.capabilities_count > 0) metaParts.push(`${k.capabilities_count} 项原生能力`);
    if (k.installed && !k.is_default && k.installed_size_mb > 0) metaParts.push(`${k.installed_size_mb} MB`);
    if (!k.installed && k.download_available && k.download_size_mb > 0) metaParts.push(`约 ${k.download_size_mb} MB`);
    if (k.profiles_count > 0) metaParts.push(`${k.profiles_count} 个环境使用`);

    let actionHtml = "";
    if (k.is_default) {
      actionHtml = `<span class="km-state ok">已内置</span>`;
    } else if (busy) {
      const stateMap = { downloading: `下载中 ${task.progress_pct || 0}%`, verifying: "校验中…", extracting: "解压中…" };
      actionHtml = `<span class="km-state">${esc(stateMap[task.state] || "处理中…")}</span>`;
    } else if (!k.installed && k.download_available) {
      actionHtml = `<button class="btn small primary" type="button" data-kernel-install="${esc(k.version)}">下载安装</button>`;
    } else if (k.can_uninstall) {
      const dis = k.running_count > 0 ? "disabled title='请先关闭使用该内核的窗口'" : "";
      actionHtml = `<span class="km-state ok">已安装</span><button class="btn small" type="button" ${dis} data-kernel-uninstall="${esc(k.version)}">卸载</button>`;
    } else if (k.installed) {
      actionHtml = `<span class="km-state ok">已安装</span>`;
    } else {
      actionHtml = `<span class="km-state">待发布</span>`;
    }

    let progressBar = "";
    if (busy) {
      const pct = Math.max(4, Math.min(100, Number(task.progress_pct || 0)));
      const dlMb = task.downloaded_bytes ? `${(task.downloaded_bytes / (1024 * 1024)).toFixed(1)} MB` : "";
      const totMb = task.total_bytes ? ` / ${(task.total_bytes / (1024 * 1024)).toFixed(1)} MB` : "";
      progressBar = `
        <div class="km-prog">
          <div class="km-prog-track"><div class="km-prog-fill" style="width:${pct}%"></div></div>
          ${dlMb ? `<div class="km-prog-meta mono">${dlMb}${totMb}</div>` : ""}
        </div>`;
    }

    const errLine = (task && task.state === "failed" && task.error)
      ? `<div class="km-error">${esc(task.error)}</div>`
      : "";

    // Each detail is its own text node so the description and the counts translate separately.
    return `
      <div class="km-row">
        <div class="km-main">
          <span class="km-dot ${dotClass}" aria-hidden="true"></span>
          <div class="km-info">
            <div class="km-title">
              <span class="km-ver mono">Chromium ${esc(k.version)}</span>
              <span class="km-channel">${esc(label)}</span>
              ${defaultTag}
            </div>
            <div class="km-desc">${metaParts.map((part) => `<span>${part}</span>`).join(" · ")}</div>
            ${progressBar}
            ${errLine}
          </div>
        </div>
        <div class="km-act">${actionHtml}</div>
      </div>`;
  }).join("");

  if (kernelsPollTimer) {
    clearTimeout(kernelsPollTimer);
    kernelsPollTimer = null;
  }
  if (hasBusy) {
    kernelsPollTimer = setTimeout(() => loadKernels(true), 1200);
  }
}

async function loadKernels(silent = false) {
  try {
    const data = await api("/kernels");
    renderKernelsList(data);
    if (silent) {
      const engine = await api("/engine");
      renderEngine(engine);
    }
  } catch (err) {
    if (!silent) toast(err.message, true);
  }
}

async function installKernelVersion(version) {
  try {
    await api("/kernels/install", { method: "POST", body: JSON.stringify({ version }) });
    toast(`开始下载安装 Chromium ${version}`);
    loadKernels(true);
  } catch (err) {
    toast(err.message, true);
  }
}

async function uninstallKernelVersion(version) {
  const ok = await askConfirm({
    title: "卸载内核",
    text: esc(`确认卸载扩展内核 Chromium ${version}？不会删除任何浏览器环境数据。`),
    okText: "卸载",
    danger: true,
  });
  if (!ok) return;
  try {
    await api(`/kernels/${encodeURIComponent(version)}`, { method: "DELETE" });
    toast(`已卸载 Chromium ${version}`);
    await loadKernels(true);
  } catch (err) {
    toast(err.message, true);
  }
}

if ($("refreshKernelsBtn")) {
  $("refreshKernelsBtn").addEventListener("click", () => loadKernels(false));
}

function renderAgentSkillsList(data) {
  const box = $("agentSkillsList");
  if (!box) return;
  const agents = Array.isArray(data?.agents) ? data.agents : [];
  if (!agents.length) {
    box.innerHTML = `<div class="st-row-desc">暂无可检测的外部 Agent</div>`;
    return;
  }
  box.innerHTML = agents.map(a => {
    const dotClass = a.installed ? "ok" : "";
    const statusText = a.installed
      ? `<span class="km-state ok">已接入</span>`
      : `<button class="btn small" type="button" data-agent-skill-install="${esc(a.id)}">安装</button>`;
    const hint = a.detected ? "已检测到本机配置目录" : "未检测到配置目录（点击安装会自动创建）";
    return `
      <div class="km-row">
        <div class="km-main">
          <span class="km-dot ${dotClass}" aria-hidden="true"></span>
          <div class="km-info">
            <div class="km-title">
              <span class="km-ver">${esc(a.name)}</span>
              <span class="km-channel">${esc(hint)}</span>
            </div>
            <div class="km-desc mono">${esc(a.skill_path || "")}</div>
          </div>
        </div>
        <div class="km-act">${statusText}</div>
      </div>`;
  }).join("");
}

document.addEventListener("click", (ev) => {
  const target = ev.target && ev.target.closest ? ev.target : null;
  if (!target) return;
  const instK = target.closest("[data-kernel-install]");
  if (instK) { installKernelVersion(instK.dataset.kernelInstall); return; }
  const uninstK = target.closest("[data-kernel-uninstall]");
  if (uninstK) { uninstallKernelVersion(uninstK.dataset.kernelUninstall); return; }
  const instA = target.closest("[data-agent-skill-install]");
  if (instA) { installAgentSkills([instA.dataset.agentSkillInstall]); }
});

async function loadAgentSkills(silent = true) {
  try {
    const data = await api("/agent-skills");
    renderAgentSkillsList(data);
  } catch (err) {
    if (!silent) toast(err.message, true);
  }
}

async function installAgentSkills(targets = null) {
  try {
    const payload = targets ? { targets } : {};
    const data = await api("/agent-skills/install", { method: "POST", body: JSON.stringify(payload) });
    renderAgentSkillsList(data);
    toast(targets ? `已安装 ${targets.join(", ")} Skill` : "已为本机外部 AI Agent 安装 moltskin-browser Skill");
  } catch (err) {
    toast(err.message, true);
  }
}

if ($("installAllAgentSkillsBtn")) {
  $("installAllAgentSkillsBtn").addEventListener("click", () => installAgentSkills(null));
}

let updatePollTimer = null;

function formatUpdateBytes(bytes) {
  const n = Number(bytes || 0);
  if (n <= 0) return "";
  return `${Math.max(1, Math.round(n / (1024 * 1024)))} MB`;
}

function renderUpdateView(statusData, checkData) {
  if (statusData?.current_version) {
    $("updCurVer").textContent = `v${statusData.current_version}`;
  }
  const check = checkData || statusData?.last_check || null;
  const job = statusData?.job || null;
  const tagEl = $("updStatusTag");
  const descEl = $("updDescText");
  const installBtn = $("updInstallBtn");
  const linkEl = $("updReleaseLink");
  const notesEl = $("updNotesBox");
  const progWrap = $("updProgressWrap");
  const progFill = $("updProgressFill");
  const progMsg = $("updProgressMsg");

  const busy = job && ["downloading", "verifying", "applying"].includes(job.state);
  $("updCheckBtn").disabled = Boolean(busy);

  if (check) {
    if (check.html_url) linkEl.href = check.html_url;
    if (check.has_update) {
      const sz = formatUpdateBytes(check.asset_size);
      tagEl.hidden = false;
      tagEl.className = "upd-status-tag has-update";
      tagEl.textContent = `可升级至 v${check.latest_version}`;
      descEl.textContent = `发现新版本 v${check.latest_version}${sz ? `（${sz}）` : ""}。升级仅替换客户端程序，全部浏览器窗口、Cookie 登录态与本地配置 100% 保留。`;
      installBtn.hidden = false;
      installBtn.disabled = Boolean(busy);
      installBtn.textContent = check.can_auto_install ? "一键下载并安装" : "下载新版本安装包";
      linkEl.hidden = false;
      if (check.notes_summary) {
        notesEl.hidden = false;
        notesEl.textContent = check.notes_summary;
      } else {
        notesEl.hidden = true;
      }
    } else {
      tagEl.hidden = false;
      tagEl.className = "upd-status-tag";
      tagEl.textContent = "已是最新版本";
      descEl.textContent = "当前运行版本已是最新发行版；所有窗口指纹、Cookie 登录态与代理数据均独立存储于本地数据目录。";
      installBtn.hidden = true;
      linkEl.hidden = true;
      notesEl.hidden = true;
    }
  }

  if (job && job.state !== "idle") {
    if (["downloading", "verifying", "applying", "ready_manual"].includes(job.state)) {
      progWrap.hidden = false;
      progFill.style.width = `${Math.max(2, Math.min(100, Number(job.percent || 0)))}%`;
      progMsg.textContent = job.message || "正在处理更新…";
    } else if (job.state === "error") {
      progWrap.hidden = false;
      progFill.style.width = "0%";
      progMsg.textContent = job.error || "下载更新失败，请重试或点击「版本详情」手动下载";
    }
  } else {
    progWrap.hidden = true;
  }
}

async function loadUpdateStatus() {
  try {
    const statusData = await api("/system/update/status");
    renderUpdateView(statusData, null);
    if (statusData?.job && ["downloading", "verifying", "applying"].includes(statusData.job.state)) {
      scheduleUpdatePolling();
    }
  } catch (_) {}
}

function scheduleUpdatePolling() {
  if (updatePollTimer) return;
  updatePollTimer = setInterval(async () => {
    try {
      const statusData = await api("/system/update/status");
      renderUpdateView(statusData, null);
      const st = statusData?.job?.state;
      if (!["downloading", "verifying", "applying"].includes(st)) {
        clearInterval(updatePollTimer);
        updatePollTimer = null;
        if (st === "ready_manual") toast("新版本安装包已下载校验完成");
        if (st === "error" && statusData?.job?.error) toast(statusData.job.error, true);
      }
    } catch (_) {
      // During macOS self-update apply, daemon restarts briefly — wait for reload
    }
  }, 900);
}

$("updCheckBtn").onclick = async () => {
  const btn = $("updCheckBtn");
  const txt = $("updCheckBtnText");
  btn.disabled = true;
  txt.textContent = "正在检查…";
  try {
    const checkData = await api("/system/update/check", { method: "POST" });
    const statusData = await api("/system/update/status");
    renderUpdateView(statusData, checkData);
    if (checkData.has_update) {
      toast(`发现新版本 v${checkData.latest_version}`);
    } else {
      toast(`当前已是最新版本 v${checkData.current_version}`);
    }
  } catch (err) {
    toast(err.message || "检查更新失败", true);
  } finally {
    btn.disabled = false;
    txt.textContent = "检查更新";
  }
};

$("updInstallBtn").onclick = async () => {
  const btn = $("updInstallBtn");
  btn.disabled = true;
  try {
    await api("/system/update/install", { method: "POST" });
    const statusData = await api("/system/update/status");
    renderUpdateView(statusData, null);
    scheduleUpdatePolling();
  } catch (err) {
    btn.disabled = false;
    toast(err.message || "启动更新失败", true);
  }
};

function renderEngine(engine) {
  $("sManagerHint").textContent = engine.dashboard_startup_available === false ? "本机已禁用启动时打开本地页面。" :
    "选择「沿用默认设置」并开启此项后，" + (engine.chromium?.supports_session_workbench ?
      "有头 Chromium 的首个标签页显示当前环境的工作台，无头 Chromium 打开空白页。" : "Chromium 默认打开空白页。");
  if ($("batchMask").open) {
    setEngineFields("b");
    renderStartupHint("b");
  }
  if (editor.classList.contains("show")) {
    setEngineFields("f");
    renderEditorSettings();
  }
  const card = $("engineCard");
  const chromium = engine.chromium;
  const version = chromium?.version || (chromium?.available ? "需选择版本" : "未就绪");
  const hostText = [chromium?.host_os, chromium?.host_arch].filter(Boolean).join(" · ") || "本机";
  const shortHost = [String(chromium?.host_os || "").split(" ")[0], chromium?.host_arch].filter(Boolean).join(" · ") || "本机";
  card.innerHTML = `<div class="engine-row"><strong>内核</strong><small>${esc(version)}</small></div>
    <div class="engine-row"><strong>宿主</strong><small>${esc(shortHost)}</small></div>`;
  const installedHtml = (chromium?.installed_versions || []).map((b) => esc(b.version)).join("<br>") || "—";
  $("enginePanel").innerHTML = `
    <div class="field"><label>Moltskin Chromium 默认版本</label><div class="mono">${esc(version)}</div>
      ${!chromium?.available && chromium?.message ? `<div class="hint">${esc(chromium.message)}</div>` : ""}</div>
    <div class="field"><label>本机运行环境</label><div class="mono">${esc(hostText)}</div></div>
    <div class="field"><label>已安装的 Chromium 内核</label><div class="mono">${installedHtml}</div></div>`;
}

$("saveSettings").onclick = async () => {
  const btn = $("saveSettings");
  btn.disabled = true;
  try {
    await api("/settings", { method: "PUT", body: JSON.stringify({
      max_concurrent: Number($("sMax").value),
      headless: $("sHeadless").value === "true",
      open_manager_on_launch: $("sManager").value === "true",
      profile_limit: Number($("sProfileLimit").value),
      daily_open_limit: Number($("sDailyLimit").value),
      proxy_check_url: $("sProxyUrl").value.trim(),
      proxy_health_check_minutes: Number($("sProxyHealth").value) || 0,
      require_proxy_ok: $("sRequireProxy").value === "true",
      port_scan_protection: $("sPortScan").value === "true",
      port_scan_allowlist: $("sPortScanAllow").value.trim(),
    })});
    toast("已保存");
    await refresh();
  } catch (err) { toast(err.message, true); }
  finally { btn.disabled = false; }
};

/* ---------------- 备份 / 恢复 ---------------- */
$("backupBtn").onclick = async () => {
  const includeProfiles = $("backupProfiles").checked;
  const btn = $("backupBtn");
  btn.disabled = true;
  btn.textContent = "打包中…";
  try {
    const res = await fetch(`/api/v1/backup?include_profiles=${includeProfiles ? "true" : "false"}`, {
      headers: { Authorization: "Bearer " + TOKEN },
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body?.error?.message || "导出失败");
    }
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `moltskin-backup-${new Date().toISOString().slice(0, 10)}.zip`;
    a.click();
    URL.revokeObjectURL(a.href);
    toast("备份已下载");
  } catch (err) {
    toast(err.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "导出备份";
  }
};

$("restoreBtn").onclick = () => $("restoreFile").click();

$("restoreFile").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const ok = await askConfirm({
    title: "恢复备份",
    text: "恢复会用备份里的数据库替换当前数据，当前数据库会自动留一份 .bak 副本。<br>确定继续？",
    okText: "恢复", danger: true,
  });
  if (!ok) return;
  const form = new FormData();
  form.append("file", file);
  try {
    const res = await fetch("/api/v1/backup/restore", {
      method: "POST",
      headers: { Authorization: "Bearer " + TOKEN },
      body: form,
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body?.error?.message || "恢复失败");
    toast(`已恢复：${body.data.manifest?.profiles?.length ?? 0} 个环境配置`);
    await refresh();
    go("windows");
  } catch (err) {
    toast(err.message, true);
  }
});

/* ---------------- 扩展中心 ---------------- */
async function loadExtensions() {
  try {
    state.extensions = await api("/extensions");
    renderExtensions();
    setNavBadge("navExtensions", state.extensions.length);
  } catch (err) { toast(err.message, true); }
}

function renderExtensions() {
  const list = state.extensions || [];
  const enabledCnt = list.filter((e) => e.enabled !== false).length;
  const totalMounts = list.reduce((acc, e) => acc + Number(e.profiles || 0), 0);
  const coveredSet = new Set();
  list.forEach((e) => (e.profile_ids || []).forEach((pid) => coveredSet.add(pid)));
  const totalProfs = (state.profiles || []).length;

  if ($("extQuota")) {
    $("extQuota").innerHTML = `
      <div class="quota-card">
        <div class="quota-top"><span class="quota-label">已安装扩展</span><span class="quota-meta">本地离线库</span></div>
        <div class="quota-main"><div class="quota-value"><strong>${list.length.toLocaleString("zh-CN")}</strong><span class="quota-limit">个扩展包</span></div></div>
        <div class="quota-track" aria-hidden="true"><span style="width:${list.length ? 100 : 0}%"></span></div>
      </div>
      <div class="quota-card">
        <div class="quota-top"><span class="quota-label">启用状态</span><span class="quota-meta">${list.length ? Math.round((enabledCnt / list.length) * 100) + "%" : "—"}</span></div>
        <div class="quota-main"><div class="quota-value"><strong>${enabledCnt.toLocaleString("zh-CN")}</strong><span class="quota-limit">/ ${list.length.toLocaleString("zh-CN")} 已启用</span></div></div>
        <div class="quota-track" aria-hidden="true"><span style="width:${list.length ? ((enabledCnt / list.length) * 100).toFixed(1) : 0}%"></span></div>
      </div>
      <div class="quota-card">
        <div class="quota-top"><span class="quota-label">窗口挂载</span><span class="quota-meta">覆盖 ${coveredSet.size} / ${totalProfs} 窗</span></div>
        <div class="quota-main"><div class="quota-value"><strong>${totalMounts.toLocaleString("zh-CN")}</strong><span class="quota-limit">次分配</span></div></div>
        <div class="quota-track" aria-hidden="true"><span style="width:${totalProfs ? Math.min(100, (coveredSet.size / totalProfs) * 100).toFixed(1) : 0}%"></span></div>
      </div>
      <div class="quota-card">
        <div class="quota-top"><span class="quota-label">存储隔离</span><span class="quota-meta">CRX3 / MV3</span></div>
        <div class="quota-main"><div class="quota-value"><strong>独立</strong><span class="quota-limit">随窗口持久化</span></div></div>
        <div class="quota-track" aria-hidden="true"><span style="width:100%"></span></div>
      </div>`;
  }

  $("extEmpty").style.display = list.length ? "none" : "block";
  $("extGrid").innerHTML = list.map((e) => {
    const size = e.size > 1024 * 1024 ? `${(e.size / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(e.size / 1024))} KB`;
    const pids = Array.isArray(e.profile_ids) ? e.profile_ids : [];
    const mountedProfs = pids.map((pid) => state.profiles.find((p) => p.id === pid)).filter(Boolean);
    const avatarsHtml = mountedProfs.length && typeof agentAvatar === "function"
      ? `<span class="group-avatar-stack">${mountedProfs.slice(0, 4).map((m) => agentAvatar(m, true)).join("")}${mountedProfs.length > 4 ? `<span class="group-avatar-more">+${mountedProfs.length - 4}</span>` : ""}</span>`
      : "";
    const mountCnt = Number(e.profiles ?? pids.length);
    return `<article class="ext-card ${e.enabled === false ? "disabled" : ""}">
      <div class="ext-card-top">
        <div class="ext-icon">${e.icon ? `<img src="${e.icon}" alt="">` : icon("puzzle")}</div>
        <div class="ext-head-main">
          <div class="ext-name" title="${esc(e.name)}">${esc(e.name)}</div>
          <div class="ext-badges">
            ${e.version ? `<span class="ext-badge">v${esc(e.version)}</span>` : ""}
            ${e.manifest_version ? `<span class="ext-badge">MV${esc(e.manifest_version)}</span>` : ""}
            <span class="ext-badge">${size}</span>
          </div>
        </div>
        <label class="switch" title="${e.enabled === false ? "已全局停用" : "已启用"}">
          <input type="checkbox" data-ext-enable="${esc(e.id)}" ${e.enabled === false ? "" : "checked"}>
          <span></span>
        </label>
      </div>
      <div class="ext-desc" title="${esc(e.description || "")}">${esc(e.description || "本地解包 Chromium 扩展，分配窗口后在启动时自动加载。")}</div>
      <div class="ext-card-foot">
        <div class="ext-mount-info">
          ${avatarsHtml}
          <span class="proxy-use-pill ${mountCnt ? "" : "zero"}">${mountCnt ? `${mountCnt} 窗口挂载` : "暂未分配"}</span>
        </div>
        <div class="ext-actions">
          <button class="btn small" type="button" data-ext-assign="${esc(e.id)}">分配窗口</button>
          <button class="icon-btn danger" type="button" data-ext-del="${esc(e.id)}" aria-label="删除扩展">${icon("trash")}</button>
        </div>
      </div>
    </article>`;
  }).join("");
}

function readFileBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = () => reject(new Error("读取文件失败"));
    reader.readAsDataURL(file);
  });
}

async function uploadExtensionFile(file) {
  if (!file) return;
  if (!/\.(crx|zip)$/i.test(file.name)) {
    return toast("请选择 .crx 或 .zip 格式的 Chromium 扩展包", true);
  }
  const btn = $("uploadExtBtn");
  btn.disabled = true;
  btn.textContent = "解析上传中…";
  try {
    const content = await readFileBase64(file);
    const created = await api("/extensions", {
      method: "POST",
      body: JSON.stringify({ filename: file.name, content }),
    });
    toast(`已添加扩展：${created.name}`);
    await loadExtensions();
  } catch (err) {
    toast(err.message, true);
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<svg class="i"><use href="#i-plus"/></svg>上传扩展`;
    $("extFile").value = "";
  }
}

$("uploadExtBtn").onclick = () => $("extFile").click();
$("emptyExtAdd").onclick = (e) => { e.stopPropagation(); $("extFile").click(); };
if ($("extDropzone")) {
  const dz = $("extDropzone");
  dz.addEventListener("click", (e) => {
    if (!e.target.closest("button")) $("extFile").click();
  });
  dz.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("extFile").click(); }
  });
  ["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => {
    e.preventDefault();
    dz.classList.add("dragover");
  }));
  ["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
  }));
  dz.addEventListener("drop", (e) => {
    const f = e.dataTransfer?.files?.[0];
    if (f) uploadExtensionFile(f);
  });
}
$("extFile").addEventListener("change", (e) => uploadExtensionFile(e.target.files[0]));

$("refreshExtensions").onclick = () => loadExtensions();

let assigningExtId = null;
function openExtAssignModal(ext) {
  if (!ext) return;
  if (!state.profiles.length) return toast("当前还没有创建浏览器窗口", true);
  assigningExtId = ext.id;
  $("extAssignTitle").textContent = `分配扩展 · ${ext.name}`;
  const selected = new Set(ext.profile_ids || []);
  const ordered = [...state.profiles].sort((a, b) => profileSeq(a.id) - profileSeq(b.id));
  const groups = state.groups || [];

  $("extAssignGroupBar").innerHTML = `
    <button type="button" class="btn small" data-ext-sel="all">全选</button>
    <button type="button" class="btn small" data-ext-sel="none">清空</button>
    ${groups.map((g) => `<button type="button" class="btn small ghost" data-ext-grp="${esc(g.id)}">+ ${esc(g.name)}</button>`).join("")}
  `;

  $("extAssignList").innerHTML = ordered.map((p) => `
    <label class="ext-assign-row">
      <input type="checkbox" data-ext-pid="${esc(p.id)}" data-grp-id="${esc(p.group?.id || "")}" ${selected.has(p.id) ? "checked" : ""}>
      ${typeof agentAvatar === "function" ? agentAvatar(p, true) : ""}
      <span class="seq">#${profileSeq(p.id)}</span>
      <span class="nm">${esc(p.name)}</span>
      ${p.status === "running" ? `<span class="muted" style="font-size:11px;flex:none">运行中·重启生效</span>` : ""}
      <span class="grp">${esc(p.group?.name || "未归组")}</span>
    </label>
  `).join("");

  const syncCount = () => {
    const cnt = $("extAssignList").querySelectorAll("input:checked").length;
    $("extAssignCount").textContent = `已选 ${cnt} / ${ordered.length} 个窗口`;
  };
  syncCount();
  $("extAssignList").onchange = syncCount;
  $("extAssignGroupBar").onclick = (ev) => {
    const selBtn = ev.target.closest("[data-ext-sel]");
    const grpBtn = ev.target.closest("[data-ext-grp]");
    if (selBtn) {
      const check = selBtn.dataset.extSel === "all";
      $("extAssignList").querySelectorAll("input[type='checkbox']").forEach((cb) => { cb.checked = check; });
      syncCount();
    } else if (grpBtn) {
      const gid = grpBtn.dataset.extGrp;
      $("extAssignList").querySelectorAll(`input[data-grp-id="${CSS.escape(gid)}"]`).forEach((cb) => { cb.checked = true; });
      syncCount();
    }
  };
  openModal("extAssignMask");
}

if ($("saveExtAssignBtn")) {
  $("saveExtAssignBtn").onclick = async () => {
    if (!assigningExtId) return;
    const pids = [...$("extAssignList").querySelectorAll("input:checked")].map((cb) => cb.dataset.extPid);
    const btn = $("saveExtAssignBtn");
    btn.disabled = true;
    try {
      const res = await api(`/extensions/${encodeURIComponent(assigningExtId)}/profiles`, {
        method: "PUT",
        body: JSON.stringify({ profile_ids: pids }),
      });
      closeModal("extAssignMask");
      const note = res.running_affected ? `（${res.running_affected} 个运行中窗口将在下次重启后生效）` : "";
      toast(`已分配至 ${res.profile_ids.length} 个窗口${note}`);
      await loadExtensions();
      await refresh();
    } catch (err) {
      toast(err.message, true);
    } finally {
      btn.disabled = false;
    }
  };
}

$("extGrid").addEventListener("change", async (e) => {
  const toggle = e.target.closest("[data-ext-enable]");
  if (!toggle) return;
  try {
    await api(`/extensions/${encodeURIComponent(toggle.dataset.extEnable)}`, {
      method: "PATCH",
      body: JSON.stringify({ enabled: toggle.checked }),
    });
    await loadExtensions();
  } catch (err) {
    toast(err.message, true);
    toggle.checked = !toggle.checked;
  }
});

$("extGrid").addEventListener("click", async (e) => {
  const del = e.target.closest("[data-ext-del]");
  const assign = e.target.closest("[data-ext-assign]");
  if (del) {
    const ext = state.extensions.find((x) => x.id === del.dataset.extDel);
    const ok = await askConfirm({
      title: "删除扩展",
      text: `删除「${esc(ext?.name || "")}」？已分配该扩展的环境将不再加载它。`,
      okText: "删除", danger: true,
    });
    if (!ok) return;
    try {
      await api(`/extensions/${ext.id}`, { method: "DELETE" });
      toast("已删除");
      await loadExtensions();
      await refresh();
    } catch (err) { toast(err.message, true); }
    return;
  }
  if (assign) {
    const ext = state.extensions.find((x) => x.id === assign.dataset.extAssign);
    openExtAssignModal(ext);
  }
});

/* 环境详情里的扩展选择 */
async function loadDetailExtensions(id) {
  const box = $("detailExtensions");
  box.innerHTML = '<span class="muted">加载中…</span>';
  try {
    const [all, current] = await Promise.all([
      Promise.resolve(state.extensions.length ? state.extensions : api("/extensions")),
      api(`/profiles/${id}/extensions`),
    ]);
    state.extensions = all;
    if (!all.length) {
      box.innerHTML = '<span class="muted">还没有扩展，先去「扩展中心」上传</span>';
      return;
    }
    const selected = new Set(current.ids);
    box.innerHTML = all.map((e) => `<label class="ext-option">
      <input type="checkbox" data-ext-toggle="${e.id}" ${selected.has(e.id) ? "checked" : ""}>
      <span class="grow">${esc(e.name)}${e.version ? ` · v${esc(e.version)}` : ""}</span>
    </label>`).join("");
  } catch (err) {
    box.innerHTML = `<div class="check-warning">${esc(err.message)}</div>`;
  }
}

$("reloadExtBtn").onclick = () => detailId && loadDetailExtensions(detailId);
$("detailExtensions").addEventListener("change", async (e) => {
  const box = e.target.closest("[data-ext-toggle]");
  if (!box || !detailId) return;
  const ids = [...$("detailExtensions").querySelectorAll("[data-ext-toggle]")]
    .filter((el) => el.checked)
    .map((el) => el.dataset.extToggle);
  try {
    await api(`/profiles/${detailId}/extensions`, { method: "PUT", body: JSON.stringify({ ids }) });
    toast("扩展已更新，重启窗口后生效");
    await loadExtensions();
  } catch (err) {
    toast(err.message, true);
    box.checked = !box.checked;
  }
});

/* ---------------- 环境同步 ---------------- */
async function loadStateSize(id) {
  const box = $("stateSize");
  try {
    const data = await api(`/profiles/${id}/state-size`);
    const mb = (n) => (n > 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(0, Math.round(n / 1024))} KB`);
    box.textContent = `Cookie ${mb(data.cookies_bytes)} · localStorage / IndexedDB ${mb(data.storage_bytes)}`;
  } catch (err) {
    box.textContent = err.message;
  }
}

$("stateSizeRefresh").onclick = () => detailId && loadStateSize(detailId);

const STATE_SYNC_FILE_PARTS = ["cookies", "storage", "bookmarks"];
function stateSyncParts() {
  return [...$("stateSyncParts").querySelectorAll("input:checked")].map((cb) => cb.value);
}
function refreshStateSyncForm() {
  const parts = stateSyncParts();
  const total = $("stateSyncList").querySelectorAll("input:enabled").length;
  const count = $("stateSyncList").querySelectorAll("input:checked").length;
  $("stateSyncCount").textContent = `已选 ${count} / ${total} 个环境`;
  $("stateSyncWarn").hidden = !parts.some((part) => part === "cookies" || part === "storage");
  $("stateSyncOk").disabled = !count || !parts.length;
}

$("syncStateBtn").onclick = () => {
  if (!detailId) return;
  const source = state.profiles.find((p) => p.id === detailId);
  const others = state.profiles
    .filter((p) => p.id !== detailId)
    .sort((a, b) => profileSeq(a.id) - profileSeq(b.id));
  if (!others.length) return toast("没有其他环境可同步", true);
  $("stateSyncTitle").textContent = `同步到其他环境 · ${source?.name || ""}`;
  $("stateSyncGroupBar").innerHTML = `
    <button type="button" class="btn small" data-sync-sel="all">全选</button>
    <button type="button" class="btn small" data-sync-sel="none">清空</button>
    ${(state.groups || []).map((g) => `<button type="button" class="btn small ghost" data-sync-grp="${esc(g.id)}">+ ${esc(g.name)}</button>`).join("")}
  `;
  $("stateSyncList").innerHTML = others.map((p) => {
    const running = p.status === "running";
    return `
    <label class="ext-assign-row">
      <input type="checkbox" data-sync-pid="${esc(p.id)}" data-grp-id="${esc(p.group?.id || "")}" ${running ? "disabled" : ""}>
      <span class="seq">#${profileSeq(p.id)}</span>
      <span class="nm">${esc(p.name)}</span>
      ${running ? `<span class="muted" style="font-size:11px;flex:none">运行中，请先关闭</span>` : ""}
      <span class="grp">${esc(p.group?.name || "未归组")}</span>
    </label>`;
  }).join("");
  refreshStateSyncForm();
  openModal("stateSyncMask");
};
$("stateSyncParts").onchange = refreshStateSyncForm;
$("stateSyncList").onchange = refreshStateSyncForm;
$("stateSyncGroupBar").onclick = (ev) => {
  const selBtn = ev.target.closest("[data-sync-sel]");
  const grpBtn = ev.target.closest("[data-sync-grp]");
  const boxes = selBtn
    ? $("stateSyncList").querySelectorAll("input:enabled")
    : grpBtn ? $("stateSyncList").querySelectorAll(`input:enabled[data-grp-id="${CSS.escape(grpBtn.dataset.syncGrp)}"]`) : [];
  const check = !selBtn || selBtn.dataset.syncSel === "all";
  boxes.forEach((cb) => { cb.checked = check; });
  refreshStateSyncForm();
};
$("stateSyncOk").onclick = async () => {
  if (!detailId) return;
  const parts = stateSyncParts();
  const targetIds = [...$("stateSyncList").querySelectorAll("input:checked")].map((cb) => cb.dataset.syncPid);
  if (!parts.length || !targetIds.length) return;
  const btn = $("stateSyncOk");
  btn.disabled = true;
  try {
    const result = await api(`/profiles/${detailId}/sync-to`, {
      method: "POST",
      body: JSON.stringify({ target_ids: targetIds, parts }),
    });
    closeModal("stateSyncMask");
    const failed = result.results.filter((item) => !item.ok);
    if (failed.length) {
      const names = failed.slice(0, 3).map((item) => {
        const p = state.profiles.find((x) => x.id === item.id);
        return `${p?.name || item.id}（${item.message}）`;
      }).join("、");
      toast(`已同步 ${result.succeeded} 个环境，${failed.length} 个失败：${names}${failed.length > 3 ? " 等" : ""}`, true);
    } else {
      toast(`已同步到 ${result.succeeded} 个环境`);
    }
    if (parts.some((part) => STATE_SYNC_FILE_PARTS.includes(part))) await loadStateSize(detailId);
    await refresh();
  } catch (err) {
    toast(err.message, true);
  } finally {
    btn.disabled = false;
  }
};

/* ---------------- Cookie ---------------- */
async function loadCookieSummary(id) {
  const box = $("cookieSummary");
  try {
    const data = await api(`/profiles/${id}/cookies`);
    if (detailId !== id) return;
    const domains = new Set(data.cookies.map((c) => c.domain));
    box.textContent = data.total
      ? `共 ${data.total} 条，覆盖 ${domains.size} 个域名`
      : "该环境还没有 Cookie";
  } catch (err) {
    if (detailId === id) box.textContent = err.message;
  }
}

$("cookieRefresh").onclick = () => detailId && loadCookieSummary(detailId);

let cookieImportTarget = null;
$("cookieImportBtn").onclick = () => {
  const profile = state.profiles.find((p) => p.id === detailId);
  if (!profile) return;
  cookieImportTarget = { id: profile.id, name: profile.name };
  $("cookieTarget").textContent = `目标环境　${profile.name}（${profile.id}）`;
  $("cookieFile").value = "";
  $("cookieText").value = "";
  $("cookieMode").value = "merge";
  setCookieImportBusy(false);
  openModal("cookieMask");
};

$("cookieFile").addEventListener("change", () => {
  if ($("cookieFile").files.length) $("cookieText").value = "";
});
$("cookieText").addEventListener("input", () => {
  if ($("cookieText").value) $("cookieFile").value = "";
});

function setCookieImportBusy(busy) {
  for (const id of ["cookieFile", "cookieText", "cookieMode", "cookieImportOk"]) {
    $(id).disabled = busy;
  }
  $("cookieImportOk").textContent = busy ? "正在导入…" : "导入";
}

$("cookieImportOk").onclick = async () => {
  const target = cookieImportTarget;
  if (!target || $("cookieImportOk").disabled) return;
  const file = $("cookieFile").files[0];
  const pasted = $("cookieText").value.trim();
  const mode = $("cookieMode").value;
  if (!file && !pasted) return toast("请选择文件或粘贴 Cookie 内容", true);
  setCookieImportBusy(true);
  try {
    const text = file ? await file.text() : pasted;
    if (target !== cookieImportTarget) return;
    const result = await api(`/profiles/${target.id}/cookies`, {
      method: "PUT",
      body: JSON.stringify({ text, mode }),
    });
    if (target === cookieImportTarget) closeModal("cookieMask");
    toast(`已向「${target.name}」写入 ${result.applied} 条 Cookie`);
    if (detailId === target.id) await loadCookieSummary(target.id);
  } catch (err) {
    if (target === cookieImportTarget) toast(err.message, true);
  } finally {
    if (target === cookieImportTarget) setCookieImportBusy(false);
  }
};

async function exportCookies(format) {
  if (!detailId) return;
  const p = state.profiles.find((x) => x.id === detailId);
  try {
    const res = await fetch(`/api/v1/profiles/${detailId}/cookies/export?format=${format}`, {
      headers: { Authorization: "Bearer " + TOKEN },
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.error?.message || "导出失败");
    }
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    const name = (p?.name || detailId).replace(/[^\p{L}\p{N}_.-]+/gu, "_").slice(0, 40);
    a.download = `cookies-${name}.${format === "netscape" ? "txt" : "json"}`;
    a.click();
    URL.revokeObjectURL(a.href);
    toast("已导出");
  } catch (err) { toast(err.message, true); }
}
$("cookieExportJson").onclick = () => exportCookies("json");
$("cookieExportNetscape").onclick = () => exportCookies("netscape");

$("cookieCopyBtn").onclick = async () => {
  if (!detailId) return;
  const others = state.profiles.filter((p) => p.id !== detailId);
  if (!others.length) return toast("没有其他环境", true);
  const res = await askChoose({
    title: "从其他环境复制 Cookie",
    label: "源环境（会合并到当前环境）",
    options: others.map((p) => ({ value: p.id, label: `${p.name} · ${p.group?.name || "未分组"}` })),
  });
  if (!res || !res.value) return;
  try {
    const result = await api(`/profiles/${detailId}/cookies/copy-from/${res.value}`, { method: "POST" });
    toast(`已复制 ${result.applied} 条 Cookie`);
    await loadCookieSummary(detailId);
  } catch (err) { toast(err.message, true); }
};

$("cookieClearBtn").onclick = async () => {
  if (!detailId) return;
  const ok = await askConfirm({
    title: "清空 Cookie",
    text: "删除该环境的全部 Cookie？下次打开需要重新登录。",
    okText: "清空", danger: true,
  });
  if (!ok) return;
  try {
    await api(`/profiles/${detailId}/cookies`, { method: "DELETE" });
    toast("已清空");
    await loadCookieSummary(detailId);
  } catch (err) { toast(err.message, true); }
};

/* ---------------- 定时任务 ---------------- */
async function loadSchedules() {
  try {
    state.schedules = await api("/schedules");
    renderSchedules();
    setNavBadge("navSchedules", state.schedules.filter((s) => s.enabled).length);
  } catch (err) { toast(err.message, true); }
}

const WEEK_NAMES = ["", "一", "二", "三", "四", "五", "六", "日"];

function scheduleTargetLabel(s) {
  if (s.target_type === "all") return "全部环境";
  if (s.target_type === "group") {
    const names = s.target_ids.map((id) => state.groups.find((g) => g.id === id)?.name).filter(Boolean);
    return names.length ? `分组：${names.join("、")}` : "分组：已删除";
  }
  const names = s.target_ids.map((id) => state.profiles.find((p) => p.id === id)?.name).filter(Boolean);
  return names.length ? `${names.length} 个环境` : "环境：已删除";
}

const WARMUP_PRESET_LABELS = {
  social_global: "社媒轨迹",
  ecommerce_us: "电商轨迹",
  tech_creator: "极客轨迹",
};

function schedulePermBadgeHtml(s) {
  if (["launch", "stop", "hibernate", "proxy_check"].includes(s.action)) {
    return '<span class="ops-badge">系统调度</span>';
  }
  const p = s.permissions || {};
  if (p.publish) {
    return '<span class="ops-badge warn" title="已授权 Solo 高敏发布/提交无人值守权限">Solo 全权</span>';
  }
  if (p.interact) {
    return '<span class="ops-badge accent" title="允许点击与拟人输入，高敏发布自动拦截待审">交互 · 发帖拦截</span>';
  }
  return '<span class="ops-badge ok" title="仅限打开网页、滚动浏览与读取内容快照">只读安全</span>';
}

function renderSchedules() {
  const list = state.schedules || [];
  if ($("scheduleResultCount")) {
    const enCnt = list.filter((s) => s.enabled).length;
    $("scheduleResultCount").textContent = list.length ? `共 ${list.length} 条计划（启用 ${enCnt} 条）` : "暂无计划";
  }
  $("scheduleEmpty").style.display = list.length ? "none" : "block";
  $("scheduleRows").innerHTML = list.map((s) => {
    const cfg = s.task_config || {};
    const days = s.mode === "interval"
      ? "循环间隔"
      : s.mode === "once"
        ? "单次定时"
        : (s.weekdays.length === 7
          ? "每天"
          : (JSON.stringify([...s.weekdays].sort()) === "[1,2,3,4,5]" ? "周一至周五" : "周" + s.weekdays.map((d) => WEEK_NAMES[d]).join("、")));

    let triggerMain = s.time_of_day || "09:00";
    if (s.mode === "interval") triggerMain = `每 ${s.interval_minutes} 分钟`;
    else if (s.mode === "multi_time") triggerMain = (cfg.run_times && cfg.run_times.length) ? cfg.run_times.join(", ") : s.time_of_day;
    else if (s.mode === "once") triggerMain = (cfg.run_at || "").replace("T", " ") || "单次";
    else if (cfg.jitter_minutes > 0) triggerMain = `${s.time_of_day} ±${cfg.jitter_minutes}m`;

    const resSummary = s.last_result?.summary ? ` · ${s.last_result.summary.slice(0, 26)}` : "";
    const result = s.last_result
      ? `成功 ${s.last_result.ok}${s.last_result.failed ? ` · 失败 ${s.last_result.failed}` : ""}${resSummary}`
      : "尚未执行";

    const actMap = {
      ai_agent: { label: "AI 智能体", cls: "launch" },
      custom_flow: { label: "自定义动作流", cls: "launch" },
      social_warmup: { label: "阶梯养号", cls: "warmup" },
      warmup: { label: "Cookie 预热", cls: "warmup" },
      launch: { label: "打开窗口", cls: "launch" },
      hibernate: { label: "智能休眠", cls: "" },
      stop: { label: "关闭窗口", cls: "" },
      proxy_check: { label: "代理巡检", cls: "" },
    };
    const actInfo = actMap[s.action] || { label: s.action, cls: "" };
    let detailSub = "";
    if (s.action === "ai_agent" && cfg.agent_prompt) {
      detailSub = cfg.agent_prompt.slice(0, 32);
    } else if (s.action === "custom_flow" && Array.isArray(cfg.custom_urls) && cfg.custom_urls.length) {
      detailSub = `${cfg.custom_urls.length} 个网址 · 滑动 ${cfg.scroll_rounds ?? 2} 轮`;
    } else if (s.action === "social_warmup") {
      detailSub = cfg.warmup_template_key ? `模版 ${cfg.warmup_template_key}` : "按窗口养号计划推进";
    } else if (s.action === "warmup") {
      detailSub = WARMUP_PRESET_LABELS[s.warmup_preset] || "社媒轨迹";
    } else if (cfg.post_action === "hibernate" && !["launch", "stop", "hibernate", "proxy_check"].includes(s.action)) {
      detailSub = "跑完自动休眠";
    }
    const subHtml = detailSub ? `<span class="proxy-detail" title="${esc(detailSub)}">${esc(detailSub)}</span>` : "";
    const tgt = s.action === "proxy_check" && s.target_type === "all" ? "全部代理节点" : scheduleTargetLabel(s);

    return `<tr>
      <td><div class="proxy-lines"><button type="button" class="group-name-btn" data-sch-edit="${s.id}" title="${esc(s.name)}">${esc(s.name)}</button><span class="proxy-detail" title="${esc(tgt)}">${esc(tgt)}</span></div></td>
      <td><div class="proxy-lines"><span class="sch-act-pill ${actInfo.cls}">${esc(actInfo.label)}</span>${subHtml}</div></td>
      <td>${schedulePermBadgeHtml(s)}</td>
      <td><div class="proxy-lines"><span class="mono">${esc(triggerMain)}</span><span class="proxy-detail">${esc(days)}</span></div></td>
      <td><div class="proxy-lines"><span class="mono">${s.enabled && s.next_run_at ? esc(fmtTime(s.next_run_at)) : "已暂停"}</span><span class="proxy-detail" title="${esc(result)}">${esc(result)}</span></div></td>
      <td><div class="action-cell" style="gap:7px">
        <label class="switch" title="${s.enabled ? "已启用" : "已暂停"}"><input type="checkbox" data-sch-toggle="${s.id}" ${s.enabled ? "checked" : ""}><span></span></label>
        <button class="btn small" type="button" data-sch-run="${s.id}">运行</button>
        <button class="icon-btn" type="button" data-sch-edit="${s.id}" aria-label="编辑">${icon("edit")}</button>
        <button class="icon-btn danger" type="button" data-sch-del="${s.id}" aria-label="删除">${icon("trash")}</button>
      </div></td>
    </tr>`;
  }).join("");
}

let editingSchedule = null;
async function populateScheduleWarmupTemplates(selectedKey = "") {
  const sel = $("scSocialWarmupTpl");
  if (!sel) return;
  try {
    const d = await api("/social-ops/warmup");
    const pbs = d.playbooks || [];
    sel.innerHTML = `<option value="">优先沿用窗口已绑定的养号计划（未绑定则默认 TikTok 7 天）</option>` + pbs.map((tpl) =>
      `<option value="${esc(tpl.key)}">${esc(tpl.label)}（${tpl.total_days} 天${tpl.custom ? " · 自定义" : ""}）</option>`
    ).join("");
    sel.value = selectedKey || "";
  } catch (_) {
    sel.innerHTML = `<option value="tiktok_7d">TikTok 新号破冷启动（7 天）</option>`;
  }
}

async function openScheduleModal(schedule = null) {
  editingSchedule = schedule && schedule.id ? schedule.id : null;
  $("scheduleModalTitle").textContent = editingSchedule ? "编辑定制化定时任务" : "新建定制化定时任务";
  const act = schedule?.action || "ai_agent";
  const cfg = schedule?.task_config || {};
  const perms = schedule?.permissions || {
    window_lifecycle: true,
    page_read: true,
    interact: ["ai_agent", "custom_flow"].includes(act),
    publish: false,
  };

  $("scName").value = schedule?.name || "";
  $("scAction").value = act;
  if ($("scWarmupPreset")) $("scWarmupPreset").value = schedule?.warmup_preset || "social_global";
  $("scAgentPrompt").value = cfg.agent_prompt || "";
  $("scCustomUrls").value = Array.isArray(cfg.custom_urls) ? cfg.custom_urls.join("\n") : (cfg.custom_urls || "");
  $("scDwellSec").value = cfg.dwell_seconds ?? 3;
  $("scScrollRounds").value = cfg.scroll_rounds ?? 2;
  $("scClickSel").value = cfg.click_selector || "";
  $("scFillSel").value = cfg.fill_selector || "";
  $("scFillText").value = cfg.fill_text || "";

  $("scMode").value = schedule?.mode || "daily";
  $("scInterval").value = schedule?.interval_minutes || 60;
  $("scTime").value = schedule?.time_of_day || "09:00";
  $("scJitter").value = cfg.jitter_minutes ?? 0;
  $("scMultiTimes").value = Array.isArray(cfg.run_times) && cfg.run_times.length ? cfg.run_times.join(", ") : "09:00, 15:00, 21:00";
  if ($("scOnceAt")) {
    const defOnce = new Date(Date.now() + 3600 * 1000);
    defOnce.setMinutes(defOnce.getMinutes() - defOnce.getTimezoneOffset());
    $("scOnceAt").value = cfg.run_at ? cfg.run_at.slice(0, 16) : defOnce.toISOString().slice(0, 16);
  }

  const days = new Set(schedule?.weekdays || [1, 2, 3, 4, 5, 6, 7]);
  $("scWeekdays").querySelectorAll("input").forEach((el) => { el.checked = days.has(Number(el.value)); });

  $("scTarget").value = schedule?.target_type || "all";
  $("scStaggerSec").value = cfg.stagger_seconds ?? 3;
  renderScheduleTarget(schedule?.target_type || "all", schedule?.target_ids || []);

  $("scPermLifecycle").checked = perms.window_lifecycle !== false;
  $("scPermRead").checked = perms.page_read !== false;
  $("scPermInteract").checked = Boolean(perms.interact);
  $("scPermPublish").checked = Boolean(perms.publish);
  $("scPostAction").value = cfg.post_action || (["launch", "stop", "hibernate", "proxy_check"].includes(act) ? "keep" : "hibernate");
  $("scWebhookUrl").value = cfg.webhook_url || "";

  await populateScheduleWarmupTemplates(cfg.warmup_template_key || "");
  toggleScheduleMode();
  openModal("scheduleMask");
}

function renderScheduleTarget(type, selected = []) {
  const wrap = $("scTargetWrap");
  const grid = $("scTargetChecks");
  if (!wrap || !grid) return;
  if (type === "all") {
    wrap.style.display = "none";
    grid.innerHTML = "";
    return;
  }
  wrap.style.display = "";
  const selSet = new Set(selected || []);
  if (type === "group") {
    $("scTargetLabel").textContent = "勾选生效分组（可多选）";
    grid.innerHTML = state.groups.length
      ? state.groups.map((g) => `<label class="pool-check-item">
          <input type="checkbox" name="scTargetCheck" value="${esc(g.id)}"${selSet.has(g.id) ? " checked" : ""}>
          <span>${esc(g.name)}</span>
        </label>`).join("")
      : '<div class="muted" style="font-size:12px">暂无分组</div>';
  } else {
    $("scTargetLabel").textContent = "勾选目标浏览器窗口（可多选）";
    const sorted = [...(state.profiles || [])].sort((a, b) => profileSeq(a.id) - profileSeq(b.id));
    grid.innerHTML = sorted.length
      ? sorted.map((p) => `<label class="pool-check-item">
          <input type="checkbox" name="scTargetCheck" value="${esc(p.id)}"${selSet.has(p.id) ? " checked" : ""}>
          <span>#${profileSeq(p.id)} ${esc(p.name)}</span>
        </label>`).join("")
      : '<div class="muted" style="font-size:12px">暂无浏览器窗口</div>';
  }
}

$("scTarget").addEventListener("change", (e) => renderScheduleTarget(e.target.value, []));
$("scTargetAllBtn")?.addEventListener("click", () => {
  document.querySelectorAll('input[name="scTargetCheck"]').forEach((el) => { el.checked = true; });
});
$("scTargetClearBtn")?.addEventListener("click", () => {
  document.querySelectorAll('input[name="scTargetCheck"]').forEach((el) => { el.checked = false; });
});
$("scPermPublish")?.addEventListener("change", () => {
  if ($("scPermPublish").checked) $("scPermInteract").checked = true;
});

function toggleScheduleMode() {
  const mode = $("scMode").value;
  const act = $("scAction").value;
  $("scTimeWrap").style.display = mode === "daily" ? "" : "none";
  $("scMultiTimeWrap").style.display = mode === "multi_time" ? "" : "none";
  $("scIntervalWrap").style.display = mode === "interval" ? "" : "none";
  $("scOnceWrap").style.display = mode === "once" ? "" : "none";
  $("scWeekWrap").style.display = (mode === "daily" || mode === "multi_time") ? "" : "none";

  $("scAgentWrap").style.display = act === "ai_agent" ? "" : "none";
  $("scFlowWrap").style.display = act === "custom_flow" ? "" : "none";
  $("scSocialWarmupWrap").style.display = act === "social_warmup" ? "" : "none";
  if ($("scWarmupWrap")) $("scWarmupWrap").style.display = act === "warmup" ? "" : "none";

  const isSimpleSys = ["launch", "stop", "hibernate", "proxy_check"].includes(act);
  if ($("scPermSection")) $("scPermSection").style.display = isSimpleSys ? "none" : "";
  if ($("scPostActionWrap")) $("scPostActionWrap").style.display = isSimpleSys ? "none" : "";
}
$("scMode").addEventListener("change", toggleScheduleMode);
$("scAction").addEventListener("change", () => {
  const act = $("scAction").value;
  if (["ai_agent", "custom_flow"].includes(act)) $("scPermInteract").checked = true;
  toggleScheduleMode();
});

if ($("schedulePresets")) {
  $("schedulePresets").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-sch-preset]");
    if (!btn) return;
    const key = btn.dataset.schPreset;
    const firstGrp = state.groups?.[0]?.id ? [state.groups[0].id] : [];
    const presets = {
      ai_patrol: {
        name: "每日 AI 智能体消息与通知巡检",
        action: "ai_agent",
        mode: "daily",
        time_of_day: "10:00",
        weekdays: [1, 2, 3, 4, 5, 6, 7],
        target_type: firstGrp.length ? "group" : "all",
        target_ids: firstGrp,
        task_config: {
          agent_prompt: "打开当前窗口的主页与通知页，检查是否有未读私信、客户评论或异常安全提示，并用简短要点总结。",
          jitter_minutes: 10,
          post_action: "hibernate",
        },
        permissions: { window_lifecycle: true, page_read: true, interact: false, publish: false },
      },
      custom_flow: {
        name: "多时段自定义网页浏览与签到动作流",
        action: "custom_flow",
        mode: "multi_time",
        time_of_day: "09:30",
        weekdays: [1, 2, 3, 4, 5, 6, 7],
        target_type: firstGrp.length ? "group" : "all",
        target_ids: firstGrp,
        task_config: {
          run_times: ["09:30", "15:30", "21:00"],
          custom_urls: ["https://www.reddit.com/", "https://x.com/home"],
          dwell_seconds: 3,
          scroll_rounds: 3,
          post_action: "hibernate",
        },
        permissions: { window_lifecycle: true, page_read: true, interact: true, publish: false },
      },
      social_warmup: {
        name: "每日社媒阶梯模版自动养号",
        action: "social_warmup",
        mode: "daily",
        time_of_day: "11:00",
        weekdays: [1, 2, 3, 4, 5, 6, 7],
        target_type: firstGrp.length ? "group" : "all",
        target_ids: firstGrp,
        task_config: { jitter_minutes: 15, post_action: "hibernate", stagger_seconds: 5 },
        permissions: { window_lifecycle: true, page_read: true, interact: false, publish: false },
      },
      morning_launch: {
        name: "工作日早间错峰批量开窗",
        action: "launch",
        mode: "daily",
        time_of_day: "09:00",
        weekdays: [1, 2, 3, 4, 5],
        target_type: firstGrp.length ? "group" : "all",
        target_ids: firstGrp,
        task_config: { stagger_seconds: 5, post_action: "keep" },
      },
      night_hibernate: {
        name: "夜间自动保存标签并休眠释放内存",
        action: "hibernate",
        mode: "daily",
        time_of_day: "23:30",
        weekdays: [1, 2, 3, 4, 5, 6, 7],
        target_type: "all",
        target_ids: [],
      },
      proxy_patrol: {
        name: "每小时代理池连通性与出口 IP 巡检",
        action: "proxy_check",
        mode: "interval",
        interval_minutes: 60,
        time_of_day: "09:00",
        weekdays: [1, 2, 3, 4, 5, 6, 7],
        target_type: "all",
        target_ids: [],
      },
    };
    if (presets[key]) openScheduleModal(presets[key]);
  });
}

$("newScheduleBtn").onclick = () => openScheduleModal();
$("emptyScheduleAdd").onclick = () => openScheduleModal();
$("refreshSchedules").onclick = () => loadSchedules();

$("saveSchedule").onclick = async () => {
  const name = $("scName").value.trim();
  if (!name) return toast("请填写任务名称", true);
  const mode = $("scMode").value;
  const action = $("scAction").value;
  const weekdays = [...$("scWeekdays").querySelectorAll("input")]
    .filter((el) => el.checked)
    .map((el) => Number(el.value));
  if ((mode === "daily" || mode === "multi_time") && !weekdays.length) {
    return toast("请至少勾选一天生效星期", true);
  }
  const targetType = $("scTarget").value;
  const targetIds = targetType === "all"
    ? []
    : [...document.querySelectorAll('input[name="scTargetCheck"]:checked')].map((o) => o.value).filter(Boolean);
  if (targetType !== "all" && !targetIds.length) {
    return toast("请至少勾选 1 个目标分组或窗口", true);
  }

  const payload = {
    name,
    action,
    warmup_preset: $("scWarmupPreset") ? $("scWarmupPreset").value : "social_global",
    mode,
    interval_minutes: Number($("scInterval").value) || 60,
    time_of_day: $("scTime").value || "09:00",
    weekdays: weekdays.length ? weekdays : [1, 2, 3, 4, 5, 6, 7],
    target_type: targetType,
    target_ids: targetIds,
    task_config: {
      run_at: $("scOnceAt")?.value || "",
      run_times: $("scMultiTimes")?.value || "",
      jitter_minutes: Number($("scJitter")?.value || 0),
      stagger_seconds: Number($("scStaggerSec")?.value ?? 3),
      post_action: $("scPostAction")?.value || "hibernate",
      webhook_url: $("scWebhookUrl")?.value.trim() || "",
      agent_prompt: $("scAgentPrompt")?.value.trim() || "",
      warmup_template_key: $("scSocialWarmupTpl")?.value || "",
      custom_urls: $("scCustomUrls")?.value || "",
      dwell_seconds: Number($("scDwellSec")?.value || 3),
      scroll_rounds: Number($("scScrollRounds")?.value ?? 2),
      click_selector: $("scClickSel")?.value.trim() || "",
      fill_selector: $("scFillSel")?.value.trim() || "",
      fill_text: $("scFillText")?.value || "",
    },
    permissions: {
      window_lifecycle: Boolean($("scPermLifecycle")?.checked),
      page_read: Boolean($("scPermRead")?.checked),
      interact: Boolean($("scPermInteract")?.checked),
      publish: Boolean($("scPermPublish")?.checked),
      respect_ip_guard: true,
    },
  };

  const btn = $("saveSchedule");
  btn.disabled = true;
  try {
    if (editingSchedule) {
      await api(`/schedules/${editingSchedule}`, { method: "PATCH", body: JSON.stringify(payload) });
    } else {
      await api("/schedules", { method: "POST", body: JSON.stringify(payload) });
    }
    toast("定时任务已保存");
    closeModal("scheduleMask");
    await loadSchedules();
  } catch (err) {
    toast(err.message, true);
  } finally {
    btn.disabled = false;
  }
};

$("scheduleRows").addEventListener("change", async (e) => {
  const toggle = e.target.closest("[data-sch-toggle]");
  if (!toggle) return;
  try {
    await api(`/schedules/${toggle.dataset.schToggle}`, {
      method: "PATCH",
      body: JSON.stringify({ enabled: toggle.checked }),
    });
    await loadSchedules();
  } catch (err) {
    toast(err.message, true);
    toggle.checked = !toggle.checked;
  }
});

$("scheduleRows").addEventListener("click", async (e) => {
  const run = e.target.closest("[data-sch-run]");
  const edit = e.target.closest("[data-sch-edit]");
  const del = e.target.closest("[data-sch-del]");
  if (run) {
    run.disabled = true;
    run.textContent = "执行中…";
    try {
      const result = await api(`/schedules/${run.dataset.schRun}/run`, { method: "POST" });
      toast(`成功 ${result.ok}${result.failed ? `，失败 ${result.failed}` : ""}${result.skipped ? `，跳过 ${result.skipped}` : ""}`, result.failed > 0);
    } catch (err) {
      toast(err.message, true);
    }
    await loadSchedules();
    await refresh();
    return;
  }
  if (edit) {
    const schedule = state.schedules.find((s) => s.id === edit.dataset.schEdit);
    if (schedule) openScheduleModal(schedule);
    return;
  }
  if (del) {
    const schedule = state.schedules.find((s) => s.id === del.dataset.schDel);
    const ok = await askConfirm({
      title: "删除定时任务",
      text: `删除「${esc(schedule?.name || "")}」？`,
      okText: "删除", danger: true,
    });
    if (!ok) return;
    try {
      await api(`/schedules/${schedule.id}`, { method: "DELETE" });
      toast("已删除");
      await loadSchedules();
    } catch (err) { toast(err.message, true); }
  }
});

/* ---------------- 批量任务进度 ---------------- */
let jobTimer = null;
async function runBatchJob(action, ids) {
  const names = new Map(state.profiles.map((p) => [p.id, p.name]));
  $("jobTitle").textContent = action === "launch" ? "批量打开" : "批量关闭";
  $("jobSummary").textContent = `准备中…（${ids.length} 个环境）`;
  $("jobBarFill").style.width = "0%";
  $("jobList").innerHTML = ids.map((id) => `<div class="job-row" data-job="${id}">
    <span class="grow">${esc(names.get(id) || id)}</span><span class="st">等待</span></div>`).join("");
  openModal("jobMask");

  let job;
  try {
    job = await api("/profiles/batch-async", {
      method: "POST",
      body: JSON.stringify({ action, ids }),
    });
  } catch (err) {
    toast(err.message, true);
    closeModal("jobMask");
    return;
  }

  const tick = async () => {
    let current;
    try {
      current = await api(`/jobs/${job.id}`);
    } catch (_) {
      return;
    }
    const pct = current.total ? Math.round((current.done / current.total) * 100) : 100;
    $("jobBarFill").style.width = pct + "%";
    $("jobSummary").textContent = `完成 ${current.done}/${current.total} · 成功 ${current.ok} · 失败 ${current.failed}`;
    for (const item of current.items) {
      const row = $("jobList").querySelector(`[data-job="${item.id}"]`);
      if (!row) continue;
      row.className = "job-row " + item.state;
      const st = row.querySelector(".st");
      st.textContent = { pending: "等待", running: "进行中", done: "完成", failed: "失败" }[item.state] || item.state;
      if (item.error) row.title = item.error;
    }
    if (current.state === "finished") {
      clearInterval(jobTimer);
      jobTimer = null;
      const done = action === "launch" ? "批量打开完成" : "批量关闭完成";
      toast(current.failed ? `${done}：成功 ${current.ok}，失败 ${current.failed}` : `${done}：成功 ${current.ok}`, current.failed > 0);
      await refresh();
    }
  };
  await tick();
  clearInterval(jobTimer);
  jobTimer = setInterval(tick, 800);
}
$("jobMask").querySelectorAll("[data-close]").forEach((el) =>
  el.addEventListener("click", () => { if (jobTimer) { clearInterval(jobTimer); jobTimer = null; } }));


async function loadDashboardProfiles() {
  const pageSize = Math.max(200, state.profiles.length);
  const result = await api(`/profiles?page_size=${pageSize}`);
  if (result.total > pageSize) return api(`/profiles?page_size=${result.total}`);
  return result;
}

async function refresh({ silent = false } = {}) {
  try {
    const [profiles, stats, proxies, groups, tags, extensions, schedules] = await Promise.all([
      loadDashboardProfiles(),
      api("/stats"),
      api("/proxies"),
      api("/groups"),
      api("/tags"),
      api("/extensions"),
      api("/schedules"),
    ]);
    const sig = JSON.stringify({ p: profiles.items, r: stats.profiles_running, t: stats.profiles_total });
    const changed = sig !== state.sig;
    state.sig = sig;
    state.profiles = profiles.items;
    const edited = state.editingId && state.profiles.find((p) => p.id === state.editingId);
    if (edited) updateEditLock(edited.id, edited.status);
    state.stats = stats;
    state.proxies = proxies;
    state.groups = groups;
    state.tags = tags;
    state.extensions = extensions;
    state.schedules = schedules;
    state.loading = false;

    if (!state.engine) {
      state.engine = await api("/engine");
      renderEngine(state.engine);
    }
    $("errorBanner").style.display = "none";
    fillSelects();
    renderList();
    setNavBadge("navExtensions", extensions.length);
    setNavBadge("navSchedules", schedules.filter((s) => s.enabled).length);
    if (state.page === "proxies") renderProxies();
    if (state.page === "extensions") renderExtensions();
    if (state.page === "schedules") renderSchedules();
    if (state.page === "ai-web-hub" && typeof window.loadAiWebHub === "function") window.loadAiWebHub();
    if (["ecommerce-hub", "ecommerce-preflight", "ecommerce-migration"].includes(state.page) && typeof window.loadEcommerceHub === "function") window.loadEcommerceHub();
    renderAgentWelcomeState(false);
    if (agentState.open && !agentState.monitorHiddenByUser) syncRunningWindowsToMonitor();
  } catch (err) {
    state.loading = false;
    $("errorBanner").style.display = "flex";
    renderList();
    if (!silent) toast(err.message, true);
  }
}

$("retryBtn").onclick = () => refresh();
$("refreshBtn").onclick = async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  await refresh();
  btn.disabled = false;
};

/* ---------------- 键盘 ---------------- */
document.addEventListener("keydown", (e) => {
  const meta = e.metaKey || e.ctrlKey;
  if (document.querySelector("dialog[open]")) {
    if (meta && ["k", "n"].includes(e.key.toLowerCase())) e.preventDefault();
    return;
  }
  if (meta && e.key.toLowerCase() === "k") {
    e.preventDefault();
    go("windows");
    $("searchInput").focus();
  }
  if (meta && e.key.toLowerCase() === "n") {
    e.preventDefault();
    openProfileModal();
  }
  if (e.key === "Escape") {
    if (pop.classList.contains("show")) closePop();
  }
});

function canAutoRefresh() {
  if (mobileNav.open || trashDialog.open || document.querySelector(".mask.show")) return false;
  if (pop.classList.contains("show")) return false;
  const active = document.activeElement;
  if (active && (active.tagName === "INPUT" || active.tagName === "SELECT" || active.tagName === "TEXTAREA")) return false;
  return true;
}

/* ---------------- 侧栏底部：检查 GitHub 新版本更新 ---------------- */
let latestUpdateInfo = null;
function applyUpdateButtonState(info) {
  latestUpdateInfo = info || null;
  const btn = $("sideUpdateBtn");
  const badge = $("sideUpdateBadge");
  const label = $("sideUpdateLabel");
  if (!btn) return;
  const hasNew = Boolean(info && info.has_update);
  btn.classList.toggle("has-update", hasNew);
  if (badge) {
    badge.hidden = !hasNew;
    if (hasNew) badge.textContent = `v${info.latest_version}`;
  }
  if (label) label.textContent = hasNew ? "发现新版本" : "检查更新";
}

async function runUpdateCheck(manual = false) {
  const btn = $("sideUpdateBtn");
  const label = $("sideUpdateLabel");
  if (!btn) return;
  if (manual) {
    btn.disabled = true;
    if (label) label.textContent = "检查中…";
  }
  try {
    const info = await api(`/system/update-check${manual ? "?force=1" : ""}`);
    applyUpdateButtonState(info);
    if (!manual) return;
    if (info?.error) {
      toast(info.error, true);
      return;
    }
    if (info?.has_update) {
      const notesHtml = info.notes
        ? `<div style="margin-top:8px;padding:8px 10px;border-radius:8px;background:var(--panel-2);font-size:12px;white-space:pre-wrap;max-height:160px;overflow:auto">${esc(info.notes)}</div>`
        : "";
      const ok = await askConfirm({
        title: `发现新版本 v${info.latest_version}`,
        text: `当前版本：<b>v${esc(info.current_version)}</b> → 最新版本：<b>v${esc(info.latest_version)}</b>${notesHtml}`,
        okText: "前往下载更新",
      });
      if (ok) {
        window.open(info.download_url || info.release_url, "_blank", "noopener");
      }
    } else {
      toast(`当前已是最新版本（v${info?.current_version || ""}）`);
    }
  } catch (err) {
    if (manual) toast(err.message || "检查更新失败", true);
  } finally {
    if (manual) {
      btn.disabled = false;
      applyUpdateButtonState(latestUpdateInfo);
    }
  }
}

$("sideUpdateBtn")?.addEventListener("click", () => runUpdateCheck(true));
setTimeout(() => runUpdateCheck(false), 2500);

