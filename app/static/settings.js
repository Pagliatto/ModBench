// 설정 창 (RaidBriefer 설정 방식): 위쪽 줄 톱니바퀴 또는 '내 진행' 요약 칩으로 열림
// 탭: 내 진행(캐릭터·상인 레벨, 끝낸 퀘스트·게임 폴더) / 일반(언어) / 정보·신고(버전, 문제 신고)
// 화면 글자는 모두 t("…") 사전으로. state·api·el 은 home.js 것을 씀

const REPO_URL = "https://github.com/QuinniLab/ModBench";
const RELEASES_URL = REPO_URL + "/releases";
const REOPEN_KEY = "modbench.settingsTab"; // 언어를 바꿔 화면을 다시 불러온 뒤 설정 창을 그 탭으로 다시 염

let settingsTab = "progress";
let aboutInfo = null; // /api/about (버전·언어·신고용 정보), 창을 열 때마다 새로 받음

function openSettings(tab) {
  if (tab) settingsTab = tab;
  hideRoutePop();
  toggleAlerts(false); // 알림함이 펼쳐져 있으면 닫음
  renderSettings();
  const dialog = $("settings");
  if (!dialog.open) dialog.showModal();
  api("/api/about").then((info) => {
    aboutInfo = info;
    if (dialog.open && settingsTab !== "progress") renderSettings();
  }).catch(() => {});
}

function renderSettings() {
  for (const tab of document.querySelectorAll(".set-tab")) {
    const on = tab.dataset.tab === settingsTab;
    tab.classList.toggle("on", on);
    tab.setAttribute("aria-selected", String(on));
  }
  for (const page of document.querySelectorAll(".set-page")) page.hidden = page.dataset.tab !== settingsTab;
  if (settingsTab === "progress") renderProgressTab();
  else if (settingsTab === "general") renderGeneralTab();
  else renderAboutTab();
}

// 구간 하나: 제목 + 설명 (+ 내용은 부르는 쪽이 붙임)
function setSection(title, help) {
  const box = el("section", "set-item");
  box.append(el("h3", "", title));
  if (help) box.append(el("p", "set-help", help));
  return box;
}

// ---------- 위쪽 줄 요약 칩 ----------

// "Lv.27" 만 (사용자 2026-12-01: 퀘스트 수는 숨김, 설정 '내 진행' 탭에서 봄). 누르면 그 탭.
// 게임 로그를 못 읽으면 칩만 붉게 + 마우스를 올리면 이유
function renderProgressChip() {
  const chip = $("progressChip");
  if (!state.data) { chip.hidden = true; return; }
  const q = state.data.data.quests || {};
  const bad = q.state === "noFolder" || q.state === "error";
  chip.textContent = t("settings.chip", { level: state.data.settings.playerLevel });
  chip.title = bad ? t("settings.chipNoLog") : t("settings.chipHint");
  chip.className = "progress-chip bar-ctl" + (bad ? " warn" : "");
  chip.hidden = false;
}

// ---------- 탭 1: 내 진행 ----------

function renderProgressTab() {
  const page = $("setProgress");
  if (!state.data) { page.replaceChildren(el("p", "note", t("common.loading"))); return; }
  const s = state.data.settings;

  const levels = setSection(t("levels.title"), t("levels.note"));
  levels.append(levelGrid());

  const quests = setSection(t("quests.title"), t("quests.hint"));
  quests.append(el("p", "q-state", ""), gameDirSection());
  page.replaceChildren(levels, quests);
  renderQuestState();
}

// 캐릭터·상인 레벨 칸 (설정 '내 진행' 탭과 처음 설정 창이 같이 씀). 바꾸면 바로 저장
function levelGrid() {
  const s = state.data.settings;
  const grid = el("div", "lv-grid");
  const player = el("input");
  player.type = "number";
  player.min = 1;
  player.max = state.data.maxPlayerLevel;
  player.value = s.playerLevel;
  player.onchange = () => {
    const value = Math.round(Number(player.value));
    if (!(value >= 1 && value <= state.data.maxPlayerLevel)) { player.value = s.playerLevel; return; }
    saveLevels({ playerLevel: value });
  };
  grid.append(levelRow(t("top.playerLevel"), player, "player"));
  // 상인 줄 위 제목: 무엇을 고르는지 알게 (사용자 2026-12-02: 처음 설정에서 '상인 우호도'라는 표시가 없어 헷갈림)
  const head = el("div", "lv-head");
  head.append(el("b", "", t("levels.tradersHead")), el("span", "", t("levels.tradersHelp")));
  grid.append(head);
  // 상인 칸은 위에서 아래로 (사용자 2026-12-02: 게임 아이콘 순서를 세로로 읽게). 왼쪽 열부터 반씩
  const traders = el("div", "lv-traders");
  traders.style.gridTemplateRows = `repeat(${Math.max(1, Math.ceil(state.data.traders.length / 2))}, auto)`;
  for (const trader of state.data.traders) {
    const select = el("select");
    for (let lv = 1; lv <= trader.maxLevel; lv++) {
      const opt = el("option", "", String(lv));
      opt.value = lv;
      const need = trader.playerLevels[String(lv)];
      if (lv > 1 && need) opt.textContent = t("levels.option", { level: lv, player: need });
      select.append(opt);
    }
    select.value = s.traders[trader.id] || 1;
    select.onchange = () => saveLevels({ traders: { [trader.id]: Number(select.value) } });
    traders.append(levelRow(trader.name, select));
  }
  grid.append(traders);
  return grid;
}

// ---------- 처음 설정 (사용자 2026-12-01: RaidBriefer 처럼, 캐릭터·상인 레벨만) ----------
// 그 모드를 처음 쓸 때 한 번 (PvE 처음 켤 때, PvP·시즌으로 처음 바꿀 때). [시작하기]나 닫기로 끝냄 → 다시 안 뜸

const setupAsked = new Set(); // 이번 실행에서 이미 띄운 모드들 (끝내기 저장이 실패해도 다시 뜨지 않게)

function maybeOpenSetup() {
  if (!state.data || $("setupDialog").open) return;
  const mode = state.data.settings.mode;
  if ((state.data.settings.setupModes || []).includes(mode) || setupAsked.has(mode)) return;
  setupAsked.add(mode);
  renderSetup();
  hideRoutePop();
  $("setupDialog").showModal();
}

function renderSetup() {
  const mode = state.data.settings.mode;
  const names = { pve: "modes.pve", pvp: "modes.pvp", season: "modes.season" };
  const body = $("setupBody");
  body.replaceChildren(
    el("p", "set-help", t("setup.help", { mode: t(names[mode] || "modes.pve") })),
    levelGrid(),
    el("p", "set-help", t("setup.later")),
  );
}

async function finishSetup() {
  const mode = state.data && state.data.settings.mode;
  $("setupDialog").close();
  if (!mode) return;
  try {
    const s = await api("/api/settings", { setupDone: mode });
    if (state.data) state.data.settings.setupModes = s.setupModes;
  } catch (error) {
    showSaveError(error.message);
  }
}

function levelRow(label, control, cls) {
  const line = el("label", "lv-row" + (cls ? " " + cls : ""));
  line.append(el("span", "", label), control);
  return line;
}

// 저장 실패 안내를 열린 설정 창 위쪽에 (창이 아래 데이터 줄을 가리므로). 탭을 다시 그리면 사라짐
function showSettingsError(message) {
  if (!$("settings").open) return;
  const page = document.querySelector(".set-page:not([hidden])");
  if (!page) return;
  page.querySelector(".set-error")?.remove();
  page.prepend(el("p", "set-result bad set-error", message));
}

// 홈 데이터가 막 준비됐을 때: 설정 창이 '불러오는 중'으로 열려 있었으면 내용을 그림
// (이미 그려져 있으면 다시 그리지 않음: 게임 폴더 칸에 치던 글자가 지워지지 않게)
function settingsDataReady() {
  if ($("settings").open && settingsTab === "progress" && !document.querySelector("#setProgress .lv-grid")) renderProgressTab();
}

// 끝낸 퀘스트 상태 한 줄 (로그를 다시 읽으면 home.js showQuests 가 부름)
function renderQuestState() {
  const line = document.querySelector("#setProgress .q-state");
  const q = state.data && state.data.data.quests;
  if (!line || !q) return;
  const key = { ok: "quests.done", reading: "quests.reading", idle: "quests.reading", noFolder: "quests.noFolder", error: "quests.error" }[q.state] || "quests.error";
  line.textContent = t(key, { n: q.done });
  line.className = "q-state " + (q.state === "ok" ? "ok" : q.state === "noFolder" || q.state === "error" ? "warn" : "");
}

function saveLevels(changes) {
  // 저장 → 살 수 있나 다시 계산 (서버가 계산). 끝나면 열려 있는 설정 창도 저장된 값으로 다시 그림.
  // 고친 순간의 모드를 같이 보냄: 그 사이 모드가 바뀌었으면 서버가 거절 (다른 모드 칸에 저장되지 않게)
  const mode = state.data && state.data.settings.mode;
  queueSave(async () => {
    try {
      await api("/api/settings", mode ? { ...changes, mode } : changes);
      await loadHome();
      if (!$("build").hidden) await builderRefresh(); // 조립 화면이면 부품의 구하는 법도 다시
    } finally {
      if ($("settings").open && settingsTab === "progress") renderProgressTab();
      if ($("setupDialog").open) renderSetup();
    }
  });
}

function gameDirSection() {
  const box = el("div", "gd");
  box.append(el("b", "", t("quests.folderTitle")));
  const input = el("input");
  input.type = "text";
  input.spellcheck = false;
  input.value = state.data.gameDir || "";
  input.placeholder = t("quests.folderPlaceholder");
  const msg = el("p", "set-result", t("quests.folderNote"));
  const save = el("button", "btn", t("quests.save"));
  save.type = "button";
  const auto = el("button", "btn", t("quests.auto"));
  auto.type = "button";
  const send = async (path) => {
    try {
      const res = await api("/api/game-dir", { path });
      state.data.gameDir = res.gameDir;
      input.value = res.gameDir;
      showQuests(res.quests);
      msg.textContent = t("quests.saved");
      msg.className = "set-result ok";
    } catch (error) {
      msg.textContent = error.message;
      msg.className = "set-result bad";
    }
  };
  save.onclick = () => send(input.value);
  auto.onclick = () => send("");
  const buttons = el("div", "set-actions");
  buttons.append(auto, save);
  box.append(input, buttons, msg);
  return box;
}

// ---------- 탭 2: 일반 ----------

function renderGeneralTab() {
  const page = $("setGeneral");
  const lang = setSection(t("settings.langTitle"), t("settings.langHelp"));
  if (!aboutInfo) {
    lang.append(el("p", "note", t("common.loading")));
    page.replaceChildren(lang);
    return;
  }
  const picks = el("div", "set-picks");
  const names = Object.fromEntries(aboutInfo.langs);
  const choices = [["", t("settings.langAuto", { lang: names[aboutInfo.systemLang] })], ...aboutInfo.langs];
  const msg = el("p", "set-result", "");
  for (const [code, label] of choices) {
    const pick = el("button", "chip" + (code === aboutInfo.chosenLang ? " on" : ""), label);
    pick.type = "button";
    pick.setAttribute("aria-pressed", String(code === aboutInfo.chosenLang));
    pick.onclick = async () => {
      if (code === aboutInfo.chosenLang) return;
      try {
        await api("/api/settings", { lang: code });
        sessionStorage.setItem(REOPEN_KEY, "general");
        // 화면 글자 사전이 바뀌므로 다시 불러옴. 주소에 시험용 ?lang= 이 있으면 그게 설정보다 앞서므로 떼고 엶
        if (location.search) location.replace(location.pathname + location.hash);
        else location.reload();
      } catch (error) {
        msg.textContent = error.message;
        msg.className = "set-result bad";
      }
    };
    picks.append(pick);
  }
  lang.append(picks, msg);
  page.replaceChildren(lang);
}

// ---------- 탭 3: 정보·신고 ----------

function renderAboutTab() {
  const page = $("setAbout");
  if (!aboutInfo) { page.replaceChildren(el("p", "note", t("common.loading"))); return; }

  const version = setSection(t("settings.versionTitle"), "");
  const line = el("p", "set-version", "v" + aboutInfo.version);
  if (aboutInfo.version.includes("-dev")) line.append(el("span", "dev", t("settings.devBuild")));
  // 버전 오른쪽 빈 곳에 퀴니 얼굴 64px + 'QuinniLab 캐릭터' (2026-12-05 회의)
  const quinni = el("figure", "q-about");
  const face = el("img");
  face.src = (window.QUINNI || {}).avatar || "";
  face.alt = "";
  face.draggable = false;
  face.onerror = () => quinni.remove();
  quinni.append(face, el("figcaption", "", t("quinni.about")));
  version.classList.add("q-about-sec");
  version.prepend(quinni);
  version.append(line, el("div", "update-box")); // [최신 버전 확인]·[배포 페이지] 한 줄 (update.js drawUpdateSettings)

  // 문제 신고: 알림함과 같은 버튼 (신고 내용·링크는 alerts.js)
  const report = setSection(t("settings.reportTitle"), t("settings.reportHelp"));
  const warn = el("p", "set-warn", t("alerts.noLogFiles"));
  const msg = el("p", "set-result", "");
  const copy = el("button", "btn", t("alerts.copy"));
  copy.type = "button";
  copy.onclick = () => copyReport(msg, "set-result ok", "set-result bad");
  const file = el("button", "btn", t("alerts.openFile"));
  file.type = "button";
  file.onclick = () => openReportFolder(msg, "set-result bad");
  const actions = el("div", "set-actions");
  actions.append(linkButton(REPORT_DISCORD, t("alerts.discord"), "btn primary"), linkButton(REPORT_GITHUB, t("alerts.github")), copy, file);
  report.append(warn, actions, msg);
  // 업데이트 기록: 버전마다 바뀐 점 (update.js drawUpdateHistory, data/release_notes.json)
  const history = setSection(t("whatsNew.historyTitle"), t("whatsNew.historyHelp"));
  history.append(el("div", "update-history"));
  page.replaceChildren(version, report, history); // 기록은 길어질 수 있어 맨 아래 (신고 버튼이 밀려나지 않게)
  drawUpdateSettings(); // 새 버전·[최신 버전 확인] (update.js)
  drawUpdateHistory();
}

// ---------- 시작 ----------

$("settingsBtn").onclick = () => openSettings();
$("setupStart").onclick = finishSetup;
$("setupDialog").addEventListener("cancel", () => finishSetup()); // Esc 로 닫아도 끝낸 것으로
$("progressChip").onclick = () => openSettings("progress");
$("setClose").onclick = () => $("settings").close();
for (const tab of document.querySelectorAll(".set-tab")) {
  tab.onclick = () => { settingsTab = tab.dataset.tab; renderSettings(); };
}
// 창 바깥(어두운 곳)을 누르면 닫힘. 창 안을 누르고 끌다가 바깥에서 놓은 건 닫지 않음
let pressedOutside = false;
$("settings").addEventListener("mousedown", (e) => { pressedOutside = e.target === $("settings"); });
$("settings").addEventListener("click", (e) => { if (pressedOutside && e.target === $("settings")) $("settings").close(); });
{
  const reopen = sessionStorage.getItem(REOPEN_KEY);
  if (reopen) {
    sessionStorage.removeItem(REOPEN_KEY);
    openSettings(reopen);
  }
}
