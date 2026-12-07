/* ---------------- 表格列 ---------------- */
function theadHtml() {
  const c = state.columns;
  const sortBtn = (key, label, width = 210) => {
    const active = state.sort === key;
    const order = state.order === "desc" ? "descending" : "ascending";
    return `<th class="sortable ${active ? "sorted" : ""}" data-sort="${key}" aria-sort="${active ? order : "none"}" style="--column-width:${width}px">
      <button type="button" class="column-sort">${label}
        ${active ? `<span class="sort" aria-hidden="true"><i class="${state.order === "desc" ? "down" : ""}"></i></span>` : ""}
      </button></th>`;
  };
  return `
    <th style="--column-width:36px"><input type="checkbox" id="selectAll" aria-label="全选"></th>
    ${sortBtn("name", "窗口名称", 355)}
    ${c.sequence ? '<th style="--column-width:42px">序号</th>' : ""}
    ${c.group ? `<th style="--column-width:98px">所属模块</th>` : ""}
    ${c.proxy ? `<th style="--column-width:168px">代理 IP</th>` : ""}
    ${c.remark ? `<th style="--column-width:120px">备注</th>` : ""}
    ${c.created ? sortBtn("created_at", "创建时间", 110) : ""}
    ${c.config ? '<th style="--column-width:190px">配置</th>' : ""}
    ${c.browser_version ? '<th style="--column-width:130px" title="上次成功启动的浏览器内核版本">上次启动版本</th>' : ""}
    ${c.last_opened ? sortBtn("last_opened", "最近打开时间", 128) : ""}
    <th class="col-actions" style="--column-width:176px">操作</th>`;
}

/* ---------------- 列表逻辑 ---------------- */
function filtered() {
  const q = state.q.trim().toLowerCase();
  let list = state.profiles;

  if (state.tab === "running") list = list.filter((p) => p.status === "running");
  else if (state.tab === "stopped") list = list.filter((p) => p.status !== "running");
  else if (state.tab === "crashed") list = list.filter((p) => p.status === "crashed" || p.status === "proxy_failed");
  else if (state.tab === "unopened") list = list.filter((p) => !p.last_opened_at);

  if (state.groupId === "__none__") list = list.filter((p) => !p.group);
  else if (state.groupId) list = list.filter((p) => p.group?.id === state.groupId);
  if (state.moduleKey === "__none__") list = list.filter((p) => profileModulesOf(p).length === 0);
  else if (state.moduleKey) list = list.filter((p) => profileModulesOf(p).includes(state.moduleKey));

  if (state.tag) list = list.filter((p) => (p.tags || []).includes(state.tag));

  if (q) {
    const match = (p) => {
      const values = {
        name: p.name,
        remark: p.remark,
        proxy: p.proxy?.exit_ip || "",
        group: moduleLabelsText(p),
      };
      const pool = state.field === "all" ? Object.values(values) : [values[state.field] || ""];
      const matches = (v) => {
        const text = String(v).toLowerCase();
        if (state.op === "equals") return text === q;
        return text.includes(q);
      };
      return state.op === "not_contains" ? !pool.some(matches) : pool.some(matches);
    };
    list = list.filter(match);
  }

  const dir = state.order === "asc" ? 1 : -1;
  const key = {
    sequence: (p) => profileSeq(p.id),
    name: (p) => p.name,
    created_at: (p) => p.created_at,
    last_opened: (p) => p.last_opened_at || "",
    open_count: (p) => p.open_count || 0,
  }[state.sort];
  if (key) {
    list = [...list].sort((a, b) => {
      const av = key(a), bv = key(b);
      if (av === bv) return 0;
      if (state.sort === "last_opened" && (!av || !bv)) return av ? -1 : 1;
      return av > bv ? dir : -dir;
    });
  }
  return list;
}

function statusHtml(p) {
  if (p.status !== "running" && p.hibernated_at) {
    const tabCnt = Array.isArray(p.hibernated_tabs) ? p.hibernated_tabs.length : 0;
    const label = tabCnt > 0 ? `已休眠 · ${tabCnt}页` : "已休眠";
    return `<span class="status" title="已保存标签页与 Cookie 并释放内存，点击打开自动恢复"><span class="dot-s s-ready" aria-hidden="true"></span>${esc(label)}</span>`;
  }
  const unopened = p.status === "ready" && !p.last_opened_at && !p.open_count;
  const st = unopened ? ["未打开", "s-ready"] : STATUS[p.status] || [p.status, "s-ready"];
  const pinSuffix = p.pinned_resident ? " · 常驻" : "";
  return `<span class="status"><span class="dot-s ${st[1]}" aria-hidden="true"></span>${esc(st[0] + pinSuffix)}</span>`;
}

function engineName() {
  return "Moltskin Chromium";
}

function fontsLabel(p) {
  return p.local_fonts === "restricted" ? "禁止枚举" : "站点授权";
}

const chromiumProfileFields = [
  {control: "BrowserLanguage", key: "browser_language", options: "browser_languages", fallback: "浏览器默认"},
  {control: "BrowserTimezone", key: "browser_timezone", options: "browser_timezones", fallback: "跟随系统"},
  {control: "BrowserWindowSize", key: "browser_window_size", options: "browser_window_sizes", fallback: "浏览器默认"},
  {control: "ChromiumScreen", key: "chromium_screen", options: "chromium_screen_presets", fallback: "跟随系统"},
  {control: "ChromiumPlatform", key: "chromium_platform", options: "chromium_platform_presets", fallback: "跟随系统"},
  {control: "ChromiumWebgl", key: "chromium_webgl", options: "chromium_webgl_presets", fallback: "跟随系统", label: webglLabel},
];
const chromiumPrivacyFields = [
  { key: "hardware_reporting", control: "HardwareReporting", hint: "HardwareReportingHint", restricted: "limited",
    description: "限制后，网页最多读到 4 个逻辑处理器和 4 GiB 近似设备内存。低于上限时沿用原读数。" },
  { key: "canvas_readback", control: "CanvasReadback", hint: "CanvasHint", restricted: "blocked",
    description: "限制后，网页无法读取 2D 画布像素，部分图片编辑和画布导出功能可能无法使用。" },
  { key: "webgl_debug_info", control: "WebglDebugInfo", hint: "WebglHint", restricted: "blocked",
    description: "限制网页通过 WebGL 调试扩展读取显卡厂商和型号。3D 绘图仍可使用。" },
];
const chromiumResourceFields = [
  {control: "HardwareConcurrency", key: "chromium_hardware_concurrency", options: "chromium_hardware_concurrency_values", unit: "核"},
  {control: "DeviceMemory", key: "chromium_device_memory", options: "chromium_device_memory_values", unit: "GiB"},
  {control: "RendererLimit", key: "chromium_renderer_limit", options: "chromium_renderer_limits", unit: "个进程"},
  {control: "HeapLimit", key: "chromium_js_heap_mb", options: "chromium_js_heap_limits", unit: "MiB"},
];
const regionNames = {
  "zh-CN": "简体中文", "en-US": "英语（美国）", "en-GB": "英语（英国）", "ja-JP": "日语",
  "de-DE": "德语", "fr-FR": "法语", "Asia/Shanghai": "上海", "Asia/Singapore": "新加坡",
  "Asia/Tokyo": "东京", "Asia/Seoul": "首尔", "Asia/Hong_Kong": "香港", "Asia/Taipei": "台北",
  "Europe/London": "伦敦", "Europe/Berlin": "柏林", "Europe/Paris": "巴黎", "Europe/Moscow": "莫斯科",
  "America/New_York": "纽约", "America/Chicago": "芝加哥", "America/Los_Angeles": "洛杉矶",
  "America/Toronto": "多伦多", "America/Sao_Paulo": "圣保罗", "Australia/Sydney": "悉尼",
};
function regionLabel(value) {
  if (/^\d+x\d+$/.test(value)) return value.replace("x", " × ");
  if (/^\d+x\d+x\d+@[\d.]+$/.test(value)) {
    const [geometry, scale] = value.split("@");
    return geometry.split("x").join(" × ") + " · " + scale + "x";
  }
  if (/^(windows|macos|linux):/.test(value)) {
    const [os, version, arch] = value.split(":");
    const name = {windows: "Windows", macos: "macOS", linux: "Linux"}[os] || os;
    return `${name} ${version} · ${arch}`;
  }
  return regionNames[value] ? regionNames[value] + " · " + value : value;
}
function webglLabel(value) {
  return value ? value.split("|")[0] : "";
}
function chromiumConfigSummary(p) {
  return [p.browser_language, p.browser_timezone, p.browser_window_size && regionLabel(p.browser_window_size),
    p.chromium_screen && regionLabel(p.chromium_screen), p.chromium_platform && regionLabel(p.chromium_platform),
    p.chromium_webgl && webglLabel(p.chromium_webgl), p.chromium_canvas_noise && "像素噪声",
    p.chromium_audio_noise && "音频噪声"]
    .filter(Boolean).join(" · ") || "浏览器默认";
}

function presetScreenSize(preview) {
  const size = preview?.screen;
  return typeof size === "string" && /^[1-9]\d*[x×][1-9]\d*$/.test(size) ? size : null;
}

function lastOpenedHtml(value) {
  if (!value) return '<span class="dim">从未打开</span>';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  const seconds = String(date.getSeconds()).padStart(2, "0");
  return `<time class="last-opened" datetime="${esc(value)}" title="${esc(date.toLocaleString("zh-CN"))}">${fmtTime(value)}:${seconds}</time>`;
}

function lastBrowserVersion(p) {
  return p.browser_version || (p.open_count ? "暂无版本记录" : "尚未启动");
}

function rowHtml(p, index) {
  const proxy = proxyLabel(p);
  const c = state.columns;
  const cfg = [p.chromium_version ? "Chromium " + p.chromium_version : "Chromium", chromiumConfigSummary(p),
    "字体" + fontsLabel(p), p.media_capture === "blocked" && "音视频采集已阻止",
    p.geolocation === "blocked" ? "位置已阻止" : p.geolocation === "auto" ? "代理定位拟真" : p.geolocation === "custom" ? "自定义定位" : null,
    p.webrtc_policy === "proxy" ? "WebRTC 代理保护" : p.webrtc_policy === "disabled" ? "禁用非代理UDP" : null,
    p.canvas_readback === "blocked" && "Canvas 读取受限", p.webgl_debug_info === "blocked" && "WebGL 显卡信息受限",
    p.chromium_hardware_concurrency && p.chromium_hardware_concurrency + " 核",
    p.chromium_device_memory && p.chromium_device_memory + " GiB",
    p.hardware_reporting === "limited" && "硬件读数受限", p.chromium_mute_audio && "静音", p.chromium_renderer_limit && p.chromium_renderer_limit + " 个渲染进程"].filter(Boolean).join(" · ");
  return `<tr class="${state.selected.has(p.id) ? "selected" : ""}" data-profile-id="${p.id}" draggable="true">
    <td><input type="checkbox" data-select="${p.id}" ${state.selected.has(p.id) ? "checked" : ""} aria-label="选择 ${esc(p.name)}"></td>
    <td class="profile-identity">
      <div class="cell-name">
        <div class="cell-name-top">
          <button type="button" class="txt" data-action="detail" data-id="${p.id}" aria-haspopup="dialog" title="${esc(p.name)}">${esc(p.name)}</button>
          ${agentControlBadge(p)}
        </div>
        <span class="profile-meta">${statusHtml(p)}<span class="profile-engine" title="${esc(cfg)}" translate="no">Chromium</span>${socialRowBadges(p)}</span>
      </div>
    </td>
    ${c.sequence ? `<td class="dim seq-cell" title="上下拖动可调整序号"><span class="row-drag-handle" aria-hidden="true">⋮⋮</span><span>${profileSeq(p.id)}</span></td>` : ""}
    ${c.group ? `<td>
      <div class="group-cell" data-action="quick-module" data-id="${p.id}" title="点击设置所属模块（支持多选）">
        <div class="module-pills-wrap">${profileModulesOf(p).length
          ? profileModulesOf(p).map((k) => `<span class="group-cell-pill assigned">${icon("folder")}<span class="ellipsis">${esc(moduleLabel(k))}</span></span>`).join("")
          : `<span class="group-cell-pill"><span class="ellipsis">未选择</span></span>`}</div>
        <button type="button" class="group-edit-btn" data-action="quick-module" data-id="${p.id}" aria-label="修改所属模块" title="修改所属模块">${icon("edit")}</button>
      </div>
    </td>` : ""}
    ${c.proxy ? `<td>
      <div class="ip-cell">
        ${proxy.badgeHtml || `<span class="badge">${proxy.flag || icon("globe")}</span>`}
        <div class="stack">
          <span class="addr">${esc(proxy.text)}</span>
          ${proxy.geo ? `<span class="geo">${esc(proxy.geo)}</span>` : ""}
        </div>
        <button type="button" class="ip-edit-btn" data-action="quick-proxy" data-id="${p.id}" data-seq="${profileSeq(p.id)}" aria-label="修改代理" title="修改代理">${icon("edit")}</button>
      </div>
    </td>` : ""}
    ${c.remark ? `<td class="muted ellipsis" title="${esc(p.remark || "")}">${esc(p.remark || "—")}</td>` : ""}
    ${c.created ? `<td class="muted nowrap">${esc(fmtTime(p.created_at))}</td>` : ""}
    ${c.config ? `<td>
      <div class="cfg">
        ${icon("finger")}
        <div class="stack">
          <span title="${esc(cfg)}" style="font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(cfg)}</span>
          <span class="sub">打开 ${p.open_count || 0} 次</span>
        </div>
      </div>
    </td>` : ""}
    ${c.browser_version ? `<td class="muted nowrap">${esc(lastBrowserVersion(p))}</td>` : ""}
    ${c.last_opened ? `<td class="muted nowrap">${lastOpenedHtml(p.last_opened_at)}</td>` : ""}
    <td class="col-actions">
      <div class="action-cell">
        ${openBtn(p)}
        <button class="icon-btn" data-menu="${p.id}" aria-label="更多操作">${icon("more")}</button>
      </div>
    </td>
  </tr>`;
}

function openBtn(p) {
  const running = p.status === "running";
  const busy = state.busy.has(p.id);
  const liveBtn = running && !busy
    ? `<button type="button" class="live-btn" data-action="live-view" data-id="${p.id}" title="在 Moltskin 内嵌视口实时查看并操控（可点击、输入、扫码）"><svg class="i" aria-hidden="true"><use href="#i-window"/></svg>内嵌操控</button>`
    : "";
  return `${liveBtn}<button class="open-btn ${running ? "stop" : ""}" data-action="${running ? "stop" : "start"}" data-id="${p.id}" ${busy ? 'disabled aria-label="正在处理"' : ""}>
    ${busy ? '<span class="spinner"></span>' : (running ? "关闭" : "打开")}
  </button>`;
}

function cardHtml(p) {
  const proxy = proxyLabel(p);
  return `<article class="env-card ${state.selected.has(p.id) ? "selected" : ""}">
    <div class="env-card-head">
      <input type="checkbox" data-select="${p.id}" ${state.selected.has(p.id) ? "checked" : ""} aria-label="选择 ${esc(p.name)}">
      <div class="grow">
        <button type="button" class="env-card-name" data-action="detail" data-id="${p.id}" aria-haspopup="dialog">${esc(p.name)}</button>
        <div class="env-card-sub">${engineName(p)} · <button type="button" class="card-group-link" data-action="quick-module" data-id="${p.id}" title="点击设置所属模块">${esc(moduleLabelsText(p))}</button>${(parseProfilePlatforms(p).length > 0 || p.account_username) && !p.has_account_password ? ` · <button type="button" class="cred-pending-pill" data-action="edit-credentials" data-id="${p.id}" title="点击填写该窗口的账号与密码">账号密码待输入中</button>` : ""}</div>
      </div>
      ${statusHtml(p)}
    </div>
    <div class="env-card-meta">
      <div><span class="k">代理</span><span class="v mono">${esc(proxy.text)}${proxy.geo ? ` · ${esc(proxy.geo)}` : ""}</span></div>
      <div><span class="k">指纹设置</span><span class="v">${esc(chromiumConfigSummary(p))}</span></div>
      <div><span class="k">打开次数</span><span class="v">${p.open_count || 0} 次</span></div>
      <div><span class="k">上次版本</span><span class="v">${esc(lastBrowserVersion(p))}</span></div>
      <div><span class="k">最近打开</span><span class="v">${lastOpenedHtml(p.last_opened_at)}</span></div>
    </div>
    ${(p.tags || []).length ? `<div class="env-card-tags">${p.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div>` : ""}
    <div class="env-card-foot">
      ${openBtn(p)}
      <button class="icon-btn" data-menu="${p.id}" aria-label="更多操作">${icon("more")}</button>
    </div>
  </article>`;
}

function renderList() {
  const list = filtered();
  const totalPages = Math.max(1, Math.ceil(list.length / state.pageSize));
  if (state.pageNo > totalPages) state.pageNo = totalPages;
  const start = (state.pageNo - 1) * state.pageSize;
  const pageItems = list.slice(start, start + state.pageSize);

  const focused = document.activeElement;
  const focusedSort = focused.closest("th[data-sort]")?.dataset.sort;
  let rowControl;
  if (focused.closest("#rows, #cards")) {
    const { id, action, menu, select } = focused.dataset;
    if (id && action) rowControl = `[data-action="${CSS.escape(action)}"][data-id="${CSS.escape(id)}"]`;
    else if (menu) rowControl = `[data-menu="${CSS.escape(menu)}"]`;
    else if (select) rowControl = `[data-select="${CSS.escape(select)}"]`;
  }
  $("theadRow").innerHTML = theadHtml();
  if (focusedSort) $("theadRow").querySelector(`[data-sort="${focusedSort}"] button`)?.focus({ preventScroll: true });
  $("rows").innerHTML = pageItems.map(rowHtml).join("");
  $("cards").innerHTML = pageItems.map(cardHtml).join("");

  const tableMode = state.view === "table";
  $("profileTable").style.display = tableMode ? "" : "none";
  $("cards").style.display = tableMode ? "none" : "";
  if (rowControl) {
    const replacement = $(tableMode ? "rows" : "cards").querySelector(rowControl);
    (replacement && !replacement.disabled ? replacement : $("searchInput")).focus({ preventScroll: true });
  } else if (focused.id === "selectAll") {
    $("selectAll")?.focus({ preventScroll: true });
  }
  const empty = Boolean(state.stats) && !state.loading && list.length === 0;
  $("empty").hidden = !empty;
  if (empty) {
    const filteredOut = state.profiles.length > 0;
    const activeGrp = (filteredOut && state.groupId && state.groupId !== "__none__" && !state.search.trim() && !state.tag)
      ? (state.groups || []).find((g) => g.id === state.groupId)
      : null;
    if (activeGrp) {
      $("windowEmptyTitle").textContent = `分组「${activeGrp.name}」还没有移入窗口`;
      $("windowEmptyHint").textContent = "点击下方按钮将现有浏览器窗口勾选归入此分组，或查看全部环境。";
    } else {
      $("windowEmptyTitle").textContent = filteredOut ? "没有匹配的环境" : "还没有浏览器环境";
      $("windowEmptyHint").textContent = filteredOut
        ? "试试其他关键词，或清除当前筛选条件。" : "为第一个 Moltskin Chromium 环境命名，或一键生成自洽指纹画像。";
    }
    $("windowEmptyCreate").hidden = filteredOut;
    $("windowEmptyImport").hidden = filteredOut;
    if ($("windowEmptyAssignGroup")) {
      $("windowEmptyAssignGroup").hidden = !activeGrp;
      $("windowEmptyAssignGroup").dataset.groupId = activeGrp ? activeGrp.id : "";
    }
    $("windowEmptyReset").hidden = !filteredOut;
  }

  $("listTotal").textContent = state.loading ? "正在加载…" : `共 ${list.length} 条`;
  $("pager").innerHTML = pagerHtml(state.pageNo, totalPages, "data-page");

  const selectedHere = pageItems.filter((p) => state.selected.has(p.id)).length;
  $("mobileSelectLabel").hidden = tableMode || !pageItems.length;
  for (const selectAll of [$("selectAll"), $("mobileSelectAll")]) {
    selectAll.checked = selectedHere > 0 && selectedHere === pageItems.length;
    selectAll.indeterminate = selectedHere > 0 && selectedHere < pageItems.length;
  }
  $("batchBar").hidden = state.selected.size === 0;
  $("selCount").textContent = state.selected.size;
  renderFilterBar();
  renderQuota();
}

function pagerHtml(current, total, attr, pageSize = state.pageSize) {
  const pages = [];
  const push = (n) => pages.push(`<button ${attr}="${n}" class="${n === current ? "active" : ""}" aria-label="第 ${n} 页" ${n === current ? 'aria-current="page"' : ""}>${n}</button>`);
  if (total <= 7) {
    for (let i = 1; i <= total; i++) push(i);
  } else {
    push(1);
    if (current > 3) pages.push('<button disabled>…</button>');
    for (let i = Math.max(2, current - 1); i <= Math.min(total - 1, current + 1); i++) push(i);
    if (current < total - 2) pages.push('<button disabled>…</button>');
    push(total);
  }
  return `<button ${attr}="${Math.max(1, current - 1)}" ${current === 1 ? "disabled" : ""} aria-label="上一页">${icon("left")}</button>
    ${pages.join("")}
    <button ${attr}="${Math.min(total, current + 1)}" ${current === total ? "disabled" : ""} aria-label="下一页">${icon("right")}</button>
    <span class="jump">前往<input aria-label="跳转到页码" inputmode="numeric" type="number" min="1" max="${total}" value="${current}" data-jump="${attr}">页</span>
    <select class="select page-size" aria-label="每页显示条数" data-pagesize="${attr}">${[10, 20, 50, 100].map((n) =>
      `<option value="${n}" ${n === pageSize ? "selected" : ""}>${n} 条/页</option>`).join("")}</select>`;
}

function renderQuota() {
  const s = state.stats;
  if (!s) return;
  const pxList = state.proxies || [];
  const pxTotal = pxList.length || s.proxies_total || 0;
  const pxAvail = pxList.filter((x) => x.status === "available").length || pxTotal;
  const latencies = pxList.map((x) => Number(x.latency_ms)).filter((n) => n > 0);
  const avgMs = latencies.length ? Math.round(latencies.reduce((a, b) => a + b, 0) / latencies.length) : 0;
  const countries = new Set(pxList.map((x) => x.country).filter(Boolean)).size;
  const runCnt = Number(s.profiles_running) || 0;
  const maxConc = Math.max(1, Number(s.max_concurrent ?? 10));
  const profCap = Number(s.profile_limit ?? 200);
  const profUsed = Number(s.profiles_total) || 0;
  const profPct = profCap > 0 ? Math.min(100, (profUsed / profCap) * 100) : 0;
  const dayCap = Number(s.daily_open_limit ?? 20000);
  const dayUsed = Number(s.today_opened) || 0;
  const dayPct = dayCap > 0 ? Math.min(100, (dayUsed / dayCap) * 100) : 0;

  const slotCount = 10;
  const activeSlots = Math.min(slotCount, Math.round((runCnt / maxConc) * slotCount));
  const slotsHtml = Array.from({ length: slotCount }, (_, i) => `<i class="${i < activeSlots ? "on" : ""}"></i>`).join("");
  const directMeta = state.directIp?.country
    ? `${flagOf(state.directIp.country)} 系统网络(${state.directIp.country})`
    : "系统网络";
  const proxyMeta = pxTotal > 0
    ? [countries ? `${countries} 国出口` : "", avgMs ? `${avgMs}ms` : ""].filter(Boolean).join(" · ") || `${pxTotal} 节点`
    : directMeta;
  const pxPct = pxTotal > 0 ? Math.min(100, (pxAvail / pxTotal) * 100) : 0;

  $("quota").innerHTML = `
    <div class="quota-card">
      <div class="quota-top"><span class="quota-label">环境配额</span><a class="quota-gear" href="#/settings" title="调整上限" aria-label="调整上限">${icon("gear")}</a></div>
      <div class="quota-main"><div class="quota-value"><strong>${profUsed.toLocaleString("zh-CN")}</strong><span class="quota-limit">/ ${profCap <= 0 ? "不限" : profCap.toLocaleString("zh-CN")}</span></div><span class="quota-meta">余量 ${Math.max(0, profCap - profUsed)}</span></div>
      <div class="quota-track" aria-hidden="true"><span style="width:${Math.max(profUsed > 0 ? 4 : 0, profPct).toFixed(1)}%"></span></div>
    </div>
    <div class="quota-card">
      <div class="quota-top"><span class="quota-label">并发实例</span><span class="quota-meta">${Math.round((runCnt / maxConc) * 100)}% 负载</span></div>
      <div class="quota-main"><div class="quota-value"><strong>${runCnt.toLocaleString("zh-CN")}</strong><span class="quota-limit">/ ${maxConc.toLocaleString("zh-CN")}</span></div><span class="quota-meta">独立进程</span></div>
      <div class="quota-slots" aria-hidden="true">${slotsHtml}</div>
    </div>
    <div class="quota-card">
      <div class="quota-top"><span class="quota-label">代理通道</span><span class="quota-meta">${esc(proxyMeta)}</span></div>
      <div class="quota-main"><div class="quota-value"><strong>${pxAvail.toLocaleString("zh-CN")}</strong><span class="quota-limit">/ ${pxTotal.toLocaleString("zh-CN")} 可用</span></div></div>
      <div class="quota-track" aria-hidden="true"><span style="width:${pxPct.toFixed(1)}%"></span></div>
    </div>
    <div class="quota-card">
      <div class="quota-top"><span class="quota-label">今日启动</span><span class="quota-meta">${dayCap > 0 ? (dayPct < 1 && dayUsed > 0 ? "< 1%" : Math.round(dayPct) + "%") : "不限"}</span></div>
      <div class="quota-main"><div class="quota-value"><strong>${dayUsed.toLocaleString("zh-CN")}</strong><span class="quota-limit">/ ${dayCap <= 0 ? "不限" : dayCap.toLocaleString("zh-CN")}</span></div></div>
      <div class="quota-track" aria-hidden="true"><span style="width:${Math.max(dayUsed > 0 ? 3 : 0, dayPct).toFixed(1)}%"></span></div>
    </div>`;
  setNavBadge("navWindows", s.profiles_total);
  setNavBadge("navProxies", pxTotal);
  $("tabAll").textContent = state.profiles.length;
  $("tabRunning").textContent = state.profiles.filter((p) => p.status === "running").length;
  $("tabStopped").textContent = state.profiles.filter((p) => p.status !== "running").length;
  $("tabCrashed").textContent = state.profiles.filter((p) => p.status === "crashed" || p.status === "proxy_failed").length;
  $("tabUnopened").textContent = state.profiles.filter((p) => !p.last_opened_at).length;
}

function renderFilterBar() {
  const chips = [];
  if (state.moduleKey) {
    const name = state.moduleKey === "__none__" ? "未选择" : moduleLabel(state.moduleKey);
    chips.push(`<span class="chip">所属模块：${esc(name)}<button data-clear="module" aria-label="清除所属模块筛选">${icon("x")}</button></span>`);
  }
  if (state.groupId) {
    const name = state.groupId === "__none__" ? "未分组" : (state.groups.find((g) => g.id === state.groupId)?.name || "分组");
    chips.push(`<span class="chip">分组：${esc(name)}<button data-clear="group" aria-label="清除分组筛选">${icon("x")}</button></span>`);
  }
  if (state.tag) {
    chips.push(`<span class="chip">标签：${esc(state.tag)}<button data-clear="tag" aria-label="清除标签筛选">${icon("x")}</button></span>`);
  }
  if (state.q) {
    chips.push(`<span class="chip">${state.op === "not_contains" ? "排除" : "关键词"}：${esc(state.q)}<button data-clear="q" aria-label="清除关键词">${icon("x")}</button></span>`);
  }
  $("filterChips").innerHTML = chips.length
    ? chips.join("") + `<button class="btn small ghost" data-clear="all">清除全部</button>`
    : "";
}

function setTab(tab) {
  state.tab = tab;
  state.pageNo = 1;
  document.querySelectorAll("#tabs button").forEach((button) => {
    const active = button.dataset.tab === tab;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  renderList();
}

$("tabs").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-tab]");
  if (btn) setTab(btn.dataset.tab);
});
$("windowEmptyReset").onclick = () => {
  state.groupId = "";
  state.moduleKey = "";
  state.tag = "";
  state.q = "";
  $("searchInput").value = "";
  setTab("all");
};
$("filterChips").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-clear]");
  if (!btn) return;
  const what = btn.dataset.clear;
  if (what === "group" || what === "all") state.groupId = "";
  if (what === "module" || what === "all") state.moduleKey = "";
  if (what === "tag" || what === "all") state.tag = "";
  if (what === "q" || what === "all") { state.q = ""; $("searchInput").value = ""; }
  state.pageNo = 1;
  renderList();
});

let searchTimer;
$("searchInput").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    state.q = e.target.value;
    state.pageNo = 1;
    renderList();
  }, 160);
});
$("searchField").addEventListener("change", (e) => { state.field = e.target.value; state.pageNo = 1; renderList(); });
$("searchOp").addEventListener("change", (e) => { state.op = e.target.value; state.pageNo = 1; renderList(); });

$("mobileFilterBtn").onclick = (e) => {
  const expanded = $("filterBar").classList.toggle("filters-expanded");
  e.currentTarget.setAttribute("aria-expanded", String(expanded));
};
$("viewTable").onclick = () => setView("table", true);
$("viewGrid").onclick = () => setView("grid", true);
function setView(view, remember = false) {
  state.view = view;
  if (remember) localStorage.setItem(viewPreferenceKey(), view);
  $("viewTable").classList.toggle("active", view === "table");
  $("viewGrid").classList.toggle("active", view === "grid");
  $("viewTable").setAttribute("aria-pressed", view === "table");
  $("viewGrid").setAttribute("aria-pressed", view === "grid");
  $("columnsBtn").disabled = view === "grid";
  renderList();
}

$("columnsBtn").onclick = (e) => {
  const html = `<div class="pop-title">显示的列</div>` + COLUMNS.map((c) =>
    `<label class="opt"><input type="checkbox" data-col="${c.key}" ${state.columns[c.key] ? "checked" : ""}>${c.label}</label>`).join("");
  openPop(e.currentTarget, html, { align: "right" });
};

$("groupFilterBtn").onclick = (e) => {
  const count = (key) => state.profiles.filter((p) => (key === "__none__" ? profileModulesOf(p).length === 0 : profileModulesOf(p).includes(key))).length;
  const items = [
    `<button data-module-pick="">全部模块</button>`,
    '<div class="sep"></div>',
    ...MODULES.map((m) => `<button data-module-pick="${m.key}">
      <span style="flex:1">${esc(m.label)}</span><span class="dim">${count(m.key)}</span></button>`),
    `<button data-module-pick="__none__"><span style="flex:1">未选择</span><span class="dim">${count("__none__")}</span></button>`,
  ];
  openPop(e.currentTarget, `<div class="scroll-list">${items.join("")}</div>`, { align: "right" });
};

if ($("tagFilterBtn")) $("tagFilterBtn").onclick = (e) => {
  const items = [
    `<button data-tag-pick="">全部标签</button>`,
    state.tags.length ? '<div class="sep"></div>' : "",
    ...state.tags.map((t) => `<button data-tag-pick="${esc(t.tag)}">
      <span style="flex:1">${esc(t.tag)}</span><span class="dim">${t.count}</span></button>`),
  ];
  openPop(e.currentTarget, `<div class="scroll-list">${items.join("")}</div>`, { align: "right" });
};

pop.addEventListener("click", async (e) => {
  const m = e.target.closest("[data-module-pick]");
  const t = e.target.closest("[data-tag-pick]");
  if (m) {
    state.moduleKey = m.dataset.modulePick;
    state.pageNo = 1;
    closePop();
    renderList();
  }
  if (t) {
    state.tag = t.dataset.tagPick;
    state.pageNo = 1;
    closePop();
    renderList();
  }
});
pop.addEventListener("change", (e) => {
  const box = e.target.closest("[data-col]");
  if (!box) return;
  state.columns[box.dataset.col] = box.checked ? 1 : 0;
  localStorage.setItem("moltskin.columns.v2", JSON.stringify(state.columns));
  renderList();
});

$("pager").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-page]");
  if (!btn || btn.disabled) return;
  state.pageNo = Number(btn.dataset.page);
  renderList();
});
$("pager").addEventListener("change", (e) => {
  const size = e.target.closest("[data-pagesize]");
  if (size) { state.pageSize = Number(size.value); state.pageNo = 1; renderList(); }
  const jump = e.target.closest("[data-jump]");
  if (jump) {
    const list = filtered();
    const total = Math.max(1, Math.ceil(list.length / state.pageSize));
    state.pageNo = Math.min(total, Math.max(1, Number(jump.value) || 1));
    renderList();
  }
});
$("logPager").addEventListener("change", (e) => {
  const size = e.target.closest("[data-pagesize]");
  if (size) { state.logs.pageSize = Number(size.value); state.logs.page = 1; loadLogs(); }
  const jump = e.target.closest("[data-jump]");
  if (jump) {
    const total = Math.max(1, Math.ceil(state.logs.total / state.logs.pageSize));
    state.logs.page = Math.min(total, Math.max(1, Number(jump.value) || 1));
    loadLogs();
  }
});

/* 表头排序 */
$("profileTable").addEventListener("click", (e) => {
  const th = e.target.closest("th[data-sort]");
  if (!th) return;
  const key = th.dataset.sort;
  if (state.sort === key) state.order = state.order === "desc" ? "asc" : "desc";
  else { state.sort = key; state.order = key === "name" ? "asc" : "desc"; }
  state.pageNo = 1;
  renderList();
});

/* 选择 */
function onSelectChange(e) {
  const el = e.target.closest("[data-select]");
  if (!el) return;
  if (el.checked) state.selected.add(el.dataset.select);
  else state.selected.delete(el.dataset.select);
  renderList();
}
$("rows").addEventListener("change", onSelectChange);
$("cards").addEventListener("change", onSelectChange);
function selectPage(e) {
  const list = filtered();
  const start = (state.pageNo - 1) * state.pageSize;
  const pageItems = list.slice(start, start + state.pageSize);
  pageItems.forEach((p) => e.target.checked ? state.selected.add(p.id) : state.selected.delete(p.id));
  renderList();
}
$("mobileSelectAll").addEventListener("change", selectPage);
$("profileTable").addEventListener("change", (e) => {
  if (e.target.id === "selectAll") selectPage(e);
});

/* 行内操作 */
async function handleProfileAction(e) {
  const el = e.target.closest("[data-action]");
  const menuBtn = e.target.closest("[data-menu]");
  if (menuBtn) {
    openRowMenu(menuBtn, menuBtn.dataset.menu);
    return;
  }
  if (!el) return;
  const { action, id } = el.dataset;
  if (action === "detail") return openDetail(id);
  if (action === "quick-module") return openModulePicker([id]);
  if (action === "quick-group") return openQuickGroupModal([id]);
  if (action === "quick-proxy") return openQuickProxyModal(id, el.dataset.seq);
  if (action === "quick-tags") return openQuickTagsModal(id);
  if (action === "edit-credentials") {
    await openProfileModal(id, { section: "profileSocial", credPlatform: el.dataset.credPlat || "" });
    setTimeout(() => ($("fAccountUser")?.value ? $("fAccountPass") : $("fAccountUser"))?.focus(), 60);
    return;
  }
  if (action === "copy-totp") return copyProfileTotp(id);
  if (action === "autofill") return autofillProfileLogin(id);
  if (action === "start") return startProfile(id);
  if (action === "stop") return stopProfile(id);
  if (action === "live-view") return dockWindowInRightMonitor(id, { expandDock: true });
  if (action === "create") return openProfileModal();
  if (action === "export") return exportProfiles();
  if (action === "import") return $("importFile").click();
}
$("rows").addEventListener("click", handleProfileAction);
$("cards").addEventListener("click", handleProfileAction);

/* 页面头部 / 空状态的动作 */
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-action]");
  if (!el) return;
  const action = el.dataset.action;
  if (action === "create") openProfileModal();
  else if (action === "export") exportProfiles();
  else if (action === "import") $("importFile").click();
});

function openRowMenu(anchor, id) {
  const p = state.profiles.find((x) => x.id === id);
  if (!p) return;
  const running = p.status === "running";
  const hasCreds = Boolean(p.account_username || p.has_account_password || p.has_totp);
  const html = `
    <button data-cmd="${running ? "stop" : "start"}" data-id="${id}" ${state.busy.has(id) ? "disabled" : ""}>${icon(running ? "stop" : "play")}${running ? "关闭窗口" : "打开窗口"}</button>
    ${running
      ? `<button data-cmd="live-view" data-id="${id}">${icon("expand")}内嵌实时操控（点击/输入/扫码）</button>`
      : `<button data-cmd="start-live" data-id="${id}" ${state.busy.has(id) ? "disabled" : ""}>${icon("expand")}后台静默打开并内嵌操控</button>`}
    <button data-cmd="detail" data-id="${id}">${icon("finger")}查看详情</button>
    ${hasCreds ? `<button data-cmd="autofill" data-id="${id}" ${running ? "" : "disabled"}>${icon("shield")}一键仿真填入账密/2FA</button>` : ""}
    ${p.has_totp ? `<button data-cmd="copy-totp" data-id="${id}">${icon("copy")}复制 2FA 动态码</button>` : ""}
    <button data-cmd="paste-human" data-id="${id}" ${running ? "" : "disabled"}>${icon("bolt")}仿真人工输入文本</button>
    <button data-cmd="warmup" data-id="${id}">${icon("cookie")}Cookie Robot 自动养号</button>
    ${running ? `<button data-cmd="hibernate" data-id="${id}">${icon("layers")}休眠省内存（保留标签页）</button>` : ""}
    <button data-cmd="toggle-pin-resident" data-id="${id}">${icon("pin")}${p.pinned_resident ? "取消常驻锁定" : "常驻锁定（豁免自动换出）"}</button>
    <div class="sep"></div>
    <button data-cmd="edit" data-id="${id}">${icon("edit")}编辑环境</button>
    <button data-cmd="quick-module" data-id="${id}">${icon("folder")}设置所属模块</button>
    <button data-cmd="quick-proxy" data-id="${id}" ${running ? "disabled" : ""}>${icon("globe")}修改代理</button>
    <button data-cmd="duplicate" data-id="${id}">${icon("copy")}复制环境</button>
    <button data-cmd="randomize-chromium" data-id="${id}" ${running ? "disabled" : ""}>${icon("shuffle")}重新生成自洽画像</button>
    <div class="sep"></div>
    <button data-cmd="trash" data-id="${id}">${icon("trash")}移入回收站</button>`;
  openPop(anchor, html, { align: "right" });
}
pop.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-cmd]");
  if (!btn) return;
  const { cmd, id } = btn.dataset;
  closePop();
  if (cmd === "start") return startProfile(id);
  if (cmd === "start-live") return startProfile(id, { background: true, openLive: true });
  if (cmd === "live-view") return openLiveViewport(id);
  if (cmd === "stop") return stopProfile(id);
  if (cmd === "detail") return openDetail(id);
  if (cmd === "edit") return openProfileModal(id);
  if (cmd === "quick-module") return openModulePicker([id]);
  if (cmd === "quick-group") return openQuickGroupModal([id]);
  if (cmd === "quick-tags") return openQuickTagsModal(id);
  if (cmd === "quick-proxy") return openQuickProxyModal(id);
  if (cmd === "autofill") return autofillProfileLogin(id);
  if (cmd === "copy-totp") return copyProfileTotp(id);
  if (cmd === "paste-human") return openPasteHumanModal(id);
  if (cmd === "warmup") return openWarmupModal([id]);
  if (cmd === "hibernate" && typeof window.hibernateWindowById === "function") return window.hibernateWindowById(id);
  if (cmd === "toggle-pin-resident" && typeof window.togglePinResidentById === "function") return window.togglePinResidentById(id);
  if (cmd === "duplicate") return duplicateProfile(id);
  if (cmd === "trash") return trashProfile(id);
  if (cmd === "randomize-chromium") {
    const ok = await askConfirm({
      title: "重新生成自洽指纹画像",
      text: "将为该 Chromium 环境重新生成一套自洽的平台、UA、显卡、屏幕、CPU/内存与噪声画像，Cookie 和登录态保持不变。",
      okText: "重新生成",
    });
    if (!ok) return;
    try {
      await api(`/profiles/${id}/randomize-chromium`, { method: "POST", body: JSON.stringify({ os_family: "auto" }) });
      toast("已重新生成自洽指纹画像");
      await refresh();
    } catch (err) { toast(err.message, true); }
    return;
  }
  if (cmd === "reset") {
    const ok = await askConfirm({
      title: "重置指纹",
      text: "将重新生成一份随机指纹，Cookie 和登录状态保持不变。<br><b>已登录的站点可能要求重新验证。</b>",
      okText: "重置",
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`/profiles/${id}/reset-fingerprint`, { method: "POST" });
      toast("指纹已重置");
      await refresh();
    } catch (err) { toast(err.message, true); }
  }
});

/* 批量 */
$("batchBar").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-batch]");
  if (!btn) return;
  await runBatch(btn.dataset.batch);
});

async function runBatch(action) {
  const ids = [...state.selected];
  if (!ids.length) return;
  if (action === "clear") { state.selected.clear(); renderList(); return; }
  if (action === "export") return exportProfiles(ids);
  if (action === "warmup") return openWarmupModal(ids);

  if (action === "launch" || action === "stop") {
    await runBatchJob(action, ids);
    return;
  }
  if (action === "move") {
    return openQuickGroupModal(ids, { fromBatch: true });
  }

  if (action === "trash") {
    const ok = await askConfirm({
      title: "移入回收站",
      text: `将选中的 <b>${ids.length}</b> 个环境移入回收站？你可以恢复环境及其浏览数据。`,
      okText: "移入回收站",
    });
    if (!ok) return;
  }

  const body = { action, ids };
  if (action === "move") return openModulePicker(ids);
  if (action === "tag") {
    const value = await askText({ title: "编辑标签", label: "标签（逗号分隔，留空清除）", value: "" });
    if (value === null) return;
    body.tags = value.split(",").map((x) => x.trim()).filter(Boolean);
  }

  try {
    const data = await api("/profiles/batch", { method: "POST", body: JSON.stringify(body) });
    if (action === "trash") {
      const failure = data.results.find((r) => !r.ok);
      for (const result of data.results) if (result.ok) state.selected.delete(result.id);
      let msg = `已移入回收站 ${data.ok} 个`;
      if (failure) msg += `，失败 ${data.failed} 个。${failure.error?.message || "请重试"}`;
      toast(msg, Boolean(failure));
    } else {
      toast(`完成 ${data.ok} 个${data.failed ? `，失败 ${data.failed} 个` : ""}`, data.failed > 0);
      if (!data.failed) state.selected.clear();
    }
    await refresh();
  } catch (err) { toast(err.message, true); }
}

/* ---------------- 环境操作 ---------------- */
async function startProfile(id, opts = {}) {
  const profile = state.profiles.find((p) => p.id === id);
  if (!profile || state.busy.has(id)) return;
  state.busy.add(id);
  const dialog = $("launchMask");
  const visible = () => dialog.open && dialog.dataset.profileId === id;
  dialog.dataset.profileId = id;
  $("launchTitle").textContent = opts.background ? "正在后台启动浏览器" : "正在启动浏览器";
  $("launchName").textContent = profile.name;
  $("launchMeter").hidden = false;
  $("launchStatus").classList.remove("field-error");
  $("launchStatus").textContent = `正在等待 ${engineName(profile)} 确认启动…`;
  $("launchDismiss").textContent = "后台继续";
  openModal("launchMask");
  renderList();
  try {
    const result = await api(`/profiles/${id}/launch`, {
      method: "POST",
      body: JSON.stringify({ background: Boolean(opts.background) }),
    });
    if (opts.openLive) {
      closeModal("launchMask");
      await refresh({ silent: true });
      openLiveViewport(id);
      return;
    }
    if (visible()) closeModal("launchMask");
    toast(result?.state === "running" ? `「${profile.name}」已启动` : `「${profile.name}」已提交启动请求`);
    await refresh({ silent: true });
    dockWindowInRightMonitor(id, { expandDock: true });
    return;
  } catch (err) {
    if (visible()) {
      $("launchTitle").textContent = "启动失败";
      $("launchMeter").hidden = true;
      $("launchStatus").classList.add("field-error");
      $("launchStatus").textContent = err.message;
      $("launchDismiss").textContent = "返回列表";
    } else {
      toast(`「${profile.name}」启动失败：${err.message}`, true);
    }
  } finally {
    state.busy.delete(id);
    await refresh();
  }
}
async function stopProfile(id) {
  state.busy.add(id); renderList();
  try {
    await api(`/profiles/${id}/stop`, { method: "POST" });
    toast("正在关闭…");
  } catch (err) {
    toast(err.message, true);
  } finally {
    state.busy.delete(id);
    await refresh();
  }
}
async function duplicateProfile(id) {
  const choice = await askChoose({
    title: "复制环境",
    label: "除配置与指纹外，还要复制哪些内容",
    options: [
      { value: "", label: "只复制配置" },
      { value: "extensions,bookmarks", label: "配置 + 扩展 + 书签" },
      { value: "extensions,bookmarks,storage,cookies", label: "全部（含登录态，两个环境会登录同一账号）" },
    ],
  });
  if (!choice) return;
  const parts = choice.value ? choice.value.split(",") : [];
  try {
    const data = await api(`/profiles/${id}/duplicate`, { method: "POST", body: JSON.stringify({ parts }) });
    toast(`已复制：${data.name}`);
    await refresh();
  } catch (err) { toast(err.message, true); }
}
async function trashProfile(id) {
  const p = state.profiles.find((x) => x.id === id);
  const ok = await askConfirm({
    title: "移入回收站",
    text: `将「<b>${esc(p?.name || "")}</b>」移入回收站？你可以恢复环境及其浏览数据。`,
    okText: "移入回收站",
  });
  if (!ok) return;
  try {
    await api(`/profiles/${encodeURIComponent(id)}/trash`, { method: "POST" });
    toast("已移入回收站");
    state.selected.delete(id);
    await refresh();
  } catch (err) { toast(err.message, true); }
}

/* ---------------- 环境回收站 ---------------- */
const trashDialog = $("trashDialog");
const trashConfirm = $("trashConfirm");
let trashProfiles = [];
let trashLoadId = 0;
let trashLoading = false;
let trashLoadError = "";
let trashNotice = "";
let trashPending = null;
const trashErrors = new Map();

function renderTrash() {
  const query = $("trashSearch").value.trim().toLocaleLowerCase();
  const rows = trashProfiles.filter((p) => p.name.toLocaleLowerCase().includes(query));
  const notice = $("trashNotice");
  let message = trashNotice;
  if (trashLoading) message = "正在读取回收站…";
  else if (trashLoadError) message = trashLoadError;
  else if (!rows.length) message = [message, query ? "没有匹配的环境。" : "回收站为空。"].filter(Boolean).join(" ");
  notice.textContent = message;
  notice.classList.toggle("trash-error", Boolean(trashLoadError));
  $("trashRefresh").disabled = trashLoading || Boolean(trashPending);
  $("trashItems").innerHTML = trashLoadError ? "" : rows.map((p) => {
    const pending = trashPending?.id === p.id ? trashPending.action : null;
    const disabled = trashPending || trashLoading ? "disabled" : "";
    const error = trashErrors.get(p.id);
    return `<li class="trash-item" data-id="${esc(p.id)}">
      <div class="trash-meta"><strong>${esc(p.name)}</strong>
        <div class="hint">${esc(engineName(p))} · 移入于 ${esc(fmtTime(p.trashed_at))}</div>
        ${p.purge_started ? '<div class="hint">删除中断，请重试永久删除。</div>' : ""}
        ${error ? `<div class="trash-error" role="alert">${esc(error)}</div>` : ""}
      </div>
      <button class="btn small" data-trash-action="restore" ${disabled || (p.purge_started ? "disabled" : "")}>${pending === "restore" ? "恢复中…" : "恢复"}</button>
      <button class="btn small danger" data-trash-action="purge" ${disabled}>${pending === "purge" ? "删除中…" : "永久删除"}</button>
    </li>`;
  }).join("");
}

async function loadTrash() {
  const loadId = ++trashLoadId;
  trashLoading = true;
  trashLoadError = "";
  renderTrash();
  try {
    const rows = await api("/trash/profiles");
    if (loadId === trashLoadId) trashProfiles = rows;
  } catch (err) {
    if (loadId === trashLoadId) trashLoadError = `读取失败。${err.message}`;
  } finally {
    if (loadId === trashLoadId) {
      trashLoading = false;
      renderTrash();
    }
  }
}

function openTrashModal() {
  $("trashSearch").value = "";
  trashProfiles = [];
  trashNotice = "";
  trashErrors.clear();
  trashDialog.showModal();
  loadTrash();
}
if ($("trashBtn")) $("trashBtn").onclick = openTrashModal;
if ($("moreToolsBtn")) {
  $("moreToolsBtn").onclick = (e) => {
    openPop(e.currentTarget, `
      <button data-more-tool="import">${icon("import")}导入配置（JSON）</button>
      <button data-more-tool="export">${icon("export")}导出全部配置</button>
      <div class="sep"></div>
      <button data-more-tool="trash">${icon("trash")}回收站</button>
    `, { align: "right" });
    pop.querySelectorAll("[data-more-tool]").forEach((btn) => {
      btn.onclick = () => {
        closePop();
        const act = btn.dataset.moreTool;
        if (act === "import") $("importFile").click();
        else if (act === "export") exportProfiles();
        else if (act === "trash") openTrashModal();
      };
    });
  };
}
$("trashClose").onclick = () => trashDialog.close();
$("trashSearch").oninput = renderTrash;
$("trashRefresh").onclick = () => { trashNotice = ""; loadTrash(); };
$("trashItems").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-trash-action]");
  if (!button || trashPending || trashLoading) return;
  const profile = trashProfiles.find((p) => p.id === button.closest(".trash-item").dataset.id);
  if (!profile) return;
  const action = button.dataset.trashAction;
  if (action === "purge") {
    $("trashConfirmText").textContent = `永久删除「${profile.name}」及其本地浏览数据？此操作无法撤销。`;
    trashConfirm.returnValue = "cancel";
    trashConfirm.showModal();
    await new Promise((resolve) => trashConfirm.addEventListener("close", resolve, { once: true }));
    if (trashConfirm.returnValue !== "purge") return;
  }
  trashPending = { id: profile.id, action };
  trashErrors.delete(profile.id);
  trashNotice = "";
  renderTrash();
  const path = "/trash/profiles/" + encodeURIComponent(profile.id);
  try {
    if (action === "restore") {
      const restored = await api(path + "/restore", { method: "POST" });
      trashNotice = `已恢复「${restored.name}」。`;
    } else {
      await api(path, { method: "DELETE" });
      trashNotice = `已永久删除「${profile.name}」。`;
    }
  } catch (err) {
    trashErrors.set(profile.id, err.message);
    trashNotice = `「${profile.name}」操作失败。`;
  } finally {
    trashPending = null;
    await Promise.all([loadTrash(), refresh({ silent: true })]);
    if (trashDialog.open && !trashDialog.contains(document.activeElement)) $("trashSearch").focus();
  }
});

/* ---------------- 创建 / 编辑 ---------------- */
const editor = $("profileMask");
const editorNav = editor.querySelector(".editor-nav");
let profileForm = null;

function newPresetDraftId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  // LAN dashboards served over HTTP still have getRandomValues.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
}

function canPreviewPreset() {
  return Boolean(profileForm && !profileForm.id);
}

function renderPresetAction() {
  const button = $("previewPreset");
  button.hidden = !canPreviewPreset();
  button.disabled = Boolean(profileForm?.saving || profileForm?.generatingPreset || $("fLocalFonts").disabled);
  const label = button.querySelector("span");
  if (profileForm?.generatingPreset) label.textContent = "正在生成…";
  else if (profileForm?.generatedBundle) label.textContent = "换一套指纹配置";
  else label.textContent = "一键随机生成指纹配置";
  $("confirmProfile").disabled = Boolean(profileForm?.saving || profileForm?.generatingPreset);
}

$("previewPreset").onclick = async () => {
  if (!canPreviewPreset() || profileForm.saving || profileForm.generatingPreset) return;
  await applyGeneratedChromiumPreset();
  showEditorSection("profileBrowser");
  $("fPresetInfo").scrollIntoView({ block: "nearest" });
};
function showEditorSection(id) {
  const section = $(id);
  section.open = true;
  section.querySelector("summary").focus();
  section.scrollIntoView({ block: "nearest" });
}
editorNav.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (button) showEditorSection(button.getAttribute("aria-controls"));
});
editor.querySelectorAll(".editor-section").forEach((section) => {
  section.addEventListener("toggle", () => {
    for (const button of editorNav.querySelectorAll("button")) {
      if ($(button.getAttribute("aria-controls")).open) button.setAttribute("aria-current", "location");
      else button.removeAttribute("aria-current");
    }
  });
});

function renderStartupHint(prefix) {
  const startup = $(prefix + "StartupPage");
  const hint = $(prefix + "DashboardHint");
  const urlsWrap = $(prefix + "StartupUrlsWrap");
  if (urlsWrap) urlsWrap.hidden = startup.value !== "custom";
  const blocked = state.engine?.dashboard_startup_available === false;
  startup.querySelector('[value="dashboard"]').disabled = blocked;
  let text = "";
  if (blocked && startup.value === "dashboard") {
    text = "本机已禁用启动时打开本地页面。";
  } else if (startup.value === "restore") {
    text = "下次启动时自动恢复上次正常关闭前保留的标签页。";
  } else if (startup.value === "custom") {
    text = "启动时按顺序在独立标签页中打开下方填写的网址。";
  } else if (startup.value === "default" && $(prefix + "Engine").value === "chromium" && state.engine) {
    text = $(prefix + "Headless").value === "1" || !state.engine.chromium?.supports_session_workbench ?
      "此启动方式默认打开空白页。" :
      "开启「启动时打开本地页面」后，有头 Chromium 的首个标签页显示当前环境的工作台。关闭该设置或无头运行时打开空白页。";
  }
  hint.textContent = text;
  hint.hidden = !text;
}

function toggleGeoCustomFields(prefix) {
  const wrap = $(prefix + "GeoCustomFields");
  if (!wrap) return;
  const isChromium = $(prefix + "Engine").value === "chromium";
  const show = isChromium && $(prefix + "Geolocation").value === "custom";
  wrap.hidden = !show;
  wrap.style.display = show ? "grid" : "none";
}

function parseStartupUrlsInput(prefix) {
  const raw = ($(prefix + "StartupUrls")?.value || "").split(/\r?\n/).map(s => s.trim()).filter(Boolean);
  return raw;
}

async function applyGeneratedChromiumPreset(osFamily = null) {
  const family = osFamily || $("fPresetOsFamily").value || "auto";
  const btn = $("fGenerateChromiumPreset");
  const locked = $("fLocalFonts").disabled;
  if (locked) return;
  if (profileForm) profileForm.generatingPreset = true;
  btn.disabled = true;
  renderPresetAction();
  try {
    const preset = await api("/chromium/fingerprint-preset", {
      method: "POST",
      body: JSON.stringify({
        os_family: family,
        chromium_version: $("fChromiumVersion").value || "",
        proxy_id: $("fProxy")?.value || null,
      }),
    });
    $("fUserAgent").value = preset.chromium_user_agent || "";
    validateUserAgent("f");
    if (!$("fChromiumPlatform").disabled) $("fChromiumPlatform").value = preset.chromium_platform || "";
    if (!$("fChromiumWebgl").disabled) $("fChromiumWebgl").value = preset.chromium_webgl || "";
    if (!$("fChromiumScreen").disabled) $("fChromiumScreen").value = preset.chromium_screen || "";
    if (!$("fBrowserWindowSize").disabled) $("fBrowserWindowSize").value = preset.browser_window_size || "";
    if (!$("fBrowserLanguage").disabled && preset.browser_language) {
      $("fBrowserLanguage").value = preset.browser_language;
    }
    if (!$("fBrowserTimezone").disabled && preset.browser_timezone) {
      $("fBrowserTimezone").value = preset.browser_timezone;
    }
    if (!$("fHardwareConcurrency").disabled) $("fHardwareConcurrency").value = String(preset.chromium_hardware_concurrency || 0);
    if (!$("fDeviceMemory").disabled) $("fDeviceMemory").value = String(preset.chromium_device_memory || 0);
    if (!$("fCanvasNoise").disabled) $("fCanvasNoise").checked = Boolean(preset.chromium_canvas_noise);
    if (!$("fAudioNoise").disabled) $("fAudioNoise").checked = Boolean(preset.chromium_audio_noise);
    if (!$("fGeolocation").disabled && !$("fGeolocation").querySelector('[value="auto"]')?.disabled) {
      $("fGeolocation").value = preset.geolocation || "auto";
      toggleGeoCustomFields("f");
    }
    if (!$("fWebrtcPolicy").disabled && !$("fWebrtcPolicy").querySelector('[value="proxy"]')?.disabled) {
      $("fWebrtcPolicy").value = preset.webrtc_policy || "proxy";
    }
    if (profileForm) profileForm.generatedBundle = preset;
    const modeTag = preset.cross_os_simulated ? "跨系统兼容模拟（高风控建议选跟随本机原生系统）" : "原生同宿主真机规格";
    $("fChromiumPresetLabel").textContent = `已套用：${preset.template_label} · ${modeTag}`;
    renderEditorPreset(preset);
    renderEditorSettings();
  } catch (err) {
    toast(err.message, true);
  } finally {
    if (profileForm) profileForm.generatingPreset = false;
    btn.disabled = $("fLocalFonts").disabled;
    renderPresetAction();
  }
}

function renderEditorSettings() {
  const engine = state.engine;
  const chromiumInfo = engine?.chromium;
  $("fHostOs").textContent = chromiumInfo?.host_os || (engine ? "未提供" : "正在读取…");
  $("fHostArch").textContent = chromiumInfo?.host_arch || (engine ? "未提供" : "正在读取…");
  $("fBrowserSummary").textContent = ["Moltskin Chromium", $("fChromiumVersion").value || chromiumInfo?.version, chromiumInfo?.host_os].filter(Boolean).join(" · ");
  $("fFingerprintSummary").textContent = chromiumConfigSummary({
    browser_language: $("fBrowserLanguage").value, browser_timezone: $("fBrowserTimezone").value,
    browser_window_size: $("fBrowserWindowSize").value, chromium_screen: $("fChromiumScreen").value,
    chromium_platform: $("fChromiumPlatform").value, chromium_webgl: $("fChromiumWebgl").value,
    chromium_canvas_noise: $("fCanvasNoise").checked, chromium_audio_noise: $("fAudioNoise").checked,
  });
  $("fNetworkSummary").textContent = $("fProxy").selectedOptions[0]?.text || "";
  const startup = $("fStartupPage");
  renderStartupHint("f");
  $("fStartupSummary").textContent = [$("fHeadless").selectedOptions[0].text,
    startup.selectedOptions[0]?.text, $("fBlockImages").checked && "禁止图片", $("fMuteAudio").checked && "静音"].filter(Boolean).join(" · ");
  const hardwareSummary = chromiumResourceFields.map(f => $("f" + f.control))
    .filter(control => Number(control.value)).map(control => control.selectedOptions[0].text);
  if ($("fHardwareReporting").value === "limited") hardwareSummary.unshift("硬件读数受限");
  $("fHardwareSummary").textContent = hardwareSummary.join(" · ") || "由 Chromium 分配";
}
function updateEditorName() {
  $("fBasicSummary").textContent = $("fName").value.trim() || "待填写名称";
  $("fName").removeAttribute("aria-invalid");
  $("fNameError").textContent = "";
  $("fNameError").hidden = true;
}
function reportNameError(message) {
  $("profileBasics").open = true;
  $("fNameError").textContent = message;
  $("fNameError").hidden = false;
  $("fName").setAttribute("aria-invalid", "true");
  $("fName").focus();
}
$("fName").addEventListener("input", updateEditorName);
editor.addEventListener("change", renderEditorSettings);

function renderEditorPreset(bundle) {
  const items = bundle ? [
    ["画像机型", bundle.template_label],
    ["运行平台", bundle.chromium_platform ? regionLabel(bundle.chromium_platform) : (bundle.platform || bundle.os)],
    ["显卡渲染", bundle.chromium_webgl ? webglLabel(bundle.chromium_webgl) : bundle.webgl_renderer],
    ["屏幕 / 窗口", [bundle.chromium_screen && regionLabel(bundle.chromium_screen), bundle.browser_window_size && ("窗口 " + regionLabel(bundle.browser_window_size)), presetScreenSize(bundle)].filter(Boolean).join(" · ")],
    ["CPU / 内存", [bundle.chromium_hardware_concurrency && `${bundle.chromium_hardware_concurrency} 核`, bundle.chromium_device_memory && `${bundle.chromium_device_memory} GiB`].filter(Boolean).join(" · ")],
    ["User-Agent", bundle.chromium_user_agent || bundle.user_agent],
  ].filter(([, value]) => value) : [];
  $("fPresetCaption").textContent = profileForm?.id ? "已保存的环境指纹摘要" : "本次创建将使用的自洽指纹配置";
  $("fPresetValues").replaceChildren();
  $("fPresetInfo").hidden = !items.length;
  for (const [label, value] of items) {
    const term = document.createElement("dt");
    const description = document.createElement("dd");
    term.textContent = label;
    description.textContent = value;
    $("fPresetValues").append(term, description);
  }
}

function updateOptions(control, choices, value) {
  if (control.options.length !== choices.length || choices.some(([key, label], i) =>
    control.options[i]?.value !== key || control.options[i]?.text !== label)) {
    control.replaceChildren(...choices.map(([key, label]) => new Option(label, key)));
  }
  if (control.value !== value) control.value = value;
}

function setChromiumBuildChoices(prefix, info, storedVersion, locked) {
  const catalog = info?.installed_versions;
  const version = $(prefix + "ChromiumVersion");
  const pin = storedVersion ?? version.value;
  const builds = catalog || [];
  const versionOptions = [["", info?.version ? "跟随本机默认 · " + info.version : "跟随本机默认"],
    ...builds.map(build => [build.version, build.version])];
  const selected = builds.find(build => build.version === pin);
  if (pin && !selected) versionOptions.push([pin, pin + "（本机未安装）"]);
  updateOptions(version, versionOptions, pin);
  if (pin && !selected) version.selectedOptions[0].disabled = true;
  version.disabled = locked || !catalog || (!builds.length && !pin);
  const versionHint = $(prefix + "ChromiumVersionHint");
  if (!state.engine) versionHint.textContent = "正在读取已安装内核…";
  else if (pin && !selected) versionHint.textContent = "此窗口固定的版本不可用。启动前请重新安装或选择其他版本。";
  else if (!catalog) versionHint.textContent = "当前服务未提供已安装版本列表。";
  else if (!builds.length) versionHint.textContent = "本机尚无可用内核。";
  else if (!info.version && !pin) versionHint.textContent = "本机缺少默认内核，请选择一个已安装版本。";
  else versionHint.textContent = `本机可用 ${builds.length} 个版本。选择具体版本可固定此窗口的内核。`;
  return pin ? selected : info;
}

function validateUserAgent(prefix, focusInvalid = false) {
  const ua = $(prefix + "UserAgent");
  const value = ua.value;
  const error = $(prefix + "UserAgentError");
  let message = "";
  if (!ua.disabled && $(prefix + "Engine").value === "chromium") {
    if (value.length > 512) message = "User-Agent 最多 512 个字符，请缩短后保存。";
    else if (/[^\x20-\x7e]/.test(value)) message = "请使用单行可打印 ASCII 字符，移除换行、制表符或非英文字符。";
    else if (value !== value.trim()) message = "请移除首尾空格，或清空以使用默认值。";
  }
  error.textContent = message;
  error.hidden = !message;
  ua.setAttribute("aria-invalid", String(Boolean(message)));
  $(prefix + "ResetUserAgent").disabled = ua.disabled || !value;
  if (focusInvalid && message) {
    if (prefix === "f") showEditorSection("profileBrowser");
    ua.focus();
  }
  return !message;
}

const platformPreviewChoices = [
  {control: "PreviewPlatform", key: "preview_platform", options: "preview_platforms", fallback: "跟随本机系统"},
  {control: "PreviewArchitecture", key: "preview_architecture", options: "preview_architectures", fallback: "跟随本机架构"},
];
let platformPreviewRequest = null;

function platformPreviewSettings(prefix) {
  return {
    preview_platform: $(prefix + "PreviewPlatform").value,
    preview_architecture: $(prefix + "PreviewArchitecture").value,
    preview_platform_version: $(prefix + "PreviewPlatformVersion").value,
  };
}

function clearPlatformPreview() {
  platformPreviewRequest?.abort();
  platformPreviewRequest = null;
  $("fPlatformPreviewResult").textContent = "";
}

function updatePlatformPreviewActions(prefix, focusInvalid = false) {
  const version = $(prefix + "PreviewPlatformVersion");
  const invalid = $(prefix + "Engine").value === "chromium" && !version.disabled && version.validity.patternMismatch;
  version.setAttribute("aria-invalid", String(invalid));
  $(prefix + "PreviewVersionError").hidden = !invalid;
  const settings = platformPreviewSettings(prefix);
  $(prefix + "ResetPlatformPreview").disabled = version.disabled || !Object.values(settings).some(Boolean);
  if (prefix === "f") {
    const build = $("fChromiumVersion");
    const hasBuild = build.value ? !build.selectedOptions[0]?.disabled : Boolean(state.engine?.chromium?.version);
    $("fRunPlatformPreview").disabled = version.disabled || !hasBuild || invalid || Boolean(platformPreviewRequest);
  }
  if (invalid && focusInvalid) {
    if (prefix === "f") showEditorSection("profileBrowser");
    version.focus();
  }
  return !invalid;
}

function setPlatformPreviewFields(prefix, info, saved, locked) {
  const supported = platformPreviewChoices.every(field => info?.[field.options]?.length);
  for (const {control, key, options, fallback} of platformPreviewChoices) {
    const input = $(prefix + control);
    const value = saved ? saved[key] || "" : input.value;
    const choices = [["", fallback], ...(info?.[options] || []).filter(Boolean).map(v => [v, v])];
    if (value && !choices.some(([key]) => key === value)) choices.push([value, value + "（已保存）"]);
    updateOptions(input, choices, value);
    input.disabled = locked || !supported;
  }
  const version = $(prefix + "PreviewPlatformVersion");
  if (saved) version.value = saved.preview_platform_version || "";
  version.disabled = locked || !supported;
  const note = $(prefix + "PreviewAvailability");
  note.textContent = !state.engine ? "正在读取预览选项…" : !supported ? "当前服务版本未提供本地预览。" :
    locked ? "关闭此窗口后可修改预览设置。" : "";
  note.hidden = !note.textContent;
  updatePlatformPreviewActions(prefix);
}

async function runPlatformPreview() {
  const button = $("fRunPlatformPreview");
  if (button.disabled || !profileForm) return;
  const result = $("fPlatformPreviewResult");
  const request = new AbortController();
  platformPreviewRequest = request;
  button.disabled = true;
  result.textContent = "正在读取本地测试页…";
  try {
    const data = await api("/chromium/platform-preview", {method: "POST", signal: request.signal,
      body: JSON.stringify({...platformPreviewSettings("f"), chromium_version: $("fChromiumVersion").value})});
    if (platformPreviewRequest !== request) return;
    const readings = [["系统", data.platform], ["系统版本", data.platform_version], ["架构", data.architecture], ["位数", data.bitness]];
    result.textContent = "UA-CH 实测　" + readings.map(([label, value]) => label + " " + (value || "浏览器未提供")).join(" · ");
  } catch (err) {
    if (platformPreviewRequest === request) result.textContent = "本地预览失败：" + err.message;
  } finally {
    if (platformPreviewRequest === request) {
      platformPreviewRequest = null;
      updatePlatformPreviewActions("f");
    }
  }
}

function setEngineFields(prefix, saved = null) {
  const select = $(prefix + "Engine");
  const chromium = select.value === "chromium";
  for (const field of select.closest("dialog").querySelectorAll("[data-engine]")) {
    field.hidden = field.dataset.engine !== select.value;
  }
  const hint = $(prefix + "EngineHint");
  const unavailable = state.engine?.chromium?.available === false;
  const locked = $(prefix + "LocalFonts").disabled;
  const proxy = $(prefix + "Proxy");
  proxy.disabled = chromium && locked;
  fillProxyChoices(prefix, saved ? saved.proxy?.id || "" : proxy.value);
  const info = state.engine?.chromium;
  const ua = $(prefix + "UserAgent");
  if (saved) ua.value = saved.chromium_user_agent || "";
  ua.disabled = locked || !info?.supports_custom_user_agent;
  $(prefix + "UserAgentHint").textContent = locked ? "关闭此窗口后可修改 User-Agent。" :
    !state.engine ? "正在读取内核设置…" : !info?.supports_custom_user_agent ? "当前服务版本未提供 UA 编辑，请更新后使用。" :
    "下次启动生效。最多 512 个可打印 ASCII 字符。Client Hints 由 Chromium 处理。";
  validateUserAgent(prefix);
  const capabilities = setChromiumBuildChoices(prefix, info, saved ? saved.chromium_version || "" : null, locked);
  for (const field of chromiumPrivacyFields) {
    const control = $(prefix + field.control);
    const supported = capabilities?.["supports_" + field.key + "_policy"] === true;
    if (saved) control.value = saved[field.key] || "standard";
    control.disabled = locked || !state.engine;
    control.querySelector(`option[value="${field.restricted}"]`).disabled = !supported;
    $(prefix + field.hint).textContent = !state.engine ? "正在读取内核设置…" :
      supported ? field.description : "当前选择的内核不支持此限制，可使用标准设置。";
  }
  setPlatformPreviewFields(prefix, info, saved, locked);
  for (const field of chromiumResourceFields) {
    const control = $(prefix + field.control);
    const limits = info?.[field.options] || [];
    const limit = saved ? String(saved[field.key] || 0) : control.value;
    const choices = [["0", "由 Chromium 分配"], ...limits.map(n => [String(n), n + " " + field.unit])];
    if (!choices.some(([key]) => key === limit)) choices.push([limit, limit + " " + field.unit + "（已保存）"]);
    updateOptions(control, choices, limit);
    control.disabled = locked || !limits.length;
  }
  const mute = $(prefix + "MuteAudio");
  if (saved) mute.checked = Boolean(saved.chromium_mute_audio);
  mute.disabled = locked || !info?.chromium_renderer_limits;
  const canvasNoise = $(prefix + "CanvasNoise");
  const canvasNoiseSupported = capabilities?.supports_canvas_noise_policy === true;
  if (saved) canvasNoise.checked = Boolean(saved.chromium_canvas_noise);
  canvasNoise.disabled = locked || !canvasNoiseSupported;
  const canvasNoiseHint = "开启后，Canvas 和 WebGL 读回的部分像素会有 ±1 的色值变化。精确取色、逐像素比对或无损复制时，请关闭此项。";
  $(prefix + "CanvasNoiseHint").textContent = locked ? (canvasNoise.checked ? canvasNoiseHint + "关闭窗口后可修改。" : "关闭此窗口后可修改像素噪声。") :
    !state.engine ? "正在读取内核设置…" : !canvasNoiseSupported ? "当前内核不支持像素噪声，请更新内核后使用。" :
    canvasNoiseHint;
  const audioNoise = $(prefix + "AudioNoise");
  const audioNoiseSupported = capabilities?.supports_audio_noise_policy === true;
  if (saved) audioNoise.checked = Boolean(saved.chromium_audio_noise);
  audioNoise.disabled = locked || !audioNoiseSupported;
  $(prefix + "AudioNoiseHint").textContent = locked ? "关闭此窗口后可修改音频噪声。" :
    !state.engine ? "正在读取内核设置…" : !audioNoiseSupported ? "当前内核不支持音频噪声，请更新内核后使用。" :
    "开启后，OfflineAudioContext 渲染结果和解码音频会带稳定的微小样本扰动，听感不变。";
  for (const field of chromiumProfileFields) {
    const choices = state.engine?.chromium?.[field.options] || [];
    const control = $(prefix + field.control);
    const value = saved ? saved[field.key] || "" : control.value;
    const values = ["", ...choices];
    if (value && !values.includes(value)) values.push(value);
    const optionLabel = field.label || regionLabel;
    if (values.length !== control.options.length || values.some((v, i) => control.options[i]?.value !== v)) {
      control.replaceChildren(...values.map(v => new Option(v ? optionLabel(v) : field.fallback, v)));
    }
    if (control.value !== value) control.value = value;
    control.disabled = locked || !choices.length;
  }
  if (prefix === "f") {
    const note = $("fRegionHint");
    note.textContent = locked ? "关闭此窗口后可修改指纹设置。" :
      !state.engine ? "正在读取内核支持的设置…" :
      chromiumProfileFields.every(f => !state.engine.chromium?.[f.options]?.length) ? "当前服务未提供区域设置选项。" : "";
    note.hidden = !note.textContent;
  }
  for (const [field, hintId, supported, label, message] of [
    ["MediaCapture", "MediaHint", capabilities?.supports_media_capture_policy, "媒体", "已经授权的网站也无法采集。"],
    ["Geolocation", "LocationHint", capabilities?.supports_geolocation_policy, "定位", "已经授权的网站也无法读取位置。"],
  ]) {
    const control = $(prefix + field);
    control.disabled = locked || supported === undefined;
    control.querySelector('[value="blocked"]').disabled = !supported;
    if (field === "Geolocation") {
      const spoofSupported = capabilities?.supports_geolocation_spoof_policy !== false;
      for (const mode of ["auto", "custom"]) {
        const opt = control.querySelector(`[value="${mode}"]`);
        if (opt) opt.disabled = !spoofSupported;
      }
      if (saved) {
        $(prefix + "GeoLat").value = saved.geolocation_latitude ?? "";
        $(prefix + "GeoLon").value = saved.geolocation_longitude ?? "";
        $(prefix + "GeoAcc").value = saved.geolocation_accuracy ? String(saved.geolocation_accuracy) : "";
      }
      for (const sub of ["GeoLat", "GeoLon", "GeoAcc"]) $(prefix + sub).disabled = locked;
      toggleGeoCustomFields(prefix);
    }
    $(prefix + hintId).textContent = !state.engine ? "正在读取内核信息…" :
      supported === undefined ? `选择支持${label}权限的已安装内核后可设置。` :
      !supported ? `需要安装支持${label}权限的 Moltskin Chromium，才能以阻止模式启动。` :
      field === "Geolocation" ? "自动定位使用代理出口坐标。缺少出口坐标时，窗口和自检都将阻止网站读取位置。" :
      "选择阻止后，" + message;
  }
  const webrtcControl = $(prefix + "WebrtcPolicy");
  if (webrtcControl) {
    if (saved) webrtcControl.value = saved.webrtc_policy || "standard";
    const webrtcIpSupported = capabilities?.supports_webrtc_ip_policy !== false;
    const proxyOpt = webrtcControl.querySelector('[value="proxy"]');
    if (proxyOpt) proxyOpt.disabled = !webrtcIpSupported;
    webrtcControl.disabled = locked || !state.engine;
  }
  if (prefix === "f") {
    $("fPresetOsFamily").disabled = locked;
    $("fGenerateChromiumPreset").disabled = locked;
  }
  hint.textContent = chromium && unavailable ? "本机 Chromium 暂不可用，可先保存环境配置。" : "";
  if (chromium && locked) {
    hint.textContent += "关闭此窗口后可修改指纹设置。";
  }
  hint.hidden = !hint.textContent;
}

function engineSettings(prefix, creating) {
  const engine = $(prefix + "Engine").value;
  const values = creating ? { engine } : {};
  const proxy = $(prefix + "Proxy");
  if (!proxy.disabled) values.proxy_id = proxy.value || null;
  if (engine === "chromium") {
    const version = $(prefix + "ChromiumVersion");
    const ua = $(prefix + "UserAgent");
    if (!ua.disabled) values.chromium_user_agent = ua.value;
    if (!version.disabled && !version.selectedOptions[0]?.disabled) values.chromium_version = version.value;
    if (!$(prefix + "PreviewPlatformVersion").disabled) Object.assign(values, platformPreviewSettings(prefix));
    for (const field of chromiumResourceFields) {
      const control = $(prefix + field.control);
      if (!control.disabled) values[field.key] = Number(control.value);
    }
    const mute = $(prefix + "MuteAudio");
    if (!mute.disabled) values.chromium_mute_audio = mute.checked;
    const canvasNoise = $(prefix + "CanvasNoise");
    if (!canvasNoise.disabled) values.chromium_canvas_noise = canvasNoise.checked;
    const audioNoise = $(prefix + "AudioNoise");
    if (!audioNoise.disabled) values.chromium_audio_noise = audioNoise.checked;
    for (const field of chromiumProfileFields) {
      const control = $(prefix + field.control);
      if (!control.disabled) values[field.key] = control.value;
    }
    const fonts = $(prefix + "LocalFonts");
    if (!fonts.disabled) values.local_fonts = fonts.value;
    const media = $(prefix + "MediaCapture");
    if (!media.disabled) values.media_capture = media.value;
    const location = $(prefix + "Geolocation");
    if (!location.disabled) {
      values.geolocation = location.value;
      if (location.value === "custom") {
        const latRaw = $(prefix + "GeoLat").value.trim();
        const lonRaw = $(prefix + "GeoLon").value.trim();
        const accRaw = $(prefix + "GeoAcc").value.trim();
        values.geolocation_latitude = latRaw === "" ? null : Number(latRaw);
        values.geolocation_longitude = lonRaw === "" ? null : Number(lonRaw);
        values.geolocation_accuracy = accRaw === "" ? 0 : Number(accRaw);
      } else {
        values.geolocation_latitude = null;
        values.geolocation_longitude = null;
        values.geolocation_accuracy = 0;
      }
    }
    const webrtc = $(prefix + "WebrtcPolicy");
    if (webrtc && !webrtc.disabled) values.webrtc_policy = webrtc.value;
    for (const field of chromiumPrivacyFields) {
      const control = $(prefix + field.control);
      if (!control.disabled) values[field.key] = control.value;
    }
  }
  return values;
}

$("fEngine").onchange = () => { clearPlatformPreview(); setEngineFields("f"); toggleGeoCustomFields("f"); renderPresetAction(); };
$("fGeolocation").onchange = () => toggleGeoCustomFields("f");
$("bGeolocation").onchange = () => toggleGeoCustomFields("b");
$("fStartupPage").onchange = () => renderStartupHint("f");
$("fGenerateChromiumPreset").onclick = () => applyGeneratedChromiumPreset();
$("bEngine").onchange = () => { setEngineFields("b"); toggleGeoCustomFields("b"); renderStartupHint("b"); };
$("bHeadless").onchange = $("bStartupPage").onchange = () => renderStartupHint("b");
for (const prefix of ["f", "b"]) {
  $(prefix + "PlatformPreview").insertAdjacentHTML("beforeend", `<div class="preview-fields">
    <p class="preview-note">这些设置仅用于本地测试页的 UA-CH 读数。常规网页仍使用实际运行环境，操作系统和 CPU 指令集均由本机提供。</p>
    <div class="field"><label for="${prefix}PreviewPlatform">测试系统</label><select class="select" id="${prefix}PreviewPlatform"><option value="">跟随本机系统</option></select></div>
    <div class="field"><label for="${prefix}PreviewArchitecture">测试处理器架构</label><select class="select" id="${prefix}PreviewArchitecture"><option value="">跟随本机架构</option></select></div>
    <div class="field full"><label for="${prefix}PreviewPlatformVersion">系统版本（可选）</label>
      <input class="input" id="${prefix}PreviewPlatformVersion" pattern="[0-9]{1,5}([.][0-9]{1,5}){0,2}" placeholder="例如 15.4.1" dir="ltr" spellcheck="false" aria-describedby="${prefix}PreviewVersionHint ${prefix}PreviewVersionError">
      <span class="hint" id="${prefix}PreviewVersionHint">UA-CH 的 platformVersion。留空时，同一系统沿用本机读数，跨系统则留空。</span>
      <span class="hint field-error" id="${prefix}PreviewVersionError" aria-live="polite" hidden>请输入 1 至 3 段数字，每段 1 至 5 位，以英文句点分隔。</span>
    </div>
    <p class="preview-note" id="${prefix}PreviewAvailability" hidden></p>
    <div class="preview-actions">${prefix === "f" ? '<button class="btn" id="fRunPlatformPreview" type="button">运行本地预览</button>' : ""}
      <button class="btn" id="${prefix}ResetPlatformPreview" type="button">重置预览设置</button></div>
    ${prefix === "f" ? '<p class="preview-result" id="fPlatformPreviewResult" role="status"></p>' : ""}
  </div>`);
  const changed = () => {
    if (prefix === "f") clearPlatformPreview();
    updatePlatformPreviewActions(prefix);
  };
  $(prefix + "PreviewPlatform").onchange = changed;
  $(prefix + "PreviewArchitecture").onchange = changed;
  $(prefix + "PreviewPlatformVersion").oninput = changed;
  $(prefix + "ResetPlatformPreview").onclick = () => {
    for (const control of ["PreviewPlatform", "PreviewArchitecture", "PreviewPlatformVersion"]) $(prefix + control).value = "";
    changed();
    $(prefix + "PreviewPlatform").focus();
  };
  $(prefix + "ChromiumVersion").onchange = () => {
    if (prefix === "f") clearPlatformPreview();
    setEngineFields(prefix);
  };
  const ua = $(prefix + "UserAgent");
  ua.oninput = () => validateUserAgent(prefix);
  $(prefix + "ResetUserAgent").onclick = () => {
    ua.value = "";
    validateUserAgent(prefix);
    ua.focus();
  };
}
$("fRunPlatformPreview").onclick = runPlatformPreview;

function updateEditLock(id, status) {
  if (!$("profileMask").classList.contains("show") || state.editingId !== id || $("fEngine").value !== "chromium") return;
  $("fLocalFonts").disabled = status === "running";
  setEngineFields("f");
}

async function openProfileModal(id = null, {engine = "chromium", section = "profileBasics", autoPreset = false, credPlatform = ""} = {}) {
  clearPlatformPreview();
  const form = { id, saving: false, generatingPreset: false, generatedBundle: null };
  profileForm = form;
  state.editingId = id;
  const isEdit = Boolean(id);
  $("profileModalTitle").textContent = isEdit ? "编辑环境" : "创建窗口";
  $("confirmProfile").textContent = isEdit ? "保存更改" : "创建窗口";
  fillSelects();

  let p = null;
  if (isEdit) {
    try {
      p = await api(`/profiles/${id}`);
    } catch (err) {
      return toast(err.message, true);
    }
    if (profileForm !== form) return;
  }
  $("fName").value = p?.name || "";
  updateEditorName();
  $("fEngine").value = "chromium";
  $("fEngine").disabled = true;
  $("fLocalFonts").value = p?.local_fonts || "standard";
  $("fLocalFonts").disabled = p?.status === "running";
  $("fMediaCapture").value = p?.media_capture || "standard";
  $("fGeolocation").value = p?.geolocation || "standard";
  $("fWebrtcPolicy").value = p?.webrtc_policy || "standard";
  $("fChromiumPresetLabel").textContent = "自动匹配 OS、UA、显卡 ANGLE 后端、屏幕尺寸、CPU/内存、微噪声、代理定位与 WebRTC IP。";
  setEngineFields("f", p || {});
  renderModuleCheckboxes("fModule", isEdit ? profileModulesOf(p) : (defaultNewWindowModule() ? [defaultNewWindowModule()] : []));
  $("fHeadless").value = p?.headless ? "1" : "0";
  if ($("fTags")) $("fTags").value = (p?.tags || []).join(", ");
  $("fRemark").value = p?.remark || "";
  initSocialCredDrafts(p, credPlatform);
  updateSocialSummary();
  $("fStartupPage").value = p?.startup_page || "default";
  $("fStartupUrls").value = (p?.startup_urls || []).join("\n");
  $("fBlockImages").checked = Boolean(p?.block_images);
  $("fNextLaunch").hidden = !isEdit;
  resetInlineCustomProxyFields();
  renderDirectIpHints();
  renderEditorPreset(p?.fingerprint_preview || null);
  renderPresetAction();
  renderEditorSettings();
  if (!isEdit && autoPreset) {
    await applyGeneratedChromiumPreset("auto");
  }
  $(section).open = true;
  openModal("profileMask", section === "profileBasics" ? $("fName") : $(section).querySelector("summary"));
  if (section === "profileBasics") editor.querySelector(".editor-sections").scrollTop = 0;
  else showEditorSection(section);
}

function fillProxyChoices(prefix, selected) {
  const control = $(prefix + "Proxy");
  const chromium = $(prefix + "Engine").value === "chromium";
  const choices = [["", chromium ? "系统网络" : "不使用代理"]];
  const unavailable = new Set();
  for (const p of state.proxies) {
    const compatible = p.chromium_compatible ?? ["http", "https", "socks5"].includes(p.protocol);
    if (chromium && !compatible) {
      choices.push([p.id, p.name + "（Chromium 不支持）"]);
      unavailable.add(p.id);
    } else {
      choices.push([p.id, `${p.name} · ${p.host}:${p.port}${p.country ? " (" + p.country + ")" : ""}`]);
    }
  }
  if (selected && !choices.some(([id]) => id === selected)) {
    choices.push([selected, "已选代理不在代理库中"]);
    unavailable.add(selected);
  }
  updateOptions(control, choices, selected);
  for (const option of control.options) option.disabled = unavailable.has(option.value);
  $(prefix + "ProxyHint").textContent = chromium ?
    "支持 HTTP、HTTPS 和 SOCKS5（含账号密码）。密码由本地代理桥转发，不会写入浏览器命令行。" :
    "可在「代理 IP」中添加代理，再绑定到窗口。";
}

$("fAlignProxy").onclick = async () => {
  const proxyId = $("fProxy").value;
  if (!proxyId) return toast("请先选择一个代理。", true);
  if (!state.editingId) return toast("请先保存环境，再按代理出口对齐时区和语言。", true);
  const button = $("fAlignProxy");
  button.disabled = true;
  try {
    const data = await api(`/profiles/${state.editingId}/align-proxy`, { method: "POST" });
    $("fBrowserTimezone").value = data.browser_timezone || "";
    $("fBrowserLanguage").value = data.browser_language || "";
    const hint = $("fAlignProxyHint");
    hint.hidden = false;
    hint.textContent = `已按出口 ${data.country || "未知"}（${data.exit_ip || "?"}）对齐：${data.browser_timezone} · ${data.browser_language}。保存后生效。`;
    toast("已按代理出口对齐时区和语言。");
  } catch (err) {
    toast(err.message, true);
  } finally {
    button.disabled = false;
  }
};

function validateProxyChoice(prefix) {
  const control = $(prefix + "Proxy");
  if (control.disabled || !control.selectedOptions[0]?.disabled) return true;
  if (prefix === "f") showEditorSection("profileNetwork");
  control.focus();
  toast("当前内核无法使用已选代理，请重新选择网络。", true);
  return false;
}

function validatePrivacyChoices(prefix) {
  if ($(prefix + "Engine").value !== "chromium") return true;
  for (const field of chromiumPrivacyFields) {
    const control = $(prefix + field.control);
    if (!control.disabled && control.selectedOptions[0]?.disabled) {
      if (prefix === "f") showEditorSection(control.closest(".editor-section").id);
      control.focus();
      toast(`请选择支持「${control.labels[0].textContent}」限制的内核，或将该设置改为标准。`, true);
      return false;
    }
  }
  return true;
}

function renderModuleCheckboxes(containerId, selectedKeys = []) {
  const box = $(containerId);
  if (!box) return;
  const set = new Set(Array.isArray(selectedKeys) ? selectedKeys : []);
  box.innerHTML = MODULES.map((m) => {
    const checked = set.has(m.key);
    return `<label class="module-check-item${checked ? " checked" : ""}">
      <input type="checkbox" value="${m.key}" ${checked ? "checked" : ""}>
      <span class="module-check-text"><strong>${esc(m.label)}</strong><small>${esc(m.hint)}</small></span>
    </label>`;
  }).join("");
  box.onchange = (e) => {
    const item = e.target.closest(".module-check-item");
    if (item) item.classList.toggle("checked", e.target.checked);
  };
}

function readModuleCheckboxes(containerId) {
  const box = $(containerId);
  if (!box) return [];
  return [...box.querySelectorAll('input[type="checkbox"]:checked')].map((el) => el.value);
}

function fillSelects() {
  fillProxyChoices("f", $("fProxy").value);
  if ($("batchMask").open) fillProxyChoices("b", $("bProxy").value);

  const modBox = $("fModule");
  if (modBox && !modBox.children.length) {
    renderModuleCheckboxes("fModule", defaultNewWindowModule() ? [defaultNewWindowModule()] : []);
  }
}

$("confirmProfile").onclick = async () => {
  const form = profileForm;
  if (!form || form.saving || form.generatingPreset) return;
  const name = $("fName").value.trim();
  if (!name) return reportNameError("请填写窗口名称");
  if (Array.from(name).length > 120) return reportNameError("窗口名称最多 120 个字符");
  const selectedModules = readModuleCheckboxes("fModule");
  if (!state.editingId && !selectedModules.length) {
    toast("请至少选择 1 个所属模块", true);
    $("fModule")?.querySelector('input[type="checkbox"]')?.focus();
    return;
  }
  if (!validateProxyChoice("f") || !validatePrivacyChoices("f") || !updatePlatformPreviewActions("f", true) || !validateUserAgent("f", true)) return;
  flushActiveSocialCredDraft();
  const selPlats = getSelectedSocialPlatformList();
  const primaryDraft = getSocialCredDraft(selPlats[0] || "__default__");
  const payload = {
    name,
    ...engineSettings("f", !state.editingId),
    startup_page: $("fStartupPage").value,
    startup_urls: $("fStartupPage").value === "custom" ? parseStartupUrlsInput("f") : [],
    block_images: $("fBlockImages").checked,
    module: selectedModules.join(","),
    modules: selectedModules,
    headless: $("fHeadless").value === "1",
    remark: $("fRemark").value.trim(),
    social_platform: $("fSocialPlatform").value,
    account_username: primaryDraft.username,
    tags: ($("fTags")?.value || "").split(",").map((x) => x.trim()).filter(Boolean),
  };
  if (primaryDraft.password) payload.account_password = primaryDraft.password;
  else if (!state.editingId) payload.account_password = "";
  if (primaryDraft.totp_secret) payload.totp_secret = primaryDraft.totp_secret;
  else if (!state.editingId) payload.totp_secret = "";
  if (selPlats.length) {
    payload.platform_credentials = selPlats.map((pk) => {
      const d = getSocialCredDraft(pk);
      const entry = { platform: pk, username: d.username };
      if (d.site_url) entry.site_url = d.site_url;
      if (d.password) entry.password = d.password;
      if (d.totp_secret) entry.totp_secret = d.totp_secret;
      return entry;
    });
  }
  form.saving = true;
  renderPresetAction();
  try {
    const customHost = $("fCustomHost").value.trim();
    const customPort = Number($("fCustomPort").value);
    const rawPaste = $("fProxyPaste").value.trim();
    if (!customHost && rawPaste) {
      const parsed = await api("/proxies/parse", { method: "POST", body: JSON.stringify({ text: rawPaste }) });
      fillInlineCustomProxyFields(parsed);
    }
    if ($("fCustomHost").value.trim()) {
      const pHost = $("fCustomHost").value.trim();
      const pPort = Number($("fCustomPort").value);
      if (!pPort || pPort < 1 || pPort > 65535) {
        showEditorSection("profileNetwork");
        $("fCustomPort").focus();
        throw new Error("自定义代理端口须在 1–65535 之间");
      }
      const createdProxy = await api("/proxies", {
        method: "POST",
        body: JSON.stringify({
          name: $("fCustomProxyName").value.trim() || `${pHost}:${pPort}`,
          protocol: $("fCustomProto").value,
          host: pHost,
          port: pPort,
          username: $("fCustomUser").value.trim() || null,
          password: $("fCustomPass").value || null,
        }),
      });
      payload.proxy_id = createdProxy.id;
      api(`/proxies/${createdProxy.id}/check?channel=${encodeURIComponent($("fProxyChannel").value)}`, { method: "POST" })
        .then(() => { refreshProxies(); refresh({ silent: true }); })
        .catch(() => {});
    }
    if (state.editingId) {
      const saved = await api(`/profiles/${state.editingId}`, { method: "PATCH", body: JSON.stringify(payload) });
      state.profiles = state.profiles.map(profile => profile.id === saved.id ? saved : profile);
      toast("已保存");
    } else {
      await api("/profiles", { method: "POST", body: JSON.stringify(payload) });
      toast("创建成功");
    }
    if (profileForm === form) closeModal("profileMask");
    await refreshProxies();
    await refresh();
  } catch (err) {
    if (profileForm !== form) return;
    if (err.code === "PROFILE_NAME_EXISTS") return reportNameError("已有同名窗口，请换一个名称");
    toast(err.message, true);
  } finally {
    form.saving = false;
    if (profileForm === form) renderPresetAction();
  }
};

function openChromiumSettingsDraft(section = "profileFingerprint") {
  return openProfileModal(null, {engine: "chromium", section});
}
$("createMenuBtn").onclick = (e) => {
  openPop(e.currentTarget, `
    <button data-create="chromium-auto">${icon("bolt")}一键生成自洽指纹窗口</button>
    <button data-create="email-window"><span class="social-opt-ico" style="width:16px;height:16px;border-radius:4px;background:#EA4335;display:inline-flex;align-items:center;justify-content:center;flex:none">${brandIcon("gmail")}</span>创建独立邮箱窗口</button>
    <button data-create="single">${icon("plus")}创建空白自定义窗口</button>
    <button data-create="chromium">${icon("finger")}精细调节窗口指纹</button>
    <button data-create="batch">${icon("copy")}批量创建</button>
    <div class="sep"></div>
    <button data-create="import">${icon("import")}从 JSON 导入</button>
    <button data-create="export">${icon("export")}导出全部配置</button>
  `, { align: "right" });
};
pop.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-create]");
  if (!btn) return;
  closePop();
  const what = btn.dataset.create;
  if (what === "single") openProfileModal();
  if (what === "chromium-auto") openProfileModal(null, {engine: "chromium", section: "profileBasics", autoPreset: true});
  if (what === "email-window") {
    await openProfileModal(null, {engine: "chromium", section: "profileSocial", autoPreset: true});
    setSelectedSocialPlatforms(["gmail"], "gmail");
    if (!$("fName").value.trim()) {
      $("fName").value = "Gmail · 独立邮箱窗";
      updateEditorName();
    }
    $("fStartupPage").value = "custom";
    $("fStartupUrls").value = "https://mail.google.com/";
    renderStartupHint("f");
  }
  if (what === "chromium") openChromiumSettingsDraft();
  if (what === "batch") openBatchModal();
  if (what === "import") $("importFile").click();
  if (what === "export") exportProfiles();
});

/* ---------------- 批量创建 ---------------- */
function openBatchModal() {
  fillBatchSelects();
  $("bCount").value = 5;
  $("bPrefix").value = "";
  $("bStart").value = 1;
  $("bEngine").value = "chromium";
  $("bEngine").disabled = true;
  $("bLocalFonts").value = "standard";
  $("bMediaCapture").value = "standard";
  $("bGeolocation").value = "standard";
  $("bWebrtcPolicy").value = "standard";
  $("bAutoChromiumPreset").checked = true;
  $("bStartupPage").value = "default";
  $("bStartupUrls").value = "";
  renderStartupHint("b");
  $("bBlockImages").value = "0";
  setEngineFields("b", {});
  if ($("bTags")) $("bTags").value = "";
  const check = $("batchPreview");
  check.textContent = "";
  openModal("batchMask");
  updateBatchPreview();
}
function updateBatchPreview() {
  const count = Math.max(1, Math.min(200, Number($("bCount").value) || 1));
  const prefix = $("bPrefix").value.trim() || "环境";
  const start = Math.max(1, Number($("bStart").value) || 1);
  const pad = (n) => String(n).padStart(String(start + count - 1).length, "0");
  const names = Array.from({ length: Math.min(count, 3) }, (_, i) => `${prefix}-${pad(start + i)}`);
  $("batchPreview").textContent = count > 3
    ? `${names.join("、")} … 共 ${count} 个`
    : names.join("、");
}
["bCount", "bPrefix", "bStart"].forEach((id) => {
  $(id).addEventListener("input", updateBatchPreview);
});
function fillBatchSelects() {
  const current = readModuleCheckboxes("bModule");
  const initial = current.length ? current : (defaultNewWindowModule() ? [defaultNewWindowModule()] : []);
  renderModuleCheckboxes("bModule", initial);
}
$("confirmBatch").onclick = async () => {
  const batchModules = readModuleCheckboxes("bModule");
  if (!batchModules.length) {
    toast("请至少选择 1 个所属模块", true);
    $("bModule")?.querySelector('input[type="checkbox"]')?.focus();
    return;
  }
  if (!validateProxyChoice("b") || !validatePrivacyChoices("b") || !updatePlatformPreviewActions("b", true) || !validateUserAgent("b", true)) return;
  const count = Math.max(1, Math.min(200, Number($("bCount").value) || 1));
  const prefix = $("bPrefix").value.trim() || "环境";
  const start = Math.max(1, Number($("bStart").value) || 1);
  const pad = (n) => String(n).padStart(String(start + count - 1).length, "0");
  const base = {
    ...engineSettings("b", true),
    module: batchModules.join(","),
    modules: batchModules,
    headless: $("bHeadless").value === "1",
    startup_page: $("bStartupPage").value,
    startup_urls: $("bStartupPage").value === "custom" ? parseStartupUrlsInput("b") : [],
    block_images: $("bBlockImages").value === "1",
    tags: ($("bTags")?.value || "").split(",").map((x) => x.trim()).filter(Boolean),
    remark: "",
  };
  const autoChromium = $("bEngine").value === "chromium" && $("bAutoChromiumPreset").checked;
  const btn = $("confirmBatch");
  btn.disabled = true;
  btn.textContent = `创建中 0/${count}`;
  let ok = 0, failed = 0, firstError = "";
  for (let i = 0; i < count; i++) {
    try {
      let rowPayload = { ...base, name: `${prefix}-${pad(start + i)}` };
      if (autoChromium) {
        const preset = await api("/chromium/fingerprint-preset", {
          method: "POST",
          body: JSON.stringify({
            os_family: "auto",
            chromium_version: base.chromium_version || "",
            proxy_id: base.proxy_id || null,
          }),
        });
        const canGeoAuto = !$("bGeolocation").disabled && !$("bGeolocation").querySelector('[value="auto"]')?.disabled;
        const canWebrtcProxy = !$("bWebrtcPolicy").disabled && !$("bWebrtcPolicy").querySelector('[value="proxy"]')?.disabled;
        rowPayload = {
          ...rowPayload,
          chromium_platform: rowPayload.chromium_platform || ($("bChromiumPlatform").disabled ? "" : preset.chromium_platform),
          chromium_user_agent: rowPayload.chromium_user_agent || ($("bUserAgent").disabled ? "" : preset.chromium_user_agent),
          chromium_webgl: rowPayload.chromium_webgl || ($("bChromiumWebgl").disabled ? "" : preset.chromium_webgl),
          chromium_screen: rowPayload.chromium_screen || ($("bChromiumScreen").disabled ? "" : preset.chromium_screen),
          browser_window_size: rowPayload.browser_window_size || ($("bBrowserWindowSize").disabled ? "" : preset.browser_window_size),
          browser_language: rowPayload.browser_language || ($("bBrowserLanguage").disabled ? "" : preset.browser_language),
          browser_timezone: rowPayload.browser_timezone || ($("bBrowserTimezone").disabled ? "" : preset.browser_timezone),
          chromium_hardware_concurrency: rowPayload.chromium_hardware_concurrency || ($("bHardwareConcurrency").disabled ? 0 : preset.chromium_hardware_concurrency),
          chromium_device_memory: rowPayload.chromium_device_memory || ($("bDeviceMemory").disabled ? 0 : preset.chromium_device_memory),
          chromium_canvas_noise: rowPayload.chromium_canvas_noise || (!$("bCanvasNoise").disabled && Boolean(preset.chromium_canvas_noise)),
          chromium_audio_noise: rowPayload.chromium_audio_noise || (!$("bAudioNoise").disabled && Boolean(preset.chromium_audio_noise)),
          geolocation: rowPayload.geolocation !== "standard" ? rowPayload.geolocation : (canGeoAuto ? preset.geolocation : "standard"),
          webrtc_policy: rowPayload.webrtc_policy !== "standard" ? rowPayload.webrtc_policy : (canWebrtcProxy ? preset.webrtc_policy : "standard"),
        };
      }
      await api("/profiles", {
        method: "POST",
        body: JSON.stringify(rowPayload),
      });
      ok++;
    } catch (err) {
      if (!failed) firstError = err.message;
      failed++;
    }
    btn.textContent = `创建中 ${i + 1}/${count}`;
  }
  btn.disabled = false;
  btn.textContent = "开始创建";
  closeModal("batchMask");
  toast(`创建 ${ok} 个${failed ? `，失败 ${failed} 个。首条错误：${firstError}` : ""}`, failed > 0);
  await refresh();
};

/* ---------------- 导入导出 ---------------- */
async function exportProfiles(ids = null) {
  try {
    const options = { headers: { Authorization: "Bearer " + TOKEN } };
    if (ids !== null) {
      options.method = "POST";
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify({ ids });
    }
    const res = await fetch("/api/v1/export/profiles", options);
    const payload = await res.json();
    if (!res.ok) {
      if (payload.error?.code === "PROFILE_SELECTION_CHANGED") {
        for (const id of payload.error.missing_ids) state.selected.delete(id);
        await refresh({ silent: true });
      }
      throw new Error(payload.error?.message || `导出失败 (${res.status})`);
    }
    if (!Array.isArray(payload.profiles)) throw new Error("导出文件缺少环境列表");
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `moltskin-profiles-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
    toast(`已导出 ${payload.profiles.length} 个环境`);
  } catch (err) { toast(err.message, true); }
}

$("importFile").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    const result = await api("/import/profiles", { method: "POST", body: JSON.stringify(data) });
    const { created, skipped = [], renamed = [] } = result;
    if (skipped.length || renamed.length) {
      $("importReportSummary").textContent = `已导入 ${created} 个环境，跳过 ${skipped.length} 条。`;
      $("importSkipped").hidden = !skipped.length;
      $("importSkipped").querySelector("ul").innerHTML = skipped.map((item) =>
        `<li>${item.row ? `第 ${esc(item.row)} 条 · ` : ""}${esc(item.name || "未命名")} — ${esc(item.reason)}</li>`).join("");
      $("importRenamed").hidden = !renamed.length;
      $("importRenamed").querySelector("ul").innerHTML = renamed.map((item) =>
        `<li>${esc(item.from)} → ${esc(item.to)}</li>`).join("");
      openModal("importReportMask");
    } else {
      toast(`已导入 ${created} 个环境`);
    }
    await refresh();
  } catch (err) {
    toast(err.message, true);
  } finally {
    e.target.value = "";
  }
});

/* ---------------- 详情 ---------------- */
function webrtcProtectionLabel(p) {
  if (p.webrtc_policy === "proxy") {
    const ip = p.proxy?.exit_ip;
    if (!ip) return "出口 IP 未知，仅禁用非代理 UDP";
    return ip.includes(":") ? "IPv6 出口，仅使用真实 TURN 中继" : "IPv4 出口，可向网站报告配置地址";
  }
  return p.webrtc_policy === "disabled" || p.proxy ? "禁用非代理 UDP" : "标准";
}

let detailId = null;
let verifyRequest = 0;
let detailView = 0;
$("editFingerprint").onclick = () => {
  if (!detailId) return;
  const id = detailId;
  closeModal("detailMask");
  openProfileModal(id, {section: "profileFingerprint"});
};
function openDetail(id, initialFocus = null) {
  const p = state.profiles.find((x) => x.id === id);
  if (!p) return;
  detailId = id;
  detailView++;
  $("detailName").textContent = p.name;
  $("detailSub").textContent = [
    moduleLabelsText(p),
    engineName(p),
    `上次启动版本 · ${lastBrowserVersion(p)}`,
    p.proxy ? "指定代理 · " + (p.proxy.name || proxyLabel(p).text) : "系统网络",
    `打开 ${p.open_count || 0} 次`,
  ].join(" · ");
  $("detailStatus").innerHTML = statusHtml(p);

  $("detailConfigHeading").textContent = "指纹设置";
  $("presetDetails").open = true;
  $("detailFingerprintActions").hidden = false;
  const running = p.status === "running";
  $("editFingerprint").querySelector("span").textContent = running ? "查看指纹设置" : "编辑指纹设置";
  $("detailFingerprintHint").textContent = running ? "关闭此窗口后可修改。" : "";
  const info = state.engine?.chromium;
  const defaultVersion = info?.version ? "跟随本机默认 · " + info.version : "跟随本机默认";
  $("fingerprintPreview").innerHTML = `<div class="kv"><div class="k">启动内核版本</div><div class="v">${esc(p.chromium_version || defaultVersion)}</div></div>
    <div class="kv"><div class="k">运行系统</div><div class="v">${esc([info?.host_os, info?.host_arch].filter(Boolean).join(" · ") || "未提供")}</div></div>
    <div class="kv full"><div class="k">本地兼容性预览设置</div><div class="v">${esc([p.preview_platform || "跟随本机系统", p.preview_architecture || "跟随本机架构", p.preview_platform_version && "系统版本 " + p.preview_platform_version].filter(Boolean).join(" · "))}</div></div>
    <div class="kv full"><div class="k">User-Agent</div><div class="v">${esc(p.chromium_user_agent || "跟随内核默认")}</div></div>
    <div class="kv"><div class="k">网站首选语言</div><div class="v">${esc(regionLabel(p.browser_language) || "浏览器默认")}</div></div>
    <div class="kv"><div class="k">时区</div><div class="v">${esc(regionLabel(p.browser_timezone) || "跟随系统")}</div></div>
    <div class="kv"><div class="k">启动窗口大小</div><div class="v">${esc(regionLabel(p.browser_window_size) || "浏览器默认")}</div></div>
    <div class="kv"><div class="k">屏幕分辨率与像素比</div><div class="v">${esc(regionLabel(p.chromium_screen) || "跟随系统")}</div></div>
    <div class="kv"><div class="k">运行平台与架构</div><div class="v">${esc(regionLabel(p.chromium_platform) || "跟随系统")}</div></div>
    <div class="kv"><div class="k">WebGL 显卡型号</div><div class="v">${esc(webglLabel(p.chromium_webgl) || "跟随系统")}</div></div>
    <div class="kv"><div class="k">Canvas 与 WebGL 像素噪声</div><div class="v">${p.chromium_canvas_noise ? "开启" : "关闭"}</div></div>
    <div class="kv"><div class="k">AudioContext 指纹噪声</div><div class="v">${p.chromium_audio_noise ? "开启" : "关闭"}</div></div>
    <div class="kv"><div class="k">本机字体访问</div><div class="v">${fontsLabel(p)}</div></div>
    <div class="kv"><div class="k">Canvas 像素读取</div><div class="v">${p.canvas_readback === "blocked" ? "限制读取" : "标准"}</div></div>
    <div class="kv"><div class="k">WebGL 显卡信息</div><div class="v">${p.webgl_debug_info === "blocked" ? "限制读取" : "标准"}</div></div>
    <div class="kv"><div class="k">摄像头和麦克风</div><div class="v">${p.media_capture === "blocked" ? "始终阻止" : "由网站请求授权"}</div></div>
    <div class="kv"><div class="k">地理位置</div><div class="v">${p.geolocation === "blocked" ? "始终阻止" : p.geolocation === "auto" ? "跟随代理 IP 自动拟真" : p.geolocation === "custom" ? esc(`自定义 (${p.geolocation_latitude}, ${p.geolocation_longitude})`) : "由网站请求授权"}</div></div>
    <div class="kv"><div class="k">WebRTC 公网 IP 保护设置</div><div class="v">${webrtcProtectionLabel(p)}</div></div>
    <div class="kv"><div class="k">启动页面</div><div class="v">${p.startup_page === "restore" ? "恢复上次打开的标签页" : p.startup_page === "custom" ? esc(`自定义 (${(p.startup_urls || []).length} 个标签)`) : p.startup_page === "dashboard" ? "管理首页" : p.startup_page === "blank" ? "空白页" : "沿用默认设置"}</div></div>
    <div class="kv"><div class="k">启动方式</div><div class="v">${p.headless ? "无头（后台）" : "有头（显示窗口）"}</div></div>
    <div class="kv"><div class="k">逻辑处理器数量</div><div class="v">${p.chromium_hardware_concurrency ? esc(p.chromium_hardware_concurrency) + " 核" : "由 Chromium 分配"}</div></div>
    <div class="kv"><div class="k">设备内存容量</div><div class="v">${p.chromium_device_memory ? esc(p.chromium_device_memory) + " GiB" : "由 Chromium 分配"}</div></div>
    <div class="kv"><div class="k">网页可读取的硬件信息</div><div class="v">${p.hardware_reporting === "limited" ? "最多 4 个逻辑处理器、4 GiB 近似设备内存" : "Chromium 默认"}</div></div>
    <div class="kv"><div class="k">渲染进程上限</div><div class="v">${p.chromium_renderer_limit ? esc(p.chromium_renderer_limit) + " 个进程" : "由 Chromium 分配"}</div></div>
    <div class="kv"><div class="k">JS 老生代堆上限</div><div class="v">${p.chromium_js_heap_mb ? esc(p.chromium_js_heap_mb) + " MiB" : "由 Chromium 分配"}</div></div>
    <div class="kv"><div class="k">静音播放</div><div class="v">${p.chromium_mute_audio ? "开启" : "关闭"}</div></div>`;

  $("selfTestResult").innerHTML = "";
  $("selfTestBtn").disabled = running;
  $("selfTestBtn").textContent = running ? "请先关闭环境" : "运行自检";
  openModal("detailMask", initialFocus);
  runVerify(id);
  loadDetailExtensions(id);
  loadCookieSummary(id);
  loadStateSize(id);
  loadCloudDetail(id);
}

async function runVerify(id) {
  const request = ++verifyRequest;
  const box = $("consistency");
  box.textContent = "正在读取检查结果…";
  box.setAttribute("aria-busy", "true");
  try {
    const data = await api(`/profiles/${id}/verify`, { method: "POST" });
    if (request !== verifyRequest || detailId !== id) return;
    const measured = data.checks.filter((check) => check.source === "runtime");
    const other = data.checks.filter((check) => check.source !== "runtime");
    let note = "当前配置还没有实测记录。启动环境后，刷新结果即可查看。";
    if (data.measured_at) {
      note = `最近一次启动采样 · ${fmtTime(data.measured_at)}`;
    } else if (!("measured_at" in data) && !measured.length) {
      note = "当前服务只提供配置记录。更新并重启本机服务后，启动环境即可采样。";
    }
    let html = `<p class="hint">${esc(note)}</p>`;
    if (measured.length) {
      measured.sort((a, b) => Number(b.status === "mismatch") - Number(a.status === "mismatch"));
      const rows = measured.map((check) => {
        const { status } = check;
        const label = status === "match" ? "一致" : status === "mismatch" ? "不一致" : "未验证";
        return `<tr class="${status === "mismatch" ? "mismatch-row" : ""}">
          <th scope="row">${esc(check.name)}</th><td>${esc(check.expected ?? "—")}</td>
          <td>${esc(check.observed ?? "—")}</td><td><span class="check-state ${esc(status)}">${label}</span></td></tr>`;
      }).join("");
      html += `<table class="comparison-table" aria-label="预设值与浏览器实测值对照">
        <thead><tr><th scope="col">项目</th><th scope="col">预设值</th>
        <th scope="col">实测值</th><th scope="col">结果</th></tr></thead><tbody>${rows}</tbody></table>`;
    }
    if (other.length) {
      html += '<h4>配置与代理检查</h4>' + other.map((check) => {
        const known = check.source === "proxy" || check.source === "configuration";
        const status = known && check.ok === true ? "match" : known && check.ok === false ? "mismatch" : "";
        const label = status === "match" ? "正常" : status === "mismatch" ? "需检查" : known ? "未验证" : "配置记录";
        return `<div class="check-row"><div>${esc(check.name)}<span class="detail">${esc(check.detail)}</span></div>
          <span class="check-state ${status}">${label}</span></div>`;
      }).join("");
    }
    if (data.warnings?.length) html += `<div class="check-warning">${data.warnings.map(esc).join("<br>")}</div>`;
    box.innerHTML = html;
  } catch (err) {
    if (request === verifyRequest && detailId === id) box.innerHTML = `<div class="check-warning">${esc(err.message)}</div>`;
  } finally {
    if (request === verifyRequest && detailId === id) box.removeAttribute("aria-busy");
  }
}

$("recheckBtn").onclick = () => detailId && runVerify(detailId);
$("selfTestBtn").onclick = async () => {
  if (!detailId) return;
  const view = detailView;
  const btn = $("selfTestBtn");
  btn.disabled = true;
  btn.textContent = "运行中（约 20 秒）…";
  $("selfTestResult").innerHTML = '<div class="muted">正在打开 CreepJS 并截图…</div>';
  try {
    const data = await api(`/profiles/${detailId}/self-test`, { method: "POST" });
    if (detailView !== view) return;
    $("selfTestResult").innerHTML = `
      <img src="${esc(data.image_url)}" alt="CreepJS 自检截图">
      <div class="selftest-meta">${esc(data.url)} · ${esc(fmtTime(data.created_at))}</div>`;
  } catch (err) {
    if (detailView === view) $("selfTestResult").innerHTML = `<div class="check-warning">${esc(err.message)}</div>`;
  } finally {
    if (detailView === view) {
      btn.disabled = false;
      btn.textContent = "重新自检";
    }
  }
};



/* ---------------- 所属模块：设置 / 概览 ---------------- */
async function openModulePicker(ids) {
  const first = state.profiles.find((p) => p.id === ids[0]);
  const initial = ids.length === 1 ? profileModulesOf(first) : [];
  const res = await askChoose({
    title: "设置所属模块（可多选）",
    label: ids.length > 1 ? `勾选目标模块（共 ${ids.length} 个窗口）` : `勾选目标模块 · ${first?.name || ""}`,
    multi: true,
    options: MODULES.map((m) => ({ value: m.key, title: m.label, hint: m.hint, label: `${m.label} · ${m.hint}` })),
    values: initial,
  });
  if (!res) return;
  const chosen = Array.isArray(res.values) ? res.values : [];
  if (!chosen.length) {
    toast("请至少勾选 1 个所属模块", true);
    return;
  }
  try {
    await api("/profiles/batch", {
      method: "POST",
      body: JSON.stringify({ action: "module", ids, modules: chosen, module: chosen.join(",") }),
    });
    toast(`已设为「${moduleLabelsText(chosen)}」`);
    await refresh({ silent: true });
  } catch (err) { toast(err.message, true); }
}

/* ---------------- 拖拽上下调整窗口序号 ---------------- */
(function initProfileRowDragReorder() {
  const tbody = $("rows");
  if (!tbody) return;
  let dragId = null;
  let dragBlocked = false;
  let dropTargetId = null;
  let dropAfter = false;

  const clearDragMarks = () => {
    tbody.querySelectorAll("tr.is-dragging, tr.drag-over-top, tr.drag-over-bottom").forEach((tr) => {
      tr.classList.remove("is-dragging", "drag-over-top", "drag-over-bottom");
    });
  };

  tbody.addEventListener("pointerdown", (e) => {
    dragBlocked = Boolean(e.target.closest("input, button, a, select, textarea, .group-cell"));
  });

  tbody.addEventListener("dragstart", (e) => {
    const tr = e.target.closest("tr[data-profile-id]");
    if (!tr || dragBlocked) {
      e.preventDefault();
      return;
    }
    dragId = tr.dataset.profileId;
    dropTargetId = null;
    tr.classList.add("is-dragging");
    if (e.dataTransfer) {
      e.dataTransfer.effectAllowed = "copyMove";
      e.dataTransfer.setData("text/plain", dragId);
      e.dataTransfer.setData("application/x-moltskin-agent-drop", JSON.stringify({ type: "profile", id: dragId }));
    }
  });

  tbody.addEventListener("dragover", (e) => {
    if (!dragId) return;
    const tr = e.target.closest("tr[data-profile-id]");
    if (!tr || tr.dataset.profileId === dragId) return;
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
    const rect = tr.getBoundingClientRect();
    const after = e.clientY > rect.top + rect.height / 2;
    if (dropTargetId === tr.dataset.profileId && dropAfter === after) return;
    tbody.querySelectorAll("tr.drag-over-top, tr.drag-over-bottom").forEach((row) => {
      row.classList.remove("drag-over-top", "drag-over-bottom");
    });
    dropTargetId = tr.dataset.profileId;
    dropAfter = after;
    tr.classList.add(after ? "drag-over-bottom" : "drag-over-top");
  });

  tbody.addEventListener("dragend", () => {
    dragId = null;
    dropTargetId = null;
    dragBlocked = false;
    clearDragMarks();
  });

  tbody.addEventListener("drop", async (e) => {
    if (!dragId) return;
    e.preventDefault();
    const tr = e.target.closest("tr[data-profile-id]");
    const targetId = tr?.dataset.profileId || dropTargetId;
    const srcId = dragId;
    const after = tr ? (e.clientY > tr.getBoundingClientRect().top + tr.getBoundingClientRect().height / 2) : dropAfter;
    dragId = null;
    dropTargetId = null;
    clearDragMarks();
    if (!targetId || srcId === targetId) return;

    const visibleIds = [...tbody.querySelectorAll("tr[data-profile-id]")].map((r) => r.dataset.profileId);
    const fromIdx = visibleIds.indexOf(srcId);
    if (fromIdx < 0) return;
    const nextVisible = visibleIds.filter((id) => id !== srcId);
    let toIdx = nextVisible.indexOf(targetId);
    if (toIdx < 0) return;
    if (after) toIdx += 1;
    nextVisible.splice(toIdx, 0, srcId);
    if (nextVisible.every((id, i) => id === visibleIds[i])) return;

    // Optimistic local sort_order update matching backend slot replacement
    const globalOrder = orderedProfilesList().map((p) => p.id);
    const visSet = new Set(nextVisible);
    let vi = 0;
    const newGlobal = globalOrder.map((id) => (visSet.has(id) ? nextVisible[vi++] : id));
    const orderMap = new Map(newGlobal.map((id, i) => [id, i + 1]));
    for (const p of state.profiles) {
      if (orderMap.has(p.id)) p.sort_order = orderMap.get(p.id);
    }
    state.sort = "sequence";
    state.order = "asc";
    renderList();

    try {
      await api("/profiles/reorder", { method: "POST", body: JSON.stringify({ ids: nextVisible }) });
      toast("窗口序号已更新");
      await refresh({ silent: true });
    } catch (err) {
      toast(err.message || "调整序号失败", true);
      await refresh({ silent: true });
    }
  });
})();
