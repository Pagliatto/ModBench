// 설정 창 (RaidBriefer 설정 방식): 위쪽 줄 톱니바퀴 또는 '내 진행' 요약 칩으로 열림
// 탭: 내 진행(캐릭터·상인 레벨, 끝낸 퀘스트·게임 폴더) / 일반(언어) / 정보·신고(버전, 문제 신고)
// 화면 글자는 모두 t("…") 사전으로. state·api·el 은 home.js 것을 씀

const REPO_URL = "https://github.com/Pagliatto/ModBench";
const REPORT_URL = REPO_URL + "/issues/new";
const RELEASES_URL = REPO_URL + "/releases";
const REOPEN_KEY = "modbench.settingsTab"; // 언어를 바꿔 화면을 다시 불러온 뒤 설정 창을 그 탭으로 다시 염

let settingsTab = "progress";
let aboutInfo = null; // /api/about (버전·언어·신고용 정보), 창을 열 때마다 새로 받음

function openSettings(tab) {
  if (tab) settingsTab = tab;
  hideRoutePop();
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

// "캐릭터 27 · 퀘스트 116" (로그를 못 읽으면 붉은 칩). 누르면 설정 '내 진행' 탭
function renderProgressChip() {
  const chip = $("progressChip");
  if (!state.data) { chip.hidden = true; return; }
  const q = state.data.data.quests || {};
  const bad = q.state === "noFolder" || q.state === "error";
  const key = q.state === "ok" ? "settings.chip" : bad ? "settings.chipNoLog" : "settings.chipReading";
  chip.textContent = t(key, { level: state.data.settings.playerLevel, n: q.done });
  chip.className = "progress-chip bar-ctl" + (bad ? " warn" : "");
  chip.hidden = false;
}

// ---------- 탭 1: 내 진행 ----------

function renderProgressTab() {
  const page = $("setProgress");
  if (!state.data) { page.replaceChildren(el("p", "note", t("common.loading"))); return; }
  const s = state.data.settings;

  const levels = setSection(t("levels.title"), t("levels.note"));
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
    grid.append(levelRow(trader.name, select));
  }
  levels.append(grid);

  const quests = setSection(t("quests.title"), t("quests.hint"));
  quests.append(el("p", "q-state", ""), gameDirSection());
  page.replaceChildren(levels, quests);
  renderQuestState();
}

function levelRow(label, control, cls) {
  const line = el("label", "lv-row" + (cls ? " " + cls : ""));
  line.append(el("span", "", label), control);
  return line;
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
  // 저장 → 살 수 있나 다시 계산 (서버가 계산). 끝나면 열려 있는 설정 창도 저장된 값으로 다시 그림
  queueSave(async () => {
    try {
      await api("/api/settings", changes);
      await loadHome();
      if (!$("build").hidden) await builderRefresh(); // 조립 화면이면 부품의 구하는 법도 다시
    } finally {
      if ($("settings").open && settingsTab === "progress") renderProgressTab();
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
  version.append(line, linkButton(RELEASES_URL, t("settings.releases")));

  const report = setSection(t("settings.reportTitle"), t("settings.reportHelp"));
  const warn = el("p", "set-warn", t("settings.noLogFiles"));
  const msg = el("p", "set-result", "");
  const copy = el("button", "btn", t("settings.copy"));
  copy.type = "button";
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(reportText());
      msg.textContent = t("settings.copied");
      msg.className = "set-result ok";
    } catch (error) {
      msg.textContent = t("settings.copyFailed");
      msg.className = "set-result bad";
    }
  };
  const actions = el("div", "set-actions");
  actions.append(copy, linkButton(REPORT_URL, t("settings.reportOpen")));
  report.append(warn, actions, msg);
  page.replaceChildren(version, report);
}

// 바깥 링크: 프로그램 창에서는 target=_blank 링크가 기본 브라우저로 열림 (pywebview)
function linkButton(url, label) {
  const link = el("a", "btn", label);
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener";
  return link;
}

// 신고 내용: 버전·Windows·언어·데이터 확인 시각·로그 상태만 (경로·이름 같은 개인 정보 없음)
function reportText() {
  const when = aboutInfo.dataChecked ? new Date(aboutInfo.dataChecked * 1000).toISOString().slice(0, 16).replace("T", " ") + " UTC" : "-";
  return t("settings.reportTemplate", {
    version: aboutInfo.version, windows: aboutInfo.windows, lang: window.LANG, data: when, quests: aboutInfo.quests,
  });
}

// ---------- 시작 ----------

$("settingsBtn").onclick = () => openSettings();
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
