// 새 버전 안내 + 자동 업데이트 (서버 app/updater.py, RaidBriefer update.js 를 ModBench 에 맞게 줄임)
// - 켤 때 서버가 깃허브에 최신 버전을 물어봄 → 화면은 /api/data (5초마다) 에 같이 온 update 를 봄
// - 새 버전이면 위쪽 줄 아래에 띠 + 톱니바퀴에 빨간 점. [나중에]를 누르면 그 버전은 띠를 다시 안 띄움 (이 PC 에 기억)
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

// 위쪽 줄 아래 띠: 새 버전 / 받는 중 / 바꾸는 중 / 실패
function drawUpdateBanner() {
  const s = upd.info;
  const banner = $("updateBanner");
  const parts = [];
  if (s && busy(s)) {
    parts.push(el("span", "", t(s.status === "installing" ? "update.installing" : "update.downloading")));
  } else if (s && s.status === "failed") {
    parts.push(el("span", "", t("update.failed")));
    if (s.retry) parts.push(updateButton(t("update.retry"), startUpdate, "primary"));
    parts.push(updateLink(t("update.page"), s.page));
  } else if (s && s.available && laterVersion() !== s.latest) {
    parts.push(el("span", "", t("update.available", { latest: s.latest, current: s.current })));
    parts.push(s.can_apply ? updateButton(t("update.apply"), startUpdate, "primary") : updateLink(t("update.download"), s.page, "primary"));
    parts.push(updateLink(t("update.notes"), s.page));
    parts.push(updateButton(t("update.later"), () => {
      upd.later = s.latest;
      try { localStorage.setItem(UPDATE_LATER_KEY, s.latest); } catch (e) { /* 기억 못 해도 이번 실행 동안은 숨김 */ }
      drawUpdateBanner();
      drawUpdateDot();
    }));
  }
  banner.replaceChildren(...parts);
  banner.hidden = !parts.length;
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
