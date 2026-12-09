/* ---------------- DeepSeek 多窗口 AI 中控 Side Agent（记忆库 · 多窗监视器 · 五类交互卡片） ---------------- */
const AGENT_MODE_HINTS = {
  confirm_account: "审批模式：操作账号与最终发布前均需人工确认，可在卡片中直接改稿。",
  confirm_publish: "自动模式：开窗与写草稿自动执行，仅在最终发布前请你确认。",
  auto: "Solo模式：全程自主并发操控，实时画面同步回传，可随时中断。",
};

const AGENT_PLATFORMS = {
  x: ["x", "#09090b"],
  twitter: ["x", "#09090b"],
  tiktok: ["tiktok", "#09090b"],
  instagram: ["instagram", "linear-gradient(135deg, #f58529, #dd2a7b 55%, #8134af)"],
  facebook: ["facebook", "#0866FF"],
  reddit: ["reddit", "#FF4500"],
  youtube: ["youtube", "#FF0000"],
  discord: ["discord", "#5865F2"],
  linkedin: ["linkedin", "#0A66C2"],
  telegram: ["telegram", "#26A5E4"],
  pinterest: ["pinterest", "#BD081C"],
  amazon: ["amazon", "#232F3E"],
  tiktok_shop: ["tiktok", "#0f172a"],
  shopify: ["shopify", "#5E8E3E"],
  shopee: ["shopee", "#EE4D2D"],
  temu: ["temu", "#FB7701"],
  ebay: ["ebay", "#0064D2"],
  etsy: ["etsy", "#F1641E"],
  walmart: ["walmart", "#0071CE"],
  chatgpt: ["chatgpt", "#10a37f"],
  claude: ["claude", "#d97757"],
  gemini: ["gemini", "linear-gradient(135deg, #3186FF, #7A5AF8 55%, #D96570)"],
  grok: ["grok", "#09090b"],
  perplexity: ["perplexity", "#20808d"],
  deepseek: ["deepseek", "#4d6bfe"],
  gmail: ["gmail", "#EA4335"],
  outlook: ["outlook", "#0078D4"],
  protonmail: ["protonmail", "#6D4AFF"],
  yahoo: ["yahoo", "#6001D2"],
  email: ["email", "#0284c7"],
};
const AGENT_PLATFORM_NAMES = {
  x: "X", twitter: "X", tiktok: "TikTok", instagram: "Instagram", facebook: "Facebook", reddit: "Reddit",
  youtube: "YouTube", discord: "Discord", linkedin: "LinkedIn", telegram: "Telegram", pinterest: "Pinterest",
  amazon: "Amazon", tiktok_shop: "TikTok Shop", shopify: "Shopify", shopee: "Shopee", temu: "Temu",
  ebay: "eBay", etsy: "Etsy", walmart: "Walmart",
  chatgpt: "ChatGPT", claude: "Claude", gemini: "Gemini", grok: "Grok", perplexity: "Perplexity", deepseek: "DeepSeek",
  gmail: "Gmail", outlook: "Outlook", protonmail: "Proton", yahoo: "Yahoo", email: "企业邮箱",
};

function agentAvatar(p, small = false) {
  const keys = parseProfilePlatforms(p).filter((k) => AGENT_PLATFORMS[k]);
  if (keys.length === 1) {
    const hit = AGENT_PLATFORMS[keys[0]];
    return `<span class="agent-avatar${small ? " sm" : ""}" style="background:${hit[1]}" aria-hidden="true">${brandIcon(hit[0])}</span>`;
  }
  if (keys.length > 1) {
    if (small) {
      const chips = keys.slice(0, 3).map((k) => {
        const hit = AGENT_PLATFORMS[k];
        return `<span class="agent-avatar sm" style="background:${hit[1]}">${brandIcon(hit[0])}</span>`;
      }).join("");
      return `<span class="agent-avatar-stack" aria-hidden="true">${chips}</span>`;
    }
    const cells = keys.slice(0, 4).map((k) => {
      const hit = AGENT_PLATFORMS[k];
      return `<span style="background:${hit[1]}">${brandIcon(hit[0])}</span>`;
    }).join("");
    return `<span class="agent-avatar-mosaic" aria-hidden="true">${cells}</span>`;
  }
  return `<span class="agent-avatar neutral${small ? " sm" : ""}" aria-hidden="true">${icon("window")}</span>`;
}

function monitorPlatformIcon(p) {
  const keys = parseProfilePlatforms(p).filter((k) => AGENT_PLATFORMS[k]);
  if (!keys.length) return "";
  const hit = AGENT_PLATFORMS[keys[0]];
  return `<span class="mon-plat-ico" style="background:${hit[1]}" aria-hidden="true">${brandIcon(hit[0])}</span>`;
}

function agentProfileMain(p) {
  const plat = parseProfilePlatforms(p).map((k) => AGENT_PLATFORM_NAMES[k]).filter(Boolean).join(" / ");
  const subParts = [];
  if (p?.account_username) subParts.push(`<span class="mono">${esc(p.account_username)}</span>`);
  if (plat) subParts.push(`<span>${esc(plat)}</span>`);
  if (p?.proxy) subParts.push(`<span>${esc(p.proxy)}</span>`);
  const sub = subParts.join('<i class="agent-prof-dot"></i>');
  return `<div class="agent-prof-main">
    <div class="agent-prof-line">
      <span class="agent-prof-seq">#${esc(p?.seq ?? "?")}</span>
      <strong>${esc(p?.name || p?.id || "未知窗口")}</strong>
      ${p?.has_memory || p?.persona_brief ? `<span class="agent-mem-chip" title="${esc(p?.persona_brief || "已保存窗口记忆")}">已设记忆</span>` : ""}
    </div>
    ${sub ? `<div class="agent-prof-sub">${sub}</div>` : ""}
  </div>`;
}

function agentProfileState(p) {
  const on = p?.status === "running";
  return `<span class="agent-prof-state${on ? " on" : ""}">${on ? "运行中" : "未打开"}</span>`;
}

function agentStepIcon(stateName) {
  if (stateName === "ok") return icon("check");
  if (stateName === "err") return icon("x");
  return "";
}

function agentResolvedHtml(ok, text) {
  return `<span class="agent-resolved ${ok ? "ok" : "no"}">${icon(ok ? "check" : "x")}${esc(text)}</span>`;
}

const FALLBACK_AGENT_PROVIDERS = [
  { id: "deepseek", name: "DeepSeek", default_base_url: "https://api.deepseek.com", base_url: "https://api.deepseek.com", key_placeholder: "sk-…", has_api_key: false, masked_key: "", selected_model: "deepseek-chat", models: [{ id: "deepseek-chat", label: "DeepSeek V4.1 Flash" }, { id: "deepseek-reasoner", label: "DeepSeek R1" }] },
  { id: "openai", name: "OpenAI", default_base_url: "https://api.openai.com/v1", base_url: "https://api.openai.com/v1", key_placeholder: "sk-proj-…", has_api_key: false, masked_key: "", selected_model: "gpt-4.1", models: [{ id: "gpt-4.1", label: "GPT-4.1" }, { id: "gpt-4.1-mini", label: "GPT-4.1 Mini" }, { id: "gpt-4o", label: "GPT-4o" }, { id: "o4-mini", label: "o4-mini" }] },
  { id: "anthropic", name: "Anthropic Claude", default_base_url: "https://api.anthropic.com/v1", base_url: "https://api.anthropic.com/v1", key_placeholder: "sk-ant-…", has_api_key: false, masked_key: "", selected_model: "claude-sonnet-4-20250514", models: [{ id: "claude-sonnet-4-20250514", label: "Claude Sonnet 4" }, { id: "claude-3-7-sonnet-latest", label: "Claude 3.7 Sonnet" }, { id: "claude-3-5-haiku-latest", label: "Claude 3.5 Haiku" }] },
  { id: "gemini", name: "Google Gemini", default_base_url: "https://generativelanguage.googleapis.com/v1beta/openai", base_url: "https://generativelanguage.googleapis.com/v1beta/openai", key_placeholder: "AIzaSy…", has_api_key: false, masked_key: "", selected_model: "gemini-2.5-flash", models: [{ id: "gemini-2.5-flash", label: "Gemini 2.5 Flash" }, { id: "gemini-2.5-pro", label: "Gemini 2.5 Pro" }] },
  { id: "qwen", name: "通义千问 (百炼)", default_base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1", base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1", key_placeholder: "sk-…", has_api_key: false, masked_key: "", selected_model: "qwen-plus", models: [{ id: "qwen-plus", label: "Qwen-Plus" }, { id: "qwen-max", label: "Qwen-Max" }, { id: "qwen3-235b-a22b", label: "Qwen3-235B" }] },
  { id: "volcengine", name: "火山方舟 (豆包)", default_base_url: "https://ark.cn-beijing.volces.com/api/v3", base_url: "https://ark.cn-beijing.volces.com/api/v3", key_placeholder: "API Key…", has_api_key: false, masked_key: "", selected_model: "doubao-seed-1-6-250615", models: [{ id: "doubao-seed-1-6-250615", label: "Doubao Seed 1.6" }, { id: "doubao-1-5-pro-32k-250115", label: "Doubao 1.5 Pro" }] },
  { id: "moonshot", name: "Moonshot (Kimi)", default_base_url: "https://api.moonshot.cn/v1", base_url: "https://api.moonshot.cn/v1", key_placeholder: "sk-…", has_api_key: false, masked_key: "", selected_model: "kimi-k2-0711-preview", models: [{ id: "kimi-k2-0711-preview", label: "Kimi K2" }, { id: "moonshot-v1-128k", label: "Moonshot v1 128K" }] },
  { id: "openrouter", name: "OpenRouter", default_base_url: "https://openrouter.ai/api/v1", base_url: "https://openrouter.ai/api/v1", key_placeholder: "sk-or-v1-…", has_api_key: false, masked_key: "", selected_model: "anthropic/claude-sonnet-4", models: [{ id: "anthropic/claude-sonnet-4", label: "Claude Sonnet 4 · OR" }, { id: "openai/gpt-4.1", label: "GPT-4.1 · OR" }, { id: "google/gemini-2.5-pro", label: "Gemini 2.5 Pro · OR" }, { id: "deepseek/deepseek-chat-v3-0324", label: "DeepSeek V3 · OR" }] },
  { id: "custom", name: "自定义兼容接口", default_base_url: "https://api.openai.com/v1", base_url: "https://api.openai.com/v1", key_placeholder: "sk-…（本地 Ollama 可填 local）", has_api_key: false, masked_key: "", selected_model: "gpt-4o-mini", models: [{ id: "gpt-4o-mini", label: "gpt-4o-mini (示例)" }] },
];

const agentState = {
  open: false,
  wide: false,
  _wideInit: false,
  monitorHiddenByUser: false,
  sessionId: "",
  title: "新对话",
  mode: "confirm_account",
  provider: "deepseek",
  providerName: "DeepSeek",
  baseUrl: "https://api.deepseek.com",
  model: "deepseek-chat",
  modelLabel: "DeepSeek V4.1 Flash",
  hasApiKey: false,
  maskedKey: "",
  providers: FALLBACK_AGENT_PROVIDERS.map((p) => ({ ...p, models: p.models.map((m) => ({ ...m })) })),
  streaming: false,
  abortCtrl: null,
  pinnedIds: [],
  attachedEndpoints: [],
  windowFrames: new Map(), // profile_id -> { profile, preview_image }
  activeMonitorPid: "",
  monitorGrid: false,
  userChoseSingle: false,
  activeAiCalls: new Map(), // call_id -> string[] (profile_ids)
  aiHoldUntil: new Map(),   // profile_id -> timestamp ms
  aiHoldTimers: new Map(),  // profile_id -> timeout id
  awaitingConfirmPids: new Set(),
};

function getAgentProviders() {
  return Array.isArray(agentState.providers) && agentState.providers.length
    ? agentState.providers
    : FALLBACK_AGENT_PROVIDERS;
}

function findAgentProvider(providerId) {
  const list = getAgentProviders();
  return list.find((p) => p.id === providerId) || list[0];
}

function renderComposerModelSelect() {
  const sel = $("agentModelSelect");
  if (!sel) return;
  const list = getAgentProviders();
  const visibleProviders = list.filter((p) => p.has_api_key || p.id === agentState.provider);
  const groupsHtml = visibleProviders.map((p) => {
    const models = Array.isArray(p.models) ? [...p.models] : [];
    if (p.id === agentState.provider && agentState.model && !models.some((m) => m.id === agentState.model)) {
      models.unshift({ id: agentState.model, label: agentState.modelLabel || agentState.model });
    }
    const opts = models.map((m) => `<option value="${esc(p.id + "::" + m.id)}">${esc(m.label || m.id)}</option>`).join("");
    return `<optgroup label="${esc(p.name)}">${opts}</optgroup>`;
  }).join("");
  const moreHtml = `<optgroup label="更多模型接口"><option value="__configure_new__">+ 配置其他模型 API…</option></optgroup>`;
  sel.innerHTML = groupsHtml + moreHtml;
  const targetVal = `${agentState.provider}::${agentState.model}`;
  if ([...sel.options].some((o) => o.value === targetVal)) {
    sel.value = targetVal;
  }
  sel.title = sel.options[sel.selectedIndex]?.text || "";
}

function syncProviderFormScope(scope, providerId, preferredModel = "") {
  const isSettings = scope === "settings";
  const provSel = $(isSettings ? "sAgentProvider" : "agentQuickProvider");
  const modSel = $(isSettings ? "sDeepseekModel" : "agentQuickModel");
  const customWrap = $(isSettings ? "sAgentCustomModelWrap" : "agentQuickCustomModelWrap");
  const customInput = $(isSettings ? "sAgentCustomModel" : "agentQuickCustomModel");
  const baseInput = $(isSettings ? "sAgentBaseUrl" : "agentQuickBaseUrl");
  const keyInput = $(isSettings ? "sDeepseekKey" : "agentQuickKey");
  if (!provSel || !modSel) return;

  const list = getAgentProviders();
  const prov = findAgentProvider(providerId || agentState.provider);
  provSel.innerHTML = list.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}${p.has_api_key ? " · 已配" : ""}</option>`).join("");
  provSel.value = prov.id;

  const presetModels = Array.isArray(prov.models) ? prov.models : [];
  const activeMod = preferredModel || (prov.id === agentState.provider ? agentState.model : prov.selected_model) || (presetModels[0]?.id || "");
  modSel.innerHTML = presetModels.map((m) => `<option value="${esc(m.id)}">${esc(m.label || m.id)}</option>`).join("")
    + `<option value="__custom__">自定义模型 ID…</option>`;

  const inPreset = presetModels.some((m) => m.id === activeMod);
  const hasFetched = Number(prov.fetched_count || 0) > 0;
  const useCustom = (prov.id === "custom" && !hasFetched) || (Boolean(activeMod) && !inPreset);
  modSel.value = useCustom && !inPreset ? "__custom__" : (inPreset ? activeMod : (presetModels[0]?.id || "__custom__"));
  if (customWrap && customInput) {
    const showCustom = (prov.id === "custom" && !hasFetched) || modSel.value === "__custom__";
    customWrap.hidden = !showCustom;
    if (showCustom && activeMod && (!inPreset || prov.id === "custom")) {
      customInput.value = activeMod;
    } else if (!showCustom) {
      customInput.value = "";
    }
  }
  if (baseInput) {
    baseInput.placeholder = prov.default_base_url || "https://api.openai.com/v1";
    baseInput.value = prov.base_url || prov.default_base_url || "";
  }
  if (keyInput) {
    keyInput.value = "";
    keyInput.placeholder = prov.has_api_key
      ? `已存 ${prov.masked_key}（留空保持不变）`
      : (prov.key_placeholder || "sk-…");
  }
  if (!isSettings && $("agentKeySavedTag")) {
    $("agentKeySavedTag").textContent = prov.has_api_key ? `已连接 · ${prov.masked_key}` : "未配置";
    $("agentKeySavedTag").className = "agent-pill " + (prov.has_api_key ? "ok" : "warn");
  }
  if (isSettings && $("sAgentKeyBadge")) {
    $("sAgentKeyBadge").textContent = prov.has_api_key
      ? `${prov.name} · ${prov.masked_key}`
      : `${prov.name} · 未配置`;
    $("sAgentKeyBadge").className = "agent-pill " + (prov.has_api_key ? "ok" : "warn");
  }
}

function applyAgentConfigPayload(cfg) {
  if (!cfg || typeof cfg !== "object") return;
  if (Array.isArray(cfg.providers) && cfg.providers.length) {
    agentState.providers = cfg.providers;
  }
  agentState.provider = cfg.provider || "deepseek";
  agentState.providerName = cfg.provider_name || findAgentProvider(agentState.provider).name;
  agentState.baseUrl = cfg.base_url || findAgentProvider(agentState.provider).base_url || "";
  agentState.hasApiKey = Boolean(cfg.has_api_key);
  agentState.maskedKey = cfg.masked_key || "";
  agentState.model = cfg.model || "deepseek-chat";
  agentState.modelLabel = cfg.model_label || agentState.model;
  agentState.mode = cfg.mode || "confirm_account";
  syncProviderFormScope("quick", agentState.provider, agentState.model);
  syncProviderFormScope("settings", agentState.provider, agentState.model);
  syncAgentModeUI();
}

const _WELCOME_LINES = [
  { match: (h) => h >= 5 && h < 9, text: "晨光初起，窗已推开" },
  { match: (h) => h >= 9 && h < 12, text: "早安，窗外已是万里" },
  { match: (h) => h >= 12 && h < 14, text: "此刻，从哪一扇窗开始" },
  { match: (h) => h >= 14 && h < 18, text: "午后好，风正顺，宜远行" },
  { match: (h) => h >= 18 && h < 22, text: "暮色四合，彼岸正值白昼" },
  { match: (h) => h >= 22 || h < 5, text: "夜深了，余下的交给我" },
  { match: () => false, text: "隐于无形，千窗同往" },
  { match: () => false, text: "尺幅之内，山海同频" },
];
let _welcomeLineOffset = 0;



function renderAgentWelcomeState(advance = false) {
  const wrap = $("agentWelcome");
  const titleEl = $("agentWelcomeTitle");
  if (!wrap || !titleEl) return;

  const hour = new Date().getHours();
  const lines = _WELCOME_LINES;
  let baseIdx = lines.findIndex((item) => item.match(hour));
  if (baseIdx < 0) baseIdx = 1;
  if (advance) _welcomeLineOffset = (_welcomeLineOffset + 1) % lines.length;
  const chosen = lines[(baseIdx + _welcomeLineOffset) % lines.length].text;

  if (advance) {
    wrap.classList.add("fading");
    setTimeout(() => {
      titleEl.textContent = chosen;
      wrap.classList.remove("fading");
    }, 150);
  } else {
    titleEl.textContent = chosen;
  }
}

function syncAgentModeUI() {
  if ($("agentModeSelect")) {
    $("agentModeSelect").value = agentState.mode;
  }
  if ($("agentModeWrap")) {
    $("agentModeWrap").title = AGENT_MODE_HINTS[agentState.mode] || "安全执行模式";
  }
  if ($("agentModeHint")) $("agentModeHint").textContent = AGENT_MODE_HINTS[agentState.mode] || "";
  if ($("sAgentDefaultMode")) {
    $("sAgentDefaultMode").value = agentState.mode;
    document.querySelectorAll("#sAgentModeCards .ai-mode-card").forEach((c) => {
      const on = c.getAttribute("data-ai-mode") === agentState.mode;
      c.classList.toggle("active", on);
      c.setAttribute("aria-checked", on ? "true" : "false");
    });
  }
  renderComposerModelSelect();
  if ($("agentTitleText")) {
    const hasTurns = Boolean($("agentTimeline")?.children.length);
    const realTitle = agentState.title && agentState.title !== "新对话" ? agentState.title : "";
    $("agentTitleText").textContent = realTitle;
    $("agentTitleText").hidden = !(hasTurns && realTitle);
  }
  const activeProv = findAgentProvider(agentState.provider);
  const matchedLabel = (activeProv.models || []).find((m) => m.id === agentState.model)?.label;
  agentState.modelLabel = matchedLabel || agentState.modelLabel || agentState.model || "DeepSeek V4.1 Flash";
  if ($("agentQuickProvider")?.value === agentState.provider && $("agentKeySavedTag")) {
    $("agentKeySavedTag").textContent = agentState.hasApiKey ? `已连接 · ${agentState.maskedKey}` : "未配置";
    $("agentKeySavedTag").className = "agent-pill " + (agentState.hasApiKey ? "ok" : "warn");
  }
  if ($("sAgentProvider")?.value === agentState.provider && $("sAgentKeyBadge")) {
    $("sAgentKeyBadge").textContent = agentState.hasApiKey
      ? `${agentState.providerName} · ${agentState.maskedKey}`
      : `${agentState.providerName} · 未配置`;
    $("sAgentKeyBadge").className = "agent-pill " + (agentState.hasApiKey ? "ok" : "warn");
  }
  renderAgentWelcomeState(false);
}

function renderPinnedWindowChips() {
  const box = $("agentPinnedChips");
  const addBtn = $("agentPinAddBtn");
  if (!box) return;
  const totalCount = agentState.pinnedIds.length + agentState.attachedEndpoints.length;
  if (addBtn) addBtn.classList.toggle("compact", totalCount > 0);
  const winChips = agentState.pinnedIds.map((pid) => {
    const p = state.profiles.find((x) => x.id === pid);
    const seq = p ? `#${profileSeq(pid)}` : "";
    const name = p ? p.name : pid;
    const full = seq ? `${seq} ${name}` : name;
    return `<span class="agent-pin-chip" title="${esc(full)}">${agentAvatar(p || { name: pid }, true)}${seq ? `<em class="pin-seq">${esc(seq)}</em>` : ""}<span class="pin-name">${esc(name)}</span><button type="button" data-unpin="${esc(pid)}" aria-label="移除绑定"><svg class="i" aria-hidden="true"><use href="#i-x"/></svg></button></span>`;
  }).join("");
  const epChips = agentState.attachedEndpoints.map((ep) => {
    const key = ep.endpoint || `${ep.platform}/${ep.action}`;
    return `<span class="agent-pin-chip is-endpoint" title="${esc(ep.title)} (${esc(key)})"><span class="pin-ep-ico" aria-hidden="true">⚡</span><span class="pin-name">${esc(ep.title || key)}</span><button type="button" data-unpin-ep="${esc(key)}" aria-label="移除接口"><svg class="i" aria-hidden="true"><use href="#i-x"/></svg></button></span>`;
  }).join("");
  box.innerHTML = winChips + epChips;
  box.querySelectorAll("[data-unpin]").forEach((btn) => {
    btn.onclick = () => {
      agentState.pinnedIds = agentState.pinnedIds.filter((x) => x !== btn.dataset.unpin);
      renderPinnedWindowChips();
    };
  });
  box.querySelectorAll("[data-unpin-ep]").forEach((btn) => {
    btn.onclick = () => {
      const k = btn.dataset.unpinEp;
      agentState.attachedEndpoints = agentState.attachedEndpoints.filter((x) => (x.endpoint || `${x.platform}/${x.action}`) !== k);
      renderPinnedWindowChips();
    };
  });
}

function openPinWindowPopover(anchor) {
  if (!state.profiles.length) return toast("当前还没有创建浏览器窗口", true);
  const ordered = [...state.profiles].sort((a, b) => profileSeq(a.id) - profileSeq(b.id));
  const itemsHtml = `<div class="pop-title">引用窗口至当前对话</div><div class="scroll-list">` +
    ordered.map((p) => {
      const checked = agentState.pinnedIds.includes(p.id) ? "checked" : "";
      const st = p.status === "running" ? `<small style="margin-left:auto;font-size:10.5px;color:#15803d;font-weight:550">运行中</small>` : "";
      return `<label class="opt" style="gap:7px"><input type="checkbox" data-pin-opt="${esc(p.id)}" ${checked}>${agentAvatar(p, true)}<span style="color:#64748b;font-size:11.5px;font-variant-numeric:tabular-nums">#${profileSeq(p.id)}</span><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(p.name)}</span>${st}</label>`;
    }).join("") + `</div>`;
  openPop(anchor, itemsHtml);
  pop.querySelectorAll("[data-pin-opt]").forEach((cb) => {
    cb.onchange = () => {
      const pid = cb.dataset.pinOpt;
      if (cb.checked && !agentState.pinnedIds.includes(pid)) agentState.pinnedIds.push(pid);
      else if (!cb.checked) agentState.pinnedIds = agentState.pinnedIds.filter((x) => x !== pid);
      renderPinnedWindowChips();
    };
  });
}

$("agentPinAddBtn").onclick = (e) => openPinWindowPopover(e.currentTarget);

/* ---------------- 多窗口实时画面监视器 + AI 动态炫彩边框与实时鼠标轨迹 ---------------- */
const _AI_BROWSER_TOOLS = new Set([
  "launch_profile", "batch_launch_profiles", "batch_dispatch_windows", "compare_windows_snapshots",
  "navigate_page", "snapshot_page", "screenshot_page", "wait_for_page", "autofill_login",
  "type_text_human", "click_element", "scroll_page", "press_key", "warmup_profile",
]);

const _AI_CURSOR_SVG = `<svg class="ai-cursor-svg" viewBox="0 0 24 24" aria-hidden="true">
  <path d="M5.5 3.21V20.8c0 .45.54.67.85.35l4.86-4.86a.5.5 0 0 1 .35-.15h6.87c.45 0 .67-.53.35-.85L6.35 2.86a.5.5 0 0 0-.85.35Z" fill="#18181b" stroke="#ffffff" stroke-width="1.8" stroke-linejoin="round"/>
</svg>`;

const agentMonitorStreams = new Map(); // pid -> { ws, connecting, retryTimer, idleTimer, objUrl, vw, vh, lastCursor }
const _monHeaderDecoder = new TextDecoder("utf-8");

function isProfileAiActing(pid) {
  if (!pid) return false;
  if (agentState.awaitingConfirmPids.has(pid)) return true;
  for (const pids of agentMonitorActivePidsIter()) {
    if (pids.includes(pid)) return true;
  }
  const hold = agentState.aiHoldUntil.get(pid) || 0;
  return hold > Date.now();
}

function* agentMonitorActivePidsIter() {
  for (const pids of agentState.activeAiCalls.values()) {
    yield pids;
  }
}

function hasAnyAiActing() {
  for (const [pid] of agentState.windowFrames) {
    if (isProfileAiActing(pid)) return true;
  }
  return agentState.activeAiCalls.size > 0;
}

function _ensureCursorEl(layerEl) {
  if (!layerEl) return null;
  let cur = layerEl.querySelector(".ai-cursor");
  if (!cur) {
    cur = document.createElement("div");
    cur.className = "ai-cursor ai-anim";
    cur.innerHTML = _AI_CURSOR_SVG;
    layerEl.appendChild(cur);
  }
  return cur;
}

function _stagePercentForCover(stageEl, x, y, vw, vh) {
  const sw = stageEl?.clientWidth || 0;
  const sh = stageEl?.clientHeight || 0;
  const fw = Math.max(1, Number(vw) || 1280);
  const fh = Math.max(1, Number(vh) || 800);
  if (!sw || !sh) {
    return {
      leftPct: Math.max(0, Math.min(100, (x / fw) * 100)),
      topPct: Math.max(0, Math.min(100, (y / fh) * 100)),
    };
  }
  const arStage = sw / sh;
  const arFrame = fw / fh;
  let pxX, pxY;
  if (arFrame >= arStage) {
    const rw = sh * arFrame;
    const offX = (sw - rw) * 0.5;
    pxX = offX + (x / fw) * rw;
    pxY = (y / fh) * sh;
  } else {
    const rh = sw / arFrame;
    pxX = (x / fw) * sw;
    pxY = (y / fh) * rh; // object-position: top center
  }
  return {
    leftPct: Math.max(1, Math.min(98, (pxX / sw) * 100)),
    topPct: Math.max(1, Math.min(98, (pxY / sh) * 100)),
  };
}

function _spawnClickRipple(layerEl, leftStyle, topStyle) {
  if (!layerEl) return;
  const ring = document.createElement("span");
  ring.className = "ai-click-ring ai-anim";
  ring.style.left = leftStyle;
  ring.style.top = topStyle;
  layerEl.appendChild(ring);
  setTimeout(() => ring.remove(), 520);
}

function _applyAiCursorToLayer(layerEl, stageEl, msg, mode = "cover", pid = "") {
  if (!layerEl || !stageEl || !msg) return;
  const cur = _ensureCursorEl(layerEl);
  if (!cur) return;
  let leftStyle, topStyle;
  if (mode === "canvas") {
    const canvas = $("liveViewCanvas");
    const cRect = canvas.getBoundingClientRect();
    const sRect = stageEl.getBoundingClientRect();
    if (!cRect.width || !cRect.height || !sRect.width || !sRect.height) return;
    const fw = Math.max(1, Number(msg.vw) || liveViewState.deviceWidth || 1280);
    const fh = Math.max(1, Number(msg.vh) || liveViewState.deviceHeight || 800);
    const px = (cRect.left - sRect.left) + (msg.x / fw) * cRect.width;
    const py = (cRect.top - sRect.top) + (msg.y / fh) * cRect.height;
    leftStyle = `${px.toFixed(1)}px`;
    topStyle = `${py.toFixed(1)}px`;
  } else {
    const { leftPct, topPct } = _stagePercentForCover(stageEl, msg.x, msg.y, msg.vw, msg.vh);
    leftStyle = `${leftPct.toFixed(2)}%`;
    topStyle = `${topPct.toFixed(2)}%`;
    cur.classList.toggle("near-right", leftPct > 74);
  }
  cur.style.left = leftStyle;
  cur.style.top = topStyle;
  cur.classList.add("visible");
  cur.classList.toggle("pressed", Boolean(msg.pressed));
  if (msg.pressed) {
    _spawnClickRipple(layerEl, leftStyle, topStyle);
  }
  clearTimeout(cur._fadeTimer);
  const armFade = () => {
    cur._fadeTimer = setTimeout(() => {
      if (pid && isProfileAiActing(pid)) {
        armFade();
        return;
      }
      cur.classList.remove("visible", "pressed");
    }, 4600);
  };
  armFade();
}

function _handleAiCursorPacket(pid, msg) {
  if (!pid || !msg) return;
  let st = agentMonitorStreams.get(pid);
  if (!st) {
    st = { ws: null, connecting: false, retryTimer: null, idleTimer: null, objUrl: "", prevObjUrl: "", vw: msg.vw || 1280, vh: msg.vh || 800, lastCursor: null };
    agentMonitorStreams.set(pid, st);
  }
  st.lastCursor = { ...msg, ts: Date.now() };
  // 1) Update Grid cell cursor layer if visible
  const grid = $("agentMonitorGrid");
  if (grid && !grid.hidden) {
    const cell = grid.querySelector(`[data-mon-focus="${CSS.escape(pid)}"]`);
    if (cell) {
      const stageEl = cell.querySelector(".agent-monitor-stage");
      const layerEl = cell.querySelector(".ai-cursor-layer");
      _applyAiCursorToLayer(layerEl, stageEl, msg, "cover", pid);
    }
  }
  // 2) Update Single monitor cursor layer if visible and matching pid
  const single = $("agentMonitorSingle");
  if (single && !single.hidden && agentState.activeMonitorPid === pid) {
    _applyAiCursorToLayer($("agentSingleCursorLayer"), $("agentMonitorSingleStage"), msg, "cover", pid);
  }
  // 3) Update Full Live Viewport modal cursor layer if open for pid
  if ($("liveViewMask")?.open && liveViewState.profileId === pid) {
    _applyAiCursorToLayer($("liveStageCursorLayer"), $("liveStage"), msg, "canvas", pid);
  }
}

function _applyMonitorFrameUrl(pid, imgUrl) {
  const existing = agentState.windowFrames.get(pid);
  if (existing) {
    existing.preview_image = imgUrl;
  }
  const grid = $("agentMonitorGrid");
  if (grid && !grid.hidden) {
    const cell = grid.querySelector(`[data-mon-focus="${CSS.escape(pid)}"]`);
    if (cell) {
      const img = cell.querySelector("img.mon-live-img");
      const ph = cell.querySelector(".mon-stage-placeholder");
      if (img) {
        img.src = imgUrl;
        img.hidden = false;
      }
      if (ph) ph.hidden = true;
    }
  }
  if (!$("agentMonitorSingle").hidden && agentState.activeMonitorPid === pid) {
    const sImg = $("agentMonitorImg");
    sImg.src = imgUrl;
    sImg.hidden = false;
    const sPh = $("agentMonitorSingleEmpty");
    if (sPh) sPh.hidden = true;
  }
}

function _armMonitorStreamIdle(pid, ms = 45000) {
  const st = agentMonitorStreams.get(pid);
  if (!st) return;
  clearTimeout(st.idleTimer);
  st.idleTimer = setTimeout(() => {
    if (isProfileAiActing(pid)) {
      _armMonitorStreamIdle(pid, 30000);
      return;
    }
    teardownMonitorStream(pid);
  }, ms);
}

function teardownMonitorStream(pid) {
  const st = agentMonitorStreams.get(pid);
  if (!st) return;
  clearTimeout(st.retryTimer);
  clearTimeout(st.idleTimer);
  if (st.ws) {
    const w = st.ws;
    st.ws = null;
    w.onopen = w.onmessage = w.onerror = w.onclose = null;
    try { w.close(); } catch (_) {}
  }
  // Keep latest preview_image valid if it's pointing to st.objUrl until replaced
  agentMonitorStreams.delete(pid);
}

async function ensureMonitorLiveStream(pid) {
  if (!pid || pid === "default") return;
  let st = agentMonitorStreams.get(pid);
  if (st && (st.connecting || (st.ws && st.ws.readyState <= WebSocket.OPEN))) {
    _armMonitorStreamIdle(pid, 50000);
    return;
  }
  if (!st) {
    st = { ws: null, connecting: false, retryTimer: null, idleTimer: null, objUrl: "", prevObjUrl: "", vw: 1280, vh: 800, lastCursor: null };
    agentMonitorStreams.set(pid, st);
  }
  st.connecting = true;
  clearTimeout(st.retryTimer);
  try {
    const sess = await api(`/profiles/${encodeURIComponent(pid)}/live/session`, {
      method: "POST",
      body: JSON.stringify({ width: 0, height: 0, passive: true }),
    });
    const curSt = agentMonitorStreams.get(pid);
    if (!curSt) return;
    const ws = new WebSocket(sess.ws_url);
    ws.binaryType = "arraybuffer";
    curSt.ws = ws;
    curSt.connecting = false;
    _armMonitorStreamIdle(pid, 55000);

    ws.onmessage = (ev) => {
      if (ev.data instanceof ArrayBuffer) {
        const buf = ev.data;
        if (buf.byteLength < 8) return;
        const metaLen = new DataView(buf, 0, 4).getUint32(0, false);
        if (4 + metaLen >= buf.byteLength) return;
        try {
          const hdr = JSON.parse(_monHeaderDecoder.decode(new Uint8Array(buf, 4, metaLen)));
          if (hdr.w > 0 && hdr.h > 0) {
            curSt.vw = hdr.w;
            curSt.vh = hdr.h;
          }
        } catch (_) {}
        const blob = new Blob([new Uint8Array(buf, 4 + metaLen)], { type: "image/jpeg" });
        const nextUrl = URL.createObjectURL(blob);
        const oldPrev = curSt.prevObjUrl;
        curSt.prevObjUrl = curSt.objUrl;
        curSt.objUrl = nextUrl;
        if (oldPrev) {
          try { URL.revokeObjectURL(oldPrev); } catch (_) {}
        }
        _applyMonitorFrameUrl(pid, nextUrl);
      } else if (typeof ev.data === "string") {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "cursor") {
            _handleAiCursorPacket(pid, msg);
          }
        } catch (_) {}
      }
    };
    ws.onclose = () => {
      if (curSt.ws === ws) curSt.ws = null;
      if (isProfileAiActing(pid)) {
        curSt.retryTimer = setTimeout(() => ensureMonitorLiveStream(pid), 450);
      }
    };
    ws.onerror = () => {};
  } catch (_) {
    const curSt = agentMonitorStreams.get(pid);
    if (!curSt) return;
    curSt.connecting = false;
    if (isProfileAiActing(pid)) {
      curSt.retryTimer = setTimeout(() => ensureMonitorLiveStream(pid), 550);
    }
  }
}

function markAiStepStart(callId, toolName, evProfile, evProfiles) {
  if (!_AI_BROWSER_TOOLS.has(toolName)) return;
  const list = Array.isArray(evProfiles) && evProfiles.length
    ? evProfiles
    : (evProfile?.id ? [evProfile] : []);
  const pids = list.map((p) => p?.id).filter(Boolean);
  if (!pids.length) return;

  agentState.monitorHiddenByUser = false;
  agentState.activeAiCalls.set(callId, pids);
  // Keep clean 2-up or 4-up grid by pruning idle unpinned frames if adding new AI targets exceeds 4
  for (const prof of list) {
    if (!prof?.id) continue;
    if (!agentState.windowFrames.has(prof.id) && agentState.windowFrames.size >= 4) {
      for (const [oldPid] of agentState.windowFrames) {
        if (!pids.includes(oldPid) && !isProfileAiActing(oldPid) && !agentState.pinnedIds.includes(oldPid)) {
          teardownMonitorStream(oldPid);
          agentState.windowFrames.delete(oldPid);
          break;
        }
      }
    }
    clearTimeout(agentState.aiHoldTimers.get(prof.id));
    agentState.aiHoldUntil.delete(prof.id);
    if (!agentState.windowFrames.has(prof.id)) {
      agentState.windowFrames.set(prof.id, {
        profile: prof,
        preview_image: "",
      });
    } else {
      agentState.windowFrames.get(prof.id).profile = {
        ...agentState.windowFrames.get(prof.id).profile,
        ...prof,
      };
    }
    ensureMonitorLiveStream(prof.id);
  }
  if (agentState.windowFrames.size > 1 && !agentState.userChoseSingle) {
    agentState.monitorGrid = true;
  } else if (pids.length === 1) {
    agentState.activeMonitorPid = pids[0];
  }
  if (!agentState.activeMonitorPid) agentState.activeMonitorPid = pids[0];
  renderAgentMonitor();
}

function markAiStepDone(callId, holdMs = 1150) {
  const pids = agentState.activeAiCalls.get(callId) || [];
  agentState.activeAiCalls.delete(callId);
  for (const pid of pids) {
    agentState.aiHoldUntil.set(pid, Date.now() + holdMs);
    clearTimeout(agentState.aiHoldTimers.get(pid));
    agentState.aiHoldTimers.set(pid, setTimeout(() => {
      if ((agentState.aiHoldUntil.get(pid) || 0) <= Date.now()) {
        agentState.aiHoldUntil.delete(pid);
      }
      syncAgentMonitorChrome();
    }, holdMs + 40));
    ensureMonitorLiveStream(pid);
  }
  syncAgentMonitorChrome();
}

function clearAllAiActing() {
  for (const callId of [...agentState.activeAiCalls.keys()]) {
    markAiStepDone(callId, 650);
  }
}

function upsertMonitorFrame(prof, imgDataUrl) {
  if (!prof?.id) return;
  const pid = prof.id;
  const prev = agentState.windowFrames.get(pid);
  agentState.windowFrames.set(pid, {
    profile: prof || prev?.profile,
    preview_image: imgDataUrl || prev?.preview_image || "",
  });
  if (!agentState.activeMonitorPid || !agentState.windowFrames.has(agentState.activeMonitorPid)) {
    agentState.activeMonitorPid = pid;
  } else if (!agentState.monitorGrid) {
    agentState.activeMonitorPid = pid;
  }
  if (agentState.windowFrames.size > 1 && !agentState.userChoseSingle) {
    agentState.monitorGrid = true;
  }
  if (pid !== "default") {
    ensureMonitorLiveStream(pid);
  }
  renderAgentMonitor();
}

function dockWindowInRightMonitor(profileId, opts = {}) {
  const expandDock = opts.expandDock !== false;
  const p = state.profiles.find((x) => x.id === profileId);
  if (!p) return toast("未找到对应窗口", true);
  if (p.status !== "running") return toast("请先启动该窗口", true);

  agentState.monitorHiddenByUser = false;
  if (expandDock && !agentState.open) {
    toggleSideAgent(true, { userInitiated: true });
  }
  const prev = agentState.windowFrames.get(profileId);
  agentState.windowFrames.set(profileId, {
    profile: { ...p, seq: profileSeq(profileId) },
    preview_image: prev?.preview_image || "",
  });
  agentState.activeMonitorPid = profileId;
  if (agentState.windowFrames.size > 1 && !agentState.userChoseSingle) {
    agentState.monitorGrid = true;
  } else if (agentState.windowFrames.size <= 1) {
    agentState.monitorGrid = false;
  }
  if ($("agentMonitorTabs")) $("agentMonitorTabs").dataset.sig = "";
  if ($("agentMonitorGrid")) $("agentMonitorGrid").dataset.sig = "";
  ensureMonitorLiveStream(profileId);
  renderAgentMonitor();
  // Kick off an immediate preview frame if none cached yet
  if (!prev?.preview_image) {
    api(`/agent/preview/${encodeURIComponent(profileId)}`, { method: "POST" })
      .then((res) => {
        if (res?.preview_image && agentState.windowFrames.has(profileId)) {
          upsertMonitorFrame(res.profile || { ...p, seq: profileSeq(profileId) }, res.preview_image);
        }
      })
      .catch(() => {});
  }
}

function removeWindowFromRightMonitor(profileId) {
  if (!profileId) return;
  teardownMonitorStream(profileId);
  agentState.windowFrames.delete(profileId);
  if ($("agentMonitorTabs")) $("agentMonitorTabs").dataset.sig = "";
  if ($("agentMonitorGrid")) $("agentMonitorGrid").dataset.sig = "";
  if (!agentState.windowFrames.size) {
    agentState.activeMonitorPid = "";
    agentState.monitorGrid = false;
    $("agentLiveMonitor").hidden = true;
    return;
  }
  if (!agentState.windowFrames.has(agentState.activeMonitorPid)) {
    agentState.activeMonitorPid = agentState.windowFrames.keys().next().value || "";
  }
  if (agentState.windowFrames.size === 1) {
    agentState.monitorGrid = false;
  }
  renderAgentMonitor();
}

function syncRunningWindowsToMonitor() {
  if (!Array.isArray(state.profiles) || !state.profiles.length) return;
  if (location.hostname === "panel.test") return;
  const byId = new Map(state.profiles.map((p) => [p.id, p]));
  let changed = false;

  // 1) Remove stopped windows from right monitor (unless actively controlled by AI)
  for (const [pid, item] of [...agentState.windowFrames.entries()]) {
    if (pid === "default") continue;
    const p = byId.get(pid);
    if ((!p || p.status !== "running") && !isProfileAiActing(pid)) {
      teardownMonitorStream(pid);
      agentState.windowFrames.delete(pid);
      changed = true;
    } else if (p) {
      item.profile = { ...item.profile, ...p, seq: profileSeq(pid) };
    }
  }

  // 2) Only auto-add windows when AI is actively operating them (never force idle windows open)
  if (!agentState.monitorHiddenByUser) {
    for (const p of state.profiles) {
      if (p.status === "running" && isProfileAiActing(p.id) && !agentState.windowFrames.has(p.id)) {
        agentState.windowFrames.set(p.id, {
          profile: { ...p, seq: profileSeq(p.id) },
          preview_image: "",
        });
        ensureMonitorLiveStream(p.id);
        changed = true;
      }
    }
  }

  if (!agentState.windowFrames.size) {
    $("agentLiveMonitor").hidden = true;
    return;
  }
  if (agentState.windowFrames.size === 1) {
    agentState.monitorGrid = false;
  } else if (agentState.windowFrames.size >= 2 && !agentState.userChoseSingle) {
    agentState.monitorGrid = true;
  }
  if (!agentState.activeMonitorPid || !agentState.windowFrames.has(agentState.activeMonitorPid)) {
    const firstKey = agentState.windowFrames.keys().next().value;
    if (firstKey) agentState.activeMonitorPid = firstKey;
  }
  if (changed || (!$("agentLiveMonitor").hidden && agentState.windowFrames.size)) {
    renderAgentMonitor();
  }
}

function syncAgentMonitorChrome() {
  const wrap = $("agentLiveMonitor");
  if (!wrap || wrap.hidden) return;
  const anyActing = hasAnyAiActing();
  const pill = $("agentLivePill");
  if (pill) {
    pill.classList.toggle("acting", anyActing);
    pill.textContent = anyActing ? "AI 操控中" : "实时";
  }
  $("agentMonitorTabs")?.querySelectorAll("[data-mon-pid]").forEach((btn) => {
    const pid = btn.dataset.monPid;
    const acting = isProfileAiActing(pid);
    const active = !agentState.monitorGrid && pid === agentState.activeMonitorPid;
    btn.classList.toggle("active", active);
    btn.classList.toggle("ai-tab", acting);
    const dot = btn.querySelector(".agent-monitor-dot");
    if (dot) {
      dot.classList.toggle("acting", acting);
      dot.classList.toggle("ai-anim", acting);
    }
  });
  const grid = $("agentMonitorGrid");
  if (grid && !grid.hidden) {
    grid.querySelectorAll("[data-mon-focus]").forEach((cell) => {
      const pid = cell.dataset.monFocus;
      const acting = isProfileAiActing(pid);
      cell.classList.toggle("ai-acting", acting);
      cell.classList.toggle("ai-anim", acting);
      const badge = cell.querySelector(".mon-ai-badge");
      if (badge) badge.hidden = !acting;
    });
  }
  const single = $("agentMonitorSingle");
  if (single && !single.hidden) {
    const acting = isProfileAiActing(agentState.activeMonitorPid);
    single.classList.toggle("ai-acting", acting);
    single.classList.toggle("ai-anim", acting);
  }
}

function renderAgentMonitor() {
  const wrap = $("agentLiveMonitor");
  if (!agentState.windowFrames.size) {
    wrap.hidden = true;
    return;
  }
  wrap.hidden = false;
  const entries = [...agentState.windowFrames.entries()];
  const multi = entries.length > 1;
  $("agentMonitorGridBtn").hidden = !multi;
  $("agentMonitorGridBtn").innerHTML = agentState.monitorGrid
    ? `${icon("square")}单窗`
    : `${icon("grid2")}同屏 ${entries.length}`;

  const tabsBox = $("agentMonitorTabs");
  const tabsSig = entries.map(([pid, it]) => `${pid}:${it.profile?.seq || ""}:${it.profile?.name || ""}`).join("|");
  if (tabsBox.dataset.sig !== tabsSig) {
    tabsBox.dataset.sig = tabsSig;
    tabsBox.innerHTML = entries.map(([pid, item]) => {
      const p = item.profile || {};
      const name = String(p.name || pid);
      const tag = `#${p.seq || "?"} ${name.length > 10 ? name.slice(0, 10) + "…" : name}`;
      return `<div class="agent-monitor-tab" data-mon-pid="${esc(pid)}" title="${esc(name)}">
        <i class="agent-monitor-dot"></i><span>${esc(tag)}</span>
        <button type="button" class="mon-tab-close" data-mon-close="${esc(pid)}" title="关闭此窗口画面" aria-label="关闭此窗口画面"><svg class="i" aria-hidden="true"><use href="#i-x"/></svg></button>
      </div>`;
    }).join("");
    tabsBox.querySelectorAll("[data-mon-pid]").forEach((btn) => {
      btn.onclick = (e) => {
        const closeBtn = e.target.closest("[data-mon-close]");
        if (closeBtn) {
          e.stopPropagation();
          removeWindowFromRightMonitor(closeBtn.dataset.monClose);
          return;
        }
        agentState.activeMonitorPid = btn.dataset.monPid;
        agentState.monitorGrid = false;
        agentState.userChoseSingle = true;
        renderAgentMonitor();
      };
    });
  }

  const grid = $("agentMonitorGrid");
  const single = $("agentMonitorSingle");
  if (agentState.monitorGrid && multi) {
    single.hidden = true;
    grid.hidden = false;
    const gridSig = entries.map(([pid, it]) => `${pid}:${it.profile?.seq || ""}:${it.profile?.name || ""}:${it.profile?.social_platform || ""}`).join("|");
    if (grid.dataset.sig !== gridSig) {
      grid.dataset.sig = gridSig;
      grid.innerHTML = entries.map(([pid, item]) => {
        const p = item.profile || {};
        const hasImg = Boolean(item.preview_image);
        return `<div class="agent-monitor-cell" data-mon-focus="${esc(pid)}">
          <div class="agent-monitor-cell-head">
            <span class="mon-seq">#${esc(p.seq || "?")}</span>
            ${monitorPlatformIcon(p)}
            <span class="mon-title" title="${esc(p.name || pid)}">${esc(p.name || pid)}</span>
            <span class="mon-ai-badge" hidden><i class="ai-anim"></i>AI</span>
            <button type="button" class="mon-open-btn" data-mon-open="${esc(pid)}" title="放大进入大屏可交互投屏" aria-label="放大操控"><svg class="i" aria-hidden="true"><use href="#i-arrow-up-right"/></svg></button>
            <button type="button" class="mon-open-btn mon-close-btn" data-mon-close="${esc(pid)}" title="关闭此画面" aria-label="关闭此画面"><svg class="i" aria-hidden="true"><use href="#i-x"/></svg></button>
          </div>
          <div class="agent-monitor-stage">
            <img class="mon-live-img" src="${hasImg ? item.preview_image : ""}" alt="${esc(p.name || pid)}" ${hasImg ? "" : "hidden"}>
            <div class="mon-stage-placeholder" ${hasImg ? "hidden" : ""}><span>正在同步窗口画面…</span></div>
            <div class="ai-cursor-layer"></div>
          </div>
        </div>`;
      }).join("");
      grid.querySelectorAll("[data-mon-focus]").forEach((cell) => {
        cell.onclick = (e) => {
          const closeBtn = e.target.closest("[data-mon-close]");
          if (closeBtn) {
            e.stopPropagation();
            removeWindowFromRightMonitor(closeBtn.dataset.monClose);
            return;
          }
          const openBtn = e.target.closest("[data-mon-open]");
          if (openBtn) {
            e.stopPropagation();
            openLiveViewport(openBtn.dataset.monOpen);
            return;
          }
          agentState.activeMonitorPid = cell.dataset.monFocus;
          agentState.monitorGrid = false;
          agentState.userChoseSingle = true;
          renderAgentMonitor();
        };
      });
    } else {
      for (const [pid, item] of entries) {
        if (item.preview_image) {
          const cell = grid.querySelector(`[data-mon-focus="${CSS.escape(pid)}"]`);
          const img = cell?.querySelector("img.mon-live-img");
          const ph = cell?.querySelector(".mon-stage-placeholder");
          if (img && img.getAttribute("src") !== item.preview_image) img.src = item.preview_image;
          if (img) img.hidden = false;
          if (ph) ph.hidden = true;
        }
      }
    }
    // Restore active/recent cursors on all visible grid cells after DOM build or update
    for (const [pid] of entries) {
      const st = agentMonitorStreams.get(pid);
      const lc = st?.lastCursor;
      if (lc && ((Date.now() - (lc.ts || 0)) < 15000 || isProfileAiActing(pid))) {
        const cell = grid.querySelector(`[data-mon-focus="${CSS.escape(pid)}"]`);
        if (cell) {
          _applyAiCursorToLayer(
            cell.querySelector(".ai-cursor-layer"),
            cell.querySelector(".agent-monitor-stage"),
            lc,
            "cover",
            pid
          );
        }
      }
    }
  } else {
    grid.hidden = true;
    single.hidden = false;
    if (!agentState.activeMonitorPid || !agentState.windowFrames.has(agentState.activeMonitorPid)) {
      agentState.activeMonitorPid = entries[0][0];
    }
    const cur = agentState.windowFrames.get(agentState.activeMonitorPid) || entries[0][1];
    const sImg = $("agentMonitorImg");
    const sPh = $("agentMonitorSingleEmpty");
    if (cur.preview_image) {
      if (sImg.getAttribute("src") !== cur.preview_image) sImg.src = cur.preview_image;
      sImg.hidden = false;
      if (sPh) sPh.hidden = true;
    } else {
      sImg.hidden = true;
      if (sPh) sPh.hidden = false;
    }
    const stSingle = agentMonitorStreams.get(agentState.activeMonitorPid);
    const lcSingle = stSingle?.lastCursor;
    if (lcSingle && ((Date.now() - (lcSingle.ts || 0)) < 15000 || isProfileAiActing(agentState.activeMonitorPid))) {
      _applyAiCursorToLayer($("agentSingleCursorLayer"), $("agentMonitorSingleStage"), lcSingle, "cover", agentState.activeMonitorPid);
    }
  }
  syncAgentMonitorChrome();
}

$("agentMonitorGridBtn").onclick = () => {
  agentState.monitorGrid = !agentState.monitorGrid;
  agentState.userChoseSingle = !agentState.monitorGrid;
  renderAgentMonitor();
};
$("agentMonitorTakeoverBtn").onclick = () => {
  const pid = agentState.activeMonitorPid;
  if (!pid || pid === "default") return toast("请先选择一个运行中的窗口", true);
  openLiveViewport(pid);
};
$("agentMonitorRefreshBtn").onclick = async () => {
  const pid = agentState.activeMonitorPid;
  if (!pid || pid === "default") return;
  try {
    const res = await api(`/agent/preview/${encodeURIComponent(pid)}`, { method: "POST" });
    if (res?.preview_image) upsertMonitorFrame(res.profile, res.preview_image);
  } catch (err) {
    toast(err.message, true);
  }
};

/* ---------------- 历史对话列表切换 ---------------- */
const threadHistory = $("agentThreadHistory");
const historySearch = $("agentHistorySearch");
const historyClearBtn = $("agentHistoryClearBtn");
const historyNewBtn = $("agentHistoryNewBtn");
const historyList = $("agentHistoryList");
let historyItems = null;
let historyRequest = 0;
let historySelection = 0;
let renamingThreadId = null;
let confirmDeleteThreadId = null;
const expandedThreadScopes = new Set();
const expandedHistoryGroups = new Set();
const HISTORY_GROUP_LIMIT = { "近 7 天": 10, "更早": 6 };
const escapeRegExp = (v) => String(v).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
let historySearchTimer = 0;

function historyHighlight(text, terms) {
  const raw = String(text ?? "");
  if (!terms.length) return esc(raw);
  const re = new RegExp(`(${terms.map(escapeRegExp).join("|")})`, "gi");
  return raw.split(re).map((part, i) => (i % 2 ? `<mark class="thread-hit">${esc(part)}</mark>` : esc(part))).join("");
}

function threadWindowLabels(thread) {
  return (thread.scope_profiles || [])
    .map(id => {
      const p = state.profiles.find(profile => profile.id === id);
      return p ? `#${profileSeq(id)} ${p.name}` : "";
    })
    .filter(Boolean);
}

function placeThreadHistory() {
  const bar = $("agentThreadsBtn").closest(".agent-head").getBoundingClientRect();
  threadHistory.style.setProperty("--history-top", `${bar.bottom + 5}px`);
  threadHistory.style.setProperty("--history-right", `${Math.max(8, document.documentElement.clientWidth - bar.right + 8)}px`);
  threadHistory.style.setProperty("--history-width", `${bar.width - 16}px`);
}
new ResizeObserver(() => {
  if (threadHistory.matches(":popover-open")) placeThreadHistory();
}).observe($("agentDock"));

function formatHistoryTime(date, isToday, isYesterday, sameYear, inPinnedGroup) {
  if (!Number.isFinite(date.getTime())) return "";
  const hm = date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  if (isToday) return hm;
  if (isYesterday) return inPinnedGroup ? `昨天 ${hm}` : hm;
  const md = `${date.getMonth() + 1}/${date.getDate()}`;
  return sameYear ? md : `${date.getFullYear()}/${md}`;
}

function renderThreadHistory() {
  if (!historyItems) return;
  const rawQuery = historySearch.value.trim();
  if (historyClearBtn) historyClearBtn.hidden = !rawQuery;
  const terms = rawQuery.toLocaleLowerCase().split(/\s+/).filter(Boolean);
  const today = new Date();
  const todayStart = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime();
  const yesterdayStart = todayStart - 86400000;
  const weekStart = todayStart - 6 * 86400000;

  const groupOrder = ["置顶", "今天", "昨天", "近 7 天", "更早"];
  const groups = new Map(groupOrder.map(g => [g, []]));
  let matches = 0;

  for (const thread of historyItems) {
    const title = thread.title || "新对话";
    const preview = (thread.preview || "").trim();
    const windows = thread._wins || (thread._wins = threadWindowLabels(thread));
    if (terms.length) {
      const hay = thread._hay || (thread._hay = [title, preview, thread.search_text || "", ...windows].join("\n").toLocaleLowerCase());
      if (!terms.every(t => hay.includes(t))) continue;
    }
    matches++;

    const tsRaw = thread.updated_at || thread.created_at || "";
    const date = new Date(tsRaw);
    const dated = Number.isFinite(date.getTime());
    const dayMs = dated ? new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime() : NaN;
    const isToday = dayMs === todayStart;
    const isYesterday = dayMs === yesterdayStart;
    const sameYear = dated && date.getFullYear() === today.getFullYear();

    let group = "更早";
    if (thread.pinned) group = "置顶";
    else if (isToday) group = "今天";
    else if (isYesterday) group = "昨天";
    else if (dated && dayMs >= weekStart) group = "近 7 天";

    const time = dated ? formatHistoryTime(date, isToday, isYesterday, sameYear, group === "置顶") : "";
    const current = thread.id === agentState.sessionId;
    const isRenaming = renamingThreadId === thread.id;
    const isConfirming = confirmDeleteThreadId === thread.id;
    const turnCount = Number(thread.turn_count || 0);
    const expandedWins = expandedThreadScopes.has(thread.id);
    const shownWins = expandedWins || windows.length <= 2 ? windows : windows.slice(0, 2);
    const hiddenWinCount = windows.length - shownWins.length;
    const hasMeta = turnCount > 1 || windows.length > 0;

    if (isRenaming) {
      groups.get(group).push(`<div class="thread-history-row is-renaming ${current ? 'is-current' : ''}" data-thread-id="${esc(thread.id)}">
        <form class="thread-rename-form" data-rename-form="${esc(thread.id)}">
          <input type="text" class="thread-rename-input" value="${esc(title)}" maxlength="60" aria-label="重命名对话" autocomplete="off">
          <button type="submit" class="thread-act-btn" title="保存 (Enter)" aria-label="保存标题">${icon("check")}</button>
          <button type="button" class="thread-act-btn" data-cancel-rename title="取消 (Esc)" aria-label="取消重命名">${icon("x")}</button>
        </form>
      </div>`);
      continue;
    }

    groups.get(group).push(`<div class="thread-history-row ${current ? 'is-current' : ''} ${thread.pinned ? 'is-pinned' : ''} ${isConfirming ? 'is-confirming' : ''}" data-thread-id="${esc(thread.id)}">
      <button type="button" class="thread-history-open" data-load-thread="${esc(thread.id)}" ${current ? 'aria-current="true"' : ''}>
        <span class="thread-history-top">
          <span class="thread-history-title-wrap">
            ${thread.pinned && group !== "置顶" ? `<span class="thread-history-pin-mark" aria-hidden="true">${icon("pin")}</span>` : ""}
            <span class="thread-history-title" title="${esc(title)}">${historyHighlight(title, terms)}</span>
            ${current ? '<span class="thread-history-badge">当前</span>' : ""}
          </span>
          ${time ? `<time class="thread-history-time" datetime="${esc(tsRaw)}">${esc(time)}</time>` : '<span class="thread-history-time"></span>'}
        </span>
        ${preview ? `<span class="thread-history-preview">${historyHighlight(preview, terms)}</span>` : ""}
      </button>
      ${hasMeta ? `<div class="thread-history-meta" data-meta-load="${esc(thread.id)}">
        ${turnCount > 1 ? `<span class="thread-meta-turns">${turnCount} 轮</span>` : ""}
        ${shownWins.map(w => `<span class="thread-meta-pill" title="${esc(w)}">${esc(w)}</span>`).join("")}
        ${hiddenWinCount > 0 ? `<button type="button" class="thread-win-more" data-expand-wins="${esc(thread.id)}" title="${esc(windows.slice(2).join(" · "))}">+${hiddenWinCount}</button>` : ""}
      </div>` : ""}
      <div class="thread-history-actions">
        ${isConfirming ? `
          <button type="button" class="thread-del-pill confirm" data-confirm-del="${esc(thread.id)}">删除</button>
          <button type="button" class="thread-del-pill cancel" data-cancel-del>取消</button>
        ` : `
          <button type="button" class="thread-act-btn ${thread.pinned ? 'active' : ''}" data-pin-thread="${esc(thread.id)}" title="${thread.pinned ? '取消置顶' : '置顶对话'}" aria-label="${thread.pinned ? '取消置顶' : '置顶对话'}">${icon("pin")}</button>
          <button type="button" class="thread-act-btn" data-rename-thread="${esc(thread.id)}" title="重命名" aria-label="重命名对话">${icon("edit")}</button>
          <button type="button" class="thread-act-btn danger" data-del-thread="${esc(thread.id)}" title="删除" aria-label="删除对话">${icon("trash")}</button>
        `}
      </div>
    </div>`);
  }

  const sectionsHtml = groupOrder
    .filter(label => groups.get(label).length > 0)
    .map(label => {
      const rows = groups.get(label);
      const limit = terms.length ? Infinity : (HISTORY_GROUP_LIMIT[label] || Infinity);
      const folded = !expandedHistoryGroups.has(label) && rows.length > limit;
      const shown = folded ? rows.slice(0, limit) : rows;
      const more = folded
        ? `<button type="button" class="thread-history-more" data-expand-group="${esc(label)}">展开其余 ${rows.length - limit} 段</button>`
        : "";
      return `<section class="thread-history-section"><h3 class="thread-history-group">${esc(label)}<span class="thread-history-group-count">${rows.length}</span></h3>${shown.join("")}${more}</section>`;
    })
    .join("");

  historyList.innerHTML = sectionsHtml || (terms.length
    ? `<p class="thread-history-state" role="status">没有找到「${esc(rawQuery)}」相关的对话<br><button type="button" class="btn small" data-history-clear-search>清除搜索</button></p>`
    : '<p class="thread-history-state" role="status">暂无历史对话，发送消息后将自动保存</p>');
  $("agentHistoryCount").textContent = terms.length ? `匹配 ${matches} / ${historyItems.length} 段` : `共 ${matches} 段对话`;

  if (renamingThreadId) {
    const inp = historyList.querySelector(".thread-rename-input");
    if (inp) {
      inp.focus();
      inp.select();
    }
  }
}

async function fetchThreadHistory() {
  const request = ++historyRequest;
  historyItems = null;
  renamingThreadId = null;
  confirmDeleteThreadId = null;
  $("agentHistoryCount").textContent = "";
  historyList.innerHTML = '<p class="thread-history-state" role="status">加载中…</p>';
  try {
    const data = await api("/agent/threads");
    if (request !== historyRequest) return;
    historyItems = Array.isArray(data) ? data : [];
    renderThreadHistory();
  } catch (err) {
    if (request !== historyRequest) return;
    historyList.innerHTML = `<p class="thread-history-state" role="status">未能加载历史对话 <button type="button" class="btn small" data-history-retry>重试</button></p>`;
  }
}

threadHistory.addEventListener("beforetoggle", event => {
  const open = event.newState === "open";
  $("agentThreadsBtn").setAttribute("aria-expanded", String(open));
  if (open) {
    placeThreadHistory();
    historySearch.value = "";
    expandedHistoryGroups.clear();
    if (historyClearBtn) historyClearBtn.hidden = true;
    fetchThreadHistory();
  } else {
    ++historyRequest;
    renamingThreadId = null;
    confirmDeleteThreadId = null;
  }
});

historySearch.addEventListener("input", () => {
  confirmDeleteThreadId = null;
  clearTimeout(historySearchTimer);
  historySearchTimer = setTimeout(renderThreadHistory, 90);
});
if (historyClearBtn) {
  historyClearBtn.addEventListener("click", event => {
    event.preventDefault();
    historySearch.value = "";
    historyClearBtn.hidden = true;
    renderThreadHistory();
    historySearch.focus();
  });
}
if (historyNewBtn) {
  historyNewBtn.addEventListener("click", async () => {
    if (agentState.streaming) return toast("请先停止当前回复，再新建对话。", true);
    threadHistory.hidePopover();
    await $("agentResetBtn").onclick();
    $("agentPromptInput")?.focus();
  });
}

threadHistory.addEventListener("keydown", event => {
  if (event.isComposing) return;
  if (event.target.matches(".thread-rename-input") && event.key === "Escape") {
    event.preventDefault();
    event.stopPropagation();
    renamingThreadId = null;
    renderThreadHistory();
    historySearch.focus();
    return;
  }
  if (confirmDeleteThreadId && event.key === "Escape") {
    event.preventDefault();
    event.stopPropagation();
    confirmDeleteThreadId = null;
    renderThreadHistory();
    return;
  }
  if (event.shiftKey || event.altKey || event.ctrlKey || event.metaKey) return;
  const inSearch = event.target === historySearch;
  if (!inSearch && !event.target.matches("[data-load-thread]")) return;
  const entries = [...historyList.querySelectorAll("[data-load-thread]")];
  if (!entries.length) return;
  const index = entries.indexOf(event.target);
  if (event.key === "ArrowDown") {
    event.preventDefault();
    entries[Math.min(index + 1, entries.length - 1)].focus();
  } else if (event.key === "ArrowUp") {
    event.preventDefault();
    (inSearch ? entries.at(-1) : entries[index - 1] || historySearch).focus();
  } else if (event.key === "Enter" && inSearch) {
    event.preventDefault();
    entries[0].click();
  }
});

historyList.addEventListener("submit", async event => {
  const form = event.target.closest("[data-rename-form]");
  if (!form) return;
  event.preventDefault();
  const id = form.dataset.renameForm;
  const input = form.querySelector(".thread-rename-input");
  const nextTitle = (input?.value || "").trim();
  if (!nextTitle) return toast("请输入对话标题", true);
  try {
    const updated = await api(`/agent/threads/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify({ title: nextTitle }),
    });
    if (historyItems) {
      historyItems = historyItems.map(item => (item.id === id ? { ...item, ...updated, title: updated.title || nextTitle, title_custom: true } : item));
    }
    if (id === agentState.sessionId) {
      agentState.title = updated?.title || nextTitle;
    }
    renamingThreadId = null;
    renderThreadHistory();
  } catch (err) {
    toast(err.message || "重命名失败", true);
  }
});

historyList.addEventListener("click", async event => {
  const button = event.target.closest("button");
  if (button?.hasAttribute("data-history-retry")) {
    fetchThreadHistory();
    return;
  }
  if (button?.hasAttribute("data-expand-group")) {
    expandedHistoryGroups.add(button.dataset.expandGroup);
    renderThreadHistory();
    return;
  }
  if (button?.hasAttribute("data-history-clear-search")) {
    historySearch.value = "";
    renderThreadHistory();
    historySearch.focus();
    return;
  }
  const row = event.target.closest(".thread-history-row");
  if (!row) return;
  const id = row.dataset.threadId;

  if (button?.hasAttribute("data-expand-wins")) {
    event.stopPropagation();
    expandedThreadScopes.add(id);
    renderThreadHistory();
    return;
  }
  if (button?.hasAttribute("data-cancel-rename")) {
    renamingThreadId = null;
    renderThreadHistory();
    return;
  }
  if (button?.hasAttribute("data-rename-thread")) {
    confirmDeleteThreadId = null;
    renamingThreadId = id;
    renderThreadHistory();
    return;
  }
  if (button?.hasAttribute("data-pin-thread")) {
    const currentItem = historyItems?.find(item => item.id === id);
    if (!currentItem) return;
    const nextPinned = !currentItem.pinned;
    try {
      const updated = await api(`/agent/threads/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify({ pinned: nextPinned }),
      });
      if (historyItems) {
        historyItems = historyItems
          .map(item => (item.id === id ? { ...item, ...updated, pinned: nextPinned } : item))
          .sort((a, b) => (Number(Boolean(b.pinned)) - Number(Boolean(a.pinned))) || String(b.updated_at || "").localeCompare(String(a.updated_at || "")));
      }
      renderThreadHistory();
    } catch (err) {
      toast(err.message || "置顶状态更新失败", true);
    }
    return;
  }
  if (button?.hasAttribute("data-del-thread")) {
    if (agentState.streaming && id === agentState.sessionId) return toast("请先停止当前回复，再删除对话。", true);
    renamingThreadId = null;
    confirmDeleteThreadId = id;
    renderThreadHistory();
    return;
  }
  if (button?.hasAttribute("data-cancel-del")) {
    confirmDeleteThreadId = null;
    renderThreadHistory();
    return;
  }
  if (button?.hasAttribute("data-confirm-del")) {
    if (agentState.streaming && id === agentState.sessionId) return toast("请先停止当前回复，再删除对话。", true);
    button.disabled = true;
    try {
      await api(`/agent/threads/${encodeURIComponent(id)}`, { method: "DELETE" });
      if (id === agentState.sessionId) await $("agentResetBtn").onclick();
      if (historyItems) historyItems = historyItems.filter(item => item.id !== id);
      confirmDeleteThreadId = null;
      if (threadHistory.matches(":popover-open")) {
        renderThreadHistory();
        if (!threadHistory.contains(document.activeElement)) historySearch.focus();
      }
      toast("对话已删除");
    } catch (err) {
      button.disabled = false;
      toast(err.message || "删除失败，请重试", true);
    }
    return;
  }
  if (button?.hasAttribute("data-load-thread") || event.target.closest("[data-meta-load]")) {
    if (agentState.streaming && id !== agentState.sessionId) return toast("请先停止当前回复，再切换对话。", true);
    threadHistory.hidePopover();
    if (id !== agentState.sessionId) await loadSavedAgentThread(id);
  }
});

async function loadSavedAgentThread(threadId) {
  const selection = ++historySelection;
  try {
    const data = await api(`/agent/threads/${encodeURIComponent(threadId)}`);
    if (selection !== historySelection || agentState.streaming) return;
    agentState.sessionId = data.id;
    agentState.title = data.title || "新对话";
    agentState.pinnedIds = Array.isArray(data.scope_profiles) ? data.scope_profiles : [];
    syncAgentModeUI();
    renderPinnedWindowChips();
    const timeline = $("agentTimeline");
    timeline.innerHTML = "";
    $("agentWelcome").hidden = Boolean(data.ui_events?.length);
    let curBot = null;
    for (const ev of data.ui_events || []) {
      if (ev.type === "user") {
        curBot = null;
        const u = document.createElement("div");
        u.className = "agent-msg-user";
        const pins = Array.isArray(ev.pinned) ? ev.pinned : [];
        const eps = Array.isArray(ev.endpoints) ? ev.endpoints : [];
        if (pins.length || eps.length) {
          const pinsHtml = pins.map((pid) => {
            const p = state.profiles.find((x) => x.id === pid);
            return `<span class="agent-user-pin">@ ${esc(p ? `#${profileSeq(pid)} ${p.name}` : pid)}</span>`;
          }).join("") + eps.map((ep) =>
            `<span class="agent-user-pin is-endpoint">⚡ ${esc(ep.title || ep.endpoint || `${ep.platform}/${ep.action}`)}</span>`
          ).join("");
          u.innerHTML = `<div class="agent-user-pins">${pinsHtml}</div><div class="agent-msg-user-text">${esc(ev.text || "")}</div>`;
        } else {
          const td = document.createElement("div");
          td.className = "agent-msg-user-text";
          td.textContent = ev.text || "";
          u.appendChild(td);
        }
        timeline.appendChild(u);
      } else {
        if (!curBot) {
          curBot = document.createElement("div");
          curBot.className = "agent-msg-bot";
          timeline.appendChild(curBot);
        }
        if (ev.type === "step") {
          const s = document.createElement("div");
          s.className = "agent-step " + (ev.ok ? "ok" : "err");
          s.innerHTML = `<span class="agent-step-ico">${agentStepIcon(ev.ok ? "ok" : "err")}</span>
            <div class="agent-step-body"><strong>${esc(ev.title || ev.tool)}</strong><small>${esc(agentStepSummary(ev))}</small></div>`;
          curBot.appendChild(s);
          if (ev.card) curBot.appendChild(renderStructuredCard(ev.card));
        } else if (ev.type === "bot_text") {
          const t = document.createElement("div");
          t.className = "agent-bot-text";
          t.innerHTML = renderAgentMarkdown(ev.text || "");
          curBot.appendChild(t);
        }
      }
    }
    syncAgentModeUI();
    scrollAgentBottom();
  } catch (err) {
    if (selection === historySelection) toast(err.message, true);
  }
}

/* ---------------- 侧栏开关、宽屏切换与拖拽调宽 ---------------- */
async function loadAgentConfig() {
  syncProviderFormScope("settings", agentState.provider, agentState.model);
  try {
    const cfg = await api("/agent/config");
    applyAgentConfigPayload(cfg);
  } catch (_) { /* ignore on offline */ }
}

function toggleSideAgent(forceOpen, opts = {}) {
  const next = typeof forceOpen === "boolean" ? forceOpen : !agentState.open;
  if (!next && threadHistory.matches(":popover-open")) threadHistory.hidePopover();
  agentState.open = next;
  if (opts.userInitiated && location.hostname !== "panel.test") {
    try { localStorage.setItem("moltskin.agentClosed", next ? "0" : "1"); } catch (_) {}
  }
  $("agentDock").classList.toggle("open", next);
  if ($("openSideAgentBtn")) {
    $("openSideAgentBtn").classList.toggle("active", next);
    $("openSideAgentBtn").setAttribute("aria-pressed", String(next));
  }
  $("agentEdgeHandle").hidden = next;
  if (next) {
    agentState.monitorHiddenByUser = false;
    renderPinnedWindowChips();
    syncRunningWindowsToMonitor();
    if (!opts.boot && !phoneLayout.matches) setTimeout(() => $("agentInput")?.focus(), 120);
  }
}

$("openSideAgentBtn").onclick = () => toggleSideAgent(undefined, { userInitiated: true });
if ($("homeHeroAgentBtn")) $("homeHeroAgentBtn").onclick = () => toggleSideAgent(true, { userInitiated: true });
if ($("helpOpenAgentBtn")) $("helpOpenAgentBtn").onclick = () => toggleSideAgent(true, { userInitiated: true });
if ($("helpCopyMcpBtn")) $("helpCopyMcpBtn").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("helpMcpCmd").textContent.trim());
    toast("已复制 MCP 接入命令");
  } catch (_) { toast("请手动选中命令复制", true); }
};
$("agentEdgeHandle").onclick = () => toggleSideAgent(true, { userInitiated: true });
$("agentCollapseBtn").onclick = () => toggleSideAgent(false, { userInitiated: true });
$("agentWideBtn").onclick = () => {
  agentState.wide = !agentState.wide;
  $("agentDock").classList.toggle("wide", agentState.wide);
  $("agentWideBtn").classList.toggle("active", agentState.wide);
  if (agentState.wide && agentState.windowFrames.size > 1) {
    agentState.monitorGrid = true;
    renderAgentMonitor();
  }
};
$("agentHideMonitorBtn").onclick = () => {
  agentState.monitorHiddenByUser = true;
  for (const pid of [...agentMonitorStreams.keys()]) teardownMonitorStream(pid);
  agentState.windowFrames.clear();
  agentState.activeMonitorPid = "";
  agentState.monitorGrid = false;
  if ($("agentMonitorTabs")) $("agentMonitorTabs").dataset.sig = "";
  if ($("agentMonitorGrid")) $("agentMonitorGrid").dataset.sig = "";
  $("agentLiveMonitor").hidden = true;
};
$("agentMonitorSingleStage").title = "点击打开内嵌实时操控视口（可直接点击、输入、扫码）";
$("agentMonitorSingleStage").onclick = () => {
  const pid = agentState.activeMonitorPid;
  if (pid && pid !== "default") openLiveViewport(pid);
};

// Drag / double-click / keyboard resize for Side Agent width
$("agentResizeGrip").addEventListener("mousedown", (e) => {
  e.preventDefault();
  agentState.wide = false;
  $("agentDock").classList.remove("wide");
  $("agentWideBtn").classList.remove("active");
  document.body.style.userSelect = "none";
  const onMove = (ev) => {
    const isRtl = document.documentElement.dir === "rtl";
    const w = Math.max(360, Math.min(720, isRtl ? ev.clientX : window.innerWidth - ev.clientX));
    document.documentElement.style.setProperty("--agent-w", w + "px");
  };
  const onUp = () => {
    document.body.style.userSelect = "";
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
  };
  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onUp);
});
$("agentResizeGrip").addEventListener("dblclick", () => {
  agentState.wide = false;
  $("agentDock").classList.remove("wide");
  $("agentWideBtn").classList.remove("active");
  document.documentElement.style.setProperty("--agent-w", "440px");
});
$("agentResizeGrip").addEventListener("keydown", (e) => {
  if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
  e.preventDefault();
  agentState.wide = false;
  $("agentDock").classList.remove("wide");
  $("agentWideBtn").classList.remove("active");
  const cur = $("agentDock").getBoundingClientRect().width || 440;
  const isRtl = document.documentElement.dir === "rtl";
  const grow = isRtl ? e.key === "ArrowRight" : e.key === "ArrowLeft";
  const next = Math.max(360, Math.min(720, cur + (grow ? 24 : -24)));
  document.documentElement.style.setProperty("--agent-w", Math.round(next) + "px");
});

document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "j") {
    e.preventDefault();
    toggleSideAgent();
  }
});

if ($("agentModeSelect")) {
  $("agentModeSelect").onchange = async (e) => {
    agentState.mode = e.target.value;
    syncAgentModeUI();
    try { await api("/agent/config", { method: "PUT", body: JSON.stringify({ mode: agentState.mode }) }); } catch (_) {}
  };
}

$("agentModelSelect").onchange = async (e) => {
  const rawVal = e.target.value;
  if (rawVal === "__configure_new__") {
    renderComposerModelSelect();
    go("settings");
    setTimeout(() => $("sDeepseekKey")?.focus(), 80);
    return;
  }
  try {
    const cfg = await api("/agent/config", { method: "PUT", body: JSON.stringify({ model: rawVal }) });
    applyAgentConfigPayload(cfg);
  } catch (_) {
    if (rawVal.includes("::")) {
      const [prov, mod] = rawVal.split("::", 2);
      agentState.provider = prov;
      agentState.model = mod;
    } else {
      agentState.model = rawVal;
    }
    syncAgentModeUI();
  }
};

function bindProviderFormEvents(scope) {
  const isSettings = scope === "settings";
  const provSel = $(isSettings ? "sAgentProvider" : "agentQuickProvider");
  const modSel = $(isSettings ? "sDeepseekModel" : "agentQuickModel");
  const customWrap = $(isSettings ? "sAgentCustomModelWrap" : "agentQuickCustomModelWrap");
  const customInput = $(isSettings ? "sAgentCustomModel" : "agentQuickCustomModel");
  if (provSel) {
    provSel.onchange = () => {
      syncProviderFormScope(scope, provSel.value);
    };
  }
  if (modSel) {
    modSel.onchange = () => {
      const provObj = findAgentProvider(provSel?.value);
      const hasFetched = Number(provObj?.fetched_count || 0) > 0;
      const showCustom = (provSel?.value === "custom" && !hasFetched) || modSel.value === "__custom__";
      if (customWrap) customWrap.hidden = !showCustom;
      if (showCustom && customInput) customInput.focus();
    };
  }
}
bindProviderFormEvents("settings");

function collectAgentFormPayload(scope) {
  const isSettings = scope === "settings";
  const prov = $(isSettings ? "sAgentProvider" : "agentQuickProvider")?.value || agentState.provider;
  const modVal = $(isSettings ? "sDeepseekModel" : "agentQuickModel")?.value || "";
  const customMod = ($(isSettings ? "sAgentCustomModel" : "agentQuickCustomModel")?.value || "").trim();
  const useCustom = modVal === "__custom__" || (prov === "custom" && Boolean(customMod));
  const finalModel = useCustom ? customMod : modVal;
  if (!finalModel) {
    throw new Error("请填写自定义模型名称（Model ID）");
  }
  const baseUrl = ($(isSettings ? "sAgentBaseUrl" : "agentQuickBaseUrl")?.value || "").trim();
  const keyInput = $(isSettings ? "sDeepseekKey" : "agentQuickKey");
  const rawKey = (keyInput?.value || "").trim();
  const modeVal = isSettings ? ($("sAgentDefaultMode")?.value || agentState.mode) : agentState.mode;
  return { prov, finalModel, baseUrl, rawKey, keyInput, modeVal };
}

async function saveAgentProviderFrom(scope) {
  const hintEl = $(scope === "settings" ? "sAgentTestResult" : "agentQuickHintText");
  try {
    const { prov, finalModel, baseUrl, rawKey, keyInput, modeVal } = collectAgentFormPayload(scope);
    const cfg = await api("/agent/config", {
      method: "PUT",
      body: JSON.stringify({
        provider: prov,
        base_url: baseUrl,
        api_key: rawKey || undefined,
        model: finalModel,
        mode: modeVal,
      }),
    });
    if (keyInput) keyInput.value = "";
    applyAgentConfigPayload(cfg);
    const msg = `✓ 已切换至 ${cfg.provider_name}（${cfg.model_label || cfg.model}${cfg.masked_key ? " · " + cfg.masked_key : ""}）`;
    if (hintEl) hintEl.textContent = msg;
    toast(`${cfg.provider_name} 接口配置已保存`);
    if (scope === "quick" && cfg.has_api_key) $("agentQuickCfg").hidden = true;
  } catch (err) {
    if (hintEl) hintEl.textContent = `✕ ${err.message}`;
    toast(err.message, true);
  }
}

async function testAgentProviderFrom(scope, btn) {
  const hintEl = $(scope === "settings" ? "sAgentTestResult" : "agentQuickHintText");
  const labelNode = btn.querySelector("span") || btn;
  btn.disabled = true;
  const orig = labelNode.textContent;
  labelNode.textContent = "测速中…";
  try {
    const { prov, finalModel, baseUrl, rawKey } = collectAgentFormPayload(scope);
    const res = await api("/agent/test", {
      method: "POST",
      body: JSON.stringify({
        provider: prov,
        base_url: baseUrl,
        api_key: rawKey,
        model: finalModel,
      }),
    });
    const msg = `✓ ${res.provider_name || prov} 接口连通正常（${res.model} · ${res.latency_ms}ms）`;
    if (hintEl) hintEl.textContent = msg;
    toast(msg);
  } catch (err) {
    if (hintEl) hintEl.textContent = `✕ ${err.message}`;
    toast(err.message, true);
  } finally {
    btn.disabled = false;
    labelNode.textContent = orig;
  }
}

async function fetchAgentModelsFrom(scope, btn) {
  const isSettings = scope === "settings";
  const hintEl = $(isSettings ? "sAgentTestResult" : "agentQuickHintText");
  const prov = $(isSettings ? "sAgentProvider" : "agentQuickProvider")?.value || agentState.provider;
  const baseUrl = ($(isSettings ? "sAgentBaseUrl" : "agentQuickBaseUrl")?.value || "").trim();
  const keyInput = $(isSettings ? "sDeepseekKey" : "agentQuickKey");
  const rawKey = (keyInput?.value || "").trim();
  const labelNode = btn.querySelector("span") || btn;
  btn.disabled = true;
  const orig = labelNode.textContent;
  labelNode.textContent = "拉取中…";
  try {
    const res = await api("/agent/fetch-models", {
      method: "POST",
      body: JSON.stringify({
        provider: prov,
        base_url: baseUrl,
        api_key: rawKey,
      }),
    });
    if (keyInput && rawKey) keyInput.value = "";
    if (res.config && Array.isArray(res.config.providers)) {
      agentState.providers = res.config.providers;
    }
    const picked = $(isSettings ? "sDeepseekModel" : "agentQuickModel")?.value;
    const fetchedIds = new Set((res.models || []).map((m) => m.id));
    const preferMod = (picked && fetchedIds.has(picked)) ? picked : (res.models?.[0]?.id || "");
    syncProviderFormScope(scope, prov, preferMod);
    const otherScope = isSettings ? "quick" : "settings";
    const otherProv = $(otherScope === "settings" ? "sAgentProvider" : "agentQuickProvider")?.value;
    if (otherProv === prov) {
      syncProviderFormScope(otherScope, prov, preferMod);
    }
    syncAgentModeUI();
    const msg = `✓ 已从接口拉取 ${res.count} 个可用模型`;
    if (hintEl) hintEl.textContent = msg;
    toast(msg);
  } catch (err) {
    if (hintEl) hintEl.textContent = `✕ ${err.message}`;
    toast(err.message, true);
  } finally {
    btn.disabled = false;
    labelNode.textContent = orig;
  }
}

$("sSaveDeepseekBtn").onclick = () => saveAgentProviderFrom("settings");
$("sTestDeepseekBtn").onclick = (e) => testAgentProviderFrom("settings", e.currentTarget);
$("sFetchModelsBtn").onclick = (e) => fetchAgentModelsFrom("settings", e.currentTarget);

$("agentResetBtn").onclick = async () => {
  ++historySelection;
  if (agentState.streaming) await stopAgentStream();
  try {
    const res = await api("/agent/reset", { method: "POST", body: JSON.stringify({ session_id: agentState.sessionId }) });
    agentState.sessionId = res.session_id || "";
  } catch (_) {
    agentState.sessionId = "";
  }
  agentState.title = "新对话";
  agentState.awaitingConfirmPids.clear();
  agentState.windowFrames.clear();
  agentState.activeMonitorPid = "";
  agentState.userChoseSingle = false;
  for (const pid of [...agentMonitorStreams.keys()]) teardownMonitorStream(pid);
  if ($("agentMonitorTabs")) $("agentMonitorTabs").dataset.sig = "";
  if ($("agentMonitorGrid")) $("agentMonitorGrid").dataset.sig = "";
  syncAgentModeUI();
  $("agentTimeline").innerHTML = "";
  $("agentWelcome").hidden = false;
  syncAgentModeUI();
  $("agentLiveMonitor").hidden = true;
  if (!agentState.monitorHiddenByUser) syncRunningWindowsToMonitor();
  toast("已开启新对话");
};

function scrollAgentBottom() {
  const box = $("agentChatScroll");
  box.scrollTop = box.scrollHeight;
}

const voiceState = {
  recording: false,
  mode: "", // "speech" | "media"
  recog: null,
  mediaRec: null,
  mediaStream: null,
  chunks: [],
  baseText: "",
  finalText: "",
  origPlaceholder: "",
};

function syncComposerActionButtons() {
  const busy = Boolean(agentState.streaming);
  const rec = Boolean(voiceState.recording);
  const sendBtn = $("agentSendBtn");
  const stopBtn = $("agentStopBtn");
  const voiceBtn = $("agentVoiceBtn");
  if (sendBtn) sendBtn.hidden = busy || rec;
  if (stopBtn) {
    stopBtn.hidden = !(busy || rec);
    stopBtn.title = rec ? "停止录音" : "停止生成";
  }
  if (voiceBtn) {
    voiceBtn.classList.toggle("recording", rec);
    voiceBtn.title = rec ? "正在听写（点击完成）" : "语音输入指令";
  }
}

function setAgentStreaming(busy) {
  agentState.streaming = busy;
  syncComposerActionButtons();
}

function getSpeechLangTag() {
  const uiLang = (window.MoltskinI18n && window.MoltskinI18n.getLang && window.MoltskinI18n.getLang()) || "zh-CN";
  const map = {
    "zh-CN": "zh-CN", "zh-TW": "zh-TW", en: "en-US", ja: "ja-JP", ko: "ko-KR",
    ru: "ru-RU", pt: "pt-BR", vi: "vi-VN", de: "de-DE", es: "es-ES", fr: "fr-FR",
    tr: "tr-TR", id: "id-ID", th: "th-TH", uk: "uk-UA", hi: "hi-IN", pl: "pl-PL", it: "it-IT",
    fa: "fa-IR", ar: "ar-SA",
  };
  return map[uiLang] || "zh-CN";
}

function cleanupVoiceMedia() {
  if (voiceState.mediaStream) {
    voiceState.mediaStream.getTracks().forEach((t) => t.stop());
    voiceState.mediaStream = null;
  }
  voiceState.mediaRec = null;
}

async function startMediaRecorderFallback() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    toast("当前浏览器环境不支持麦克风录音", true);
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    voiceState.mediaStream = stream;
    voiceState.chunks = [];
    const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : (MediaRecorder.isTypeSupported("audio/mp4") ? "audio/mp4" : "");
    const mr = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
    voiceState.mediaRec = mr;
    voiceState.mode = "media";
    voiceState.recording = true;
    const inp = $("agentInput");
    if (inp) {
      voiceState.origPlaceholder = voiceState.origPlaceholder || inp.placeholder;
      inp.placeholder = "正在录音，说完点击右侧红色按钮转写…";
    }
    syncComposerActionButtons();

    mr.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) voiceState.chunks.push(ev.data);
    };
    mr.onstop = async () => {
      const usedMime = mr.mimeType || "audio/webm";
      const blob = new Blob(voiceState.chunks, { type: usedMime });
      cleanupVoiceMedia();
      voiceState.recording = false;
      syncComposerActionButtons();
      if (inp && voiceState.origPlaceholder) inp.placeholder = voiceState.origPlaceholder;
      if (blob.size < 200) return;
      try {
        toast("正在识别语音…");
        const b64 = await new Promise((resolve, reject) => {
          const r = new FileReader();
          r.onloadend = () => resolve(String(r.result || ""));
          r.onerror = reject;
          r.readAsDataURL(blob);
        });
        const res = await api("/agent/transcribe", {
          method: "POST",
          body: JSON.stringify({ audio_base64: b64, mime_type: usedMime, lang: getSpeechLangTag() }),
        });
        if (res?.text && inp) {
          const sep = inp.value && !/\s$/.test(inp.value) ? " " : "";
          inp.value = inp.value + sep + res.text;
          syncAgentComposerInputState();
          inp.focus();
        }
      } catch (err) {
        toast(err.message || "语音识别失败", true);
      }
    };
    mr.start();
  } catch (err) {
    cleanupVoiceMedia();
    voiceState.recording = false;
    syncComposerActionButtons();
    toast("无法访问麦克风，请允许麦克风权限", true);
  }
}

function stopVoiceDictation() {
  if (!voiceState.recording) return;
  if (voiceState.mode === "speech" && voiceState.recog) {
    try { voiceState.recog.stop(); } catch (_) {}
    voiceState.recog = null;
  } else if (voiceState.mode === "media" && voiceState.mediaRec && voiceState.mediaRec.state !== "inactive") {
    try { voiceState.mediaRec.stop(); } catch (_) {}
    return; // mr.onstop resets state after uploading
  }
  voiceState.recording = false;
  const inp = $("agentInput");
  if (inp && voiceState.origPlaceholder) inp.placeholder = voiceState.origPlaceholder;
  syncComposerActionButtons();
  if (inp) inp.focus();
}

function toggleVoiceDictation() {
  if (agentState.streaming) return;
  if (voiceState.recording) {
    stopVoiceDictation();
    return;
  }
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const inp = $("agentInput");
  if (!SR) {
    startMediaRecorderFallback();
    return;
  }
  try {
    const recog = new SR();
    recog.lang = getSpeechLangTag();
    recog.continuous = true;
    recog.interimResults = true;
    voiceState.recog = recog;
    voiceState.mode = "speech";
    voiceState.recording = true;
    voiceState.baseText = inp ? inp.value : "";
    voiceState.finalText = "";
    if (inp) {
      voiceState.origPlaceholder = voiceState.origPlaceholder || inp.placeholder;
      inp.placeholder = "正在听写，直接说话即可转为文字…";
    }
    syncComposerActionButtons();

    recog.onresult = (ev) => {
      let interim = "";
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const seg = ev.results[i][0]?.transcript || "";
        if (ev.results[i].isFinal) voiceState.finalText += seg;
        else interim += seg;
      }
      if (inp) {
        const sep = voiceState.baseText && !/\s$/.test(voiceState.baseText) ? " " : "";
        inp.value = voiceState.baseText + (voiceState.finalText || interim ? sep : "") + voiceState.finalText + interim;
        syncAgentComposerInputState();
      }
    };
    recog.onerror = (ev) => {
      const code = ev?.error || "";
      voiceState.recog = null;
      voiceState.recording = false;
      if (inp && voiceState.origPlaceholder) inp.placeholder = voiceState.origPlaceholder;
      syncComposerActionButtons();
      if (code === "network" || code === "service-not-allowed") {
        startMediaRecorderFallback();
        return;
      }
      if (code && code !== "aborted" && code !== "no-speech") {
        toast(code === "not-allowed" ? "请在系统或浏览器中允许麦克风权限" : `语音听写中断：${code}`, true);
      }
    };
    recog.onend = () => {
      if (voiceState.mode === "speech" && voiceState.recording) {
        voiceState.recording = false;
        voiceState.recog = null;
        if (inp && voiceState.origPlaceholder) inp.placeholder = voiceState.origPlaceholder;
        syncComposerActionButtons();
        if (inp) inp.focus();
      }
    };
    recog.start();
  } catch (_) {
    startMediaRecorderFallback();
  }
}

async function stopAgentStream() {
  if (voiceState.recording) {
    stopVoiceDictation();
    return;
  }
  if (agentState.abortCtrl) {
    agentState.abortCtrl.abort();
    agentState.abortCtrl = null;
  }
  if (agentState.sessionId) {
    try { await api("/agent/stop", { method: "POST", body: JSON.stringify({ session_id: agentState.sessionId }) }); } catch (_) {}
  }
  setAgentStreaming(false);
}
$("agentStopBtn").onclick = stopAgentStream;
$("agentVoiceBtn").onclick = toggleVoiceDictation;

/* ---------------- Streaming-Safe GFM Markdown Renderer & Clean Cards ---------------- */
function renderAgentInlineMd(rawLine) {
  const codes = [];
  const withPlaceholders = String(rawLine ?? "").replace(/`([^`\n]+)`/g, (_, codeTxt) => {
    const idx = codes.length;
    codes.push(`<code>${esc(codeTxt)}</code>`);
    return `\x00CODE${idx}\x00`;
  });
  let html = esc(withPlaceholders);
  html = html.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,!?:;，。！？：；]|$)/g, "$1<em>$2</em>");
  html = html.replace(/\x00CODE(\d+)\x00/g, (_, idx) => codes[Number(idx)] || "");
  return html;
}

function renderAgentMarkdown(rawText) {
  const src = String(rawText ?? "").replace(/\r\n/g, "\n");
  if (!src.trim()) return "";

  // Extract fenced code blocks (including unclosed trailing block during streaming)
  const blocks = [];
  const tokenized = src.replace(/```([a-zA-Z0-9_-]*)\n?([\s\S]*?)(?:```|$)/g, (_, _lang, body) => {
    const idx = blocks.length;
    blocks.push(`<pre class="ag-pre"><code>${esc(body.replace(/\n$/, ""))}</code></pre>`);
    return `\n\x00BLOCK${idx}\x00\n`;
  });

  const lines = tokenized.split("\n");
  const out = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) { i++; continue; }

    const blkMatch = trimmed.match(/^\x00BLOCK(\d+)\x00$/);
    if (blkMatch) {
      out.push(blocks[Number(blkMatch[1])] || "");
      i++;
      continue;
    }

    if (/^(-{3,}|\*{3,})$/.test(trimmed)) {
      out.push("<hr>");
      i++;
      continue;
    }

    const hMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (hMatch) {
      const tag = hMatch[1].length <= 2 ? "h4" : "h5";
      out.push(`<${tag}>${renderAgentInlineMd(hMatch[2])}</${tag}>`);
      i++;
      continue;
    }

    // GFM Table
    if (trimmed.includes("|") && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])) {
      const parseRow = (r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => renderAgentInlineMd(c.trim()));
      const headers = parseRow(line);
      i += 2;
      const bodyRows = [];
      while (i < lines.length && lines[i].trim().includes("|") && !lines[i].trim().startsWith("\x00BLOCK")) {
        bodyRows.push(parseRow(lines[i]));
        i++;
      }
      const thHtml = headers.map((h) => `<th>${h}</th>`).join("");
      const tbHtml = bodyRows.map((r) => `<tr>${headers.map((_, ci) => `<td>${r[ci] ?? ""}</td>`).join("")}</tr>`).join("");
      out.push(`<div class="ag-table-wrap"><table class="ag-table"><thead><tr>${thHtml}</tr></thead><tbody>${tbHtml}</tbody></table></div>`);
      continue;
    }

    // Blockquote
    if (trimmed.startsWith(">")) {
      const qLines = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        qLines.push(renderAgentInlineMd(lines[i].trim().replace(/^>\s?/, "")));
        i++;
      }
      out.push(`<blockquote class="ag-quote">${qLines.join("<br>")}</blockquote>`);
      continue;
    }

    // Unordered list
    if (/^[-*•]\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(`<li>${renderAgentInlineMd(lines[i].trim().replace(/^[-*•]\s+/, ""))}</li>`);
        i++;
      }
      out.push(`<ul>${items.join("")}</ul>`);
      continue;
    }

    // Ordered list
    if (/^\d+\.\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(`<li>${renderAgentInlineMd(lines[i].trim().replace(/^\d+\.\s+/, ""))}</li>`);
        i++;
      }
      out.push(`<ol>${items.join("")}</ol>`);
      continue;
    }

    // Paragraph
    const pLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(\x00BLOCK\d+\x00|#{1,4}\s+|[-*•]\s+|\d+\.\s+|>\s?|(-{3,}|\*{3,})$)/.test(lines[i].trim()) &&
      !(lines[i].includes("|") && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1]))
    ) {
      pLines.push(renderAgentInlineMd(lines[i].trim()));
      i++;
    }
    if (pLines.length) out.push(`<p>${pLines.join("<br>")}</p>`);
  }

  return out.join("");
}

function agentCardHead(title, sub, rightHtml = "") {
  return `<div class="agent-card-head">
    <div class="agent-card-title"><strong>${esc(title)}</strong>${sub ? `<small>${esc(sub)}</small>` : ""}</div>
    ${rightHtml}
  </div>`;
}

function agentStepSummary(ev) {
  const summary = ev.summary || "";
  if (ev.tool === "compare_windows_snapshots" && !ev.card) {
    // Older releases counted returned screenshots and saved no per-window read status.
    const legacy = /^已并发采集 (\d+\/\d+) 个窗口的实时快照$/.exec(summary);
    if (legacy) return `截图 ${legacy[1]} · 未记录逐窗页面读取状态`;
  }
  return summary;
}

async function downloadAgentDataset(fmt, card) {
  try {
    const res = await fetch("/api/v1/agent/export-data", {
      method: "POST",
      headers: {
        "Authorization": "Bearer " + TOKEN,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        format: fmt,
        title: card.title || card.endpoint || "moltskin-data",
        rows: Array.isArray(card.rows) ? card.rows : [],
        raw: card.raw ?? null,
        summary: `接口：${card.endpoint || ""}${card.query ? ` · 关键词：${card.query}` : ""}${card.profile ? ` · 窗口：${card.profile}` : ""}`,
      }),
    });
    if (!res.ok) throw new Error(`导出失败 (${res.status})`);
    const blob = await res.blob();
    const disp = res.headers.get("Content-Disposition") || "";
    const m = disp.match(/filename\*=UTF-8''([^;]+)/i);
    const filename = m ? decodeURIComponent(m[1]) : `${(card.endpoint || "data").replace(/[^\w-]+/g, "_")}.${fmt}`;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
    toast(`已导出 ${filename}`);
  } catch (err) {
    toast(err.message || "导出失败", true);
  }
}

function renderStructuredCard(card) {
  const el = document.createElement("div");
  if (card.card_type === "scrape_data") {
    el.className = "agent-data-card";
    const rows = Array.isArray(card.rows) ? card.rows : [];
    const cols = [];
    const colSeen = new Set();
    for (const r of rows.slice(0, 20)) {
      if (!r || typeof r !== "object") continue;
      for (const k of Object.keys(r)) {
        if (!colSeen.has(k) && cols.length < 8) { colSeen.add(k); cols.push(k); }
      }
    }
    const fmtCell = (v) => {
      if (v == null) return "";
      const s = typeof v === "object" ? JSON.stringify(v) : String(v);
      return s.length > 80 ? s.slice(0, 80) + "…" : s;
    };
    const previewRows = rows.slice(0, 10);
    const hasShot = typeof card.screenshot === "string" && card.screenshot.startsWith("data:image/");
    const shotCaption = card.blocked
      ? "页面现场截图 · 触发登录或验证码限制（点击查看大图）"
      : (previewRows.length
          ? "页面现场截图 · 采集完成时的页面画面（点击查看大图）"
          : "页面现场截图 · 本次未解析到列表数据，可直接查看页面实际状态（点击查看大图）");
    const shotHtml = hasShot
      ? `<div class="agent-data-shot">
          <div class="agent-data-shot-head">
            <span>${esc(shotCaption)}</span>
            ${card.url ? `<a href="${esc(card.url)}" target="_blank" rel="noopener" class="agent-data-shot-url" title="${esc(card.url)}">${esc(card.page_title || card.url)}</a>` : ""}
          </div>
          <button type="button" class="agent-data-shot-btn" data-shot-zoom="1" title="点击放大查看完整截图">
            <img src="${esc(card.screenshot)}" alt="采集页面现场截图" loading="lazy">
          </button>
        </div>`
      : "";
    const hasTable = Boolean(cols.length && previewRows.length);
    const defaultView = (!hasTable || card.blocked) && hasShot ? "shot" : "table";
    const tableHtml = hasTable
      ? `<div class="agent-data-table-wrap"><table class="agent-data-table"><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${previewRows.map((r) => `<tr>${cols.map((c) => `<td title="${esc(typeof r[c] === "object" ? JSON.stringify(r[c]) : String(r[c] ?? ""))}">${esc(fmtCell(r[c]))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>${rows.length > 10 ? `<div class="agent-data-more">仅预览前 10 条（共 ${rows.length} 条），导出文件包含全部数据</div>` : ""}`
      : `<div class="agent-data-empty">暂无表格行，请切换 JSON 或现场截图查看</div>`;
    const jsonText = JSON.stringify(card.raw ?? rows, null, 2);
    const metaBadges = [
      `<span class="agent-data-pill ep">${esc(card.endpoint || card.title)}</span>`,
      card.profile ? `<span class="agent-data-pill">窗口 · ${esc(card.profile)}</span>` : `<span class="agent-data-pill">公共直连</span>`,
      `<span class="agent-data-pill">${Number(card.count || rows.length)} 条</span>`,
      card.elapsed_ms ? `<span class="agent-data-pill">${Number(card.elapsed_ms)}ms</span>` : "",
    ].filter(Boolean).join("");
    el.innerHTML = `
      <div class="agent-data-head">
        <div class="agent-data-title"><strong>本次调用</strong>${metaBadges}</div>
        <div class="agent-data-tabs" role="tablist">
          <button type="button" class="agent-data-tab${defaultView === "table" ? " active" : ""}" data-view="table">表格预览</button>
          ${hasShot ? `<button type="button" class="agent-data-tab${defaultView === "shot" ? " active" : ""}" data-view="shot">现场截图</button>` : ""}
          <button type="button" class="agent-data-tab" data-view="json">JSON</button>
        </div>
      </div>
      <div class="agent-data-pane" data-pane="table"${defaultView !== "table" ? " hidden" : ""}>${tableHtml}</div>
      ${hasShot ? `<div class="agent-data-pane" data-pane="shot"${defaultView !== "shot" ? " hidden" : ""}>${shotHtml}</div>` : ""}
      <div class="agent-data-pane" data-pane="json" hidden>
        <div class="agent-data-json-bar"><button type="button" class="btn small" data-copy-json="1">复制 JSON</button></div>
        <pre class="agent-data-json">${esc(jsonText.slice(0, 24000))}</pre>
        ${jsonText.length > 24000 ? `<p class="agent-data-json-cut">已截断，请点击下方 JSON 按钮导出完整文件</p>` : ""}
      </div>
      <div class="agent-data-foot">
        <span class="agent-data-foot-label">导出：</span>
        <button type="button" class="btn small primary" data-export="xlsx">Excel (.xlsx)</button>
        <button type="button" class="btn small" data-export="csv">CSV</button>
        <button type="button" class="btn small" data-export="json">JSON</button>
        <button type="button" class="btn small" data-export="md">Markdown</button>
      </div>`;
    el.querySelectorAll("[data-view]").forEach((btn) => {
      btn.onclick = () => {
        const v = btn.dataset.view;
        el.querySelectorAll("[data-view]").forEach((b) => b.classList.toggle("active", b.dataset.view === v));
        el.querySelectorAll("[data-pane]").forEach((p) => { p.hidden = p.dataset.pane !== v; });
      };
    });
    el.querySelector("[data-copy-json]")?.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(jsonText);
        toast("已复制 JSON 到剪贴板");
      } catch {
        toast("复制失败，请使用导出 JSON 按钮", true);
      }
    });
    el.querySelectorAll("[data-export]").forEach((btn) => {
      btn.onclick = () => downloadAgentDataset(btn.dataset.export, card);
    });
    el.querySelector("[data-shot-zoom]")?.addEventListener("click", () => {
      if (!hasShot) return;
      const dlg = document.createElement("dialog");
      dlg.className = "agent-shot-lightbox";
      dlg.innerHTML = `<div class="agent-shot-lightbox-bar"><span>${esc(card.page_title || card.endpoint || "页面截图")}</span><button type="button" class="btn small">关闭</button></div><img src="${esc(card.screenshot)}" alt="采集页面现场截图">`;
      dlg.querySelector("button").onclick = () => dlg.close();
      dlg.addEventListener("click", (ev) => { if (ev.target === dlg) dlg.close(); });
      dlg.addEventListener("close", () => dlg.remove());
      document.body.appendChild(dlg);
      dlg.showModal();
    });
    return el;
  }

  if (card.card_type === "memory_saved") {
    el.className = "agent-memory-card";
    const p = card.profile || {};
    const factsHtml = (card.facts || []).slice(-6).map((f) =>
      `<span class="agent-mem-fact" title="${esc(f.key)}：${esc(f.value)}"><span><b>${esc(f.key)}</b> · ${esc(f.value)}</span></span>`
    ).join("");
    el.innerHTML = `
      ${agentCardHead("已更新窗口记忆", `#${p.seq || "?"} ${p.name || ""}${p.account_username ? " · " + p.account_username : ""}`)}
      ${(card.persona || card.sop_playbook || factsHtml) ? `<div class="agent-card-body">
        ${card.persona ? `<div><div class="agent-sub-label" style="margin-bottom:3px">定位与语气</div><div class="agent-mem-persona">${esc(card.persona)}</div></div>` : ""}
        ${card.sop_playbook ? `<div><div class="agent-sub-label" style="margin-bottom:4px">标准操作流程 SOP</div><pre class="agent-mem-sop-pre">${esc(card.sop_playbook)}</pre></div>` : ""}
        ${factsHtml ? `<div><div class="agent-sub-label" style="margin-bottom:5px">规则</div><div class="agent-mem-facts">${factsHtml}</div></div>` : ""}
      </div>` : ""}`;
    return el;
  }

  if (card.card_type === "snapshot_report") {
    el.className = "agent-batch-card";
    const items = card.items || [];
    const readCount = items.filter((it) => it.ok).length;
    const imageCount = items.filter((it) => it.has_preview).length;
    const fields = card.requested_fields || [];
    let locatedCount = 0;
    const rows = items.map((it) => {
      const status = [it.ok ? "页面已读取" : "读取失败", it.has_preview ? "已截图" : "无截图"];
      if (it.ok && it.next_text_offset != null) status.push("还有后续正文");
      let fieldStatus = "";
      if (fields.length) {
        if (!it.ok || !Array.isArray(it.missing_fields)) {
          fieldStatus = "指定文本未核对";
        } else if (it.missing_fields.length) {
          fieldStatus = `未定位：${it.missing_fields.join("、")}`;
        } else {
          fieldStatus = "指定文本均已定位";
          locatedCount++;
        }
      }
      return `<div class="agent-batch-row">
        <div class="agent-prof-main">
          <div class="agent-prof-line">
            ${it.seq != null ? `<span class="agent-prof-seq">#${esc(it.seq)}</span>` : ""}
            <strong>${esc(it.name || it.profile_id)}</strong>
          </div>
          <div class="agent-prof-sub">${status.join(" · ")}</div>
          ${fieldStatus ? `<div class="agent-snapshot-source">${esc(fieldStatus)}</div>` : ""}
          ${[it.title, it.url, it.error].filter(Boolean).map((s) => `<div class="agent-snapshot-source">${esc(s)}</div>`).join("")}
        </div>
      </div>`;
    }).join("");
    let counts = `页面读取 ${readCount}/${items.length} · 截图 ${imageCount}/${items.length}`;
    if (fields.length) counts += ` · 指定文本全部定位 ${locatedCount}/${items.length} 窗`;
    el.innerHTML = agentCardHead("多窗口页面快照", counts) +
      `<div class="agent-card-body"><div class="agent-batch-list">${rows}</div></div>`;
    return el;
  }

  if (card.card_type === "batch_report") {
    el.className = "agent-batch-card";
    const items = card.items || [];
    const okCount = items.filter((it) => it.ok).length;
    const failCount = items.length - okCount;
    const pills = `<div class="agent-batch-stats">
      <span class="agent-pill ok">${okCount} 个窗口操作完成</span>
      ${failCount ? `<span class="agent-pill warn">${failCount} 失败</span>` : ""}
    </div>`;
    const rowsHtml = items.map((it) => `
      <div class="agent-batch-row">
        <span class="agent-row-status${it.ok ? "" : " err"}">${icon(it.ok ? "check" : "x")}</span>
        <div class="agent-prof-main">
          <div class="agent-prof-line"><span class="agent-prof-seq">#${esc(it.seq ?? "?")}</span><strong>${esc(it.name || it.profile_id)}</strong></div>
          <div class="agent-prof-sub"><span title="${esc(it.detail || it.error || "")}">${esc(it.detail || it.error || "已完成")}</span></div>
        </div>
        ${it.preview_image ? `<img src="${it.preview_image}" data-focus-frame="${esc(it.profile_id)}" width="52" height="34" alt="窗口预览">` : ""}
      </div>`).join("");
    el.innerHTML = `
      ${agentCardHead(card.title || "多窗口执行结果", `共 ${items.length} 个窗口`, pills)}
      <div class="agent-card-body"><div class="agent-batch-list">${rowsHtml}</div></div>`;
    el.querySelectorAll("[data-focus-frame]").forEach((img) => {
      img.onclick = () => {
        agentState.activeMonitorPid = img.dataset.focusFrame;
        agentState.monitorGrid = false;
        renderAgentMonitor();
      };
    });
    return el;
  }
  return el;
}

function buildInteractiveConfirmCard(ev, botContainer) {
  const card = document.createElement("div");
  const kind = ev.confirm_kind || "account";
  card.className = ("agent-confirm-card " + (kind === "publish" ? "publish" : (kind === "picker" || kind === "scrape_window") ? "picker" : "")).trim();

  // Card Type A: Interactive Multi-Account Picker (`ask_account_choice`) and pre-scrape window picker (`scrape_window`)
  if (kind === "picker" || kind === "scrape_window") {
    const isScrape = kind === "scrape_window";
    const candidates = ev.profiles || (ev.profile ? [ev.profile] : []);
    const inputType = ev.allow_multiple === false ? "radio" : "checkbox";
    const optsHtml = candidates.map((p, idx) => {
      const checked = isScrape ? p.id === ev.default_id : idx === 0;
      const stateHtml = p.virtual
        ? `<span class="agent-prof-state">将新建</span>`
        : agentProfileState(p);
      const tag = p.ops_account ? `<span class="agent-pill warn" title="绑定了社媒账号，不建议用于采集">运营号</span>` : "";
      return `
      <label class="agent-picker-opt">
        <input type="${inputType}" name="cfm_${esc(ev.confirm_id)}" value="${esc(p.id)}" ${checked ? "checked" : ""}>
        ${p.virtual ? `<span class="agent-avatar" aria-hidden="true">${icon("plus")}</span>` : agentAvatar(p)}
        ${agentProfileMain(p)}
        ${tag}${stateHtml}
      </label>`;
    }).join("");

    card.innerHTML = `
      ${agentCardHead(isScrape ? "选择采集窗口" : "选择目标窗口", ev.question || "勾选本次要操作的浏览器窗口",
        `<span class="agent-pill">${inputType === "radio" ? "单选" : "可多选"}</span>`)}
      <div class="agent-card-body"><div class="agent-confirm-profs">${optsHtml}</div></div>
      <div class="agent-card-foot agent-confirm-btns">
        <button type="button" class="btn small" data-cfm="no">取消</button>
        <button type="button" class="btn small primary" data-cfm="yes">${isScrape ? "开始采集" : "继续"}</button>
      </div>`;

    const updateCount = () => {
      if (isScrape) return;
      const n = card.querySelectorAll("input:checked").length;
      const btn = card.querySelector('[data-cfm="yes"]');
      if (btn) btn.textContent = n ? `继续 (${n})` : "继续";
    };
    card.querySelectorAll("input").forEach((i) => { i.onchange = updateCount; });
    updateCount();

    const submitPicker = async (approved) => {
      const selected = [...card.querySelectorAll("input:checked")].map((i) => i.value);
      if (approved && !selected.length) return toast("请至少勾选 1 个目标窗口", true);
      card.querySelectorAll("input").forEach((i) => { i.disabled = true; });
      const pickedName = (candidates.find((c) => c.id === selected[0]) || {}).name || "";
      card.querySelector(".agent-confirm-btns").innerHTML = approved
        ? agentResolvedHtml(true, isScrape ? `使用窗口：${pickedName}` : `已选定 ${selected.length} 个窗口`)
        : agentResolvedHtml(false, "已取消");
      await consumeAgentSSE("/agent/confirm", {
        session_id: agentState.sessionId,
        confirm_id: ev.confirm_id,
        approved,
        selected_profile_ids: selected,
        mode: agentState.mode,
      }, botContainer);
    };
    card.querySelector('[data-cfm="yes"]').onclick = () => submitPicker(true);
    card.querySelector('[data-cfm="no"]').onclick = () => submitPicker(false);
    return card;
  }

  // Card Type B & C: Single / Multi-Window Studio Approval Gate Card + Inline Editable Drafts
  const profList = (ev.profiles && ev.profiles.length) ? ev.profiles : (ev.profile ? [ev.profile] : []);
  const isPublish = kind === "publish";
  card.classList.add("gate-card");
  const headTitle = isPublish
    ? "确认执行最终发布操作"
    : (profList.length > 1 ? `确认并发操控 ${profList.length} 个浏览器窗口` : "确认操作目标浏览器窗口");
  const headSub = isPublish
    ? "审批模式已挂起真实提交动作，请核对下方目标窗口与变更明细"
    : (profList.length > 1 ? "核对目标窗口与待执行动作无误后并发放行" : "核对目标窗口与待执行动作无误后继续");

  const actionsArr = Array.isArray(ev.actions) ? ev.actions : [];
  const gateRowsHtml = profList.map((prof) => {
    const matched = actionsArr.filter((a) => a.profile?.id === prof.id);
    const chipTxt = matched.length
      ? matched.map((a) => a.chip || a.title).slice(0, 2).join(" · ")
      : (actionsArr[0]?.chip || (prof.status === "running" ? "运行中 · 待执行" : "待后台启动"));
    const tipTxt = matched.map((a) => `${a.title}${a.detail ? " · " + a.detail : ""}`).join("；") || chipTxt;
    return `<div class="agent-gate-row">
      ${agentAvatar(prof, true)}
      <span class="agent-prof-seq">#${esc(prof.seq ?? "?")}</span>
      <strong>${esc(prof.name || prof.id)}</strong>
      ${prof.account_username ? `<span class="agent-gate-handle">${esc(prof.account_username)}</span>` : ""}
      <span class="agent-gate-act" title="${esc(tipTxt)}">${esc(chipTxt)}</span>
    </div>`;
  }).join("");

  const unboundActs = actionsArr.filter((a) => !a.profile?.id && !profList.length);
  const unboundHtml = unboundActs.map((a) =>
    `<li><div><strong>${esc(a.title)}</strong>${a.detail ? ` <span class="muted">· ${esc(a.detail)}</span>` : ""}</div></li>`
  ).join("");

  const drafts = ev.editable_drafts || [];
  const draftsHtml = drafts.map((d) => {
    const p = d.profile || {};
    const label = p.name ? `#${p.seq || "?"} ${p.name}` : "待输入文案";
    return `<div class="agent-draft-editor">
      <div class="agent-draft-editor-head">${agentAvatar(p, true)}<strong>${esc(label)}</strong><small data-count>${String(d.text || "").length} 字</small></div>
      <textarea data-draft-key="${esc(d.key)}" aria-label="${esc(label)} 草稿">${esc(d.text)}</textarea>
    </div>`;
  }).join("");

  card.innerHTML = `
    ${agentCardHead(headTitle, headSub, `<span class="agent-pill gate"><svg class="i"><use href="#i-lock"/></svg>${isPublish ? "审批拦截" : "待审批"}</span>`)}
    <div class="agent-card-body">
      ${gateRowsHtml ? `<div class="agent-gate-list">${gateRowsHtml}</div>` : ""}
      ${unboundHtml ? `<ol class="agent-confirm-actions-list">${unboundHtml}</ol>` : ""}
      ${draftsHtml ? `<div style="display:flex;flex-direction:column;gap:8px"><div class="agent-sub-label">草稿内容（可直接微调）</div>${draftsHtml}</div>` : ""}
    </div>
    <div class="agent-card-foot agent-confirm-btns">
      <span class="agent-foot-note"><svg class="i"><use href="#i-shield"/></svg>${isPublish ? "未获批准前不会触发提交" : "未获批准前不会执行操作"}</span>
      <button type="button" class="btn small" data-cfm="no">${isPublish ? "暂不发布" : "取消"}</button>
      <button type="button" class="btn small primary" data-cfm="yes">${isPublish ? `批准发布${profList.length > 1 ? ` (${profList.length})` : ""}` : `批准执行${profList.length > 1 ? ` (${profList.length})` : ""}`}</button>
    </div>`;

  card.querySelectorAll("textarea[data-draft-key]").forEach((ta) => {
    ta.addEventListener("input", () => {
      const counter = ta.parentElement.querySelector("[data-count]");
      if (counter) counter.textContent = `${ta.value.length} 字`;
    });
  });

  const resolveCard = async (approved) => {
    agentState.awaitingConfirmPids.clear();
    syncAgentMonitorChrome();
    const overrides = {};
    card.querySelectorAll("textarea[data-draft-key]").forEach((ta) => {
      overrides[ta.dataset.draftKey] = ta.value;
      ta.readOnly = true;
    });
    card.querySelector(".agent-confirm-btns").innerHTML =
      approved ? agentResolvedHtml(true, isPublish ? "已批准发布" : "已批准执行") : agentResolvedHtml(false, isPublish ? "已保留草稿，未发布" : "已取消");
    await consumeAgentSSE("/agent/confirm", {
      session_id: agentState.sessionId,
      confirm_id: ev.confirm_id,
      approved,
      draft_overrides: Object.keys(overrides).length ? overrides : undefined,
      mode: agentState.mode,
    }, botContainer);
  };
  card.querySelector('[data-cfm="yes"]').onclick = () => resolveCard(true);
  card.querySelector('[data-cfm="no"]').onclick = () => resolveCard(false);
  return card;
}

async function consumeAgentSSE(path, payload, botContainer) {
  setAgentStreaming(true);
  const ctrl = new AbortController();
  agentState.abortCtrl = ctrl;

  let reasoningEl = null;
  let textEl = null;
  let rawTextBuf = "";
  const stepEls = new Map();

  const resetTextSegment = () => {
    textEl = null;
    rawTextBuf = "";
  };

  const ensureTextEl = () => {
    if (!textEl) {
      textEl = document.createElement("div");
      textEl.className = "agent-bot-text";
      botContainer.appendChild(textEl);
    }
    return textEl;
  };

  try {
    const res = await fetch("/api/v1" + path, {
      method: "POST",
      headers: {
        "Authorization": "Bearer " + TOKEN,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      signal: ctrl.signal,
    });
    if (!res.ok) {
      let msg = `请求失败 (${res.status})`;
      try { const j = await res.json(); msg = j?.error?.message || msg; } catch (_) {}
      throw new Error(msg);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buf = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      let sepIdx;
      while ((sepIdx = buf.indexOf("\n\n")) !== -1) {
        const frame = buf.slice(0, sepIdx).trim();
        buf = buf.slice(sepIdx + 2);
        if (!frame.startsWith("data:")) continue;
        let ev;
        try { ev = JSON.parse(frame.slice(5).trim()); } catch (_) { continue; }

        if (ev.type === "session") {
          agentState.sessionId = ev.session_id || agentState.sessionId;
          if (ev.title) {
            agentState.title = ev.title;
            syncAgentModeUI();
          }
        } else if (ev.type === "reasoning") {
          if (!reasoningEl) {
            reasoningEl = document.createElement("details");
            reasoningEl.className = "agent-reasoning";
            reasoningEl.open = true;
            reasoningEl.innerHTML = `<summary>思考过程</summary><pre></pre>`;
            botContainer.appendChild(reasoningEl);
          }
          reasoningEl.querySelector("pre").textContent += ev.delta || "";
          resetTextSegment();
        } else if (ev.type === "text") {
          if (reasoningEl) reasoningEl.open = false;
          rawTextBuf += ev.delta || "";
          ensureTextEl().innerHTML = renderAgentMarkdown(rawTextBuf);
        } else if (ev.type === "step_start") {
          resetTextSegment();
          markAiStepStart(ev.call_id, ev.tool, ev.profile, ev.profiles);
          const step = document.createElement("div");
          step.className = "agent-step";
          step.innerHTML = `
            <span class="agent-step-ico"><svg class="agent-spin-svg" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-opacity="0.18" stroke-width="1.8"/><path d="M8 2a6 6 0 0 1 6 6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg></span>
            <div class="agent-step-body">
              <strong>${esc(ev.title || ev.tool)}</strong>
              ${ev.detail ? `<small>${esc(ev.detail)}</small>` : `<small>执行中…</small>`}
            </div>`;
          botContainer.appendChild(step);
          stepEls.set(ev.call_id, step);
        } else if (ev.type === "step_done") {
          markAiStepDone(ev.call_id);
          const step = stepEls.get(ev.call_id);
          if (step) {
            step.className = "agent-step " + (ev.ok ? "ok" : "err");
            step.querySelector(".agent-step-ico").innerHTML = agentStepIcon(ev.ok ? "ok" : "err");
            const sub = step.querySelector("small");
            if (sub) sub.textContent = agentStepSummary(ev);
          }
          if (ev.tool === "stop_profile" && ev.profile?.id) {
            teardownMonitorStream(ev.profile.id);
          }
          if (Array.isArray(ev.window_frames) && ev.window_frames.length) {
            for (const wf of ev.window_frames) {
              if (wf.preview_image) upsertMonitorFrame(wf.profile, wf.preview_image);
            }
            if (ev.window_frames.length > 1) {
              agentState.userChoseSingle = false;
              agentState.monitorGrid = true;
              renderAgentMonitor();
            }
          } else if (ev.preview_image) {
            upsertMonitorFrame(ev.profile, ev.preview_image);
          }
          if (ev.cursors && typeof ev.cursors === "object") {
            for (const [cpid, cmsg] of Object.entries(ev.cursors)) {
              if (cmsg) _handleAiCursorPacket(cpid, cmsg);
            }
          }
          if (ev.card) {
            botContainer.appendChild(renderStructuredCard(ev.card));
          }
          if (["create_profile", "launch_profile", "batch_launch_profiles", "batch_dispatch_windows", "stop_profile", "assign_profile_proxy", "warmup_profile"].includes(ev.tool)) {
            refresh({ silent: true }).catch(() => {});
          }
        } else if (ev.type === "confirm_required") {
          resetTextSegment();
          const gateProfs = Array.isArray(ev.profiles) && ev.profiles.length ? ev.profiles : (ev.profile ? [ev.profile] : []);
          agentState.awaitingConfirmPids = new Set(gateProfs.map((p) => p?.id).filter(Boolean));
          if (Array.isArray(ev.window_frames) && ev.window_frames.length) {
            for (const wf of ev.window_frames) {
              if (wf.preview_image) upsertMonitorFrame(wf.profile, wf.preview_image);
            }
          } else {
            for (const gp of gateProfs) {
              if (gp?.id && gp.status === "running" && !agentState.windowFrames.has(gp.id)) {
                upsertMonitorFrame(gp, "");
              }
            }
          }
          if (ev.cursors && typeof ev.cursors === "object") {
            for (const [cpid, cmsg] of Object.entries(ev.cursors)) {
              if (cmsg) _handleAiCursorPacket(cpid, cmsg);
            }
          }
          syncAgentMonitorChrome();
          botContainer.appendChild(buildInteractiveConfirmCard(ev, botContainer));
        } else if (ev.type === "confirm_resolved") {
          agentState.awaitingConfirmPids.clear();
          syncAgentMonitorChrome();
        } else if (ev.type === "error") {
          const errBox = document.createElement("div");
          errBox.className = "agent-bot-err";
          errBox.textContent = ev.message || "发生错误";
          if (ev.code === "NO_API_KEY") {
            const cfgBtn = document.createElement("button");
            cfgBtn.type = "button";
            cfgBtn.className = "btn small";
            cfgBtn.style.marginLeft = "8px";
            cfgBtn.textContent = "前往设置配置";
            cfgBtn.onclick = () => {
              go("settings");
              setTimeout(() => $("sDeepseekKey")?.focus(), 80);
            };
            errBox.appendChild(cfgBtn);
          }
          botContainer.appendChild(errBox);
        }
        scrollAgentBottom();
      }
    }
  } catch (err) {
    if (err.name !== "AbortError") {
      const errBox = document.createElement("div");
      errBox.className = "agent-bot-err";
      errBox.textContent = err.message;
      botContainer.appendChild(errBox);
    }
  } finally {
    for (const [, step] of stepEls) {
      if (!step.classList.contains("ok") && !step.classList.contains("err")) {
        step.className = "agent-step err";
        const ico = step.querySelector(".agent-step-ico");
        if (ico) ico.innerHTML = agentStepIcon("err");
        const sub = step.querySelector("small");
        if (sub && (!sub.textContent || sub.textContent === "执行中…")) sub.textContent = "已中断";
      }
    }
    clearAllAiActing();
    setAgentStreaming(false);
    scrollAgentBottom();
  }
}

function syncAgentComposerInputState() {
  const inp = $("agentInput");
  const box = $("agentComposerBox");
  if (!inp || !box) return;
  box.classList.toggle("has-text", Boolean(inp.value.trim()));
  inp.style.height = "auto";
  inp.style.height = Math.min(152, Math.max(46, inp.scrollHeight)) + "px";
}

async function sendAgentPrompt(customText) {
  if (voiceState.recording) stopVoiceDictation();
  if (agentState.streaming) return;
  let text = (typeof customText === "string" ? customText : $("agentInput").value).trim();
  const sentEndpoints = [...agentState.attachedEndpoints];
  if (!text && sentEndpoints.length) {
    text = `请帮我调用已拖入的采集接口（${sentEndpoints.map((e) => e.title || e.endpoint).join("、")}）并整理结果`;
  }
  if (!text) return;
  if (typeof customText !== "string") {
    $("agentInput").value = "";
    syncAgentComposerInputState();
  }
  if (sentEndpoints.length) {
    agentState.attachedEndpoints = [];
    renderPinnedWindowChips();
  }
  agentState.awaitingConfirmPids.clear();
  $("agentWelcome").hidden = true;

  const timeline = $("agentTimeline");
  const uBubble = document.createElement("div");
  uBubble.className = "agent-msg-user";
  if (agentState.pinnedIds.length || sentEndpoints.length) {
    const winPinsHtml = agentState.pinnedIds.map((pid) => {
      const p = state.profiles.find((x) => x.id === pid);
      return `<span class="agent-user-pin">@ ${esc(p ? `#${profileSeq(pid)} ${p.name}` : pid)}</span>`;
    }).join("");
    const epPinsHtml = sentEndpoints.map((ep) =>
      `<span class="agent-user-pin is-endpoint">⚡ ${esc(ep.title || ep.endpoint)}</span>`
    ).join("");
    uBubble.innerHTML = `<div class="agent-user-pins">${winPinsHtml}${epPinsHtml}</div><div class="agent-msg-user-text">${esc(text)}</div>`;
  } else {
    const txtDiv = document.createElement("div");
    txtDiv.className = "agent-msg-user-text";
    txtDiv.textContent = text;
    uBubble.appendChild(txtDiv);
  }
  timeline.appendChild(uBubble);
  if (!agentState.title || agentState.title === "新对话") {
    agentState.title = text.replace(/\s+/g, " ").slice(0, 22);
  }
  syncAgentModeUI();

  const botBox = document.createElement("div");
  botBox.className = "agent-msg-bot";
  timeline.appendChild(botBox);
  scrollAgentBottom();

  await consumeAgentSSE("/agent/chat", {
    message: text,
    session_id: agentState.sessionId,
    mode: agentState.mode,
    model: `${agentState.provider}::${agentState.model}`,
    pinned_profile_ids: agentState.pinnedIds,
    attached_endpoints: sentEndpoints,
    workspace: localStorage.getItem("moltskin.ws_mode") || "base",
  }, botBox);
}

/* ---------------- 左侧拖入右侧 AI 对话（采集接口卡片 / 浏览器窗口） ---------------- */
(function initAgentDropZone() {
  const dock = $("agentDock");
  const overlay = $("agentDropOverlay");
  if (!dock || !overlay) return;
  let depth = 0;

  const isAgentDrop = (e) => {
    const types = Array.from(e.dataTransfer?.types || []);
    return types.includes("application/x-moltskin-agent-drop");
  };

  dock.addEventListener("dragenter", (e) => {
    if (!isAgentDrop(e)) return;
    e.preventDefault();
    depth += 1;
    overlay.hidden = false;
    dock.classList.add("is-drop-active");
  });

  dock.addEventListener("dragover", (e) => {
    if (!isAgentDrop(e)) return;
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
    overlay.hidden = false;
    dock.classList.add("is-drop-active");
  });

  dock.addEventListener("dragleave", (e) => {
    if (!dock.classList.contains("is-drop-active")) return;
    depth = Math.max(0, depth - 1);
    if (depth === 0 || !dock.contains(e.relatedTarget)) {
      depth = 0;
      overlay.hidden = true;
      dock.classList.remove("is-drop-active");
    }
  });

  dock.addEventListener("drop", (e) => {
    depth = 0;
    overlay.hidden = true;
    dock.classList.remove("is-drop-active");
    const raw = e.dataTransfer?.getData("application/x-moltskin-agent-drop");
    if (!raw) return;
    e.preventDefault();
    let item;
    try { item = JSON.parse(raw); } catch { return; }
    if (!item || typeof item !== "object") return;

    if (item.type === "profile" && item.id) {
      if (!agentState.pinnedIds.includes(item.id)) {
        agentState.pinnedIds.push(item.id);
        renderPinnedWindowChips();
      }
      const p = state.profiles.find((x) => x.id === item.id);
      toast(`已引用窗口「${p ? p.name : item.id}」到 AI 对话`);
      $("agentInput")?.focus();
      return;
    }

    if (item.type === "endpoint" && item.platform && item.action) {
      const key = item.endpoint || `${item.platform}/${item.action}`;
      if (!agentState.attachedEndpoints.some((x) => (x.endpoint || `${x.platform}/${x.action}`) === key)) {
        agentState.attachedEndpoints.push({
          platform: item.platform,
          action: item.action,
          endpoint: key,
          title: item.title || key,
        });
        renderPinnedWindowChips();
      }
      toast(`已拖入采集接口「${item.title || key}」`);
      $("agentInput")?.focus();
    }
  });
})();

$("agentSendBtn").onclick = () => sendAgentPrompt();
$("agentInput").addEventListener("input", (e) => {
  syncAgentComposerInputState();
  if (e.target.value.endsWith("@")) {
    openPinWindowPopover($("agentPinAddBtn"));
  }
});
$("agentInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    sendAgentPrompt();
  }
});
if ($("agentWelcomeHero")) {
  $("agentWelcomeHero").onclick = () => renderAgentWelcomeState(true);
}
document.querySelectorAll("[data-agent-prompt]").forEach((chip) => {
  chip.onclick = () => sendAgentPrompt(chip.dataset.agentPrompt);
});

/* ---------------- 启动 ---------------- */
(function init() {
  $("searchShortcut").textContent = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘ K" : "Ctrl K";
  setView(state.view);
  fillSelects();
  renderList();
  openDashboardRoute();
  if (location.hostname !== "panel.test" && window.innerWidth >= 1220 && localStorage.getItem("moltskin.agentClosed") !== "1") {
    toggleSideAgent(true, { boot: true });
  }
  Promise.all([
    refresh({ silent: true }).then(refreshProxies).catch(() => {}),
    loadAgentConfig().catch(() => {}),
    location.hostname !== "panel.test" ? probeSystemNetworkSilently().catch(() => {}) : Promise.resolve(),
  ]).then(() => {
    renderAgentWelcomeState(false);
  });
  setInterval(() => {
    if (document.hidden) return;
    const edited = state.editingId;
    if (edited && $("profileMask").classList.contains("show") && $("fEngine").value === "chromium") {
      api(`/profiles/${edited}/status`).then((p) => updateEditLock(edited, p.status)).catch(() => {});
    } else if (canAutoRefresh()) {
      refresh({ silent: true }).catch(() => {});
    }
  }, 4000);
  if (location.hostname !== "panel.test") {
    setInterval(() => {
      if (!document.hidden && canAutoRefresh()) probeSystemNetworkSilently().catch(() => {});
    }, 60000);
  }
})();

