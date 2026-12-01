// 게임 모드 버튼 (위쪽 줄 [PvE | PvP | 시즌], 사용자 2026-12-01: 눌러서 바꿈, 로그로 자동 고르지 않음)
// 모드마다: 캐릭터·상인 레벨, 끝낸 퀘스트(로그), dev 데이터(PvE = pve, PvP·시즌 = regular)가 따로 (서버 settings·tarkov_api)
// 바꾸면 홈 목록을 새 모드로 다시 받고, 조립 화면이면 지금 조립은 그대로 둔 채 구하는 법만 새로
// state·api·el (home.js), builderRefresh (builder.js) 를 같이 씀

const MODE_NAMES = { pve: "modes.pve", pvp: "modes.pvp", season: "modes.season" }; // 사전 이름표 (검사가 찾을 수 있게 통째로)
let modeSwitching = false;

function renderModeSwitch() {
  const mode = (state.data && state.data.settings.mode) || state.mode || "pve";
  for (const b of document.querySelectorAll(".mode-btn")) {
    const on = b.dataset.mode === mode;
    b.classList.toggle("on", on);
    b.setAttribute("aria-checked", String(on));
    b.disabled = modeSwitching;
  }
}

async function switchMode(mode) {
  const now = (state.data && state.data.settings.mode) || state.mode;
  if (modeSwitching || mode === now || !MODE_NAMES[mode]) return;
  modeSwitching = true;
  state.mode = mode;
  hideRoutePop();
  renderModeSwitch();
  $("dataMsg").textContent = t("modes.switching", { mode: t(MODE_NAMES[mode]) });
  try {
    await saveQueue; // 고치던 레벨·즐겨찾기 저장이 먼저 끝나게 (그 모드 칸에 들어가도록, 검수 12)
    await api("/api/mode", { mode });
    // 새 모드 데이터를 처음 받는 중이면 목록 요청이 받기가 끝날 때까지 기다림 (화면에는 '불러오는 중')
    state.data = null;
    $("grid").replaceChildren(el("p", "note", t("common.loading")));
    await loadHome();
    await reloadBuilderForMode();
    if ($("settings").open) renderSettings();
  } catch (error) {
    $("dataMsg").textContent = error.message;
    $("dataMsg").className = "warn";
    await loadHome();
    await reloadBuilderForMode();
  } finally {
    modeSwitching = false;
    renderModeSwitch();
  }
}

// 조립 화면을 새 모드로: 이미 열린 총은 조립을 그대로 두고 정보만 새로 받음.
// 아직 여는 중이었으면 그 (옛 모드) 응답은 버리고 새로 엶. 새 모드 정보를 못 받으면 옛 모드 정보를 지우고 안내만 (검수 12)
async function reloadBuilderForMode() {
  if ($("build").hidden || !builder.gunId) return;
  if (builder.data) {
    await builderRefresh({ dropOnError: true });
  } else {
    const gunId = builder.gunId;
    builder.gunId = null; // openBuilder 가 '이미 열림'으로 건너뛰지 않게
    await openBuilder(gunId);
  }
}

for (const b of document.querySelectorAll(".mode-btn")) b.onclick = () => switchMode(b.dataset.mode);
