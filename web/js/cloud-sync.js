/* ---------------- 账号同步 ---------------- */
// Settings card (sign-in, cloud profile list) and the per-profile section in the
// profile detail. All crypto happens in the local service; this file only calls it.

const CLOUD_OS_LABELS = { macos: "macOS", windows: "Windows", linux: "Linux" };
const CLOUD_STATE_LABELS = {
  synced: "已同步",
  cloud_newer: "云端较新",
  local_ahead: "本机版本较新",
  pending_upload: "待上传",
  conflict: "有冲突",
  not_downloaded: "未下载到本机",
  deleted_locally: "本机已删除",
  unreadable: "无法解密",
};
const CLOUD_STATE_DOTS = { synced: "ok", cloud_newer: "busy", pending_upload: "busy", conflict: "err", unreadable: "err" };
const CLOUD_MODE_TEXT = {
  login: { submit: "登录", hint: "登录同一个账号的设备可以互相上传、下载环境。" },
  register: { submit: "注册并登录", hint: "密码至少 8 位，用来解开加密数据。服务器无法替你找回密码，注册后请保存恢复码。" },
  recover: { submit: "重置密码并登录", hint: "用注册时保存的恢复码设置新密码，其他设备需要用新密码重新登录。" },
};

let cloudMode = "login";
let cloudBusy = false;

function cloudSize(bytes) {
  const n = Number(bytes) || 0;
  if (n >= 1024 ** 3) return `${(n / 1024 ** 3).toFixed(2)} GB`;
  if (n >= 1024 ** 2) return `${(n / 1024 ** 2).toFixed(1)} MB`;
  return `${Math.max(0, Math.round(n / 1024))} KB`;
}

function cloudHost(url) {
  try { return new URL(url).host; } catch (_) { return url || ""; }
}

function setCloudNotice(text) {
  $("cloudNotice").textContent = text || "";
  $("cloudNotice").hidden = !text;
}

function showCloudView(view) {
  $("cloudForm").hidden = view !== "form";
  $("cloudRecovery").hidden = view !== "recovery";
  $("cloudAccount").hidden = view !== "account";
}

function setCloudMode(mode) {
  cloudMode = mode;
  $("cloudModes").querySelectorAll("[data-cloud-mode]").forEach((btn) => {
    const active = btn.dataset.cloudMode === mode;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
  $("cloudForm").querySelectorAll("[data-cloud-modes]").forEach((field) => {
    field.hidden = !field.dataset.cloudModes.split(" ").includes(mode);
  });
  $("cloudPassword").autocomplete = mode === "register" ? "new-password" : "current-password";
  $("cloudSubmit").textContent = CLOUD_MODE_TEXT[mode].submit;
  $("cloudModeHint").textContent = CLOUD_MODE_TEXT[mode].hint;
}

function renderCloudAccount(account) {
  $("cloudWho").textContent = account.email;
  $("cloudWhere").textContent = `本设备：${account.device_name} · ${cloudHost(account.server_url)}`;
  const usage = account.usage;
  if (usage) {
    const pct = usage.quota_bytes ? Math.min(100, (usage.used_bytes / usage.quota_bytes) * 100) : 0;
    $("cloudUsageFill").style.width = `${pct.toFixed(1)}%`;
    $("cloudUsageText").textContent = `已用 ${cloudSize(usage.used_bytes)} / ${cloudSize(usage.quota_bytes)}`;
  } else {
    $("cloudUsageFill").style.width = "0%";
    $("cloudUsageText").textContent = account.usage_error || "";
  }
  renderCloudAuto(account.auto_sync, account.autosync || {});
}

function renderCloudAuto(enabled, status) {
  $("cloudAutoSwitch").setAttribute("aria-checked", String(Boolean(enabled)));
  $("cloudSyncNow").hidden = !enabled;
  let text = "";
  if (enabled && status.last_error) text = `同步出错：${status.last_error.message}`;
  else if (enabled && status.last_run_at) text = `上次检查：${fmtTime(status.last_run_at)}`;
  const box = $("cloudAutoStatus");
  box.textContent = text;
  box.classList.toggle("cloud-error", Boolean(enabled && status.last_error));
  box.hidden = !text;
}

async function loadCloudAccount() {
  if (!$("cloudPanel")) return;
  try {
    const data = await api("/cloud/account");
    if (data.error) {
      // Signed in, but the keys saved on this computer cannot be opened.
      setCloudNotice(data.error.message);
      showCloudView("account");
      $("cloudWho").textContent = "";
      $("cloudWhere").textContent = "";
      $("cloudUsageText").textContent = "";
      $("cloudList").innerHTML = "";
      return;
    }
    if (!data.signed_in) {
      setCloudNotice(data.notice);
      if (!$("cloudServer").value) $("cloudServer").value = data.default_server;
      showCloudView($("cloudRecovery").hidden ? "form" : "recovery");
      setCloudMode(cloudMode);
      return;
    }
    setCloudNotice("");
    // The next time the form shows (after signing out) it should offer a plain sign-in.
    cloudMode = "login";
    renderCloudAccount(data);
    if ($("cloudRecovery").hidden) showCloudView("account");
    await loadCloudList();
  } catch (err) {
    setCloudNotice(err.message);
  }
}

function cloudRowActions(item) {
  if (item.state === "unreadable") {
    return `<button class="btn small danger" type="button" data-cloud-delete="${esc(item.id)}">删除云端副本</button>`;
  }
  const local = Boolean(item.local_name);
  const download = item.state === "not_downloaded" ? "下载到本机"
    : item.state === "deleted_locally" ? "重新下载到本机" : "用云端覆盖本机";
  const primary = item.state === "not_downloaded" || item.state === "cloud_newer";
  const buttons = [
    `<button class="btn small${primary ? " primary" : ""}" type="button" data-cloud-download="${esc(item.id)}">${download}</button>`,
  ];
  if (local) buttons.push(`<button class="btn small" type="button" data-cloud-upload="${esc(item.id)}">上传</button>`);
  buttons.push(`<button class="btn small danger" type="button" data-cloud-delete="${esc(item.id)}">删除</button>`);
  return buttons.join("");
}

async function loadCloudList() {
  const box = $("cloudList");
  try {
    const data = await api("/cloud/profiles");
    const items = data.items || [];
    if (!items.length) {
      box.innerHTML = `<div class="st-row-desc cloud-empty">云端还没有环境。打开环境详情，在「云端同步」里上传。</div>`;
      return;
    }
    box.innerHTML = items.map((item) => {
      const dot = CLOUD_STATE_DOTS[item.state] || "";
      const otherOs = item.os && item.os !== data.host_os
        ? `<span class="cloud-pill warn">${esc(CLOUD_OS_LABELS[item.os] || item.os)}</span>` : "";
      // One text node per part so each one translates on its own.
      const meta = [`第 ${item.revision} 版`, cloudSize(item.size)];
      if (item.updated_by) meta.push(`${item.updated_by} 上传于 ${fmtTime(item.updated_at)}`);
      const inUse = item.in_use_by ? `<div class="km-state err">${esc(item.in_use_by)} 正在使用</div>` : "";
      const problem = item.error && item.state !== "synced" ? `<div class="cloud-error">${esc(item.error.message)}</div>` : "";
      return `
        <div class="km-row">
          <div class="km-main">
            <span class="km-dot ${dot}" aria-hidden="true"></span>
            <div class="km-info">
              <div class="km-title">
                <span class="km-ver" data-no-i18n>${esc(item.name)}</span>
                ${item.group ? `<span class="km-channel" data-no-i18n>${esc(item.group)}</span>` : ""}
                <span class="cloud-pill">${esc(CLOUD_STATE_LABELS[item.state] || item.state)}</span>
                ${otherOs}
              </div>
              <div class="km-desc">${meta.map((part) => `<span>${esc(part)}</span>`).join(" · ")}</div>
              ${inUse}
              ${problem}
            </div>
          </div>
          <div class="km-act">${cloudRowActions(item)}</div>
        </div>`;
    }).join("");
  } catch (err) {
    box.innerHTML = `<div class="km-state err">${esc(err.message)}</div>`;
    if (err.code === "CLOUD_SIGNED_OUT") loadCloudAccount();
  }
}

async function submitCloudForm(event) {
  event.preventDefault();
  if (cloudBusy) return;
  const email = $("cloudEmail").value.trim();
  const server = $("cloudServer").value.trim();
  const password = $("cloudPassword").value;
  let path = "/cloud/login";
  let body = { server_url: server, email, password };
  if (!email) return toast("请填写邮箱", true);
  if (cloudMode === "register") {
    const invite = $("cloudInvite").value.trim();
    if (!invite) return toast("请填写邀请码", true);
    if (password.length < 8) return toast("密码至少 8 位", true);
    path = "/cloud/register";
    body = { ...body, invite_code: invite };
  } else if (cloudMode === "recover") {
    const code = $("cloudRecoveryCode").value.trim();
    const newPassword = $("cloudNewPassword").value;
    if (!code) return toast("请填写恢复码", true);
    if (newPassword.length < 8) return toast("密码至少 8 位", true);
    path = "/cloud/recover";
    body = { server_url: server, email, recovery_code: code, new_password: newPassword };
  } else if (!password) {
    return toast("请填写密码", true);
  }
  cloudBusy = true;
  const btn = $("cloudSubmit");
  btn.disabled = true;
  // Key derivation is deliberately slow (Argon2id), so say why the button is waiting.
  btn.textContent = "正在加密处理…";
  try {
    const data = await api(path, { method: "POST", body: JSON.stringify(body) });
    $("cloudPassword").value = "";
    $("cloudNewPassword").value = "";
    $("cloudRecoveryCode").value = "";
    $("cloudInvite").value = "";
    if (cloudMode === "register") {
      $("cloudRecoveryValue").textContent = data.recovery_code;
      $("cloudCodeSaved").checked = false;
      $("cloudCodeDone").disabled = true;
      showCloudView("recovery");
      $("cloudCopyCode").focus();
      toast("注册成功，请先保存恢复码");
    } else {
      toast("已登录同步账号");
      await loadCloudAccount();
    }
  } catch (err) {
    toast(err.message, true);
  } finally {
    cloudBusy = false;
    btn.disabled = false;
    btn.textContent = CLOUD_MODE_TEXT[cloudMode].submit;
  }
}

async function cloudUpload(profileId, force = false) {
  const p = state.profiles.find((x) => x.id === profileId);
  try {
    const result = await api(`/cloud/profiles/${encodeURIComponent(profileId)}/upload`, {
      method: "POST",
      body: JSON.stringify({ force }),
    });
    toast(`已上传「${p?.name || profileId}」，云端第 ${result.revision} 版`);
    return true;
  } catch (err) {
    if (err.code === "REVISION_CONFLICT" && !force) {
      const ok = await askConfirm({
        title: "云端有更新的版本",
        text: `其他设备在你上次同步后上传过「${esc(p?.name || profileId)}」。继续上传会用本机版本覆盖云端，对方的改动会丢失；也可以先下载云端版本。`,
        okText: "仍然覆盖云端",
        danger: true,
      });
      return ok ? cloudUpload(profileId, true) : false;
    }
    toast(err.message, true);
    return false;
  }
}

async function cloudDownload(profileId, name, hasLocal) {
  if (hasLocal) {
    const ok = await askConfirm({
      title: "用云端版本覆盖本机",
      text: `本机「${esc(name)}」的配置、Cookie、书签和扩展会被云端版本替换，本机还没上传的改动会丢失。`,
      okText: "覆盖本机",
      danger: true,
    });
    if (!ok) return false;
  }
  const request = (confirmCrossOs) => api(`/cloud/profiles/${encodeURIComponent(profileId)}/download`, {
    method: "POST",
    body: JSON.stringify({ confirm_cross_os: confirmCrossOs }),
  });
  try {
    let result;
    try {
      result = await request(false);
    } catch (err) {
      if (err.code !== "CROSS_OS_CONFIRM_REQUIRED") throw err;
      const ok = await askConfirm({ title: "来自其他操作系统", text: esc(err.message), okText: "仍然下载" });
      if (!ok) return false;
      result = await request(true);
    }
    toast(result.created ? `已下载「${name}」到本机` : `已用云端版本更新「${name}」`);
    await refresh();
    return true;
  } catch (err) {
    toast(err.message, true);
    return false;
  }
}

async function cloudDelete(profileId, name) {
  const ok = await askConfirm({
    title: "删除云端副本",
    text: `删除后其他设备无法再下载「${esc(name)}」。本机的环境不受影响。`,
    okText: "删除云端副本",
    danger: true,
  });
  if (!ok) return false;
  try {
    await api(`/cloud/profiles/${encodeURIComponent(profileId)}`, { method: "DELETE" });
    toast("已删除云端副本");
    return true;
  } catch (err) {
    toast(err.message, true);
    return false;
  }
}

async function withCloudButton(btn, busyText, work) {
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = busyText;
  try {
    return await work();
  } finally {
    btn.disabled = false;
    btn.textContent = label;
  }
}

/* ---- settings card events ---- */
$("cloudAutoSwitch").onclick = async () => {
  const btn = $("cloudAutoSwitch");
  const next = btn.getAttribute("aria-checked") !== "true";
  btn.disabled = true;
  try {
    await api("/cloud/settings", { method: "PUT", body: JSON.stringify({ auto_sync: next }) });
    toast(next ? "已开启自动同步" : "已关闭自动同步");
    await loadCloudAccount();
  } catch (err) {
    toast(err.message, true);
  } finally {
    btn.disabled = false;
  }
};
$("cloudSyncNow").onclick = () => withCloudButton($("cloudSyncNow"), "同步中…", async () => {
  try {
    await api("/cloud/sync-now", { method: "POST" });
    // The pass runs in the background; give it a moment before showing the result.
    await new Promise((resolve) => setTimeout(resolve, 2500));
    await loadCloudAccount();
    await refresh({ silent: true });
  } catch (err) {
    toast(err.message, true);
  }
});
$("cloudModes").onclick = (ev) => {
  const btn = ev.target.closest("[data-cloud-mode]");
  if (btn) setCloudMode(btn.dataset.cloudMode);
};
$("cloudForm").onsubmit = submitCloudForm;
$("cloudCopyCode").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("cloudRecoveryValue").textContent);
    toast("已复制恢复码");
  } catch (_) {
    toast("复制失败，请手动选择恢复码复制", true);
  }
};
$("cloudCodeSaved").onchange = () => { $("cloudCodeDone").disabled = !$("cloudCodeSaved").checked; };
$("cloudCodeDone").onclick = () => {
  $("cloudRecoveryValue").textContent = "";
  $("cloudRecovery").hidden = true;
  loadCloudAccount();
};
$("cloudRefresh").onclick = () => withCloudButton($("cloudRefresh"), "刷新中…", loadCloudAccount);
$("cloudLogout").onclick = async () => {
  const ok = await askConfirm({
    title: "退出同步账号",
    text: "退出后本机环境保留，但不再同步。重新登录需要输入密码。",
    okText: "退出登录",
  });
  if (!ok) return;
  try {
    const result = await api("/cloud/logout", { method: "POST" });
    toast(result.server_signed_out ? "已退出同步账号" : "已在本机退出；同步服务器暂时连不上，这台设备的登录会在服务器上保留到被移除");
  } catch (err) {
    toast(err.message, true);
  }
  await loadCloudAccount();
};
$("cloudList").onclick = async (ev) => {
  const btn = ev.target.closest("[data-cloud-download], [data-cloud-upload], [data-cloud-delete]");
  if (!btn) return;
  const row = btn.closest(".km-row");
  const name = row?.querySelector(".km-ver")?.textContent || "";
  const id = btn.dataset.cloudDownload || btn.dataset.cloudUpload || btn.dataset.cloudDelete;
  let changed = false;
  if (btn.dataset.cloudDownload) {
    const hasLocal = state.profiles.some((p) => p.id === id);
    changed = await withCloudButton(btn, "下载中…", () => cloudDownload(id, name, hasLocal));
  } else if (btn.dataset.cloudUpload) {
    changed = await withCloudButton(btn, "上传中…", () => cloudUpload(id));
  } else {
    changed = await cloudDelete(id, name);
  }
  if (changed) await loadCloudAccount();
};

/* ---- profile detail section ---- */
let cloudDetailRequest = 0;
async function loadCloudDetail(id) {
  const request = ++cloudDetailRequest;
  const text = $("cloudDetailState");
  const upload = $("cloudUploadBtn");
  const download = $("cloudDownloadBtn");
  const signIn = $("cloudSignInBtn");
  text.textContent = "查询中…";
  upload.hidden = false;
  upload.disabled = true;
  download.hidden = true;
  signIn.hidden = true;
  try {
    const data = await api("/cloud/profiles");
    if (request !== cloudDetailRequest || detailId !== id) return;
    const item = (data.items || []).find((x) => x.id === id);
    upload.disabled = false;
    if (!item) {
      text.textContent = "还没有上传到云端。上传后，同一账号的其他设备可以下载这个环境。";
      return;
    }
    const states = {
      synced: `云端第 ${item.revision} 版，与本机一致`,
      cloud_newer: `云端有更新的第 ${item.revision} 版`,
      local_ahead: `本机记录的版本比云端新（云端第 ${item.revision} 版）`,
      pending_upload: `本机有改动还没上传（云端第 ${item.revision} 版）`,
      conflict: "本机和云端都有新的改动，请选择保留哪一份：上传会覆盖云端，用云端版本覆盖会丢弃本机改动",
      unreadable: "云端副本无法解密，可以重新上传覆盖",
    };
    const parts = [states[item.state] || ""];
    if (item.error && !["synced", "conflict"].includes(item.state)) parts.push(item.error.message);
    if (item.updated_by && item.state !== "unreadable") parts.push(`${item.updated_by} 上传于 ${fmtTime(item.updated_at)}`);
    if (item.in_use_by) parts.push(`${item.in_use_by} 正在使用`);
    text.innerHTML = parts.map((part) => `<span>${esc(part)}</span>`).join(" · ");
    download.hidden = item.state === "unreadable";
  } catch (err) {
    if (request !== cloudDetailRequest || detailId !== id) return;
    if (err.code === "CLOUD_SIGNED_OUT") {
      text.textContent = "登录同步账号后，可以把这个环境加密上传，在其他设备上下载。";
      upload.hidden = true;
      signIn.hidden = false;
      return;
    }
    text.textContent = err.message;
    upload.disabled = false;
  }
}

$("cloudUploadBtn").onclick = async () => {
  const id = detailId;
  if (!id) return;
  if (await withCloudButton($("cloudUploadBtn"), "上传中…", () => cloudUpload(id))) loadCloudDetail(id);
};
$("cloudDownloadBtn").onclick = async () => {
  const id = detailId;
  const p = state.profiles.find((x) => x.id === id);
  if (!p) return;
  if (await withCloudButton($("cloudDownloadBtn"), "下载中…", () => cloudDownload(id, p.name, true))) {
    loadCloudDetail(id);
    loadCookieSummary(id);
    loadStateSize(id);
  }
};
$("cloudSignInBtn").onclick = () => {
  closeModal("detailMask");
  go("settings");
  requestAnimationFrame(() => $("cloudPanel").scrollIntoView({ block: "start" }));
};
