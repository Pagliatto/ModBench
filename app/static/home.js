// 홈 화면: 총 고르기 (종류·검색·정렬·거르기), 내 레벨 창, 최근 본 총, 아래 데이터 줄
// 화면 글자는 모두 t("…") 사전으로. 아이템·상인·퀘스트 이름은 서버가 dev 이름 그대로 보내 줌

const $ = (id) => document.getElementById(id);
const BUY_ORDER = { trader: 0, flea: 1, barter: 2, locked: 3, other: 4, none: 5 };
const MAX_BADGES = 3; // 카드에 보이는 구하는 법 배지 수 (나머지는 "+N" 에 마우스)
const NOW_STATES = ["trader", "flea", "barter"]; // 지금 구할 수 있는 상태 (구매 가능만 거르기)

const state = {
  data: null,        // /api/home 응답
  type: "all",       // 고른 종류
  search: "",
  sort: "buy",
  onlyBuyable: false,
  revision: null,    // 데이터 번호 (바뀌면 목록 다시 받기)
};

// ---------- 서버 ----------

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const res = await fetch(path + (path.includes("?") ? "&" : "?") + "lang=" + encodeURIComponent(window.LANG), options);
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(json.error || t("common.unknownError")), { json, fromServer: true }); // fromServer: 서버가 이미 기록함 (errors.js)
  return json;
}

async function loadHome() {
  try {
    state.data = await api("/api/home");
    state.revision = state.data.data.revision;
    state.questRev = state.data.data.quests.rev;
    showQuests(state.data.data.quests);
    showData(state.data.data);
    renderAll();
    settingsDataReady();
    maybeOpenSetup(); // 이 모드를 처음 쓰면 캐릭터·상인 레벨 물어보기 (settings.js)
  } catch (error) {
    hideRoutePop();
    state.data = null;
    renderProgressChip();
    $("grid").replaceChildren(quinniSay("error", error.message, "error"));
    if (error.json && error.json.data) showData(error.json.data);
  }
}

// ---------- 작은 도우미 ----------

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

// 구하는 법 이름 사전: 조립 화면이 열려 있으면 그 총의 데이터, 아니면 홈 데이터
// 빈 화면·오류 안내: 퀴니 전신 + 말풍선 (2026-12-05 회의). 말풍선 글은 원래 안내 문장 그대로 (사전)
// 그림을 못 불러와도 글은 그대로 보임 (그림만 숨김)
function quinniSay(kind, text, mood = "") {
  const box = el("div", "q-say" + (mood ? " " + mood : ""));
  const img = el("img", "q-body");
  img.src = (window.QUINNI || {})[kind] || "";
  img.alt = "";
  img.title = t("quinni.name");
  img.draggable = false;
  img.onerror = () => img.remove();
  const bubble = el("p", "q-bubble", text);
  bubble.setAttribute("role", mood === "error" ? "alert" : "status");
  box.append(img, bubble);
  return box;
}

function routeCtx() {
  return (typeof builder !== "undefined" && builder.data && !$("build").hidden) ? builder.data : state.data;
}

function traderName(id) {
  return routeCtx().names.traders[id] || id;
}

function itemName(id) {
  return routeCtx().names.items[id] || id;
}

function questName(id) {
  return routeCtx().names.quests[id] || id;
}

// 구하는 법 하나 → 배지 글자·색·팝업 내용 (색: 초록 상인 / 노랑 플리마켓 / 파랑 교환 / 빨강 조건 필요 / 회색 제작·퀘스트·인레이드)
function describeRoute(r) {
  const d = { gets: r.item ? itemName(r.item) : null, cost: (r.cost || []).map((c) => ({ name: itemName(c.item), count: Math.round(c.count * 100) / 100 })), notes: [] };
  const trader = traderName(r.trader);
  if (r.kind === "trader") {
    d.cls = r.ready ? "b-t" : "b-x";
    d.text = t(r.ready ? "buy.trader" : "buy.needTrader", { trader, level: r.level });
  } else if (r.kind === "barter") {
    d.cls = r.ready ? "b-b" : "b-x";
    d.text = t(r.ready ? "buy.barter" : "buy.needBarter", { trader, level: r.level });
  } else if (r.kind === "flea") {
    d.cls = r.ready ? "b-f" : "b-x";
    d.text = r.ready ? t("buy.flea") : t("buy.fleaLevel", { level: r.level });
  } else if (r.kind === "craft") {
    d.cls = "b-n";
    d.text = t("buy.craft", { station: routeCtx().names.stations[r.station] || r.station, level: r.level });
  } else if (r.kind === "quest") {
    d.cls = "b-n";
    d.text = t("buy.questReward", { quest: questName(r.task) });
    if (r.trader) d.notes.push(t("buy.questTrader", { trader }));
  } else {
    d.cls = "b-n";
    const raid = routeCtx().names.raid;
    d.text = t("buy.raid", { where: (r.who ? raid[r.who] || r.who : raid[r.map + " Name"] || r.map) });
    d.notes.push(t("buy.wikiSource"));
  }
  if (r.quest) d.text += " · " + t("buy.needQuest", { quest: questName(r.quest) });
  return d;
}

// 카드 아래 구하는 법 배지: 앞에서 MAX_BADGES 개 + 나머지는 "+N". 배지 줄에 마우스를 올리면 팝업 카드로 전부
function routeBadges(gun) {
  const box = el("div", "badges");
  const list = el("div", "badge-list"); // 배지는 이 안에서 줄바꿈, ⓘ 는 오른쪽 끝 첫 줄에 고정
  const routes = gun.routes;
  if (!routes.length) {
    list.append(el("span", "badge b-x", t(routeCtx().bartersMissing ? "buy.noSale" : "buy.cannot")));
  } else {
    const shown = routes.length > MAX_BADGES ? routes.slice(0, MAX_BADGES - 1) : routes;
    for (const r of shown) {
      const d = describeRoute(r);
      list.append(el("span", "badge " + d.cls, d.text));
    }
    if (routes.length > shown.length) list.append(el("span", "badge b-more", t("buy.more", { n: routes.length - shown.length })));
  }
  // 홈 카드: 누르면 팝업 (마우스만 올려도 뜨면 카드가 촘촘해서 너무 자주 뜸 — 사용자 2026-12-01)
  box.classList.add("clickable");
  box.append(list, infoIcon());
  box.tabIndex = 0;
  box.setAttribute("role", "button");
  box.title = t("buy.showRoutes");
  const toggle = (e) => {
    e.stopPropagation(); // 카드(총 열기)로 넘어가지 않게
    if (routePopOwner === box && !routePop.hidden) hideRoutePop();
    else showRoutePop(gun, box, true);
  };
  box.onclick = toggle;
  box.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(e); } };
  return box;
}

// 누르면 더 볼 수 있다는 표시: 테두리 없는 회색 ⓘ 그림 (글자 ⓘ 는 글꼴마다 위아래가 달라 그림으로)
function infoIcon() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("info-icon");
  const circle = document.createElementNS(ns, "circle");
  circle.setAttribute("cx", "8"); circle.setAttribute("cy", "8"); circle.setAttribute("r", "6.6");
  circle.setAttribute("fill", "none"); circle.setAttribute("stroke", "currentColor"); circle.setAttribute("stroke-width", "1.5");
  const stem = document.createElementNS(ns, "path");
  stem.setAttribute("d", "M8 7.2v4.3"); stem.setAttribute("stroke", "currentColor");
  stem.setAttribute("stroke-width", "1.7"); stem.setAttribute("stroke-linecap", "round");
  const dot = document.createElementNS(ns, "circle");
  dot.setAttribute("cx", "8"); dot.setAttribute("cy", "4.9"); dot.setAttribute("r", "1"); dot.setAttribute("fill", "currentColor");
  svg.append(circle, stem, dot);
  return svg;
}

// ---------- 구하는 법 팝업 카드 ----------

const routePop = el("div", "route-pop");
routePop.hidden = true;
document.body.append(routePop);
// 배지에서 팝업으로 마우스를 옮기는 동안은 닫지 않음 (긴 목록은 팝업 안에서 스크롤)
let routePopTimer = null;
routePop.onmouseenter = () => clearTimeout(routePopTimer);
routePop.onmouseleave = () => { if (!routePopSticky) hideRoutePopSoon(); };
let routePopSticky = false; // 눌러서 연 팝업은 마우스를 떼도 그대로 (다시 누르기·바깥 누르기·Esc·스크롤로 닫힘)
let routePopOwner = null;
routePop.onclick = (e) => e.stopPropagation();

function popSection(title, routes, kind) {
  const sec = el("section", "rp-sec " + kind); // now / locked / other → 머리줄 색
  sec.append(el("h4", "", title));
  for (const r of routes) {
    const d = describeRoute(r);
    const row = el("div", "rp-row");
    row.append(el("span", "badge " + d.cls, d.text));
    if (d.gets) row.append(popLine(t("buy.getsLabel"), [d.gets]));
    if (d.cost.length) row.append(popLine(t("buy.costLabel"), d.cost.map((c) => `${c.name} ×${c.count}`)));
    for (const n of d.notes) row.append(el("div", "rp-note", n));
    sec.append(row);
  }
  return sec;
}

function popLine(label, values) {
  const line = el("div", "rp-line");
  const list = el("ul");
  for (const v of values) list.append(el("li", "", v));
  line.append(el("span", "rp-label", label), list);
  return line;
}

function showRoutePop(gun, anchor, sticky = false) {
  routePopSticky = sticky;
  routePopOwner = anchor;
  clearTimeout(routePopTimer);
  routePop.scrollTop = 0;
  const groups = [
    ["buy.groupNow", gun.routes.filter((r) => r.ready === true), "now"],
    ["buy.groupLocked", gun.routes.filter((r) => r.ready === false), "locked"],
    ["buy.groupOther", gun.routes.filter((r) => r.ready == null), "other"],
  ].filter(([, list]) => list.length);
  routePop.replaceChildren(el("div", "rp-title", gun.name));
  if (!groups.length) {
    routePop.append(el("p", "rp-note", t(routeCtx().bartersMissing ? "buy.barterUnknown" : "buy.cannotHint")));
  }
  for (const [key, list, kind] of groups) routePop.append(popSection(t(key), list, kind));
  routePop.hidden = false;
  // 배지 줄 바로 아래에, 화면 밖으로 나가면 위로·안쪽으로
  const a = anchor.getBoundingClientRect();
  const p = routePop.getBoundingClientRect();
  const gap = 6;
  let top = a.bottom + gap;
  if (top + p.height > innerHeight - 8) top = Math.max(8, a.top - gap - p.height);
  const left = Math.min(Math.max(8, a.left), innerWidth - p.width - 8);
  routePop.style.top = `${Math.round(top)}px`;
  routePop.style.left = `${Math.round(left)}px`;
}

function hideRoutePop() {
  routePopSticky = false;
  routePopOwner = null;
  clearTimeout(routePopTimer);
  routePop.hidden = true;
}

function hideRoutePopSoon() {
  if (routePopSticky) return;
  clearTimeout(routePopTimer);
  routePopTimer = setTimeout(hideRoutePop, 200);
}

function gunImage(gun, cls) {
  const box = el("div", cls);
  if (gun.image) {
    const img = el("img");
    img.alt = "";
    img.loading = "lazy";
    img.src = gun.image;
    img.onerror = () => img.remove(); // 인터넷이 없으면 사진 자리만 남김
    box.append(img);
  }
  return box;
}

// ---------- 그리기 ----------

function renderAll() {
  renderModeSwitch();
  renderProgressChip();
  renderBuilds();
  renderRecent();
  renderTypes();
  renderGrid();
}

function renderRecent() {
  const box = $("recent");
  const guns = state.data.settings.recent
    .map((id) => state.data.guns.find((g) => g.id === id))
    .filter(Boolean);
  box.replaceChildren(el("b", "", t("home.recent")));
  if (!guns.length) {
    box.append(el("span", "note", t("home.recentEmpty")));
    return;
  }
  for (const gun of guns) {
    const chip = el("button", "chip", gun.shortName || gun.name);
    chip.type = "button";
    chip.title = gun.name;
    chip.onclick = () => openGun(gun.id);
    box.append(chip);
  }
}

function renderTypes() {
  const box = $("types");
  const all = { id: "all", name: t("home.all"), count: state.data.guns.length };
  const fav = { id: "fav", name: t("home.favorites"), count: favoriteSet().size, cls: " fav", star: true };
  box.replaceChildren(...[all, fav, ...state.data.types].map((type) => {
    const chip = el("button", "chip" + (type.cls || "") + (state.type === type.id ? " on" : ""), `${type.name} ${type.count}`);
    if (type.star) chip.prepend(starIcon(true));
    chip.type = "button";
    chip.onclick = () => { state.type = type.id; renderTypes(); renderGrid(); };
    return chip;
  }));
}

// 즐겨찾기한 총 중 지금 목록에 있는 것 (데이터에서 사라진 총은 세지 않음)
function favoriteSet() {
  const ids = new Set(state.data.guns.map((g) => g.id));
  return new Set(state.data.settings.favorites.filter((id) => ids.has(id)));
}

function visibleGuns() {
  const words = state.search.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const favorites = favoriteSet();
  const list = state.data.guns.filter((gun) => {
    if (state.type === "fav" ? !favorites.has(gun.id) : state.type !== "all" && gun.type !== state.type) return false;
    if (state.onlyBuyable && !NOW_STATES.includes(gun.buy)) return false;
    const hay = `${gun.name} ${gun.nameEn} ${gun.shortName}`.toLowerCase();
    return words.every((w) => hay.includes(w));
  });
  const byName = (a, b) => a.name.localeCompare(b.name, window.LANG);
  const num = (v, missing) => (typeof v === "number" ? v : missing);
  const sorters = {
    buy: (a, b) => BUY_ORDER[a.buy] - BUY_ORDER[b.buy] || byName(a, b),
    name: byName,
    // Desc = 큰 값부터, Asc = 작은 값부터. 값이 없는 총은 어느 쪽이든 맨 뒤
    ergoDesc: (a, b) => num(b.ergo, -1e9) - num(a.ergo, -1e9) || byName(a, b),
    ergoAsc: (a, b) => num(a.ergo, 1e9) - num(b.ergo, 1e9) || byName(a, b),
    recoilAsc: (a, b) => num(a.recoilV, 1e9) - num(b.recoilV, 1e9) || byName(a, b),
    recoilDesc: (a, b) => num(b.recoilV, -1e9) - num(a.recoilV, -1e9) || byName(a, b),
  };
  return list.sort(sorters[state.sort]);
}

function renderGrid() {
  hideRoutePop(); // 목록을 새로 그리면 옛 카드의 팝업은 닫음
  const guns = visibleGuns();
  $("count").textContent = t("home.count", { n: guns.length });
  if (!guns.length) {
    const empty = state.type === "fav" && !favoriteSet().size ? "home.favEmpty" : "home.empty";
    $("grid").replaceChildren(quinniSay("empty", t(empty)));
    return;
  }
  const favorites = favoriteSet();
  $("grid").replaceChildren(...guns.map((gun) => {
    // 카드 안에 별 버튼이 있어서 카드 자체는 button 대신 누를 수 있는 div (버튼 안에 버튼은 안 됨)
    const card = el("div", "gun");
    card.tabIndex = 0;
    card.setAttribute("role", "button");
    card.title = gun.name;
    card.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openGun(gun.id); } };
    const stats = el("div", "stats", t("home.stats", {
      ergo: gun.ergo ?? "-", recoilV: gun.recoilV ?? "-", recoilH: gun.recoilH ?? "-",
    }));
    card.append(gunImage(gun, "pic"), starButton(gun, favorites.has(gun.id)), el("div", "name", gun.name), stats, routeBadges(gun));
    card.onclick = () => openGun(gun.id);
    return card;
  }));
}

// 카드 오른쪽 위 별: 노란 별 = 즐겨찾기, 빈 별 = 아님
function starButton(gun, on) {
  const star = el("button", "star" + (on ? " on" : ""));
  star.append(starIcon(on));
  star.type = "button";
  star.title = t(on ? "home.favRemove" : "home.favAdd");
  star.setAttribute("aria-label", star.title);
  star.setAttribute("aria-pressed", String(on));
  star.onclick = (e) => { e.stopPropagation(); toggleFavorite(gun.id, !on); };
  star.onkeydown = (e) => e.stopPropagation(); // 별에서 Enter 를 눌러도 총이 열리지 않게
  return star;
}

// 별 모양 (글자 ★ 는 글꼴마다 위아래 위치가 달라서 그림으로 그려 정확히 가운데)
function starIcon(filled) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("star-icon");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", "M12 2.8l2.85 5.78 6.38.93-4.62 4.5 1.09 6.35L12 17.36l-5.7 3 1.09-6.35-4.62-4.5 6.38-.93z");
  path.setAttribute("fill", filled ? "currentColor" : "none");
  path.setAttribute("stroke", "currentColor");
  path.setAttribute("stroke-width", "1.8");
  path.setAttribute("stroke-linejoin", "round");
  svg.append(path);
  return svg;
}

// 설정 저장(레벨·즐겨찾기)은 한 줄로 세워 누른 순서대로 서버에 보냄 (응답 순서가 뒤바뀌어 옛 값으로 돌아가지 않게)
let saveQueue = Promise.resolve();
let pendingSaves = 0;
function queueSave(task) {
  pendingSaves++;
  saveQueue = saveQueue.then(task).catch(async (error) => {
    // 실패하면 서버에 실제로 저장된 값으로 화면을 다시 맞춤 (조립 화면이면 부품 즐겨찾기도).
    // 안내는 다시 맞춘 **뒤에** 적음 (먼저 적으면 loadHome 의 데이터 안내가 덮어씀)
    await loadHome();
    if (!$("build").hidden) await builderRefresh();
    showSaveError(error.message);
  }).finally(() => { pendingSaves--; });
  return saveQueue;
}

// 저장 실패 안내: 아래 데이터 줄 + (열려 있으면) 설정 창 안. 알림함 배지(SAVE-02)도 바로 다시 물음
function showSaveError(message) {
  $("dataMsg").textContent = message;
  $("dataMsg").className = "warn";
  showSettingsError(message);
  pollAlerts();
}

function toggleFavorite(id, on) {
  // 바로 바꿔 보여 주고(빠르게), 저장은 줄을 세움
  const now = state.data.settings.favorites;
  state.data.settings.favorites = on ? [...now.filter((g) => g !== id), id] : now.filter((g) => g !== id);
  renderTypes(); renderGrid();
  queueSave(async () => {
    const saved = await api("/api/favorite", { id, on });
    if (pendingSaves === 1) { // 마지막 저장일 때만 서버 값으로 맞춤 (중간 응답이 그 뒤 클릭을 덮지 않게)
      state.data.settings = saved;
      renderTypes(); renderGrid();
    }
  });
}

// ---------- 끝낸 퀘스트 (게임 로그) ----------

// 로그 상태가 바뀌면 위쪽 줄 요약 칩과 (열려 있으면) 설정 창 줄을 고침 (settings.js)
function showQuests(q) {
  if (!q) return;
  if (state.data) state.data.data.quests = q;
  renderProgressChip();
  renderQuestState();
}

// ---------- 총 열기 (조립 화면: builder.js) ----------

function openGun(id) {
  location.hash = "gun/" + id;
}

function route() {
  hideRoutePop();
  const match = /^#gun\/([\w-]+)$/.exec(location.hash);
  const gunId = match && match[1];
  $("home").hidden = Boolean(gunId);
  $("build").hidden = !gunId;
  if (gunId) {
    openBuilder(gunId);
    api("/api/recent", { id: gunId }).then((s) => { if (state.data) { state.data.settings = s; renderRecent(); } }).catch(() => {});
  } else {
    closeBuilder();
  }
}

// ---------- 아래 데이터 줄 ----------

function showData(data) {
  $("dataMsg").textContent = data.message;
  $("dataMsg").className = data.failed ? "warn" : "";
  $("refreshBtn").disabled = Boolean(data.updating);
}

async function pollData() {
  try {
    const data = await api("/api/data");
    showData(data);
    showQuests(data.quests);
    showUpdate(data.update); // 새 버전 안내 (update.js)
    // 받기가 끝났고 (목록이 아직 없거나 데이터 번호가 바뀌었으면) 목록 다시 받기.
    // 끝낸 퀘스트(로그)가 바뀌어도 '구하는 법'이 바뀌므로 다시 받음 (조립 화면이면 그 총도)
    // 데이터가 새로 받아져도(켜 둔 동안 한 시간마다 확인, 가격 등) 조립 화면의 부품 정보를 다시 받음 — 조립은 그대로
    const questChanged = state.data && data.quests && data.quests.rev !== state.questRev;
    const dataChanged = state.data && data.revision !== state.revision;
    if (!data.updating && (!state.data || dataChanged || questChanged)) {
      await loadHome();
      if ((questChanged || dataChanged) && !$("build").hidden && !modeSwitching) await builderRefresh();
    }
  } catch (error) {
    // 서버가 잠깐 대답 못 해도 다음에 다시
  }
}

async function refreshData() {
  $("refreshBtn").disabled = true;
  $("dataMsg").textContent = t("data.updating");
  try {
    showData(await api("/api/data/refresh", {}));
  } catch (error) {
    $("dataMsg").textContent = error.message;
  }
  await loadHome();
}

// ---------- 시작 ----------

// 검색어를 치면 종류 탭을 '전체'로 (사용자 결정: 다른 탭이 골라져 있어 '없어요'로 보이는 헷갈림 막기).
// 검색한 뒤에 탭을 직접 누르면 그 탭 안에서 찾음
$("search").oninput = (e) => {
  state.search = e.target.value;
  if (state.search.trim() && state.type !== "all") {
    state.type = "all";
    if (state.data) renderTypes();
  }
  if (state.data) renderGrid();
  if (!$("build").hidden) location.hash = "";
};
$("sort").onchange = (e) => { state.sort = e.target.value; if (state.data) renderGrid(); };
$("onlyBuyable").onchange = (e) => { state.onlyBuyable = e.target.checked; if (state.data) renderGrid(); };
document.addEventListener("click", (e) => {
  if (routePopSticky && !e.target.closest(".route-pop")) hideRoutePop(); // 눌러서 연 팝업은 바깥을 누르면 닫힘
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") hideRoutePop(); });
$("brand").onclick = (e) => { e.preventDefault(); location.hash = ""; };
$("refreshBtn").onclick = refreshData;
window.addEventListener("hashchange", route);
// 목록이 움직이면 팝업이 카드에서 떨어지므로 닫음 (팝업 안 스크롤은 제외)
window.addEventListener("scroll", (e) => { if (!routePop.contains(e.target)) hideRoutePop(); }, true);

// 시작은 화면 파일(settings.js 등 뒤에 읽히는 것)이 모두 읽힌 뒤에: 서버 답이 빠르면(오프라인 첫 실행 등)
// 아직 안 읽힌 파일의 함수(renderProgressChip 등)를 불러 오류가 났음 (2026-12-02 exe 시험 ERR-js-home-43)
document.addEventListener("DOMContentLoaded", () => {
  loadHome().then(route);
  setInterval(pollData, 5000); // 데이터가 뒤에서 새로 받아지면 목록을 다시 받음
});
