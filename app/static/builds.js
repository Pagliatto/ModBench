// 조립 저장·공유 (사용자 2026-12-01: 공유 코드 방식, 서버 없음)
// 공유 코드 = "MB1-" + base64url("1|총id|부품 수|자리번호경로:부품id,…")
//   부품 수: 코드 끝이 잘린 채 붙여 넣으면 알아채려고. id 는 게임 id 모양(24글자)만 받음
//   자리번호경로 = 총에서부터 몇 번째 자리인지 (예 "2.0" = 총의 3번째 자리에 낀 부품의 1번째 자리). 부품 id 는 dev id 그대로
//   불러올 때 그 자리가 없거나 그 부품을 못 끼우면 그 부품만 빼고 열고 몇 개 뺐는지 알려 줌 (게임 업데이트 대비)
// 저장한 조립은 settings.json builds (서버는 모양만 확인). 화면 글자는 t("builds.…")
// state·api·el (home.js), builder·slotsOf·openGun (builder.js·home.js) 를 같이 씀

const CODE_PREFIX = "MB1-";
const CODE_VERSION = "1";

// ---------- 공유 코드 ----------

function toBase64Url(text) {
  const bytes = new TextEncoder().encode(text);
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromBase64Url(code) {
  const b64 = code.replace(/-/g, "+").replace(/_/g, "/");
  const bin = atob(b64 + "=".repeat((4 - (b64.length % 4)) % 4));
  return new TextDecoder("utf-8", { fatal: true }).decode(Uint8Array.from(bin, (c) => c.charCodeAt(0)));
}

// 지금 조립 → 공유 코드 (나무 순서: 부모가 먼저)
function buildCode() {
  const entries = [];
  const walk = (itemId, path, idx) => {
    slotsOf(itemId).forEach((slot, i) => {
      const p = path + "/" + slot.id;
      const partId = builder.build[p];
      if (!partId) return;
      entries.push([...idx, i].join(".") + ":" + partId);
      walk(partId, p, [...idx, i]);
    });
  };
  walk(builder.data.gun.id, builder.data.gun.id, []);
  return CODE_PREFIX + toBase64Url([CODE_VERSION, builder.data.gun.id, entries.length, entries.join(",")].join("|"));
}

// 공유 코드 → {gun, entries: [[자리번호들], 부품id]} (모양이 틀리면 null). 앞뒤 공백·줄바꿈은 무시
function readCode(raw) {
  const code = String(raw || "").replace(/\s+/g, "");
  if (!code.startsWith(CODE_PREFIX) || code.length > 6000) return null;
  let text;
  try {
    text = fromBase64Url(code.slice(CODE_PREFIX.length));
  } catch (error) {
    return null;
  }
  const parts = text.split("|");
  if (parts.length !== 4 || parts[0] !== CODE_VERSION || !/^[0-9a-f]{24}$/.test(parts[1]) || !/^\d{1,4}$/.test(parts[2])) return null;
  const entries = [];
  for (const item of parts[3] ? parts[3].split(",") : []) {
    const m = /^(\d{1,3}(?:\.\d{1,3}){0,15}):([0-9a-f]{24})$/.exec(item);
    if (!m) return null;
    entries.push([m[1].split(".").map(Number), m[2]]);
  }
  if (entries.length !== Number(parts[2])) return null; // 잘린 코드
  return { gun: parts[1], entries };
}

// 읽은 코드를 지금 총 데이터에 끼움. 못 끼운 부품 수를 돌려줌.
// 못 끼우는 경우: 자리가 없음 / 그 자리에 안 맞음 / 이미 낀 부품과 같이 못 씀 (데이터가 바뀐 옛 코드) / 부모 부품을 뺐음
function applyEntries(entries) {
  builder.build = {}; // conflictWith 가 지금까지 끼운 부품과 비교하도록 하나씩 채움
  const pathOf = {}; // "2.0" → 실제 경로
  let skipped = 0;
  for (const [idx, partId] of entries) {
    const parentKey = idx.slice(0, -1).join(".");
    const parentPath = idx.length === 1 ? builder.data.gun.id : pathOf[parentKey];
    const parentItem = idx.length === 1 ? builder.data.gun.id : builder.build[parentPath];
    const slot = parentItem && slotsOf(parentItem)[idx[idx.length - 1]];
    const part = builder.data.parts[partId];
    if (!slot || !slot.allowed.includes(partId) || !part) { skipped++; continue; }
    const p = parentPath + "/" + slot.id;
    if (builder.build[p] || conflictWith(p, part)) { skipped++; continue; }
    builder.build[p] = partId;
    pathOf[idx.join(".")] = p;
  }
  builder.selPath = null;
  return skipped;
}

// ---------- 열기 (홈의 '내 조립'·코드 불러오기 → 조립 화면) ----------

// 조립 화면이 그 총 데이터를 받은 뒤 끼울 조립 (builder.js openBuilder 가 applyPendingBuild 를 부름)
let pendingBuild = null;

function openSharedBuild(read, saved) {
  pendingBuild = { gun: read.gun, entries: read.entries, saved: saved || null };
  if (builder.gunId === read.gun && builder.data) applyPendingBuild();
  else openGun(read.gun);
}

// 반환: 끼웠으면 true (기본 조립 대신). 다른 총이 열렸으면 기다리던 조립은 버림 (나중에 엉뚱하게 끼지 않게)
function applyPendingBuild() {
  const pending = pendingBuild;
  pendingBuild = null;
  if (!pending || !builder.data || pending.gun !== builder.data.gun.id) return false;
  const skipped = applyEntries(pending.entries);
  builder.saved = pending.saved;
  renderBuilder();
  if (skipped) $("bMsg").textContent = t("builds.skipped", { n: skipped });
  return true;
}

// ---------- 저장·공유 버튼 (조립 화면 윗줄) ----------

function openSaveDialog() {
  if (!builder.data) return;
  const saved = builder.saved;
  const input = el("input");
  input.type = "text";
  input.maxLength = 40;
  input.value = saved ? saved.name : builder.data.gun.shortName || builder.data.gun.name;
  input.placeholder = t("builds.namePlaceholder");
  const msg = el("p", "set-result", "");
  let sending = false; // 응답 전에 또 누르거나 Enter 를 반복해도 한 번만 (같은 조립이 두 개 생기지 않게)
  const send = async (asNew) => {
    const name = input.value.trim();
    if (!name) { msg.textContent = t("builds.nameRequired"); msg.className = "set-result bad"; return; }
    if (sending) return;
    sending = true;
    for (const b of buttons) b.disabled = true;
    try {
      const s = await api("/api/builds", { id: !asNew && saved ? saved.id : undefined, name, gun: builder.data.gun.id, code: buildCode() });
      if (state.data) { state.data.settings = s; renderBuilds(); }
      builder.saved = s.builds[0] ? { id: s.builds[0].id, name: s.builds[0].name } : null;
      renderBuildTitle();
      $("miniDialog").close();
    } catch (error) {
      msg.textContent = error.message;
      msg.className = "set-result bad";
    } finally {
      sending = false;
      for (const b of buttons) b.disabled = false;
    }
  };
  const buttons = [dialogButton(t("builds.save"), "btn primary", () => send(false))];
  if (saved) buttons.push(dialogButton(t("builds.saveNew"), "btn", () => send(true)));
  input.onkeydown = (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); send(false); } };
  showMiniDialog(t("builds.saveTitle"), saved ? t("builds.saveHelpExisting", { name: saved.name }) : t("builds.saveHelp"), input, buttons, msg);
}

async function copyBuildCode() {
  if (!builder.data) return;
  try {
    await navigator.clipboard.writeText(buildCode());
    $("bMsg").textContent = t("builds.copied");
  } catch (error) {
    $("bMsg").textContent = t("builds.copyFailed");
  }
}

// 조립 화면 제목 옆: 저장한 조립을 열었으면 그 이름
function renderBuildTitle() {
  const tag = $("bSavedName");
  tag.hidden = !builder.saved;
  tag.textContent = builder.saved ? builder.saved.name : "";
}

// ---------- 홈: 내 조립 줄 ----------

function renderBuilds() {
  const box = $("builds");
  const builds = (state.data && state.data.settings.builds) || [];
  const importBtn = el("button", "chip import", t("builds.import"));
  importBtn.type = "button";
  importBtn.onclick = openImportDialog;
  box.replaceChildren(el("b", "", t("builds.mine")));
  if (!builds.length) box.append(el("span", "note", t("builds.empty")));
  for (const b of builds) {
    const gun = state.data.guns.find((g) => g.id === b.gun);
    const chip = el("span", "chip build-chip");
    const open = el("button", "build-open", b.name);
    open.type = "button";
    open.title = gun ? gun.name : t("builds.unknownGun");
    if (gun) chip.append(open, el("span", "build-gun", gun.shortName || gun.name));
    else { chip.classList.add("gone"); chip.append(open); }
    open.onclick = () => {
      const read = readCode(b.code);
      if (!read || !gun) { $("dataMsg").textContent = read ? t("builds.unknownGun") : t("builds.badCode"); return; }
      openSharedBuild(read, { id: b.id, name: b.name });
    };
    const del = el("button", "build-del", "");
    del.type = "button";
    del.title = t("builds.delete");
    del.setAttribute("aria-label", t("builds.delete") + " " + b.name);
    del.append(xIcon());
    del.onclick = () => {
      if (!confirm(t("builds.deleteConfirm", { name: b.name }))) return;
      queueSave(async () => {
        const s = await api("/api/builds/delete", { id: b.id });
        state.data.settings = s;
        renderBuilds();
        if (builder.saved && builder.saved.id === b.id) { builder.saved = null; renderBuildTitle(); }
      });
    };
    chip.append(del);
    box.append(chip);
  }
  box.append(importBtn);
}

function xIcon() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", "12");
  svg.setAttribute("height", "12");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", "M6 6l12 12M18 6L6 18");
  path.setAttribute("stroke", "currentColor");
  path.setAttribute("stroke-width", "2.6");
  path.setAttribute("stroke-linecap", "round");
  svg.append(path);
  return svg;
}

function openImportDialog() {
  const area = el("textarea");
  area.rows = 4;
  area.spellcheck = false;
  area.placeholder = "MB1-…";
  const msg = el("p", "set-result", "");
  const go = () => {
    const read = readCode(area.value);
    if (!read) { msg.textContent = t("builds.badCode"); msg.className = "set-result bad"; return; }
    if (!state.data || !state.data.guns.some((g) => g.id === read.gun)) { msg.textContent = t("builds.unknownGun"); msg.className = "set-result bad"; return; }
    $("miniDialog").close();
    openSharedBuild(read, null);
  };
  showMiniDialog(t("builds.importTitle"), t("builds.importHelp"), area, [dialogButton(t("builds.importOpen"), "btn primary", go)], msg);
}

// ---------- 작은 창 (이름 넣기·코드 붙여 넣기) ----------

function dialogButton(label, cls, onclick) {
  const b = el("button", cls, label);
  b.type = "button";
  b.onclick = onclick;
  return b;
}

function showMiniDialog(title, help, field, buttons, msg) {
  const dialog = $("miniDialog");
  $("miniTitle").textContent = title;
  const actions = el("div", "set-actions");
  actions.append(...buttons, dialogButton(t("builds.cancel"), "btn", () => dialog.close()));
  $("miniBody").replaceChildren(el("p", "set-help", help), field, actions, msg);
  hideRoutePop();
  dialog.showModal();
  field.focus();
  if (field.select) field.select();
}

$("bSave").onclick = openSaveDialog;
$("bShare").onclick = copyBuildCode;
$("miniClose").onclick = () => $("miniDialog").close();
