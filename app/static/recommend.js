// 조건 맞춤 추천 창 (사용자 2026-12-01, design.md 2-11): 조립 화면 윗줄 [추천] → 이 창
// 에르고 최소·수직 반동 최대를 막대로 정함 (예산은 기본 끔) → [추천 만들기] → 후보 3개 (가장 싼·반동 낮은·에르고 높은) → [적용]
// 자리 줄의 자물쇠로 고정한 자리는 그대로. 계산은 서버 (app/recommend.py, 정확한 최고, 시간이 모자라면 찾은 것 중 최선)
// builder·el·api·t (builder.js·home.js), priceText (builder.js) 를 같이 씀

const rec = {
  front: [],       // 만들 수 있는 (에르고, 수직 반동) 끝선 — 막대 범위·가능 여부 (같이 못 쓰는 부품은 안 따진 대략)
  ergoMin: null,
  recoilMax: null,
  onlyBuyable: true,
  useBudget: false,
  budget: 300000,
  ticket: 0,       // 늦게 온 응답이 새 요청을 덮지 않게
  results: null,
};

const REC_GOALS = { cheap: "rec.goalCheap", recoil: "rec.goalRecoil", ergo: "rec.goalErgo", closest: "rec.goalClosest" };

async function openRecommend() {
  if (!builder.data) return;
  hideRoutePop();
  rec.results = null;
  $("recTitle").textContent = t("rec.title", { gun: builder.data.gun.shortName || builder.data.gun.name });
  $("recBody").replaceChildren(el("p", "note", t("rec.loadingRange")));
  $("recDialog").showModal();
  await loadRecRange(true);
}

// 막대 범위 받기 (고정·'지금 살 수 있는 것만'이 바뀌면 다시)
async function loadRecRange(resetValues) {
  const ticket = ++rec.ticket;
  try {
    const res = await api("/api/recommend/range", { gun: builder.data.gun.id, locks: lockedSlots(), onlyBuyable: rec.onlyBuyable, current: builder.build });
    if (ticket !== rec.ticket) return;
    rec.front = res.front;
  } catch (error) {
    if (ticket !== rec.ticket) return;
    rec.front = [];
    $("recBody").replaceChildren(el("p", "set-result bad", error.message));
    return;
  }
  const r = recRange();
  if (r && (resetValues || rec.ergoMin == null)) {
    // 처음 값: 지금 조립의 수치 (범위 안으로) → 지금보다 나은 쪽으로 막대를 옮겨 보게
    const now = computeStats(builder.build);
    rec.ergoMin = clamp(Math.floor(now.ergo), r.e0, r.e1);
    rec.recoilMax = clamp(now.recoilV, r.r0, r.r1);
  }
  renderRecommend();
}

function clamp(v, lo, hi) {
  return Math.min(Math.max(v, lo), hi);
}

// 막대 범위 = 끝선(가장 좋은 조합들)의 범위 + 지금 조립의 수치 (끝선만 쓰면 지금 조립이 범위 밖이라 처음 값이 잘려
// 지금 조립도 조건을 못 맞추는 일이 생김: M4A1 반동 78 인데 끝선 최대 76)
function recRange() {
  if (!rec.front.length) return null;
  const now = computeStats(builder.build);
  const es = [...rec.front.map((p) => p[0]), now.ergo], rs = [...rec.front.map((p) => p[1]), now.recoilV];
  return { e0: Math.floor(Math.min(...es)), e1: Math.ceil(Math.max(...es)), r0: Math.min(...rs), r1: Math.max(...rs) };
}

// 지금 막대 값으로 만들 수 있나 (끝선에 에르고 이상·반동 이하인 점이 있나)
function recPossible() {
  return rec.front.some(([e, r]) => e >= rec.ergoMin - 1e-9 && r <= rec.recoilMax);
}

function renderRecommend() {
  const body = $("recBody");
  const r = recRange();
  if (!r) {
    body.replaceChildren(el("p", "set-result bad", t("rec.noParts")));
    return;
  }
  const ergo = recSlider(t("rec.ergoMin"), rec.ergoMin, r.e0, r.e1, 1, (v) => { rec.ergoMin = v; updatePossible(); });
  const recoil = recSlider(t("rec.recoilMax"), rec.recoilMax, r.r0, r.r1, 1, (v) => { rec.recoilMax = v; updatePossible(); });
  const possible = el("p", "rec-possible");

  const opts = el("div", "rec-opts");
  const only = recCheck(t("rec.onlyBuyable"), rec.onlyBuyable, (v) => { rec.onlyBuyable = v; loadRecRange(false); });
  const budgetBox = el("div", "rec-budget");
  const budgetInput = el("input");
  budgetInput.type = "number";
  budgetInput.min = 0;
  budgetInput.step = 10000;
  budgetInput.value = rec.budget;
  budgetInput.disabled = !rec.useBudget;
  budgetInput.onchange = () => { const v = Math.round(Number(budgetInput.value)); if (v >= 0) rec.budget = v; else budgetInput.value = rec.budget; };
  const budget = recCheck(t("rec.budget"), rec.useBudget, (v) => { rec.useBudget = v; budgetInput.disabled = !v; });
  budgetBox.append(budget, budgetInput, el("span", "", "₽"));
  opts.append(only, budgetBox);

  const locks = Object.keys(lockedSlots()).length;
  const lockNote = el("p", "set-help", (locks ? t("rec.locks", { n: locks }) : t("rec.lockHint")) + " " + t("rec.magazineKept"));

  const make = el("button", "btn primary rec-make", t("rec.make"));
  make.type = "button";
  make.onclick = makeRecommend;

  const results = el("div", "rec-results");
  body.replaceChildren(ergo, recoil, possible, opts, lockNote, make, results);
  updatePossible();
  if (rec.results) renderRecResults();

  function updatePossible() {
    const ok = recPossible();
    possible.textContent = ok ? t("rec.possible") : t("rec.impossible");
    possible.className = "rec-possible " + (ok ? "ok" : "bad");
  }
}

function recSlider(label, value, lo, hi, step, onInput) {
  const box = el("label", "rec-slider");
  const head = el("div", "rec-slider-head");
  const val = el("b", "", String(value));
  head.append(el("span", "", label + " "), val, el("span", "rec-range", t("rec.range", { lo, hi })));
  const input = el("input");
  input.type = "range";
  input.min = lo;
  input.max = hi;
  input.step = step;
  input.value = value;
  input.oninput = () => { const v = Number(input.value); val.textContent = String(v); onInput(v); };
  box.append(head, input);
  return box;
}

function recCheck(label, on, onChange) {
  const box = el("label", "check");
  const input = el("input");
  input.type = "checkbox";
  input.checked = on;
  input.onchange = () => onChange(input.checked);
  box.append(input, " " + label);
  return box;
}

async function makeRecommend() {
  const results = document.querySelector("#recBody .rec-results");
  const button = document.querySelector("#recBody .rec-make");
  results.replaceChildren(el("p", "note", t("rec.working")));
  button.disabled = true;
  const ticket = ++rec.ticket;
  try {
    const res = await api("/api/recommend", {
      gun: builder.data.gun.id, locks: lockedSlots(), onlyBuyable: rec.onlyBuyable,
      ergoMin: rec.ergoMin, recoilMax: rec.recoilMax, budget: rec.useBudget ? rec.budget : null,
      current: builder.build, // 조건을 만족하면 첫 답 (적어도 지금보다 나쁜 추천은 안 나옴)
    });
    if (ticket !== rec.ticket) return;
    rec.results = res;
    renderRecResults();
  } catch (error) {
    if (ticket !== rec.ticket) return;
    results.replaceChildren(el("p", "set-result bad", error.message));
  } finally {
    button.disabled = false;
  }
}

function renderRecResults() {
  const box = document.querySelector("#recBody .rec-results");
  if (!box) return;
  const res = rec.results;
  const rows = [];
  // 답이 없을 때: 정말 없는 것(다 확인함)과 시간이 모자라 못 찾은 것을 나눠 알림
  if (!res.found) rows.push(el("p", "set-result bad", !res.exact ? t("rec.notFoundInTime") : res.candidates.length ? t("rec.notFound") : t("rec.nothing")));
  else if (!res.exact) rows.push(el("p", "set-warn", t("rec.notExact")));
  // 같은 조합이 여러 목표의 답이면 한 장으로 묶음 (예: 가장 싼 · 반동 가장 낮은)
  const groups = [];
  for (const c of res.candidates) {
    const key = JSON.stringify(Object.entries(c.build).sort());
    const same = groups.find((g) => g.key === key);
    if (same) same.goals.push(c.goal);
    else groups.push({ key, c, goals: [c.goal] });
  }
  for (const { c, goals } of groups) {
    const row = el("div", "rec-card");
    const info = el("div", "rec-info");
    info.append(el("b", "rec-goal", goals.map((g) => t(REC_GOALS[g])).join(" · ")));
    info.append(el("span", "", t("rec.stats", { ergo: c.ergo, rv: c.recoilV, rh: c.recoilH })));
    const price = el("span", "rec-price", t("price.total") + " " + priceText(c.price));
    if (c.unknownPrices) price.append(" · " + t("price.unknown", { n: c.unknownPrices }));
    info.append(price);
    const apply = el("button", "btn", t("rec.apply"));
    apply.type = "button";
    apply.onclick = () => applyRecommend(c);
    row.append(info, apply);
    rows.push(row);
  }
  box.replaceChildren(...rows);
}

function applyRecommend(c) {
  // 추천 조립을 그대로 끼움 (경로가 지금 데이터에 없는 것은 builder 가 자리 나무를 따라 그릴 때 저절로 빠짐)
  builder.build = { ...c.build };
  builder.selPath = null;
  $("recDialog").close();
  renderBuilder();
  $("bMsg").textContent = t("rec.applied", { goal: t(REC_GOALS[c.goal]) });
}

$("bRecommend").onclick = openRecommend;
$("recClose").onclick = () => $("recDialog").close();
