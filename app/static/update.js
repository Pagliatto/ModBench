// 새 버전 안내 + 자동 업데이트 (서버 app/updater.py, RaidBriefer update.js 를 ModBench 에 맞게 줄임)
// - 켤 때 서버가 깃허브에 최신 버전을 물어봄 → 화면은 /api/data (5초마다) 에 같이 온 update 를 봄
// - 새 버전이면 위쪽 줄 아래에 굵은 띠 + 톱니바퀴에 빨간 점. [나중에]를 누르면 그 버전은 띠를 다시 안 띄움 (이 PC 에 기억)
// - 업데이트 뒤 처음 켜면 '새로 바뀐 점' 창 (아래쪽), 설정 '정보·신고' 탭에 업데이트 기록
// - exe 로 실행 중이면 [지금 업데이트] = 받아서 지문 확인 → 바꾸고 다시 켬, 소스로 실행 중이면 받기 페이지 열기
// state·api·el·t (home.js) 를 같이 씀

const UPDATE_LATER_KEY = "modbench.updateLater";
const upd = { info: null, starting: false, later: null, checkFailed: false };

// [나중에]로 고른 버전: 이 PC 에 기억 (저장이 막혀 있어도 이번 실행 동안은 숨김). 이번 실행에서 고른 값이 먼저
function laterVersion() {
  if (upd.later) return upd.later;
  try { return localStorage.getItem(UPDATE_LATER_KEY); } catch (e) { return null; }
}

// "1.2.3" → [1,2,3] 비교 (updater._ver 과 같은 규칙: 숫자만)
function versionNums(text) {
  return String(text || "").replace(/^v/i, "").split(".").map((p) => Number(p.replace(/\D/g, "")) || 0);
}
function newerThan(a, b) {
  const x = versionNums(a), y = versionNums(b);
  for (let i = 0; i < Math.max(x.length, y.length); i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0);
  return false;
}

function showUpdate(info) {
  if (!info) return;
  upd.info = info;
  drawUpdateBanner();
  drawUpdateDot();
  if ($("settings").open && settingsTab === "about") drawUpdateSettings();
}

function busy(info) {
  return ["downloading", "installing"].includes(info.status) || upd.starting;
}

function drawUpdateDot() {
  const s = upd.info;
  const show = s && s.available && laterVersion() !== s.latest && !busy(s);
  let dot = $("settingsBtn").querySelector(".update-dot");
  if (show && !dot) {
    dot = el("span", "update-dot");
    dot.setAttribute("aria-hidden", "true");
    $("settingsBtn").append(dot);
  } else if (!show && dot) dot.remove();
}

// 위쪽 줄 아래 굵은 띠 (사용자 2026-12-03 시안 A: 얇은 한 줄이라 잘 안 보였음): 아이콘 + 두 줄 글 + 버튼
// 새 버전 / 받는 중 / 바꾸는 중 / 실패. 처음 설정 창이 떠 있으면 그 뒤에 가려지고, 창을 닫으면 보임
function drawUpdateBanner() {
  const s = upd.info;
  let title = "", sub = "", mood = "";
  const actions = [];
  if (s && busy(s)) {
    title = t(s.status === "installing" ? "update.installing" : "update.downloading");
  } else if (s && s.status === "failed") {
    title = t("update.failed");
    mood = "bad";
    if (s.retry) actions.push(updateButton(t("update.retry"), startUpdate, "primary"));
    actions.push(updateLink(t("update.page"), s.page));
  } else if (s && s.available && laterVersion() !== s.latest) {
    title = t("update.available", { latest: s.latest });
    sub = t(s.can_apply ? "update.availableApply" : "update.availableDownload", { current: s.current });
    actions.push(s.can_apply ? updateButton(t("update.apply"), startUpdate, "primary") : updateLink(t("update.download"), s.page, "primary"));
    actions.push(updateLink(t("update.notes"), s.page));
    actions.push(updateButton(t("update.later"), () => {
      upd.later = s.latest;
      try { localStorage.setItem(UPDATE_LATER_KEY, s.latest); } catch (e) { /* 기억 못 해도 이번 실행 동안은 숨김 */ }
      drawUpdateBanner();
      drawUpdateDot();
    }));
  }
  const banner = $("updateBanner");
  $("updateTitle").textContent = title;
  $("updateSub").textContent = sub;
  $("updateSub").hidden = !sub;
  $("updateActions").replaceChildren(...actions);
  banner.classList.toggle("bad", mood === "bad");
  banner.hidden = !title;
}

function updateButton(label, onclick, cls = "") {
  const b = el("button", "btn " + cls, label);
  b.type = "button";
  b.onclick = onclick;
  return b;
}

function updateLink(label, url, cls = "") {
  const a = el("a", "btn " + cls, label);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener";
  return a;
}

async function startUpdate() {
  if (upd.starting || !confirm(t("update.confirm", { latest: upd.info.latest }))) return;
  upd.starting = true;
  drawUpdateBanner();
  try {
    showUpdate(await api("/api/update/apply", { confirm: true }));
  } catch (error) {
    $("dataMsg").textContent = error.message;
  } finally {
    upd.starting = false;
  }
}

// 설정 '정보·신고' 탭의 버전 칸 (settings.js renderAboutTab 이 자리를 만듦)
function drawUpdateSettings() {
  const box = document.querySelector("#setAbout .update-box");
  if (!box) return;
  const s = upd.info;
  const line = el("p", "set-result");
  // 순서: 받는 중 > 새 버전 > 방금 확인 실패 > 새 버전이 있지만 받을 파일이 없음 > 최신 (지금 버전 이상일 때만)
  if (!s) line.textContent = "";
  else if (busy(s)) line.textContent = t(s.status === "installing" ? "update.installing" : "update.downloading");
  else if (s.available) line.textContent = t("update.availableShort", { latest: s.latest });
  else if (upd.checkFailed || (s.check_error && !s.latest)) { line.textContent = t("update.checkFailed"); line.className = "set-result bad"; }
  else if (s.latest && newerThan(s.latest, s.current)) { line.textContent = t("update.noPackage", { latest: s.latest }); line.className = "set-result bad"; }
  else if (s.latest) { line.textContent = t("update.upToDate"); line.className = "set-result ok"; }
  const actions = el("div", "set-actions");
  const check = updateButton(t("update.check"), async () => {
    check.disabled = true;
    try {
      const res = await api("/api/update/check", {});
      upd.checkFailed = res.result === "failed"; // 다시 그리기 전에 정해 둠 (그린 뒤에 옛 줄을 고치면 안 보임)
      showUpdate(res);
      drawUpdateSettings();
    } catch (error) {
      upd.checkFailed = true;
      drawUpdateSettings();
    } finally {
      check.disabled = false;
    }
  });
  actions.append(check);
  if (s && s.available && !busy(s)) actions.append(s.can_apply ? updateButton(t("update.apply"), startUpdate, "primary") : updateLink(t("update.download"), s.page, "primary"));
  actions.append(updateLink(t("settings.releases"), RELEASES_URL));
  box.replaceChildren(line, actions);
}

// ---------- 업데이트 뒤 '새로 바뀐 점' 창 + 설정의 업데이트 기록 (RaidBriefer update.js 방식을 줄임) ----------
// 서버 /api/whats-new 가 data/release_notes.json 을 화면 언어로 읽어 줌. 창을 닫으면 그 버전을 본 것으로 저장 → 한 번만 뜸
// 처음 설정 창·설정 창 같은 다른 창이 떠 있으면 기다렸다가 그 뒤에 띄움 (사용자 2026-12-03: 처음 설정 먼저)

const whatsNew = { info: null, loading: false, pending: false, unsaved: null, saving: false };

async function loadWhatsNew() {
  if (whatsNew.loading) return;
  whatsNew.loading = true;
  try {
    const info = await api("/api/whats-new");
    whatsNew.info = info;
    whatsNew.pending = Boolean(info.show) && whatsNew.unsaved !== info.version;
    drawUpdateHistory();
    tryOpenWhatsNew();
  } catch (error) {
    // 서버가 잠깐 대답 못 하면 다음 확인 때 다시
  } finally {
    whatsNew.loading = false;
  }
}

function tryOpenWhatsNew() {
  const info = whatsNew.info;
  const dialog = $("whatsNew");
  // 홈을 받은 뒤에만 (처음 설정을 띄울지 먼저 정해지게), 다른 창이 떠 있으면 다음 확인 때
  if (!info || !whatsNew.pending || dialog.open || !state.data || document.querySelector("dialog[open]")) return;
  const versions = (info.versions || []).filter((notes) => notes && Array.isArray(notes.lines) && notes.lines.length);
  if (!versions.length) { whatsNew.pending = false; return; }
  const [main, ...earlier] = versions;
  $("whatsNewTitle").textContent = t("whatsNew.title", { version: main.version });
  const body = $("whatsNewBody");
  body.replaceChildren(notesList(main.lines));
  if (earlier.length) {
    const more = el("details", "wn-earlier");
    more.append(el("summary", "", t("whatsNew.earlier", { n: earlier.length })));
    for (const notes of earlier) more.append(el("h3", "", "v" + notes.version), notesList(notes.lines));
    body.append(more);
  }
  body.scrollTop = 0;
  hideRoutePop();
  dialog.showModal();
  $("whatsNewOk").focus();
}

function notesList(lines) {
  const list = el("ul", "wn-list");
  for (const line of lines) list.append(el("li", "", line));
  return list;
}

// 본 것으로 저장. 실패하면(설정 파일 잠김 등) 간격을 2배씩 늘려 SEEN_TRIES 번까지만 다시 (사용자 2026-12-03, 검수 35)
// 끝내 못 하면 이번 실행에서는 그만 → 다음에 켤 때 창이 한 번 더 뜰 뿐 (저장 실패 자체는 알림함 SAVE-02 가 알림)
const SEEN_TRIES = 5;
async function saveWhatsNewSeen() {
  if (!whatsNew.unsaved || whatsNew.saving || Date.now() < (whatsNew.nextAt || 0)) return;
  whatsNew.saving = true;
  const version = whatsNew.unsaved;
  try {
    await api("/api/whats-new/seen", { version });
    if (whatsNew.unsaved === version) whatsNew.unsaved = null;
  } catch (error) {
    whatsNew.tries = (whatsNew.tries || 0) + 1;
    if (whatsNew.tries >= SEEN_TRIES) whatsNew.unsaved = null;
    else whatsNew.nextAt = Date.now() + 2000 * 2 ** whatsNew.tries; // 4·8·16·32초 뒤
  } finally {
    whatsNew.saving = false;
  }
}

// 설정 '정보·신고' 탭의 업데이트 기록: 지금 버전은 펼치고 옛 버전은 접음 (최근 5개, 더 옛 것은 배포 페이지)
function drawUpdateHistory() {
  const box = document.querySelector("#setAbout .update-history");
  if (!box) return;
  const info = whatsNew.info;
  if (!info) { box.replaceChildren(el("p", "note", t("common.loading"))); loadWhatsNew(); return; }
  box.replaceChildren(...(info.history || []).map((entry) => {
    const item = el("details", "uh-item");
    item.open = entry.version === info.version; // 지금 버전만 펼침 (지금 버전 기록이 없으면 모두 접음, 검수 35)
    const summary = el("summary");
    const name = el("b", "", "v" + entry.version);
    summary.append(name);
    if (entry.version === info.version) summary.append(el("span", "uh-current", t("whatsNew.historyCurrent")));
    if (entry.date) summary.append(el("span", "uh-date", entry.date));
    item.append(summary, notesList(entry.lines));
    return item;
  }));
}

$("whatsNewOk").onclick = () => $("whatsNew").close();
$("whatsNew").addEventListener("close", () => {
  whatsNew.pending = false;
  if (whatsNew.info) whatsNew.unsaved = whatsNew.info.version;
  saveWhatsNewSeen();
});
document.addEventListener("DOMContentLoaded", () => {
  loadWhatsNew();
  // 처음 설정·설정 창이 닫히길 기다렸다가 띄움 + 저장 실패 다시 시도
  setInterval(() => {
    saveWhatsNewSeen();
    if (!whatsNew.info) loadWhatsNew();
    else tryOpenWhatsNew();
  }, 2000);
});
