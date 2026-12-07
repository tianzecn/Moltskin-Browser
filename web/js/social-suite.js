/* ---------------- 社媒运营套件（账密/2FA · 窗口排列 · 同步器 · 书签 · Cookie Robot） ---------------- */
const SOCIAL_META = {
  x: { label: "X", icon: "x", color: "#09090b", url: "https://x.com/home" },
  tiktok: { label: "TikTok", icon: "tiktok", color: "#09090b", url: "https://www.tiktok.com/" },
  instagram: { label: "Instagram", icon: "instagram", color: "linear-gradient(135deg, #f58529, #dd2a7b 55%, #8134af)", url: "https://www.instagram.com/" },
  facebook: { label: "Facebook", icon: "facebook", color: "#0866FF", url: "https://www.facebook.com/" },
  reddit: { label: "Reddit", icon: "reddit", color: "#FF4500", url: "https://www.reddit.com/" },
  youtube: { label: "YouTube", icon: "youtube", color: "#FF0000", url: "https://studio.youtube.com/" },
  discord: { label: "Discord", icon: "discord", color: "#5865F2", url: "https://discord.com/app" },
  linkedin: { label: "LinkedIn", icon: "linkedin", color: "#0A66C2", url: "https://www.linkedin.com/feed/" },
  telegram: { label: "Telegram", icon: "telegram", color: "#26A5E4", url: "https://web.telegram.org/" },
  pinterest: { label: "Pinterest", icon: "pinterest", color: "#BD081C", url: "https://www.pinterest.com/" },
  amazon: { label: "Amazon", icon: "amazon", color: "#232F3E", url: "https://sellercentral.amazon.com/" },
  tiktok_shop: { label: "TikTok Shop", icon: "tiktok", color: "#0f172a", url: "https://seller-us.tiktok.com/" },
  shopify: { label: "Shopify", icon: "shopify", color: "#5E8E3E", url: "https://admin.shopify.com/" },
  shopee: { label: "Shopee", icon: "shopee", color: "#EE4D2D", url: "https://seller.shopee.com/" },
  temu: { label: "Temu", icon: "temu", color: "#FB7701", url: "https://seller.temu.com/" },
  ebay: { label: "eBay", icon: "ebay", color: "#0064D2", url: "https://www.ebay.com/sh/ovw" },
  etsy: { label: "Etsy", icon: "etsy", color: "#F1641E", url: "https://www.etsy.com/your/shops/me/dashboard" },
  walmart: { label: "Walmart", icon: "walmart", color: "#0071CE", url: "https://seller.walmart.com/" },
  chatgpt: { label: "ChatGPT", icon: "chatgpt", color: "#10a37f", url: "https://chatgpt.com/" },
  claude: { label: "Claude", icon: "claude", color: "#d97757", url: "https://claude.ai/new" },
  gemini: { label: "Gemini", icon: "gemini", color: "linear-gradient(135deg, #3186FF, #7A5AF8 55%, #D96570)", url: "https://gemini.google.com/app" },
  grok: { label: "Grok", icon: "grok", color: "#09090b", url: "https://grok.com/" },
  perplexity: { label: "Perplexity", icon: "perplexity", color: "#20808d", url: "https://www.perplexity.ai/" },
  deepseek: { label: "DeepSeek", icon: "deepseek", color: "#4d6bfe", url: "https://chat.deepseek.com/" },
  gmail: { label: "Gmail", icon: "gmail", color: "#EA4335", url: "https://mail.google.com/" },
  outlook: { label: "Outlook", icon: "outlook", color: "#0078D4", url: "https://outlook.live.com/mail/" },
  protonmail: { label: "Proton", icon: "protonmail", color: "#6D4AFF", url: "https://mail.proton.me/" },
  yahoo: { label: "Yahoo", icon: "yahoo", color: "#6001D2", url: "https://mail.yahoo.com/" },
  email: { label: "企业邮箱", icon: "email", color: "#0284c7", url: "" },
  custom: { label: "自定义网站", icon: "web", color: "#475569", url: "" },
};

function brandIcon(key, cls = "") {
  return key ? `<svg class="brand-ico ${cls}" aria-hidden="true"><use href="#b-${key}"/></svg>` : icon("globe");
}

function parseProfilePlatforms(p) {
  if (Array.isArray(p?.social_platforms) && p.social_platforms.length) {
    return p.social_platforms.map((x) => String(x || "").trim().toLowerCase()).filter((x) => SOCIAL_META[x]);
  }
  return String(p?.social_platform || "")
    .split(",")
    .map((x) => x.trim().toLowerCase())
    .filter((x) => SOCIAL_META[x]);
}

const AGENT_CTRL_META = {
  antigravity: {
    label: "Antigravity",
    color: "#2563eb",
    svg: `<img class="ag-ctrl-icon" src="/assets/agents/antigravity.png" alt="Antigravity">`,
  },
  claude: {
    label: "Claude",
    color: "#d97757",
    svg: `<img class="ag-ctrl-icon" src="/assets/agents/claude.png" alt="Claude">`,
  },
  codex: {
    label: "Codex",
    color: "#10a37f",
    svg: `<img class="ag-ctrl-icon" src="/assets/agents/codex.png" alt="Codex">`,
  },
  cursor: {
    label: "Cursor",
    color: "#18181b",
    svg: `<img class="ag-ctrl-icon" src="/assets/agents/cursor.png" alt="Cursor">`,
  },
  moltskin: {
    label: "内置中控",
    color: "#4f46e5",
    svg: `<img class="ag-ctrl-icon" src="/logo-browser.png" alt="Moltskin">`,
  },
  cli: {
    label: "CLI",
    color: "#475569",
    svg: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect width="24" height="24" rx="5.5" fill="#334155"/><polyline points="6.5 16 10.5 12 6.5 8" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><line x1="12.5" y1="16" x2="17.5" y2="16" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round"/></svg>`,
  },
};

function _fmtAgoShort(sec) {
  const s = Math.max(0, Math.floor(Number(sec || 0)));
  if (s < 60) return `${s}秒前`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}分钟前`;
  return `${Math.floor(m / 60)}小时前`;
}

function _fmtDurShort(sec) {
  const s = Math.max(0, Math.floor(Number(sec || 0)));
  if (s < 60) return "";
  const m = Math.floor(s / 60);
  if (m < 60) return ` ${m}m`;
  return ` ${Math.floor(m / 60)}h`;
}

function agentControlBadge(p) {
  const ctrl = p?.agent_control;
  if (!ctrl || !ctrl.agent) return "";
  const m = AGENT_CTRL_META[ctrl.agent] || AGENT_CTRL_META.cli;
  const active = Boolean(ctrl.active);
  const timeText = active ? `操控中${_fmtDurShort(ctrl.duration_seconds)}` : _fmtAgoShort(ctrl.idle_seconds);
  const actionTip = ctrl.last_action ? ` · 最近动作: ${ctrl.last_action}` : "";
  const tip = `${m.label}${active ? " 正在操控该窗口" : " 最近操控过该窗口（" + _fmtAgoShort(ctrl.idle_seconds) + "）"}${actionTip}`;
  return `<span class="ag-ctrl-tag ${active ? "is-active" : "is-idle"}" style="--ag-c:${m.color}" title="${esc(tip)}">${active ? `<span class="ag-ctrl-pulse" aria-hidden="true"></span>` : ""}${m.svg}<span>${esc(m.label)}</span><span class="ag-ctrl-time">· ${esc(timeText)}</span></span>`;
}

function socialRowBadges(p) {
  const parts = [];
  const plats = parseProfilePlatforms(p);
  if (plats.length >= 1) {
    const maxLen = plats.length === 1 ? 16 : 13;
    const shown = plats.slice(0, 4);
    const pills = shown.map((k, idx) => {
      const m = SOCIAL_META[k];
      const pInfo = p.platform_accounts?.[k] || {};
      const rawUser = pInfo.username || (idx === 0 ? (p.account_username || "") : "");
      const text = rawUser ? rawUser.slice(0, maxLen) : m.label;
      const tip = `${m.label}${rawUser ? " · " + rawUser : " · 未填账号"}（点击管理该平台账密）`;
      return `<button type="button" class="social-pill" style="background:${m.color}" data-action="edit-credentials" data-id="${p.id}" data-cred-plat="${esc(k)}" title="${esc(tip)}">${brandIcon(m.icon)}<span>${esc(text)}</span></button>`;
    }).join("");
    const extra = plats.length > 4
      ? `<span class="social-acct-chip" title="${esc(plats.slice(4).map((k) => SOCIAL_META[k]?.label || k).join(" / "))}">+${plats.length - 4}</span>`
      : "";
    parts.push(plats.length === 1 ? pills : `<span class="social-pill-group">${pills}${extra}</span>`);
  } else if (p.account_username) {
    parts.push(`<button type="button" class="social-pill" style="background:#334155" data-action="edit-credentials" data-id="${p.id}" title="${esc(p.account_username)}（点击管理账密）"><span>${esc(p.account_username.slice(0, 15))}</span></button>`);
  }
  if ((plats.length > 0 || Boolean(p.account_username)) && !p.has_account_password) {
    const missing = Array.isArray(p.missing_password_platforms) ? p.missing_password_platforms : [];
    const firstMissing = missing[0] || "";
    let pendingText = "账号密码待输入中";
    if (plats.length > 1 && missing.length > 0 && missing.length < plats.length) {
      const mLabel = SOCIAL_META[firstMissing]?.label || firstMissing;
      pendingText = missing.length === 1 ? `${mLabel} 密码待输入` : `${missing.length}/${plats.length} 平台密码待输入`;
    }
    parts.push(`<button type="button" class="cred-pending-pill" data-action="edit-credentials" data-id="${p.id}" data-cred-plat="${esc(firstMissing)}" title="点击填写该窗口的账号与密码">${esc(pendingText)}</button>`);
  }
  if (p.has_totp) {
    parts.push(`<button type="button" class="mini-act" data-action="copy-totp" data-id="${p.id}" title="点击复制当前 6 位 2FA 动态验证码">2FA</button>`);
  }
  return parts.join("");
}

let socialCredDrafts = {};
let activeCredPlatform = "__default__";

function getSelectedSocialPlatformList() {
  return String($("fSocialPlatform")?.value || "")
    .split(",")
    .map((x) => x.trim().toLowerCase())
    .filter((x) => SOCIAL_META[x]);
}

function getSocialCredDraft(platKey) {
  const key = platKey || "__default__";
  if (!socialCredDrafts[key]) {
    socialCredDrafts[key] = { site_url: "", username: "", password: "", totp_secret: "", has_password: false, has_totp: false };
  }
  return socialCredDrafts[key];
}

function flushActiveSocialCredDraft() {
  if (!$("fAccountUser") || !$("fAccountPass") || !$("fTotpSecret")) return;
  const d = getSocialCredDraft(activeCredPlatform);
  if ($("fCustomSiteUrl")) d.site_url = $("fCustomSiteUrl").value.trim();
  d.username = $("fAccountUser").value.trim();
  d.password = $("fAccountPass").value;
  d.totp_secret = $("fTotpSecret").value.trim();
}

function loadActiveSocialCredInputs() {
  const selPlats = getSelectedSocialPlatformList();
  const multi = selPlats.length > 1;
  const effKey = selPlats.includes(activeCredPlatform) ? activeCredPlatform : (selPlats[0] || "__default__");
  activeCredPlatform = effKey;
  const d = getSocialCredDraft(effKey);
  const meta = SOCIAL_META[effKey];
  const prefix = multi && meta ? `${meta.label} · ` : "";

  const urlWrap = $("fCustomSiteUrlWrap");
  const needsCustomUrl = Boolean(meta && !meta.url);
  if (urlWrap) {
    urlWrap.hidden = !needsCustomUrl;
    if ($("fCustomSiteUrlLabel")) $("fCustomSiteUrlLabel").textContent = `${prefix}${effKey === "email" ? "企业邮箱登录链接" : "自定义网站链接"}`;
    if ($("fCustomSiteUrl")) $("fCustomSiteUrl").value = d.site_url || "";
  }

  if ($("fAccountUserLabel")) $("fAccountUserLabel").textContent = `${prefix}登录账号 / 邮箱 / 手机`;
  if ($("fAccountPassLabel")) $("fAccountPassLabel").textContent = `${prefix}登录密码（Fernet 本地加密保存）`;
  if ($("fTotpSecretLabel")) $("fTotpSecretLabel").textContent = `${prefix}2FA 密钥（Base32 或 otpauth:// 链接）`;

  $("fAccountUser").value = d.username || "";
  $("fAccountPass").value = d.password || "";
  $("fAccountPass").placeholder = d.has_password ? "已加密保存密码（留空保持不变）" : "选填，Fernet 本地加密保存";
  $("fTotpSecret").value = d.totp_secret || "";
  $("fTotpSecret").placeholder = d.has_totp ? "已绑定 2FA 密钥（留空保持不变）" : "例如 JBSWY3DPEHPK3PXP 或 otpauth://…";
  if ($("fClearTotpBtn")) $("fClearTotpBtn").hidden = !(d.has_totp && state.editingId);
  $("fTotpHint").textContent = d.has_totp
    ? "已配置 2FA 动态验证，可在列表或窗口起始页一键获取验证码。"
    : "支持在窗口列表、窗口起始页实时生成 6 位动态码并一键填入。";
}

function renderPlatformCredTabs() {
  const wrap = $("fPlatformCredTabsWrap");
  const tabsEl = $("fPlatformCredTabs");
  if (!wrap || !tabsEl) return;
  const selPlats = getSelectedSocialPlatformList();
  if (selPlats.length <= 1) {
    wrap.hidden = true;
    tabsEl.innerHTML = "";
    return;
  }
  wrap.hidden = false;
  tabsEl.innerHTML = selPlats.map((pk) => {
    const m = SOCIAL_META[pk];
    const d = getSocialCredDraft(pk);
    const configured = Boolean(d.password || d.has_password);
    const isAct = pk === activeCredPlatform;
    return `<button type="button" class="social-cred-tab${isAct ? " active" : ""}${configured ? " filled" : ""}" role="tab" aria-selected="${isAct ? "true" : "false"}" data-cred-tab="${esc(pk)}">
      <span class="social-opt-ico" style="background:${m.color}">${brandIcon(m.icon)}</span>
      <span>${esc(m.label)}</span>
      <span class="social-cred-state">${configured ? "已设密码" : "待填"}</span>
    </button>`;
  }).join("");
  tabsEl.querySelectorAll("[data-cred-tab]").forEach((btn) => {
    btn.onclick = () => {
      flushActiveSocialCredDraft();
      activeCredPlatform = btn.dataset.credTab;
      loadActiveSocialCredInputs();
      renderPlatformCredTabs();
      $("fAccountUser")?.focus();
    };
  });
}

function initSocialCredDrafts(p, preferPlat = "") {
  socialCredDrafts = {};
  const rawPlats = p?.social_platforms || p?.social_platform || "";
  const list = Array.isArray(rawPlats)
    ? rawPlats.map((x) => String(x || "").trim().toLowerCase()).filter((x) => SOCIAL_META[x])
    : String(rawPlats || "").split(",").map((x) => x.trim().toLowerCase()).filter((x) => SOCIAL_META[x]);
  const uniq = [...new Set(list)];
  $("fSocialPlatform").value = uniq.join(",");

  const pa = p?.platform_accounts || {};
  for (const [pk, info] of Object.entries(pa)) {
    if (!info || typeof info !== "object") continue;
    socialCredDrafts[pk] = {
      site_url: info.site_url || "",
      username: info.username || "",
      password: "",
      totp_secret: "",
      has_password: Boolean(info.has_password),
      has_totp: Boolean(info.has_totp),
    };
  }
  if (uniq.length) {
    const first = uniq[0];
    if (!socialCredDrafts[first]) {
      socialCredDrafts[first] = {
        username: p?.account_username || "",
        password: "",
        totp_secret: "",
        has_password: Boolean(p?.has_account_password),
        has_totp: Boolean(p?.has_totp),
      };
    }
  } else {
    socialCredDrafts.__default__ = {
      username: p?.account_username || "",
      password: "",
      totp_secret: "",
      has_password: Boolean(p?.has_account_password),
      has_totp: Boolean(p?.has_totp),
    };
  }

  activeCredPlatform = (preferPlat && uniq.includes(preferPlat)) ? preferPlat : (uniq[0] || "__default__");
  renderSocialPlatformPicker();
  loadActiveSocialCredInputs();
  renderPlatformCredTabs();
}

function renderSocialPlatformPicker() {
  const grid = $("fSocialPlatformsGrid");
  if (!grid) return;
  const selected = new Set(getSelectedSocialPlatformList());
  grid.innerHTML = Object.entries(SOCIAL_META).map(([key, m]) => {
    const active = selected.has(key);
    return `<button type="button" class="social-opt-btn${active ? " active" : ""}" data-plat-opt="${esc(key)}" aria-pressed="${active ? "true" : "false"}">
      <span class="social-opt-ico" style="background:${m.color}">${brandIcon(m.icon)}</span>
      <span>${esc(m.label)}</span>
    </button>`;
  }).join("");
  grid.querySelectorAll("[data-plat-opt]").forEach((btn) => {
    btn.onclick = () => {
      const k = btn.dataset.platOpt;
      const cur = getSelectedSocialPlatformList();
      const adding = !cur.includes(k);
      const next = adding ? [...cur, k] : cur.filter((x) => x !== k);
      setSelectedSocialPlatforms(next, adding ? k : "");
    };
  });
}

function setSelectedSocialPlatforms(raw, focusPlat = "") {
  flushActiveSocialCredDraft();
  const prevList = getSelectedSocialPlatformList();
  const list = Array.isArray(raw)
    ? raw.map((x) => String(x || "").trim().toLowerCase()).filter((x) => SOCIAL_META[x])
    : String(raw || "").split(",").map((x) => x.trim().toLowerCase()).filter((x) => SOCIAL_META[x]);
  const uniq = [...new Set(list)];

  // Preserve anything typed while 0 platforms were selected onto the newly selected first platform
  if (!prevList.length && uniq.length && socialCredDrafts.__default__) {
    const def = socialCredDrafts.__default__;
    if ((def.username || def.password || def.totp_secret) && !socialCredDrafts[uniq[0]]) {
      socialCredDrafts[uniq[0]] = { ...def };
    }
  }
  $("fSocialPlatform").value = uniq.join(",");
  if (focusPlat && uniq.includes(focusPlat) && uniq.length > 1) {
    activeCredPlatform = focusPlat;
  } else if (!uniq.includes(activeCredPlatform)) {
    activeCredPlatform = uniq[0] || "__default__";
  }
  renderSocialPlatformPicker();
  loadActiveSocialCredInputs();
  renderPlatformCredTabs();
  updateSocialSummary();
}

function updateSocialSummary() {
  flushActiveSocialCredDraft();
  const keys = getSelectedSocialPlatformList();
  const platsLabel = keys.map((k) => SOCIAL_META[k]?.label || k).join(" / ");
  const users = keys.length
    ? keys.map((k) => getSocialCredDraft(k).username).filter(Boolean)
    : [getSocialCredDraft("__default__").username].filter(Boolean);
  const userSummary = users.length > 1 ? `${users[0]} 等 ${users.length} 个账号` : (users[0] || "");
  const items = [platsLabel, userSummary].filter(Boolean);
  $("fSocialSummary").textContent = items.join(" · ") || "可选托管账密与 2FA";
}
$("fCustomSiteUrl")?.addEventListener("input", () => { flushActiveSocialCredDraft(); updateSocialSummary(); });
$("fAccountUser").addEventListener("input", () => { updateSocialSummary(); renderPlatformCredTabs(); });
$("fAccountPass").addEventListener("input", () => { flushActiveSocialCredDraft(); renderPlatformCredTabs(); });
$("fTotpSecret").addEventListener("input", () => { flushActiveSocialCredDraft(); });
renderSocialPlatformPicker();

$("fApplyPlatformUrl").onclick = () => {
  flushActiveSocialCredDraft();
  const keys = String($("fSocialPlatform").value || "").split(",").map((x) => x.trim()).filter(Boolean);
  const normalizeUrl = (u) => {
    const s = String(u || "").trim();
    if (!s) return "";
    return /^https?:\/\//i.test(s) ? s : `https://${s}`;
  };
  const urls = keys
    .map((k) => normalizeUrl(SOCIAL_META[k]?.url || getSocialCredDraft(k)?.site_url || ""))
    .filter(Boolean);
  if (!urls.length) {
    return toast(
      keys.some((k) => k === "custom" || k === "email")
        ? "请先在下方填写自定义网站链接"
        : "请先勾选至少一个平台",
      true
    );
  }
  $("fStartupPage").value = "custom";
  const existing = parseStartupUrlsInput("f");
  for (const u of urls.reverse()) {
    if (!existing.includes(u)) existing.unshift(u);
  }
  $("fStartupUrls").value = existing.slice(0, 10).join("\n");
  renderStartupHint("f");
  toast(`已将 ${urls.length} 个网址添加到启动页`);
};

$("fClearTotpBtn").onclick = async () => {
  if (!state.editingId) return;
  try {
    await api(`/profiles/${state.editingId}`, { method: "PATCH", body: JSON.stringify({ totp_secret: "" }) });
    const d = getSocialCredDraft(activeCredPlatform);
    d.has_totp = false;
    d.totp_secret = "";
    loadActiveSocialCredInputs();
    await refresh({ silent: true });
    toast("已解绑 2FA 密钥");
  } catch (err) { toast(err.message, true); }
};

$("fPreviewTotpBtn").onclick = async () => {
  const raw = $("fTotpSecret").value.trim();
  if (!raw && state.editingId) {
    try {
      const pq = activeCredPlatform && activeCredPlatform !== "__default__"
        ? `?platform=${encodeURIComponent(activeCredPlatform)}`
        : "";
      const data = await api(`/profiles/${state.editingId}/totp${pq}`);
      $("fTotpHint").textContent = `当前 2FA 验证码：${data.code}（${data.remaining_seconds}s 后刷新）`;
      return;
    } catch (err) { return toast(err.message, true); }
  }
  if (!raw) return toast("请先粘贴 Base32 2FA 密钥或 otpauth:// 链接", true);
  try {
    const data = await api("/totp/generate", { method: "POST", body: JSON.stringify({ secret: raw }) });
    $("fTotpHint").textContent = `实时验证码预览：${data.code}（剩余有效 ${data.remaining_seconds}s）`;
  } catch (err) { toast(err.message, true); }
};

async function copyProfileTotp(id) {
  try {
    const data = await api(`/profiles/${id}/totp`);
    try { await navigator.clipboard.writeText(data.code); } catch (_) {}
    toast(`2FA 验证码：${data.code}（已复制 · 剩余 ${data.remaining_seconds}s）`);
  } catch (err) { toast(err.message, true); }
}

async function autofillProfileLogin(id) {
  try {
    toast("正在识别登录表单并拟人敲入…");
    const res = await api(`/profiles/${id}/autofill`, { method: "POST", body: JSON.stringify({ submit: false }) });
    if (!res.filled_fields?.length) {
      toast("当前标签页未检测到可见的账号/密码/2FA 输入框", true);
    } else {
      toast(`已完成拟人填入：${res.filled_fields.join(" + ")}`);
    }
  } catch (err) { toast(err.message, true); }
}

/* 窗口一键排列 */
if ($("arrangeWinBtn")) $("arrangeWinBtn").onclick = (e) => {
  openPop(e.currentTarget, `
    <div class="pop-title">排列已打开窗口</div>
    <button data-arrange="grid">${icon("grid")}宫格自动平铺（Grid）</button>
    <button data-arrange="horizontal">${icon("columns")}横向并排对齐</button>
    <button data-arrange="cascade">${icon("window")}瀑布流层叠排列</button>
  `, { align: "right" });
};
pop.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-arrange]");
  if (!btn) return;
  const layout = btn.dataset.arrange;
  closePop();
  try {
    const sx = Math.round(window.screen?.availLeft ?? 0);
    const sy = Math.max(25, Math.round(window.screen?.availTop ?? 28));
    const sw = Math.round(window.screen?.availWidth || 1728);
    const sh = Math.max(480, Math.round(window.screen?.availHeight || 1020));
    const runningSelected = [...state.selected].filter((id) => state.profiles.some((p) => p.id === id && p.status === "running"));
    const payload = { layout, screen_x: sx, screen_y: sy, screen_width: sw, screen_height: sh };
    if (runningSelected.length) payload.profile_ids = runningSelected;
    const res = await api("/windows/arrange", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    toast(`已按${layout === "grid" ? "宫格" : layout === "horizontal" ? "并排" : "层叠"}排列并置顶 ${res.count} 个窗口`);
  } catch (err) { toast(err.message, true); }
});

/* 仿真人工输入 */
let pasteHumanTargetId = null;
function openPasteHumanModal(id) {
  pasteHumanTargetId = id;
  const p = state.profiles.find((x) => x.id === id);
  $("pasteHumanTitle").textContent = `仿真人工输入 · ${p?.name || id}`;
  $("phText").value = "";
  $("phSelector").value = "";
  $("phSubmit").checked = false;
  openModal("pasteHumanMask", $("phText"));
}
$("phConfirmBtn").onclick = async () => {
  if (!pasteHumanTargetId) return;
  const text = $("phText").value;
  if (!text) return toast("请输入要敲入的内容", true);
  const btn = $("phConfirmBtn");
  btn.disabled = true;
  try {
    await api(`/profiles/${pasteHumanTargetId}/paste-human`, {
      method: "POST",
      body: JSON.stringify({
        text,
        selector: $("phSelector").value.trim(),
        submit: $("phSubmit").checked,
      }),
    });
    closeModal("pasteHumanMask");
    toast("已完成仿真人工输入");
  } catch (err) { toast(err.message, true); }
  finally { btn.disabled = false; }
};

/* 多窗口同步器 */
async function refreshSyncModal() {
  const running = state.profiles.filter((p) => p.status === "running");
  let syncStatus = { active: false, master_profile_id: "", follower_profile_ids: [], replicated_events: 0 };
  try { syncStatus = await api("/synchronizer/status"); } catch (_) {}

  $("syncStateBadge").textContent = syncStatus.active
    ? `实时主从同步：运行中（已同步 ${syncStatus.replicated_events || 0} 次操作）`
    : "实时主从同步：未开启";
  $("syncToggleBtn").textContent = syncStatus.active ? "停止实时同步" : "开启实时同步";
  $("syncToggleBtn").className = "btn small " + (syncStatus.active ? "danger" : "primary");

  const masterSel = $("syncMasterSelect");
  if (!running.length) {
    masterSel.innerHTML = '<option value="">当前没有运行中的窗口（请先打开至少 2 个窗口）</option>';
    $("syncFollowersBox").innerHTML = '<div class="muted" style="font-size:12px">暂无运行中的浏览器窗口。</div>';
    return;
  }
  const chosenMaster = syncStatus.master_profile_id || running[0].id;
  masterSel.innerHTML = running.map((p) => `<option value="${p.id}" ${p.id === chosenMaster ? "selected" : ""}>${esc(p.name)}</option>`).join("");
  const renderFollowers = () => {
    const mId = masterSel.value;
    const activeSet = new Set(syncStatus.follower_profile_ids?.length ? syncStatus.follower_profile_ids : running.map((r) => r.id));
    const others = running.filter((p) => p.id !== mId);
    $("syncFollowersBox").innerHTML = others.length
      ? others.map((p) => `<label style="display:flex;align-items:center;gap:8px;font-size:12.5px">
          <input type="checkbox" data-sync-follower="${p.id}" ${activeSet.has(p.id) ? "checked" : ""}>
          <span>${esc(p.name)}</span>
          <span class="dim" style="margin-left:auto">${esc(p.proxy?.exit_ip || "直连")}</span>
        </label>`).join("")
      : '<div class="muted" style="font-size:12px">请再打开至少 1 个窗口作为被控端。</div>';
  };
  masterSel.onchange = renderFollowers;
  renderFollowers();
}

function selectedSyncWindowIds(includeMaster = true) {
  const followers = [...$("syncFollowersBox").querySelectorAll("input[data-sync-follower]:checked")].map((el) => el.dataset.syncFollower);
  const master = $("syncMasterSelect").value;
  return includeMaster && master ? [master, ...followers] : followers;
}

if ($("syncCenterBtn")) $("syncCenterBtn").onclick = async () => {
  await refresh({ silent: true });
  await refreshSyncModal();
  openModal("syncMask");
};
$("syncTileGridBtn").onclick = async () => {
  const ids = selectedSyncWindowIds(true);
  try {
    const sx = Math.round(window.screen?.availLeft ?? 0);
    const sy = Math.max(25, Math.round(window.screen?.availTop ?? 28));
    const sw = Math.round(window.screen?.availWidth || 1728);
    const sh = Math.max(480, Math.round(window.screen?.availHeight || 1020));
    const res = await api("/windows/arrange", { method: "POST", body: JSON.stringify({ layout: "grid", profile_ids: ids, screen_x: sx, screen_y: sy, screen_width: sw, screen_height: sh }) });
    toast(`已宫格排列并置顶 ${res.count} 个窗口`);
  } catch (err) { toast(err.message, true); }
};
$("syncToggleBtn").onclick = async () => {
  try {
    const cur = await api("/synchronizer/status");
    if (cur.active) {
      await api("/synchronizer/stop", { method: "POST" });
      toast("已停止实时主从同步");
    } else {
      const master = $("syncMasterSelect").value;
      const followers = selectedSyncWindowIds(false);
      await api("/synchronizer/start", {
        method: "POST",
        body: JSON.stringify({
          master_profile_id: master,
          follower_profile_ids: followers,
          arrange_layout: "grid",
          sync_url: $("syncOptUrl").checked,
          sync_clicks: $("syncOptClick").checked,
          sync_scroll: $("syncOptScroll").checked,
          sync_keyboard: $("syncOptKey").checked,
        }),
      });
      toast("已开启实时主从同步并自动宫格对齐窗口");
    }
    await refreshSyncModal();
  } catch (err) { toast(err.message, true); }
};
$("syncGoUrlBtn").onclick = async () => {
  const url = $("syncBroadcastUrl").value.trim();
  if (!url) return toast("请输入要同步打开的网址", true);
  const ids = selectedSyncWindowIds(true);
  try {
    const res = await api("/synchronizer/broadcast", { method: "POST", body: JSON.stringify({ action: "navigate", profile_ids: ids, url }) });
    toast(`已在 ${res.ok} 个窗口同步打开网址`, res.failed > 0);
  } catch (err) { toast(err.message, true); }
};
$("syncTypeSameBtn").onclick = async () => {
  const text = $("syncBroadcastText").value;
  if (!text) return toast("请输入文案内容", true);
  const ids = selectedSyncWindowIds(true);
  try {
    const res = await api("/synchronizer/broadcast", {
      method: "POST",
      body: JSON.stringify({ action: "paste_same", profile_ids: ids, text, selector: $("syncTargetSelector").value.trim() }),
    });
    toast(`已在 ${res.ok} 个窗口完成仿真输入`, res.failed > 0);
  } catch (err) { toast(err.message, true); }
};
$("syncTypeUniqueBtn").onclick = async () => {
  const lines = $("syncBroadcastText").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  if (!lines.length) return toast("请每行填写一条要分发的差异化文案", true);
  const ids = selectedSyncWindowIds(true);
  try {
    const res = await api("/synchronizer/broadcast", {
      method: "POST",
      body: JSON.stringify({ action: "paste_unique", profile_ids: ids, texts_per_window: lines, selector: $("syncTargetSelector").value.trim() }),
    });
    toast(`已向 ${res.ok} 个窗口分发独立文案`, res.failed > 0);
  } catch (err) { toast(err.message, true); }
};

/* 全局与分组书签预设 */
async function loadBookmarksModal() {
  $("bmGroup").innerHTML = '<option value="">全部窗口</option>' + state.groups.map((g) => `<option value="${g.id}">${esc(g.name)}</option>`).join("");
  const list = await api("/bookmarks");
  $("bmRows").innerHTML = list.length
    ? list.map((b) => `<tr>
        <td><b>${esc(b.title)}</b></td>
        <td class="mono muted" style="max-width:240px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(b.url)}">${esc(b.url)}</td>
        <td class="muted">${esc([b.folder || "书签栏根目录", b.group_name || "全部窗口"].join(" · "))}</td>
        <td><button class="icon-btn danger" data-bm-del="${b.id}" aria-label="删除书签">${icon("trash")}</button></td>
      </tr>`).join("")
    : '<tr><td colspan="4" class="muted" style="text-align:center;padding:18px">还没有共享书签，添加后所有新打开窗口的书签栏会自动展示。</td></tr>';
}
if ($("bookmarksBtn")) $("bookmarksBtn").onclick = async () => {
  try {
    await loadBookmarksModal();
    openModal("bookmarksMask", $("bmTitle"));
  } catch (err) { toast(err.message, true); }
};
$("bmAddBtn").onclick = async () => {
  const title = $("bmTitle").value.trim();
  const url = $("bmUrl").value.trim();
  if (!title || !url) return toast("请填写书签名称和网址", true);
  try {
    await api("/bookmarks", {
      method: "POST",
      body: JSON.stringify({ title, url, folder: $("bmFolder").value.trim(), group_id: $("bmGroup").value }),
    });
    $("bmTitle").value = "";
    $("bmUrl").value = "";
    await loadBookmarksModal();
    toast("书签已添加，下次打开窗口自动生效");
  } catch (err) { toast(err.message, true); }
};
$("bmBulkImportBtn").onclick = async () => {
  const text = $("bmBulkText").value.trim();
  if (!text) return toast("请粘贴书签内容", true);
  try {
    const res = await api("/bookmarks/bulk", {
      method: "POST",
      body: JSON.stringify({ text, folder: $("bmFolder").value.trim(), group_id: $("bmGroup").value }),
    });
    $("bmBulkText").value = "";
    await loadBookmarksModal();
    toast(`成功导入 ${res.created} 条书签`);
  } catch (err) { toast(err.message, true); }
};
$("bmRows").addEventListener("click", async (e) => {
  const del = e.target.closest("[data-bm-del]");
  if (!del) return;
  try {
    await api(`/bookmarks/${del.dataset.bmDel}`, { method: "DELETE" });
    await loadBookmarksModal();
  } catch (err) { toast(err.message, true); }
});

/* Cookie Robot 自动养号预热 */
let warmupIds = [];
$("wuPreset").onchange = () => { $("wuCustomWrap").hidden = $("wuPreset").value !== "custom"; };
function openWarmupModal(ids) {
  warmupIds = ids;
  $("warmupModalTitle").textContent = `Cookie Robot 自动养号（${ids.length} 个环境）`;
  $("wuPreset").value = "social_global";
  $("wuCustomWrap").hidden = true;
  openModal("warmupMask");
}
$("wuStartBtn").onclick = async () => {
  if (!warmupIds.length) return;
  const preset = $("wuPreset").value;
  const urls = preset === "custom" ? $("wuUrls").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean) : [];
  if (preset === "custom" && !urls.length) return toast("请至少填写一个预热网址", true);
  const dwell = Number($("wuDwell").value) || 2.5;
  closeModal("warmupMask");

  const names = new Map(state.profiles.map((p) => [p.id, p.name]));
  $("jobTitle").textContent = "Cookie Robot 自动养号预热";
  $("jobSummary").textContent = `准备中…（${warmupIds.length} 个环境）`;
  $("jobBarFill").style.width = "0%";
  $("jobList").innerHTML = warmupIds.map((id) => `<div class="job-row" data-job="${id}">
    <span class="grow">${esc(names.get(id) || id)}</span><span class="st">等待</span></div>`).join("");
  openModal("jobMask");

  try {
    const job = await api("/warmup/batch", {
      method: "POST",
      body: JSON.stringify({ ids: warmupIds, preset: preset === "custom" ? "social_global" : preset, urls, dwell_seconds: dwell }),
    });
    const tick = async () => {
      let current;
      try { current = await api(`/jobs/${job.id}`); } catch (_) { return; }
      const pct = current.total ? Math.round((current.done / current.total) * 100) : 100;
      $("jobBarFill").style.width = pct + "%";
      $("jobSummary").textContent = `完成 ${current.done}/${current.total} · 成功 ${current.ok} · 失败 ${current.failed}`;
      for (const item of current.items) {
        const row = $("jobList").querySelector(`[data-job="${item.id}"]`);
        if (!row) continue;
        row.className = "job-row " + item.state;
        row.querySelector(".st").textContent = { pending: "等待", running: "养号中", done: "已完成", failed: "失败" }[item.state] || item.state;
      }
      if (current.state === "finished") {
        clearInterval(jobTimer);
        jobTimer = null;
        toast(`Cookie Robot 养号完成：成功 ${current.ok} 个`, current.failed > 0);
        await refresh();
      }
    };
    await tick();
    clearInterval(jobTimer);
    jobTimer = setInterval(tick, 900);
  } catch (err) {
    closeModal("jobMask");
    toast(err.message, true);
  }
};

