// 조립 화면: 총 하나에 부품을 끼워 보며 수치·구하는 법을 보기 (design.md 2-1, 계산식 4번)
// 조립 상태 = "부모 경로/자리 id" → 부품 id 사전 (시제품 방식). 자리 나무는 끼운 부품의 자리로 이어짐
// 화면 글자는 t("…") 사전, 아이템·자리·상인 이름은 서버가 dev 이름 그대로 줌. home.js 의 도우미(el, t, api, describeRoute …)를 같이 씀

const builder = {
  data: null,      // /api/gun/<id> 응답
  gunId: null,
  saved: null,     // 저장한 조립을 열었으면 {id, name} (builds.js, [저장]이 그 조립을 고침)
  locks: new Set(),  // 추천이 바꾸지 않을 자리 경로 (자리 줄의 자물쇠, recommend.js)
  build: {},       // 경로 → 부품 id
  base: null,      // 기본 조립의 수치 (비교 기준)
  selPath: null,   // 고른 자리 경로
  pickSearch: "",
  pickSort: "buy",
  centerCurrent: false, // 다음에 부품 목록을 그릴 때 지금 끼운 부품을 가운데로 (자리를 눌렀을 때)
  pickOnlyBuyable: false,
  pickOnlyFav: false,
  // 부품 거르기 (사용자 2026-12-02): 구할 곳 칩(켠 곳 중 하나라도 지금 되는 부품만, 다 끄면 전부), 좋아지는 것만, 같이 못 씀 숨기기
  pickRoutes: new Set(),
  pickBetter: false,
  pickHideClash: false,
  loading: 0,      // 늦게 온 응답이 새 총을 덮지 않게 (요청 번호)
};

// ---------- 열기·닫기 ----------

async function openBuilder(gunId) {
  if (builder.gunId === gunId && builder.data) { renderBuilder(); return; }
  builder.gunId = gunId;
  builder.data = null;
  builder.selPath = null;
  builder.locks = new Set();
  builder.pickSearch = "";
  $("bTitle").textContent = "";
  $("bBody").hidden = true;
  $("bMsg").textContent = t("common.loading");
  const ticket = ++builder.loading;
  try {
    const data = await api("/api/gun/" + encodeURIComponent(gunId));
    if (ticket !== builder.loading) return;
    builder.data = data;
    resetBuild(); // 기본 조립 = 비교 기준
    // 저장한 조립·공유 코드로 열었으면 그 조립을 끼움 (builds.js). 아니면 저장한 조립과 상관없는 새 조립
    if (!applyPendingBuild()) { builder.saved = null; renderBuildTitle(); }
  } catch (error) {
    if (ticket !== builder.loading) return;
    $("bMsg").textContent = error.message === t("common.unknownError") ? t("build.notFound") : error.message;
  }
}

function closeBuilder() {
  hideImagePop();
  builder.loading++;
  builder.gunId = null;
  builder.saved = null;
  pendingBuild = null; // 열던 저장 조립은 취소 (builds.js)
  builder.data = null;
}

// 레벨·모드를 바꾼 뒤: 조립은 그대로 두고 구하는 법만 새로.
// dropOnError: 모드를 바꾼 뒤처럼 옛 정보가 틀린 경우 → 못 받으면 옛 정보를 지우고 안내만
async function builderRefresh({ dropOnError = false } = {}) {
  // 처음 열기가 아직 안 끝났으면 건드리지 않음 (그 응답이 기본 조립·기준 수치를 만들어야 함)
  if (!builder.gunId || !builder.data) return;
  const ticket = ++builder.loading;
  try {
    const data = await api("/api/gun/" + encodeURIComponent(builder.gunId));
    if (ticket !== builder.loading) return;
    builder.data = data;
    renderBuilder();
  } catch (error) {
    if (ticket !== builder.loading) return;
    $("dataMsg").textContent = error.message;
    if (dropOnError) {
      builder.data = null;
      $("bBody").hidden = true;
      $("bTitle").textContent = "";
      $("bMsg").textContent = error.message;
    }
  }
}

// ---------- 조립 상태 ----------

function slotsOf(itemId) {
  return itemId === builder.data.gun.id ? builder.data.gun.slots : (builder.data.parts[itemId] || {}).slots || [];
}

function fillDefault() {
  // 기본 프리셋의 부품(평평한 목록)을 자리마다 나눠 끼움: 자리에 들어갈 수 있는 첫 부품 → 그 부품의 자리로 내려감
  const pool = builder.data.defaultParts.filter((id) => builder.data.parts[id]);
  const build = {};
  const fill = (itemId, path) => {
    for (const slot of slotsOf(itemId)) {
      const i = pool.findIndex((id) => slot.allowed.includes(id));
      if (i < 0) continue;
      const id = pool.splice(i, 1)[0];
      build[path + "/" + slot.id] = id;
      fill(id, path + "/" + slot.id);
    }
  };
  fill(builder.data.gun.id, builder.data.gun.id);
  return build;
}

function resetBuild() {
  builder.build = fillDefault();
  builder.base = computeStats(builder.build);
  builder.selPath = null;
  renderBuilder();
}

function clearBuild() {
  builder.build = {};
  builder.selPath = null;
  renderBuilder();
}

// 자리 나무를 위에서부터 펼친 줄 목록
// 부품 자리 목록 (나무 순서). 나무 선을 그리려고 줄마다 함께 둠 (renderTree treeGuides):
//   last = 같은 부모 아래 마지막 자리인지 (└ / ├), cont = 조상 칸마다 아래로 형제가 더 있는지 (│ 이어 그림),
//   kids = 이 자리에 낀 부품 아래 자리가 있는지 (아래로 선을 내림)
function treeRows(build) {
  const out = [];
  const walk = (itemId, path, depth, cont) => {
    const slots = slotsOf(itemId);
    slots.forEach((slot, i) => {
      const p = path + "/" + slot.id;
      const last = i === slots.length - 1;
      const kids = Boolean(build[p]) && slotsOf(build[p]).length > 0;
      out.push({ path: p, slot, depth, partId: build[p], last, cont, kids });
      if (build[p]) walk(build[p], p, depth + 1, depth >= 1 ? [...cont, !last] : []);
    });
  };
  walk(builder.data.gun.id, builder.data.gun.id, 0, []);
  return out;
}

function installed(build) {
  return treeRows(build).filter((r) => r.partId).map((r) => ({ path: r.path, slot: r.slot, part: builder.data.parts[r.partId] }));
}

function withPart(path, partId) {
  // 그 자리를 바꾸면 아래 자리(자식 경로)의 부품은 비움
  const next = {};
  for (const [p, id] of Object.entries(builder.build)) if (p !== path && !p.startsWith(path + "/")) next[p] = id;
  if (partId) next[path] = partId;
  return next;
}

// 계산 (design.md 4번, dev 완성 총 401개로 확인): 에르고 = 총 + Σ부품, 반동 = 총 × (1 + Σ부품% / 100) 한 번에, 무게 = 총 + Σ부품
function computeStats(build) {
  const g = builder.data.gun;
  let ergo = g.ergo, recoil = 0, weight = g.weight, capacity = null;
  for (const { part } of installed(build)) {
    ergo += part.ergo;
    recoil += part.recoil;
    weight += part.weight;
    if (part.capacity != null) capacity = part.capacity;
  }
  return {
    ergo: Math.round(ergo * 100) / 100,
    recoilV: Math.round(g.recoilV * (1 + recoil / 100)),
    recoilH: Math.round(g.recoilH * (1 + recoil / 100)),
    weight: Math.round(weight * 1000) / 1000,
    fireRate: g.fireRate,
    capacity,
  };
}

// 같이 못 끼우는지: 부품끼리(conflictingItems), 종류끼리(conflictingCategories), 자리(conflictingSlotIds) 세 가지 다
function clash(a, b) {
  const has = (list, x) => list.includes(x);
  return has(a.conflicts.items, b.id) || has(b.conflicts.items, a.id)
    || a.conflicts.categories.some((c) => b.categories.includes(c))
    || b.conflicts.categories.some((c) => a.categories.includes(c));
}

function conflictWith(path, candidate) {
  // 그 자리와 아래 자리는 바뀔 테니 빼고, 나머지 끼운 부품과 비교 → 걸리는 부품 하나
  const others = installed(builder.build).filter((x) => x.path !== path && !x.path.startsWith(path + "/"));
  const slotId = path.split("/").pop();
  for (const x of others) {
    if (clash(candidate, x.part)) return x.part;
    if (x.part.conflicts.slots.includes(slotId)) return x.part;       // 끼운 부품이 이 자리를 막음
    if (candidate.conflicts.slots.includes(x.slot.id)) return x.part;  // 새 부품이 이미 찬 자리를 막음
  }
  return null;
}

// ---------- 그리기 ----------

function renderBuilder() {
  if (!builder.data) return;
  $("bMsg").textContent = "";
  $("bBody").hidden = false;
  $("bTitle").textContent = builder.data.gun.name;
  renderBuildTitle();
  const img = $("bImg");
  img.hidden = !builder.data.gun.image;
  if (builder.data.gun.image) img.src = builder.data.gun.image;
  renderStats();
  renderTree();
  renderPick();
}

function signedNum(n, digits = 2) {
  const v = Math.round(n * 10 ** digits) / 10 ** digits;
  return (v > 0 ? "+" : "") + v;
}

// 게이지 눈금 끝 (게임 총 정보 화면처럼 절대 눈금: 총끼리 비교 가능). 에르고는 게임 최대 100
const GAUGES = [
  { key: "ergo", label: "stats.ergo", max: 100, higherIsBetter: true },
  { key: "recoilV", label: "stats.recoilV", max: 700, higherIsBetter: false },
  { key: "recoilH", label: "stats.recoilH", max: 700, higherIsBetter: false },
];

const DELTA_FULL = 25; // 변화 막대 한쪽 끝이 뜻하는 비율 (%)

function deltaBar(from, to, higherIsBetter) {
  const line = el("div", "d-row");
  const bar = el("div", "d-bar");
  bar.append(el("div", "d-mid"));
  const pctChange = from ? ((to - from) / Math.abs(from)) * 100 : 0;
  const label = el("span", "d-pct");
  if (Math.abs(pctChange) >= 0.05) {
    const good = (to > from) === higherIsBetter;
    const width = Math.min(Math.abs(pctChange), DELTA_FULL) / DELTA_FULL * 50; // 막대 절반 = DELTA_FULL%
    const seg = el("div", "d-seg " + (good ? "good" : "bad"));
    seg.style.width = width + "%";
    seg.style.left = (pctChange > 0 ? 50 : 50 - width) + "%";
    bar.append(seg);
    const over = Math.abs(pctChange) > DELTA_FULL ? (pctChange > 0 ? " ▶" : " ◀") : "";
    label.className += " " + (good ? "up" : "down");
    label.textContent = signedNum(pctChange, 1) + "%" + over;
  }
  line.append(el("span", ""), bar, label);
  return line;
}

// 수치 그리기. preview 가 있으면(부품 고르기에서 마우스를 올린 부품) 지금 → 바뀔 값을 줄무늬로 보여 줌
function renderStats(preview) {
  const now = computeStats(builder.build), base = builder.base;
  const target = preview || now;
  $("bStats").replaceChildren(...GAUGES.map((g) => {
    const row = el("div", "g-row");
    const cur = now[g.key], next = target[g.key];
    const pct = (v) => Math.max(0, Math.min(100, (v / g.max) * 100));
    const bar = el("div", "g-bar");
    const fill = el("div", "g-fill");
    fill.style.width = pct(Math.min(cur, next)) + "%";
    bar.append(fill);
    const value = el("span", "g-value");
    if (preview && next !== cur) {
      // 줄무늬 = 바뀌는 만큼. 좋아지면 초록, 나빠지면 빨강
      const good = (next > cur) === g.higherIsBetter;
      const delta = el("div", "g-delta " + (good ? "good" : "bad"));
      delta.style.left = pct(Math.min(cur, next)) + "%";
      delta.style.width = Math.abs(pct(next) - pct(cur)) + "%";
      bar.append(delta);
      value.append(cur + " → ", el("b", good ? "up" : "down", `${next} (${signedNum(next - cur)})`));
    } else {
      value.append(el("b", "", String(cur)));
      const diff = Math.round((cur - base[g.key]) * 100) / 100;
      if (diff) value.append(el("span", "g-base " + ((diff > 0) === g.higherIsBetter ? "up" : "down"), t("build.vsBase", { diff: signedNum(diff) })));
    }
    row.append(el("span", "g-label", t(g.label)), bar, value);
    // 변화 전용 막대 (사용자 고름 ①): 가운데 0, 길이 = 바뀌는 비율(%), 한쪽 끝 = ±DELTA_FULL%.
    // 부품에 마우스를 올렸을 때만 (지금 → 그 부품). 평소엔 비워 둠 — 기본과의 차이는 값 옆 '기본 ±' 글자로 (사용자 2026-12-01)
    row.append(deltaBar(cur, preview ? next : cur, g.higherIsBetter));
    return row;
  }));
  // 크게 안 바뀌는 수치는 따로 한 줄 (무게는 바뀌는 만큼 표시)
  const info = el("div", "g-info");
  const w = el("span", "g-chip w");
  w.append(t("build.weight") + " ", el("b", "", target.weight + "kg"));
  const wd = Math.round((target.weight - (preview ? now.weight : base.weight)) * 1000) / 1000;
  if (wd) w.append(el("span", (wd < 0 ? "up" : "down") + " g-base", signedNum(wd, 3)));
  const fr = el("span", "g-chip");
  fr.append(t("build.fireRate") + " ", el("b", "", target.fireRate == null ? "—" : t("build.rpm", { n: target.fireRate })));
  const cap = el("span", "g-chip cap");
  cap.append(t("build.capacity") + " ", el("b", "", target.capacity == null ? "—" : String(target.capacity)));
  info.append(w, fr, cap);
  $("bInfo").replaceChildren(info);
  if (preview) return;
  // 끼운 부품을 구하는 법 요약
  const parts = installed(builder.build).map((x) => x.part);
  const now_ = parts.filter((p) => NOW_STATES.includes(p.buy)).length;
  const locked = parts.filter((p) => p.buy === "locked").length;
  const sum = $("bSum");
  sum.replaceChildren(t("build.summary", { n: parts.length, now: now_, locked, other: parts.length - now_ - locked }));
  // 꼭 있어야 하는 자리가 비었으면 경고 (게임에서는 그 총을 쓸 수 없음 → 수치도 기본과 크게 다름)
  const missing = treeRows(builder.build).filter((r) => r.slot.required && !r.partId).length;
  sum.classList.toggle("warn-box", missing > 0);
  if (missing) sum.append(el("b", "b-missing", t("build.missingRequired", { n: missing })));
  const total = buildTotal(parts);
  const line = el("span", "b-total");
  line.append(t("price.total") + " ", el("b", "", priceText(total.sum)), " " + t("price.withGun"));
  if (total.unknown) line.append(" · " + t("price.unknown", { n: total.unknown }));
  line.title = t("price.totalHint");
  sum.append(line);
}

// ---------- 가격 (사용자 2026-12-01: 지금 가장 싼 값, 플리는 24시간 평균, 부품 줄·조립 합계) ----------

function priceText(n) {
  return t("price.rub", { n: Math.round(n).toLocaleString(window.LANG === "ko" ? "ko-KR" : "en-US") });
}

function priceTag(price) {
  const tag = el("b", "b-price", priceText(price.price));
  tag.title = price.kind === "flea" ? t("price.fromFlea") : t("price.fromTrader", { trader: traderName(price.trader) });
  return tag;
}

// 조립 합계 = 총몸 + 끼운 부품 (가격을 모르는 것은 빼고 몇 개인지 알려 줌)
function buildTotal(parts) {
  let sum = 0, unknown = 0;
  for (const p of [builder.data.gun, ...parts]) {
    if (p.price) sum += p.price.price;
    else unknown++;
  }
  return { sum, unknown };
}

function partIcon(part, cls) {
  const box = el("span", cls);
  if (part && part.icon) {
    const img = el("img");
    img.alt = "";
    img.loading = "lazy";
    img.src = part.icon;
    img.onerror = () => img.remove();
    box.append(img);
    // 사진에 마우스를 올리면 크게 (사용자 2026-12-01: 부품 자리·부품 고르기 둘 다)
    if (part.image) {
      box.onmouseenter = () => showImagePop(part, box);
      box.onmouseleave = hideImagePop;
    }
  }
  return box;
}

// ---------- 부품 사진 크게 보기 ----------

const imagePop = el("div", "img-pop");
imagePop.hidden = true;
document.body.append(imagePop);

function showImagePop(part, anchor) {
  const img = el("img");
  img.alt = "";
  img.src = part.image;
  // 큰 사진이 안 되면 작은 사진으로 한 번만 (그것도 안 되면 그만: 같은 주소를 계속 다시 부르지 않게)
  img.onerror = () => { img.onerror = null; if (part.icon && img.src !== part.icon) img.src = part.icon; };
  imagePop.replaceChildren(img, el("div", "img-pop-name", part.name));
  imagePop.hidden = false;
  // 사진 오른쪽에, 화면 밖으로 나가면 왼쪽·위로
  const a = anchor.getBoundingClientRect();
  const p = imagePop.getBoundingClientRect();
  const gap = 10;
  let left = a.right + gap;
  if (left + p.width > innerWidth - 8) left = Math.max(8, a.left - gap - p.width);
  const top = Math.min(Math.max(8, a.top + a.height / 2 - p.height / 2), innerHeight - p.height - 8);
  imagePop.style.left = `${Math.round(left)}px`;
  imagePop.style.top = `${Math.round(top)}px`;
}

function hideImagePop() {
  imagePop.hidden = true;
}
window.addEventListener("scroll", hideImagePop, true);

function firstBadge(item) {
  // 줄마다 대표 배지 하나 + 회색 ⓘ. 누르면 구하는 법 팝업 전부 (사용자 2026-12-01: 마우스만 올려도 떠서 거슬림 → 홈 카드처럼 누르기)
  // 다시 누르기·바깥 누르기·Esc·스크롤로 닫힘. 누른 것이 줄(자리 고르기·부품 끼우기)로 넘어가지 않게 막음
  const box = el("span", "b-badge clickable");
  if (item.routes.length) {
    const d = describeRoute(item.routes[0]);
    box.append(el("span", "badge " + d.cls, d.text));
    if (item.routes.length > 1) box.append(el("span", "badge b-more", t("buy.more", { n: item.routes.length - 1 })));
  } else {
    box.append(el("span", "badge b-x", t(routeCtx().bartersMissing ? "buy.noSale" : "buy.cannot")));
  }
  box.append(infoIcon());
  box.tabIndex = 0;
  box.setAttribute("role", "button");
  box.title = t("buy.showRoutes");
  const toggle = (e) => {
    e.stopPropagation();
    if (routePopOwner === box && !routePop.hidden) hideRoutePop();
    else showRoutePop(item, box, true);
  };
  box.onclick = toggle;
  box.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(e); } };
  box.onmouseenter = (e) => e.stopPropagation();
  return box;
}

const TREE_PAD = 8;   // 줄 왼쪽 여백
const TREE_STEP = 26; // 한 단계 들여쓰기 (나무 선 한 칸)
const TREE_X = 6;     // 칸 안에서 세로선 위치

// 나무 선 (사용자 2026-12-01: 빈칸 대신 선, 둥근 꺾임 + 작은 점 + 점 뒤 띄움):
//   조상 칸 │ (아래로 형제가 더 있을 때) / 내 칸: 위에서 내려와 둥글게 꺾이는 선 + 점 (민트 = 부품 있음, 회색 = 빔)
//   ├ 자리(뒤에 형제가 더 있음)는 세로선이 아래로 계속 이어짐. 아래 자리가 있는 부품은 글자 밑에서 선을 내림
// 칸 c 의 세로선 위치 = TREE_PAD + c × TREE_STEP + TREE_X. 줄 위·아래 끝까지 그려 다음 줄과 이어짐
function treeGuides(r) {
  const box = el("span", "b-guides");
  box.setAttribute("aria-hidden", "true");
  const x = (c) => TREE_PAD + c * TREE_STEP + TREE_X + "px";
  r.cont.forEach((more, c) => {
    if (!more) return;
    const line = el("span", "g-v");
    line.style.left = x(c);
    box.append(line);
  });
  if (r.depth >= 1) {
    const c = r.depth - 1;
    if (!r.last) {
      const v = el("span", "g-v");
      v.style.left = x(c);
      box.append(v);
    }
    const bend = el("span", "g-bend");
    bend.style.left = x(c);
    const dot = el("span", "g-dot" + (r.partId ? " on" : ""));
    dot.style.left = x(c);
    box.append(bend, dot);
  }
  if (r.kids) {
    const down = el("span", "g-v down");
    down.style.left = x(r.depth);
    box.append(down);
  }
  return box;
}

function renderTree() {
  hideRoutePop();
  hideImagePop(); // 목록을 새로 그리면 마우스가 있던 사진이 사라져 '떼기'가 안 옴 → 직접 닫음
  const rows = treeRows(builder.build);
  $("bTree").replaceChildren(el("h3", "b-h", t("build.slots")), ...rows.map((r) => {
    const row = el("div", "b-row" + (r.path === builder.selPath ? " sel" : "") + (r.partId ? "" : " empty")
      + (!r.partId && r.slot.required ? " missing" : ""));
    row.style.paddingLeft = TREE_PAD + r.depth * TREE_STEP + "px";
    row.append(treeGuides(r));
    row.tabIndex = 0;
    row.setAttribute("role", "button");
    const part = r.partId && builder.data.parts[r.partId];
    const slotName = el("span", "b-slot", r.slot.name);
    if (r.slot.required) slotName.append(el("span", "b-req", " *"));
    row.append(slotName, partIcon(part, "b-icon"));
    if (part) {
      row.append(el("span", "b-name", part.name), firstBadge(part));
      row.title = part.name;
    } else {
      row.append(el("span", "b-name muted", t("tree.empty", { n: r.slot.allowed.length })));
    }
    row.append(lockButton(r));
    if (builder.locks.has(r.path)) row.classList.add("locked");
    // 자리를 누르면 부품 고르기 목록에서 지금 끼운 부품을 가운데로 (사용자 2026-12-01)
    const pick = () => { builder.selPath = r.path; builder.pickSearch = ""; builder.centerCurrent = true; renderTree(); renderPick(); };
    row.onclick = pick;
    row.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } };
    return row;
  }), el("p", "note", t("build.requiredNote")));
}

// 자리 고정 (추천이 바꾸지 않음, 사용자 2026-12-01: 원하는 부품을 넣은 채로 나머지만 최고로).
// 고정은 '그 자리에 지금 있는 것'(부품 또는 빈 자리)을 지킴 → 고정한 뒤 부품을 바꿔도 바뀐 것을 지킴
function lockButton(r) {
  const on = builder.locks.has(r.path);
  const b = el("button", "lock-btn" + (on ? " on" : ""));
  b.type = "button";
  b.title = t(on ? "rec.lockOff" : "rec.lockOn");
  b.setAttribute("aria-label", b.title);
  b.setAttribute("aria-pressed", String(on));
  b.append(lockIcon(on));
  b.onclick = (e) => {
    e.stopPropagation(); // 줄(자리 고르기)로 넘어가지 않게
    if (on) builder.locks.delete(r.path);
    else builder.locks.add(r.path);
    renderTree();
  };
  b.onkeydown = (e) => e.stopPropagation();
  return b;
}

function lockIcon(closed) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("width", "14");
  svg.setAttribute("height", "14");
  svg.setAttribute("aria-hidden", "true");
  const body = document.createElementNS(ns, "rect");
  body.setAttribute("x", "3"); body.setAttribute("y", "7"); body.setAttribute("width", "10"); body.setAttribute("height", "7");
  body.setAttribute("rx", "1.5"); body.setAttribute("fill", closed ? "currentColor" : "none");
  body.setAttribute("stroke", "currentColor"); body.setAttribute("stroke-width", "1.5");
  const shackle = document.createElementNS(ns, "path");
  shackle.setAttribute("d", closed ? "M5.5 7V5a2.5 2.5 0 0 1 5 0v2" : "M5.5 7V5a2.5 2.5 0 0 1 4.8-1");
  shackle.setAttribute("fill", "none"); shackle.setAttribute("stroke", "currentColor");
  shackle.setAttribute("stroke-width", "1.5"); shackle.setAttribute("stroke-linecap", "round");
  svg.append(body, shackle);
  return svg;
}

// 추천에 보낼 고정: 지금 나무에 있는 자리만 {경로: 부품 id 또는 null}
function lockedSlots() {
  const out = {};
  for (const r of treeRows(builder.build)) if (builder.locks.has(r.path)) out[r.path] = r.partId || null;
  return out;
}

function renderPick() {
  hideImagePop();
  const box = $("bPick");
  const row = treeRows(builder.build).find((r) => r.path === builder.selPath);
  if (!row) {
    box.replaceChildren(el("h3", "b-h", t("parts.pickHint")));
    return;
  }
  const current = builder.build[row.path];
  const now = computeStats(builder.build);
  const head = el("div", "b-pick-head");
  head.append(el("h3", "b-h", t("parts.pickTitle", { slot: row.slot.name, n: row.slot.allowed.filter((id) => builder.data.parts[id]).length })));
  const list = el("div", "b-list");
  const search = el("input");
  search.type = "search";
  search.placeholder = t("build.pickSearch");
  search.value = builder.pickSearch;
  // 검색: 입력 칸은 그대로 두고 목록만 다시 그림 (한글 조합 중에 칸이 바뀌면 글자가 끊김)
  search.oninput = () => { builder.pickSearch = search.value; fillPickList(list, row, current, now); };
  const sort = el("select");
  for (const [value, key] of [["buy", "home.sortBuy"], ["price", "price.sortCheap"], ["name", "home.sortName"], ["ergoDesc", "home.sortErgoDesc"],
    ["ergoAsc", "home.sortErgoAsc"], ["recoilDesc", "home.sortRecoilDesc"], ["recoilAsc", "home.sortRecoilAsc"]]) {
    const opt = el("option", "", t(key));
    opt.value = value;
    sort.append(opt);
  }
  sort.value = builder.pickSort;
  sort.onchange = () => { builder.pickSort = sort.value; renderPick(); };
  // 거르기 상자 (사용자 2026-12-02 시안 B): 1줄 검색·정렬, 그 아래 '이름표 + 붙은 버튼 묶음' 세 줄
  //   필터: 구매 가능 · 즐겨찾기 / 구매처: 상인 · 플리마켓 · 교환 / 표시: 성능 향상 · 장착 불가 숨김
  const find = el("div", "b-pick-find");
  find.append(search, sort);
  const filterBox = el("div", "b-pick-group");
  filterBox.append(find,
    pickRow("build.rowFilter",
      pickChip("build.fBuyable", builder.pickOnlyBuyable, (on) => { builder.pickOnlyBuyable = on; }),
      pickChip("build.fFav", builder.pickOnlyFav, (on) => { builder.pickOnlyFav = on; })),
    pickRow("build.rowSource", ...[["trader", "build.fTrader"], ["flea", "build.fFlea"], ["barter", "build.fBarter"]]
      .map(([kind, key]) => pickChip(key, builder.pickRoutes.has(kind), (on) => {
        if (on) builder.pickRoutes.add(kind); else builder.pickRoutes.delete(kind);
      }))),
    pickRow("build.rowShow",
      pickChip("build.fBetter", builder.pickBetter, (on) => { builder.pickBetter = on; }),
      pickChip("build.fHideClash", builder.pickHideClash, (on) => { builder.pickHideClash = on; })));
  head.append(filterBox);
  if (!row.slot.required) {
    // 빼기: 다른 줄과 달리 버튼으로 보이게 (사용자 2026-12-01: 버튼처럼 안 보임) — 빨간 테두리 + ✕, 이미 비었으면 회색 '비어 있음'
    // 목록 위(머리 칸)에 둬서 목록을 내려도 따라다님 (사용자 2026-12-02: 상단 고정)
    const remove = el("button", "b-remove" + (current ? "" : " empty"));
    remove.type = "button";
    remove.append(xIcon(), el("span", "", t(current ? "parts.remove" : "parts.removed")));
    remove.disabled = !current;
    remove.onclick = () => choose(row.path, null);
    head.append(remove);
  }

  box.replaceChildren(head, list);
  fillPickList(list, row, current, now);
}

// 한 줄: 왼쪽 이름표 + 붙은 버튼 묶음 (위쪽 줄 PvE·PvP·시즌 버튼과 같은 모양)
function pickRow(labelKey, ...buttons) {
  const row = el("div", "b-pick-row");
  const seg = el("div", "pick-seg");
  seg.append(...buttons);
  row.append(el("span", "b-pick-label", t(labelKey)), seg);
  return row;
}

// 켜고 끄는 칩: 누르면 바꾸고 목록만 다시 그림 (머리 칸은 그대로 → 검색 칸 글자가 끊기지 않게)
function pickChip(key, on, set) {
  const chip = el("button", "pick-btn" + (on ? " on" : ""), t(key));
  chip.type = "button";
  chip.setAttribute("aria-pressed", String(on));
  chip.onclick = () => {
    const next = !chip.classList.contains("on");
    set(next);
    chip.classList.toggle("on", next);
    chip.setAttribute("aria-pressed", String(next));
    const row = treeRows(builder.build).find((r) => r.path === builder.selPath);
    const list = document.querySelector("#bPick .b-list");
    if (row && list) fillPickList(list, row, builder.build[row.path], computeStats(builder.build));
  };
  return chip;
}

// 구할 곳 칩: 켠 곳 중 하나라도 '지금 되는' 방법이 있는 부품 (다 끄면 거르지 않음)
function routeOk(part) {
  if (!builder.pickRoutes.size) return true;
  return (part.routes || []).some((r) => builder.pickRoutes.has(r.kind) && r.ready === true);
}

// 부품 목록만 그림 (검색·정렬·거르기 반영)
function fillPickList(list, row, current, now) {
  const words = builder.pickSearch.trim().toLowerCase().split(/\s+/).filter(Boolean);
  let options = row.slot.allowed.map((id) => builder.data.parts[id]).filter(Boolean).map((part) => {
    const after = computeStats(withPart(row.path, part.id));
    return { part, after, conflict: part.id === current ? null : conflictWith(row.path, part) };
  });
  options = options.filter(({ part, after, conflict }) => {
    if (part.id === current) return true; // 지금 끼운 부품은 거르지 않음 (비교 기준이라 늘 보이게)
    if (builder.pickOnlyBuyable && !NOW_STATES.includes(part.buy)) return false;
    if (builder.pickOnlyFav && !partFavs().has(part.id)) return false;
    if (!routeOk(part)) return false;
    // 좋아지는 것만: 지금보다 에르고가 오르거나 수직 반동이 줄면 (하나라도, 사용자 2026-12-02)
    if (builder.pickBetter && !(after.ergo > now.ergo || after.recoilV < now.recoilV)) return false;
    if (builder.pickHideClash && conflict) return false;
    const hay = part.name.toLowerCase() + " " + part.shortName.toLowerCase();
    return words.every((w) => hay.includes(w));
  });
  const favs = partFavs();
  const byName = (a, b) => a.part.name.localeCompare(b.part.name, window.LANG);
  const sorters = {
    buy: (a, b) => BUY_ORDER[a.part.buy] - BUY_ORDER[b.part.buy] || b.after.ergo - a.after.ergo || byName(a, b),
    // 싼 순: 가격을 모르는 부품(지금 못 삼·교환만)은 뒤로
    price: (a, b) => (a.part.price ? a.part.price.price : Infinity) - (b.part.price ? b.part.price.price : Infinity) || byName(a, b),
    name: byName,
    ergoDesc: (a, b) => b.after.ergo - a.after.ergo || byName(a, b),
    ergoAsc: (a, b) => a.after.ergo - b.after.ergo || byName(a, b),
    recoilDesc: (a, b) => b.after.recoilV - a.after.recoilV || byName(a, b),
    recoilAsc: (a, b) => a.after.recoilV - b.after.recoilV || byName(a, b),
  };
  // 즐겨찾기한 부품은 어떤 정렬이든 맨 위 (사용자 2026-12-01), 그 안에서 고른 정렬대로
  const sorter = sorters[builder.pickSort] || sorters.buy;
  options.sort((a, b) => favs.has(b.part.id) - favs.has(a.part.id) || sorter(a, b));
  const rows = [];
  for (const o of options) rows.push(optionRow(row, o, now, current));
  if (!options.length) rows.push(el("p", "note", t("home.empty")));
  hideRoutePop();
  list.replaceChildren(...rows);
  if (builder.centerCurrent) {
    builder.centerCurrent = false;
    const cur = list.querySelector(".b-opt.cur:not(.remove)");
    if (cur) list.scrollTop = Math.max(0, cur.offsetTop - (list.clientHeight - cur.offsetHeight) / 2); // .b-list 기준 위치
  }
}

function optionRow(row, o, now, current) {
  const { part, after, conflict } = o;
  const div = el("div", "b-opt" + (part.id === current ? " cur" : "") + (conflict ? " off" : ""));
  div.title = part.name;
  const info = el("div", "b-opt-info");
  // 이름 줄: 다른 부품을 더 달 수 있으면 '확장 N' 배지 (윗줄에만, 사용자 2026-12-02)
  const top = el("span", "b-opt-top");
  top.append(el("span", "b-opt-name", part.name));
  const ext = (part.slots || []).length;
  if (ext) {
    const extBadge = el("span", "badge b-ext", t("parts.ext", { n: ext }));
    extBadge.title = t("parts.extTip", { n: ext });
    top.append(extBadge);
  }
  info.append(top);
  const ergo = signedNum(part.ergo), recoil = signedNum(part.recoil);
  // 부품 수치 줄: 좋아지는 값 초록, 나빠지는 값 빨강 (에르고는 +가 좋음, 반동은 -가 좋음). 무게는 색 없음
  const statLine = el("span", "b-opt-stat");
  const colored = (text, value, higherIsBetter) =>
    el("b", value === 0 ? "" : ((value > 0) === higherIsBetter ? "up" : "down"), text);
  statLine.append(...tNodes("parts.detail", {
    ergo: colored(ergo, part.ergo, true),
    recoil: colored(recoil + "%", part.recoil, false),
    weight: el("span", "", part.weight + "kg"),
  }));
  info.append(statLine);
  const preview = el("span", "b-opt-preview");
  // 미리 보기 줄은 짧은 이름 (부품 줄 폭이 좁아서, 영어 Ergonomics → Ergo)
  preview.append(previewPart("parts.pvErgo", now.ergo, after.ergo, true), previewPart("parts.pvRecoilV", now.recoilV, after.recoilV, false));
  // 줄 높이 고정 (사용자 2026-12-01): 같이 못 쓰는 부품은 미리 보기 대신 그 이유, 구하는 법 배지는 맨 아래 줄
  // 같이 못 쓰는 이유가 잘려도 마우스를 올리면 전체 (줄 설명에도 붙임: 어떤 부품을 빼야 하는지 알 수 있게)
  const conflictText = conflict && t("parts.conflict", { name: conflict.name });
  if (conflict) {
    const line = el("span", "b-opt-conflict", conflictText);
    line.title = conflictText;
    info.append(line);
    div.title = part.name + "\n" + conflictText;
  } else {
    info.append(preview);
  }
  const badge = firstBadge(part);
  // 가격: 지금 살 수 있는 가장 싼 값 (상인·플리마켓 24시간 평균 중, 서버 best_price). 첫 배지가 그 곳
  if (part.price) badge.prepend(priceTag(part.price));
  info.append(badge);
  div.append(partStar(part), partIcon(part, "b-icon big"), info);
  // 끼운 부품을 한 번 더 누르면 빼기 (사용자 2026-12-01). 필수 자리도 뺄 수 있음 → 빈 필수 자리 경고가 뜸
  const equipped = part.id === current;
  div.onclick = () => { if (!conflict) choose(row.path, equipped ? null : part.id); };
  // 안내 줄은 보이지 않게 (사용자 2026-12-01: 줄 높이가 달라짐) → 마우스를 올렸을 때 설명에만
  if (equipped) div.title = part.name + "\n" + t("build.clickToRemove");
  // 마우스를 올리면 위 게이지에 바뀔 만큼 미리 보기
  div.onmouseenter = () => renderStats(after);
  div.onmouseleave = () => renderStats();
  return div;
}

// ---------- 부품 즐겨찾기 (별) ----------

function partFavs() {
  return new Set(builder.data.settings.partFavorites || []);
}

function partStar(part) {
  const on = partFavs().has(part.id);
  const star = el("button", "star inline" + (on ? " on" : ""));
  star.append(starIcon(on));
  star.type = "button";
  star.title = t(on ? "home.favRemove" : "home.favAdd");
  star.setAttribute("aria-label", star.title);
  star.setAttribute("aria-pressed", String(on));
  star.onclick = (e) => { e.stopPropagation(); togglePartFavorite(part.id, !on); };
  star.onkeydown = (e) => e.stopPropagation();
  return star;
}

function togglePartFavorite(id, on) {
  // 바로 바꿔 보여 주고, 저장은 줄을 세움 (home.js 의 queueSave: 누른 순서대로)
  const now = builder.data.settings.partFavorites || [];
  builder.data.settings.partFavorites = on ? [...now.filter((x) => x !== id), id] : now.filter((x) => x !== id);
  renderPick();
  queueSave(async () => {
    const saved = await api("/api/part-favorite", { id, on });
    if (pendingSaves === 1 && builder.data) {
      builder.data.settings = saved;
      renderPick();
    }
  });
}

function previewPart(label, from, to, higherIsBetter) {
  const span = el("span", "pv");
  span.append(t(label) + " " + from + " → ");
  const b = el("b", to === from ? "" : ((to > from) === higherIsBetter ? "up" : "down"), String(to));
  span.append(b);
  return span;
}

function choose(path, partId) {
  hideRoutePop();
  builder.build = withPart(path, partId);
  renderStats();
  renderTree();
  renderPick();
}

// ---------- 시작 ----------

$("bBack").onclick = () => { location.hash = ""; };
$("bReset").onclick = () => { if (builder.data) resetBuild(); };
$("bClear").onclick = () => { if (builder.data) clearBuild(); };
