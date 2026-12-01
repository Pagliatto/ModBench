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
  if (!res.ok) throw Object.assign(new Error(json.error || t("common.unknownError")), { json });
  return json;
}

async function loadHome() {
  try {
    state.data = await api("/api/home");
    state.revision = state.data.data.revision;
    showData(state.data.data);
    renderAll();
  } catch (error) {
    state.data = null;
    $("grid").replaceChildren(el("p", "note error", error.message));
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

function traderName(id) {
  return state.data.names.traders[id] || id;
}

function itemName(id) {
  return state.data.names.items[id] || id;
}

function questName(id) {
  return state.data.names.quests[id] || id;
}

function costText(cost) {
  // 소수 개수(동전 등)는 둘째 자리까지
  return cost.map((c) => `${itemName(c.item)} ×${Math.round(c.count * 100) / 100}`).join(", ");
}

// 구하는 법 하나 → 배지 글자·색·마우스 설명 (색: 초록 상인 / 노랑 플리마켓 / 파랑 교환 / 빨강 조건 필요 / 회색 제작·퀘스트·인레이드)
function describeRoute(r) {
  const tips = [];
  if (r.item) tips.push(t("buy.gets", { item: itemName(r.item) }));
  if (r.cost && r.cost.length) tips.push(t("buy.cost", { items: costText(r.cost) }));
  const trader = traderName(r.trader);
  let text, cls;
  if (r.kind === "trader") {
    cls = r.ready ? "b-t" : "b-x";
    text = t(r.ready ? "buy.trader" : "buy.needTrader", { trader, level: r.level });
  } else if (r.kind === "barter") {
    cls = r.ready ? "b-b" : "b-x";
    text = t(r.ready ? "buy.barter" : "buy.needBarter", { trader, level: r.level });
  } else if (r.kind === "flea") {
    cls = r.ready ? "b-f" : "b-x";
    text = r.ready ? t("buy.flea") : t("buy.fleaLevel", { level: r.level });
  } else if (r.kind === "craft") {
    cls = "b-n";
    text = t("buy.craft", { station: state.data.names.stations[r.station] || r.station, level: r.level });
  } else if (r.kind === "quest") {
    cls = "b-n";
    text = t("buy.questReward", { quest: questName(r.task) });
    if (r.trader) tips.unshift(t("buy.questTrader", { trader }));
  } else {
    cls = "b-n";
    const raid = state.data.names.raid;
    text = t("buy.raid", { where: (r.who ? raid[r.who] || r.who : raid[r.map + " Name"] || r.map) });
    tips.push(t("buy.wikiSource"));
  }
  if (r.quest) text += " · " + t("buy.needQuest", { quest: questName(r.quest) });
  return { text, cls, tips };
}

function badge(cls, text, tips) {
  const b = el("span", "badge " + cls, text);
  b.title = [text, ...tips].join("\n");
  return b;
}

// 카드 아래 구하는 법 배지: 앞에서 MAX_BADGES 개 + 나머지는 "+N" (마우스를 올리면 전부)
function routeBadges(routes) {
  const box = el("div", "badges");
  if (!routes.length) {
    const key = state.data.bartersMissing ? "buy.noSale" : "buy.cannot";
    box.append(badge("b-x", t(key), [t(state.data.bartersMissing ? "buy.barterUnknown" : "buy.cannotHint")]));
    return box;
  }
  const shown = routes.length > MAX_BADGES ? routes.slice(0, MAX_BADGES - 1) : routes;
  for (const r of shown) {
    const d = describeRoute(r);
    box.append(badge(d.cls, d.text, d.tips));
  }
  const rest = routes.slice(shown.length);
  if (rest.length) {
    const lines = rest.flatMap((r) => { const d = describeRoute(r); return ["• " + d.text, ...d.tips.map((x) => "   " + x)]; });
    const more = el("span", "badge b-more", t("buy.more", { n: rest.length }));
    more.title = lines.join("\n");
    box.append(more);
  }
  return box;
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
  renderLevelsButton();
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
  const guns = visibleGuns();
  $("count").textContent = t("home.count", { n: guns.length });
  if (!guns.length) {
    const empty = state.type === "fav" && !favoriteSet().size ? "home.favEmpty" : "home.empty";
    $("grid").replaceChildren(el("p", "note", t(empty)));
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
    card.append(gunImage(gun, "pic"), starButton(gun, favorites.has(gun.id)), el("div", "name", gun.name), stats, routeBadges(gun.routes));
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
  saveQueue = saveQueue.then(task).catch((error) => {
    $("dataMsg").textContent = error.message;
    return loadHome(); // 실패하면 서버에 실제로 저장된 값으로 화면을 다시 맞춤
  }).finally(() => { pendingSaves--; });
  return saveQueue;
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

// ---------- 내 레벨 창 ----------

function renderLevelsButton() {
  $("levelsBtn").textContent = t("levels.button", { level: state.data.settings.playerLevel });
}

function renderLevelsPanel() {
  const s = state.data.settings;
  const panel = $("levelsPanel");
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
  const rows = [row(t("top.playerLevel"), player)];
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
    rows.push(row(trader.name, select));
  }
  panel.replaceChildren(el("b", "", t("levels.title")), ...rows, el("p", "note", t("levels.note")));
}

function row(label, control) {
  const line = el("label", "row");
  line.append(el("span", "", label), control);
  return line;
}

function saveLevels(changes) {
  // 저장 → 살 수 있나 다시 계산 (서버가 계산). 끝나면 열려 있는 레벨 창도 저장된 값으로 다시 그림
  queueSave(async () => {
    try {
      await api("/api/settings", changes);
      await loadHome();
    } finally {
      if (!$("levelsPanel").hidden && state.data) renderLevelsPanel();
    }
  });
}

function toggleLevels(open) {
  const panel = $("levelsPanel");
  const show = open ?? panel.hidden;
  if (show && state.data) renderLevelsPanel();
  panel.hidden = !show || !state.data;
  $("levelsBtn").setAttribute("aria-expanded", String(!panel.hidden));
}

// ---------- 총 열기 (조립 화면은 다음 단계) ----------

function openGun(id) {
  location.hash = "gun/" + id;
}

function route() {
  const match = /^#gun\/([\w-]+)$/.exec(location.hash);
  const gun = match && state.data && state.data.guns.find((g) => g.id === match[1]);
  $("home").hidden = Boolean(gun);
  $("build").hidden = !gun;
  if (gun) {
    $("buildTitle").textContent = gun.name;
    api("/api/recent", { id: gun.id }).then((s) => { state.data.settings = s; renderRecent(); }).catch(() => {});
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
    // 받기가 끝났고 (목록이 아직 없거나 데이터 번호가 바뀌었으면) 목록 다시 받기
    if (!data.updating && (!state.data || data.revision !== state.revision)) await loadHome();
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
$("levelsBtn").onclick = () => toggleLevels();
document.addEventListener("click", (e) => { if (!e.target.closest(".levels")) toggleLevels(false); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") toggleLevels(false); });
$("brand").onclick = (e) => { e.preventDefault(); location.hash = ""; };
$("backBtn").onclick = () => { location.hash = ""; };
$("refreshBtn").onclick = refreshData;
window.addEventListener("hashchange", route);

loadHome().then(route);
setInterval(pollData, 5000); // 데이터가 뒤에서 새로 받아지면 목록을 다시 받음
