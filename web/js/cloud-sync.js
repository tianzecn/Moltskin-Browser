/* ---------------- 账号同步 ---------------- */
// Settings card (sign-in, teams, cloud profile list), the team members dialog and the
// per-profile section in the profile detail. All crypto happens in the local service;
// this file only calls it.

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
  needs_upgrade: "需要升级 Moltskin",
};
const CLOUD_STATE_DOTS = {
  synced: "ok", cloud_newer: "busy", pending_upload: "busy", conflict: "err", unreadable: "err", needs_upgrade: "err",
};
const CLOUD_MODE_TEXT = {
  login: { submit: "登录", hint: "登录同一个账号的设备可以互相上传、下载环境。" },
  register: { submit: "注册并登录", hint: "密码至少 8 位，用来解开加密数据。服务器无法替你找回密码，注册后请保存恢复码。" },
  recover: { submit: "重置密码并登录", hint: "用注册时保存的恢复码设置新密码，其他设备需要用新密码重新登录。" },
};

const CLOUD_ROLE_LABELS = { owner: "拥有者", admin: "管理员", member: "成员", use_only: "仅使用" };
const CLOUD_ROLE_RANK = { use_only: 0, member: 1, admin: 2, owner: 3 };

let cloudMode = "login";
let cloudBusy = false;
let cloudWorkspaces = [];
let cloudItems = [];
let cloudUnsynced = [];
let teamOpenId = "";
let teamMemberList = [];

function cloudSpaceName(ws) {
  return ws.kind === "personal" ? "个人空间" : ws.name;
}

function cloudManages(ws) {
  return ws.role === "owner" || ws.role === "admin";
}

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
      $("cloudTeamList").innerHTML = "";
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
    cloudWorkspaces = data.workspaces || [];
    renderCloudTeams();
    if ($("cloudRecovery").hidden) showCloudView("account");
    await loadCloudList();
  } catch (err) {
    setCloudNotice(err.message);
  }
}

function cloudRowActions(item, ws) {
  const id = esc(item.id);
  const canDelete = cloudManages(ws);
  if (item.state === "unreadable") {
    return canDelete ? `<button class="btn small danger" type="button" data-cloud-delete="${id}">删除云端副本</button>` : "";
  }
  const local = Boolean(item.local_name);
  if (item.state === "needs_upgrade") {
    // This version cannot read the cloud revision; only replacing it with the local copy is possible.
    const buttons = [];
    if (local) buttons.push(`<button class="btn small" type="button" data-cloud-upload="${id}">上传</button>`);
    if (canDelete) buttons.push(`<button class="btn small danger" type="button" data-cloud-delete="${id}">删除</button>`);
    return buttons.join("");
  }
  const download = item.state === "not_downloaded" ? "下载到本机"
    : item.state === "deleted_locally" ? "重新下载到本机" : "用云端覆盖本机";
  const primary = item.state === "not_downloaded" || item.state === "cloud_newer";
  const buttons = [
    `<button class="btn small${primary ? " primary" : ""}" type="button" data-cloud-download="${id}">${download}</button>`,
  ];
  if (local) buttons.push(`<button class="btn small" type="button" data-cloud-upload="${id}">上传</button>`);
  if (canDelete) buttons.push(`<button class="btn small danger" type="button" data-cloud-delete="${id}">删除</button>`);
  return buttons.join("");
}

function cloudItemRow(item, ws, hostOs) {
  const dot = CLOUD_STATE_DOTS[item.state] || "";
  const otherOs = item.os && item.os !== hostOs
    ? `<span class="cloud-pill warn">${esc(CLOUD_OS_LABELS[item.os] || item.os)}</span>` : "";
  // One text node per part so each one translates on its own.
  const meta = [`第 ${item.revision} 版`, cloudSize(item.size)];
  if (item.updated_by) meta.push(`${item.updated_by} 上传于 ${fmtTime(item.updated_at)}`);
  const inUse = item.in_use_by ? `<div class="km-state err">${esc(item.in_use_by)} 正在使用</div>` : "";
  const problem = item.error && !["synced", "needs_upgrade"].includes(item.state) ? `<div class="cloud-error">${esc(item.error.message)}</div>` : "";
  return `
    <div class="km-row" data-ws="${esc(ws.id)}">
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
      <div class="km-act">${cloudRowActions(item, ws)}</div>
    </div>`;
}

function cloudGroupHead(ws) {
  const role = ws.kind === "team" ? `<span class="cloud-pill">${esc(CLOUD_ROLE_LABELS[ws.role] || ws.role)}</span>` : "";
  const name = ws.kind === "team"
    ? `<span data-no-i18n>${esc(ws.name)}</span>` : `<span>${esc(cloudSpaceName(ws))}</span>`;
  return `<div class="cloud-group-head">${name}${role}</div>`;
}

async function loadCloudList() {
  const box = $("cloudList");
  try {
    const data = await api("/cloud/profiles");
    cloudItems = data.items || [];
    cloudWorkspaces = data.workspaces || cloudWorkspaces;
    cloudUnsynced = data.unsynced || [];
    $("cloudUploadAll").hidden = !cloudUnsynced.some((item) => !item.cloud_copy);
    renderCloudSameName();
    if (!cloudItems.length) {
      box.innerHTML = `<div class="st-row-desc cloud-empty">云端还没有环境。打开环境详情，在「云端同步」里上传。</div>`;
      return;
    }
    const grouped = cloudWorkspaces.length > 1;
    box.innerHTML = cloudWorkspaces.map((ws) => {
      const items = cloudItems.filter((item) => item.workspace_id === ws.id);
      if (!items.length) return "";
      return (grouped ? cloudGroupHead(ws) : "") + items.map((item) => cloudItemRow(item, ws, data.host_os)).join("");
    }).join("");
  } catch (err) {
    box.innerHTML = `<div class="km-state err">${esc(err.message)}</div>`;
    if (err.code === "CLOUD_SIGNED_OUT") loadCloudAccount();
  }
}

/* ---- teams ---- */
function renderCloudTeams() {
  const teams = cloudWorkspaces.filter((ws) => ws.kind === "team");
  const box = $("cloudTeamList");
  if (!teams.length) {
    box.innerHTML = `<div class="st-row-desc cloud-empty">还没有团队。</div>`;
    return;
  }
  box.innerHTML = teams.map((ws) => {
    const id = esc(ws.id);
    const meta = [`${ws.member_count} 位成员`];
    if (ws.role !== "owner") meta.push(`拥有者：${ws.owner_email}`);
    const buttons = [];
    if (cloudManages(ws)) buttons.push(`<button class="btn small" type="button" data-team-members="${id}">成员与分配</button>`);
    if (ws.role === "owner") buttons.push(`<button class="btn small danger" type="button" data-team-delete="${id}">删除团队</button>`);
    else buttons.push(`<button class="btn small" type="button" data-team-leave="${id}">退出团队</button>`);
    return `
      <div class="km-row">
        <div class="km-main">
          <span class="km-dot ${ws.error ? "err" : "ok"}" aria-hidden="true"></span>
          <div class="km-info">
            <div class="km-title">
              <span class="km-ver" data-no-i18n>${esc(ws.name)}</span>
              <span class="cloud-pill">${esc(CLOUD_ROLE_LABELS[ws.role] || ws.role)}</span>
            </div>
            <div class="km-desc">${meta.map((part) => `<span>${esc(part)}</span>`).join(" · ")}</div>
            ${ws.error ? `<div class="cloud-error">${esc(ws.error)}</div>` : ""}
          </div>
        </div>
        <div class="km-act">${buttons.join("")}</div>
      </div>`;
  }).join("");
}

function teamById(id) {
  return cloudWorkspaces.find((ws) => ws.id === id);
}

function grantableRoles(actorRole) {
  return ["admin", "member", "use_only"].filter((role) => CLOUD_ROLE_RANK[role] < CLOUD_ROLE_RANK[actorRole]);
}

async function openTeam(id) {
  const ws = teamById(id);
  if (!ws) return;
  teamOpenId = id;
  $("teamTitle").textContent = `团队成员 · ${ws.name}`;
  $("teamAddRole").innerHTML = grantableRoles(ws.role)
    .map((role) => `<option value="${role}"${role === "member" ? " selected" : ""}>${esc(CLOUD_ROLE_LABELS[role])}</option>`)
    .join("");
  $("teamAddEmail").value = "";
  openModal("teamMask", $("teamAddEmail"));
  await loadTeamMembers();
}

async function loadTeamMembers() {
  const ws = teamById(teamOpenId);
  const box = $("teamMembers");
  if (!ws) return;
  try {
    const members = await api(`/cloud/teams/${encodeURIComponent(ws.id)}/members`);
    if (!teamOpenId || teamOpenId !== ws.id) return;
    const grantable = grantableRoles(ws.role);
    box.innerHTML = members.map((m) => {
      const manageable = !m.self && CLOUD_ROLE_RANK[m.role] < CLOUD_ROLE_RANK[ws.role];
      const role = manageable
        ? `<select class="select" data-member-role="${esc(m.user_id)}" aria-label="角色">${grantable
          .map((r) => `<option value="${r}"${r === m.role ? " selected" : ""}>${esc(CLOUD_ROLE_LABELS[r])}</option>`).join("")}</select>`
        : `<span class="cloud-pill">${esc(CLOUD_ROLE_LABELS[m.role] || m.role)}</span>`;
      const access = m.profile_ids
        ? `<span>分配了 ${m.profile_ids.length} 个环境</span>` : `<span>可以使用全部环境</span>`;
      const buttons = [];
      if (m.profile_ids) buttons.push(`<button class="btn small" type="button" data-member-assign="${esc(m.user_id)}">分配环境</button>`);
      if (manageable) buttons.push(`<button class="btn small danger" type="button" data-member-remove="${esc(m.user_id)}">移出团队</button>`);
      return `
        <div class="km-row" data-email="${esc(m.email)}">
          <div class="km-main">
            <div class="km-info">
              <div class="km-title">
                <span class="km-ver" data-no-i18n>${esc(m.email)}</span>
                ${m.self ? `<span class="cloud-pill">你</span>` : ""}
              </div>
              <div class="km-desc">${access}</div>
            </div>
          </div>
          <div class="km-act">${role}${buttons.join("")}</div>
        </div>`;
    }).join("");
    teamMemberList = members;
  } catch (err) {
    box.innerHTML = `<div class="km-state err">${esc(err.message)}</div>`;
  }
}

async function assignTeamProfiles(userId) {
  const ws = teamById(teamOpenId);
  const member = teamMemberList.find((m) => m.user_id === userId);
  if (!ws || !member) return;
  try {
    const data = await api("/cloud/profiles");
    cloudItems = data.items || [];
  } catch (err) {
    toast(err.message, true);
    return;
  }
  const options = cloudItems.filter((item) => item.workspace_id === ws.id)
    .map((item) => ({ value: item.id, title: item.name, hint: item.group || "" }));
  if (!options.length) {
    toast("团队里还没有环境。先在环境详情的「云端同步」里上传到团队", true);
    return;
  }
  const picked = await askChoose({
    title: "分配环境",
    label: `${member.email} 可以使用的环境`,
    options,
    values: member.profile_ids || [],
    multi: true,
  });
  if (!picked) return;
  try {
    await api(`/cloud/teams/${encodeURIComponent(ws.id)}/members/${encodeURIComponent(userId)}/profiles`, {
      method: "PUT",
      body: JSON.stringify({ profile_ids: picked.values }),
    });
    toast("已更新分配");
    await loadTeamMembers();
  } catch (err) {
    toast(err.message, true);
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

async function cloudUpload(profileId, force = false, workspaceId = null) {
  const p = state.profiles.find((x) => x.id === profileId);
  try {
    const result = await api(`/cloud/profiles/${encodeURIComponent(profileId)}/upload`, {
      method: "POST",
      body: JSON.stringify({ force, workspace_id: workspaceId }),
    });
    toast(`已上传「${p?.name || profileId}」，云端第 ${result.revision} 版`);
    if (result.personal_copy_left) toast(`个人空间里的云端副本没有删除：${result.personal_copy_left}`, true);
    return true;
  } catch (err) {
    if (err.code === "REVISION_CONFLICT" && !force) {
      const ok = await askConfirm({
        title: "云端有更新的版本",
        text: `其他设备在你上次同步后上传过「${esc(p?.name || profileId)}」。继续上传会用本机版本覆盖云端，对方的改动会丢失；也可以先下载云端版本。`,
        okText: "仍然覆盖云端",
        danger: true,
      });
      return ok ? cloudUpload(profileId, true, workspaceId) : false;
    }
    toast(err.message, true);
    return false;
  }
}

/* Upload every local profile that has never been uploaded, one request each so a running or
   failing profile only skips itself. A same-named cloud profile came from another device and
   has its own logins, so those are listed for the user to decide one by one. */
async function cloudUploadAll() {
  const fresh = cloudUnsynced.filter((item) => !item.cloud_copy);
  const sameName = cloudUnsynced.length - fresh.length;
  if (!fresh.length) return false;
  const text = [`<p>把这台电脑上还没上传的 ${fresh.length} 个环境加密上传到个人空间，同一账号的其他设备会自动下载它们。</p>`];
  if (sameName) text.push(`<p>另有 ${sameName} 个环境和云端的环境同名，这次不会上传，请在下方逐个选择。</p>`);
  if (!(await askConfirm({ title: "上传全部本机环境", text: text.join(""), okText: "开始上传" }))) return false;

  const btn = $("cloudUploadAll");
  const label = btn.textContent;
  btn.disabled = true;
  let uploaded = 0;
  const running = [];
  const failed = [];
  try {
    for (const [index, item] of fresh.entries()) {
      btn.textContent = `上传中 ${index + 1}/${fresh.length}…`;
      try {
        await api(`/cloud/profiles/${encodeURIComponent(item.id)}/upload`, { method: "POST", body: "{}" });
        uploaded += 1;
      } catch (err) {
        if (err.code === "PROFILE_RUNNING" || err.code === "PROFILE_LOCKED") running.push(item.name);
        else failed.push({ name: item.name, message: err.message });
      }
    }
  } finally {
    btn.disabled = false;
    btn.textContent = label;
  }
  toast(`已上传 ${uploaded} 个环境`, !uploaded);
  if (running.length) toast(`${running.length} 个环境正在使用，关闭后再上传：${running.join("、")}`, true);
  if (failed.length) {
    // Names and the reason in separate toasts, so the server's message translates on its own.
    toast(`${failed.length} 个环境上传失败：${failed.map((x) => x.name).join("、")}`, true);
    toast(failed[0].message, true);
  }
  return uploaded > 0;
}

function renderCloudSameName() {
  const items = cloudUnsynced.filter((item) => item.cloud_copy);
  $("cloudSameName").hidden = !items.length;
  $("cloudSameNameAll").hidden = items.length < 2;
  $("cloudSameNameList").innerHTML = items.map((item) => {
    const id = esc(item.id);
    const copy = item.cloud_copy;
    // Same ID: a starter profile seeded on every install, uploaded from another device.
    const meta = [copy.same_id ? "另一台设备上传过同一个环境" : "云端已有同名环境"];
    if (copy.updated_by) meta.push(`${copy.updated_by} 上传于 ${fmtTime(copy.updated_at)}`);
    return `
      <div class="km-row">
        <div class="km-main">
          <span class="km-dot busy" aria-hidden="true"></span>
          <div class="km-info">
            <div class="km-title"><span class="km-ver" data-no-i18n>${esc(item.name)}</span></div>
            <div class="km-desc">${meta.map((part) => `<span>${esc(part)}</span>`).join(" · ")}</div>
          </div>
        </div>
        <div class="km-act">
          <button class="btn small" type="button" data-same-replace="${id}">用云端取代本机</button>
          <button class="btn small" type="button" data-same-keep="${id}">两个都保留</button>
        </div>
      </div>`;
  }).join("");
}

/* A local profile under the ID of the cloud copy (starter profiles have the same IDs on every
   install) first moves to a new ID with all its data, so the cloud copy can come here.
   Returns the local profile's ID afterwards, or null if it could not be moved. */
async function cloudLocalId(item) {
  if (!item.cloud_copy.same_id) return item.id;
  try {
    const result = await api(`/cloud/profiles/${encodeURIComponent(item.id)}/detach`, { method: "POST" });
    await refresh();
    return result.id;
  } catch (err) {
    toast(err.message, true);
    return null;
  }
}

/* The local profile goes to the recycle bin (restorable with its browsing data) and the
   same-named cloud profile is used instead. The local one leaves first, so the downloaded copy
   keeps its name; if the download fails, the cloud list still offers it. */
async function cloudReplaceWithCloud(item) {
  const ok = await askConfirm({
    title: "用云端取代本机",
    text: `<p>本机的「${esc(item.name)}」会移入回收站，改用云端的同名环境。</p><p>需要时可以在回收站恢复它和它的浏览数据。</p>`,
    okText: "用云端取代",
    danger: true,
  });
  if (!ok) return false;
  const copy = item.cloud_copy;
  const localId = await cloudLocalId(item);
  if (!localId) return false;
  try {
    await api(`/profiles/${encodeURIComponent(localId)}/trash`, { method: "POST" });
  } catch (err) {
    toast(err.message, true);
    return localId !== item.id;
  }
  toast(`本机的「${item.name}」已移入回收站`);
  if (!copy.on_this_device) await cloudDownload(copy.id, item.name, false, copy.workspace_id);
  await refresh();
  return true;
}

async function cloudDownload(profileId, name, hasLocal, workspaceId = null) {
  if (hasLocal) {
    const ok = await askConfirm({
      title: "用云端版本覆盖本机",
      text: `本机「${esc(name)}」的配置、Cookie、网站存储（Local Storage、IndexedDB）、书签、浏览历史、账号密码和扩展会被云端版本替换，本机还没上传的改动会丢失。`,
      okText: "覆盖本机",
      danger: true,
    });
    if (!ok) return false;
  }
  const request = (confirmCrossOs) => api(`/cloud/profiles/${encodeURIComponent(profileId)}/download`, {
    method: "POST",
    body: JSON.stringify({ confirm_cross_os: confirmCrossOs, workspace_id: workspaceId }),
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

async function cloudDelete(profileId, name, workspaceId) {
  const ok = await askConfirm({
    title: "删除云端副本",
    text: `删除后其他设备无法再下载「${esc(name)}」。本机的环境不受影响。`,
    okText: "删除云端副本",
    danger: true,
  });
  if (!ok) return false;
  try {
    await api(`/cloud/profiles/${encodeURIComponent(profileId)}?workspace_id=${encodeURIComponent(workspaceId)}`,
      { method: "DELETE" });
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
  const ws = row?.dataset.ws || null;
  const id = btn.dataset.cloudDownload || btn.dataset.cloudUpload || btn.dataset.cloudDelete;
  let changed = false;
  if (btn.dataset.cloudDownload) {
    const hasLocal = state.profiles.some((p) => p.id === id);
    changed = await withCloudButton(btn, "下载中…", () => cloudDownload(id, name, hasLocal, ws));
  } else if (btn.dataset.cloudUpload) {
    changed = await withCloudButton(btn, "上传中…", () => cloudUpload(id, false, ws));
  } else {
    changed = await cloudDelete(id, name, ws);
  }
  if (changed) await loadCloudAccount();
};

$("cloudUploadAll").onclick = async () => {
  if (await cloudUploadAll()) await loadCloudAccount();
};
$("cloudSameNameList").onclick = async (ev) => {
  const btn = ev.target.closest("[data-same-replace], [data-same-keep]");
  if (!btn) return;
  const item = cloudUnsynced.find((x) => x.id === (btn.dataset.sameReplace || btn.dataset.sameKeep));
  if (!item) return;
  const changed = btn.dataset.sameReplace
    ? await cloudReplaceWithCloud(item)
    : await withCloudButton(btn, "上传中…", () => cloudKeepBoth(item));
  if (changed) await loadCloudAccount();
};

/* One same-named profile, as in the single-item actions but without asking again; throws on
   the first failing step, leaving the local data in place (moved to a new ID at most). */
async function cloudResolveSameName(item, mode) {
  const copy = item.cloud_copy;
  const post = (path, body = {}) => api(path, { method: "POST", body: JSON.stringify(body) });
  const download = () => post(`/cloud/profiles/${encodeURIComponent(copy.id)}/download`, { workspace_id: copy.workspace_id });
  const localId = copy.same_id ? (await post(`/cloud/profiles/${encodeURIComponent(item.id)}/detach`)).id : item.id;
  if (mode === "replace") {
    await post(`/profiles/${encodeURIComponent(localId)}/trash`);
    if (!copy.on_this_device) await download();
  } else {
    await post(`/cloud/profiles/${encodeURIComponent(localId)}/upload`);
    if (copy.same_id) await download();
  }
}

/* "Replace all" / "keep all": one confirmation, then each profile on its own, so a running or
   failing profile only skips itself and stays in the list. */
async function cloudResolveAllSameName(mode, btn) {
  const items = cloudUnsynced.filter((item) => item.cloud_copy);
  if (!items.length) return false;
  const replace = mode === "replace";
  const ok = await askConfirm(replace ? {
    title: "全部用云端取代",
    text: `<p>这 ${items.length} 个本机环境会移入回收站，改用云端的同名环境。</p><p>需要时可以在回收站恢复它和它的浏览数据。</p>`,
    okText: "全部取代",
    danger: true,
  } : {
    title: "全部保留",
    text: `<p>这 ${items.length} 个本机环境会作为独立的环境上传，云端的同名环境也会保留。</p>`,
    okText: "全部保留",
  });
  if (!ok) return false;
  const label = btn.textContent;
  const buttons = [$("cloudSameReplaceAll"), $("cloudSameKeepAll"), $("cloudUploadAll")];
  buttons.forEach((b) => { b.disabled = true; });
  let done = 0;
  const running = [];
  const failed = [];
  try {
    for (const [index, item] of items.entries()) {
      btn.textContent = `处理中 ${index + 1}/${items.length}…`;
      try {
        await cloudResolveSameName(item, mode);
        done += 1;
      } catch (err) {
        if (["PROFILE_RUNNING", "PROFILE_LOCKED", "PROFILE_BUSY"].includes(err.code)) running.push(item.name);
        else failed.push({ name: item.name, message: err.message });
      }
    }
  } finally {
    buttons.forEach((b) => { b.disabled = false; });
    btn.textContent = label;
  }
  toast(replace ? `已用云端取代 ${done} 个环境` : `已保留 ${done} 个环境`, !done);
  if (running.length) toast(`${running.length} 个环境正在使用，关闭后再处理：${running.join("、")}`, true);
  if (failed.length) {
    toast(`${failed.length} 个环境处理失败：${failed.map((x) => x.name).join("、")}`, true);
    toast(failed[0].message, true);
  }
  await refresh();
  return true;
}

$("cloudSameReplaceAll").onclick = async (ev) => {
  if (await cloudResolveAllSameName("replace", ev.currentTarget)) await loadCloudAccount();
};
$("cloudSameKeepAll").onclick = async (ev) => {
  if (await cloudResolveAllSameName("keep", ev.currentTarget)) await loadCloudAccount();
};

/* Upload the local profile as a profile of its own. Under the cloud copy's ID it first moves
   to a new ID, and the cloud copy then comes here next to it. */
async function cloudKeepBoth(item) {
  const localId = await cloudLocalId(item);
  if (!localId) return false;
  await cloudUpload(localId);
  if (localId !== item.id) {
    const copy = item.cloud_copy;
    await cloudDownload(copy.id, item.name, false, copy.workspace_id);
  }
  return true;
}

$("cloudTeamCreate").onclick = async () => {
  const name = await askText({
    title: "创建团队",
    label: "团队名称",
    hint: "团队名称和成员邮箱以明文保存在同步服务器上；环境的内容仍然端对端加密。",
  });
  if (!name || !name.trim()) return;
  try {
    await api("/cloud/teams", { method: "POST", body: JSON.stringify({ name: name.trim() }) });
    toast(`已创建团队「${name.trim()}」`);
    await loadCloudAccount();
  } catch (err) {
    toast(err.message, true);
  }
};
$("cloudTeamList").onclick = async (ev) => {
  const btn = ev.target.closest("[data-team-members], [data-team-leave], [data-team-delete]");
  if (!btn) return;
  const id = btn.dataset.teamMembers || btn.dataset.teamLeave || btn.dataset.teamDelete;
  const ws = teamById(id);
  if (!ws) return;
  if (btn.dataset.teamMembers) {
    openTeam(id);
    return;
  }
  const leaving = Boolean(btn.dataset.teamLeave);
  const ok = await askConfirm(leaving ? {
    title: "退出团队",
    text: `退出「${esc(ws.name)}」后，这个团队的环境会从本机删除，需要拥有者或管理员重新添加你才能再使用。`,
    okText: "退出团队",
    danger: true,
  } : {
    title: "删除团队",
    text: `「${esc(ws.name)}」的云端环境会全部删除，成员电脑上的副本也会被删除。你本机的环境会保留，只是不再同步。`,
    okText: "删除团队",
    danger: true,
  });
  if (!ok) return;
  try {
    await api(leaving ? `/cloud/teams/${encodeURIComponent(id)}/leave` : `/cloud/teams/${encodeURIComponent(id)}`,
      { method: leaving ? "POST" : "DELETE" });
    toast(leaving ? "已退出团队" : "已删除团队");
    await loadCloudAccount();
  } catch (err) {
    toast(err.message, true);
  }
};
$("teamAddForm").onsubmit = async (ev) => {
  ev.preventDefault();
  const email = $("teamAddEmail").value.trim();
  if (!email) return toast("请填写邮箱", true);
  const btn = $("teamAddBtn");
  await withCloudButton(btn, "添加中…", async () => {
    try {
      await api(`/cloud/teams/${encodeURIComponent(teamOpenId)}/members`, {
        method: "POST",
        body: JSON.stringify({ email, role: $("teamAddRole").value }),
      });
      $("teamAddEmail").value = "";
      toast(`已添加 ${email}`);
      await loadTeamMembers();
      loadCloudAccount();
    } catch (err) {
      toast(err.message, true);
    }
  });
};
$("teamMembers").onchange = async (ev) => {
  const select = ev.target.closest("[data-member-role]");
  if (!select) return;
  try {
    await api(`/cloud/teams/${encodeURIComponent(teamOpenId)}/members/${encodeURIComponent(select.dataset.memberRole)}`, {
      method: "PATCH",
      body: JSON.stringify({ role: select.value }),
    });
    toast("已修改角色");
  } catch (err) {
    toast(err.message, true);
  }
  await loadTeamMembers();
};
$("teamMembers").onclick = async (ev) => {
  const btn = ev.target.closest("[data-member-assign], [data-member-remove]");
  if (!btn) return;
  if (btn.dataset.memberAssign) {
    await assignTeamProfiles(btn.dataset.memberAssign);
    return;
  }
  const email = btn.closest(".km-row")?.dataset.email || "";
  const ok = await askConfirm({
    title: "移出团队",
    text: `${esc(email)} 将不能再使用这个团队的环境，对方电脑上的副本会在下次同步时删除。已经复制走的数据无法收回，必要时请修改环境里账号的密码。`,
    okText: "移出团队",
    danger: true,
  });
  if (!ok) return;
  try {
    await api(`/cloud/teams/${encodeURIComponent(teamOpenId)}/members/${encodeURIComponent(btn.dataset.memberRemove)}`,
      { method: "DELETE" });
    toast(`已将 ${email} 移出团队`);
    await loadTeamMembers();
    loadCloudAccount();
  } catch (err) {
    toast(err.message, true);
  }
};

/* ---- profile detail section ---- */
let cloudDetailRequest = 0;
let cloudDetailTeams = [];
async function loadCloudDetail(id) {
  const request = ++cloudDetailRequest;
  const text = $("cloudDetailState");
  const upload = $("cloudUploadBtn");
  const team = $("cloudTeamBtn");
  const download = $("cloudDownloadBtn");
  const signIn = $("cloudSignInBtn");
  text.textContent = "查询中…";
  upload.hidden = false;
  upload.disabled = true;
  team.hidden = true;
  download.hidden = true;
  signIn.hidden = true;
  try {
    const data = await api("/cloud/profiles");
    if (request !== cloudDetailRequest || detailId !== id) return;
    const item = (data.items || []).find((x) => x.id === id);
    const ws = item && (data.workspaces || []).find((w) => w.id === item.workspace_id);
    // Teams this account may add profiles to; a profile already in a team stays there.
    cloudDetailTeams = (data.workspaces || []).filter((w) => w.kind === "team" && w.role !== "use_only" && !w.error);
    upload.disabled = false;
    if (!item || ws?.kind !== "team") {
      team.hidden = !cloudDetailTeams.length;
      team.textContent = item ? "移到团队" : "上传到团队";
      team.dataset.mode = item ? "move" : "upload";
    }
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
      needs_upgrade: `云端第 ${item.revision} 版由更新版本的 Moltskin 上传，请升级 Moltskin 后再下载`,
    };
    const parts = [states[item.state] || ""];
    if (item.error && !["synced", "conflict", "needs_upgrade"].includes(item.state)) parts.push(item.error.message);
    if (item.updated_by && item.state !== "unreadable") parts.push(`${item.updated_by} 上传于 ${fmtTime(item.updated_at)}`);
    if (item.in_use_by) parts.push(`${item.in_use_by} 正在使用`);
    if (ws?.role === "use_only") parts.push("仅使用：可以打开浏览器并自动填入账号密码，登录状态会同步回团队；不能查看密码，也不能修改设置、导出 Cookie、复制或删除");
    const html = parts.map((part) => `<span>${esc(part)}</span>`);
    if (ws?.kind === "team") {
      // The team name is user data, so it gets its own node that translation leaves alone.
      html.unshift(`<span>团队</span> <span data-no-i18n>${esc(ws.name)}</span> · <span>${esc(CLOUD_ROLE_LABELS[ws.role] || ws.role)}</span>`);
    }
    text.innerHTML = html.join(" · ");
    download.hidden = ["unreadable", "needs_upgrade"].includes(item.state);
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

$("cloudTeamBtn").onclick = async () => {
  const id = detailId;
  if (!id || !cloudDetailTeams.length) return;
  const moving = $("cloudTeamBtn").dataset.mode === "move";
  const picked = await askChoose({
    title: moving ? "移到团队" : "上传到团队",
    label: moving ? "移过去后，个人空间里的云端副本会删除，这个账号的其他设备改为跟随团队同步" : "选择团队",
    options: cloudDetailTeams.map((w) => ({ value: w.id, label: w.name })),
    value: cloudDetailTeams[0].id,
  });
  if (!picked?.value) return;
  if (await withCloudButton($("cloudTeamBtn"), "上传中…", () => cloudUpload(id, false, picked.value))) {
    loadCloudDetail(id);
  }
};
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
