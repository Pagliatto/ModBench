// 오래 켜 두는 시험의 화면 조작 도우미 (tools/soak_check.py 가 부름). Node 22 (내장 WebSocket) + Microsoft Edge (화면 없이)
// Edge 를 DevTools 연결로 켜고, 바퀴마다 사람처럼 화면을 누른 뒤 메모리를 잼 → 한 줄 JSON 으로 soak_check.py 에 알림
//   {"type":"round", round, ms, heapMB, nodes}  /  {"type":"error", text}  /  그 밖의 줄은 안내
// 다운로드·설치는 하지 않음. 화면 글자가 아니라 앱의 함수(state, treeRows …)로 조작해 언어와 상관없이 같음

import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const args = Object.fromEntries(process.argv.slice(2).reduce((acc, v, i, all) => (v.startsWith("--") ? [...acc, [v.slice(2), all[i + 1]]] : acc), []));
const URL_ = args.url, ROUNDS = Number(args.rounds || 10), PAUSE = Number(args.pause || 0) * 1000;
const DEBUG_PORT = 9333;

const say = (obj) => console.log(JSON.stringify(obj));

const edge = spawn(args.edge, [
  "--headless=new", `--remote-debugging-port=${DEBUG_PORT}`, `--user-data-dir=${args.profile}`,
  "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--window-size=1920,1080", "about:blank",
], { stdio: "ignore" });

async function json(path, method = "GET") {
  for (let i = 0; i < 50; i++) {
    try { return await (await fetch(`http://127.0.0.1:${DEBUG_PORT}${path}`, { method })).json(); } catch { await sleep(200); }
  }
  throw new Error("Edge DevTools 에 연결하지 못함");
}

let ws, nextId = 1;
const waiting = new Map();
function send(method, params = {}) {
  const id = nextId++;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((resolve, reject) => waiting.set(id, { resolve, reject }));
}

// 화면에서 실행할 한 바퀴 (앱의 전역 함수를 씀). 끝나면 걸린 ms 를 돌려줌
const ROUND = `(async (n) => {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (ok, ms = 20000) => { const t = Date.now(); while (!ok()) { if (Date.now() - t > ms) throw new Error("기다림 시간 초과"); await wait(50); } };
  const t0 = performance.now();
  // 1) 홈: 검색·종류
  location.hash = ""; await until(() => state.data && !document.getElementById("home").hidden);
  const search = document.getElementById("search");
  search.value = "AK"; search.dispatchEvent(new Event("input")); await wait(50);
  search.value = ""; search.dispatchEvent(new Event("input"));
  // 2) 총 열기 (바퀴마다 다른 총)
  const guns = state.data.guns.filter((g) => g.routes && g.routes.length);
  const gun = guns[(n * 7) % guns.length];
  location.hash = "gun/" + gun.id; await until(() => builder.data && builder.data.gun.id === gun.id);
  // 3) 자리 몇 개: 누르기(가운데 찾기) · 부품 바꾸기 · 사진 크게 · 구하는 법 팝업
  const rows = treeRows(builder.build).filter((r) => r.slot.allowed.length > 1).slice(0, 4);
  for (const r of rows) {
    builder.selPath = r.path; builder.centerCurrent = true; renderTree(); renderPick(); await wait(20);
    const opt = [...document.querySelectorAll("#bPick .b-opt:not(.off)")][1];
    if (opt) { opt.click(); await wait(20); }
    const icon = document.querySelector("#bPick .b-opt .b-icon"); if (icon) { icon.dispatchEvent(new MouseEvent("mouseenter")); icon.dispatchEvent(new MouseEvent("mouseleave")); }
    const badge = document.querySelector("#bPick .b-badge"); if (badge) { badge.click(); badge.click(); }
  }
  // 4) 추천: 창 열기 → 만들기 → 적용
  if (n % 2 === 0) {
    await openRecommend(); await until(() => document.querySelector("#recBody .rec-make"));
    document.querySelector("#recBody .rec-make").click();
    await until(() => document.querySelector("#recBody .rec-card, #recBody .set-result.bad"), 30000);
    const apply = document.querySelector("#recBody .rec-card .btn"); if (apply) apply.click(); else document.getElementById("recDialog").close();
  }
  // 5) 저장 → 코드 만들기 → 코드로 다시 열기 → 저장한 조립 지우기 (임시 폴더에만 저장됨)
  if (n % 3 === 0) {
    const code = buildCode();
    const s = await api("/api/builds", { name: "soak " + n, gun: builder.data.gun.id, code });
    openSharedBuild(readCode(code), null); await wait(100);
    const mine = s.builds.find((b) => b.name === "soak " + n);
    if (mine) await api("/api/builds/delete", { id: mine.id });
  }
  // 6) 모드 바꾸기 (PvP 데이터 복사본이 있을 때) → 다시 PvE
  if (n % 4 === 1) { await switchMode("pvp"); await switchMode("pve"); }
  // 7) 설정 창 탭 돌기
  openSettings("progress"); await wait(50);
  for (const tab of ["general", "about", "progress"]) { settingsTab = tab; renderSettings(); await wait(50); }
  document.getElementById("settings").close();
  // 8) 알림함 열고 닫기
  toggleAlerts(true); toggleAlerts(false);
  location.hash = ""; await until(() => !document.getElementById("home").hidden);
  return Math.round(performance.now() - t0);
})`;

async function main() {
  const tab = await json(`/json/new?${encodeURIComponent(URL_)}`, "PUT");
  ws = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.id && waiting.has(msg.id)) {
      const w = waiting.get(msg.id); waiting.delete(msg.id);
      msg.error ? w.reject(new Error(msg.error.message)) : w.resolve(msg.result);
      return;
    }
    // 화면 오류: 잡지 못한 오류·console.error
    if (msg.method === "Runtime.exceptionThrown") say({ type: "error", text: msg.params.exceptionDetails.exception?.description?.split("\n")[0] || msg.params.exceptionDetails.text });
    if (msg.method === "Runtime.consoleAPICalled" && msg.params.type === "error") say({ type: "error", text: msg.params.args.map((a) => a.value ?? a.description).join(" ").slice(0, 200) });
  };
  await send("Runtime.enable");
  await send("Performance.enable");
  await send("Page.enable");
  await send("Page.navigate", { url: URL_ });
  await sleep(4000);
  say({ type: "info", text: "Edge 연결, 화면 열림" });
  for (let n = 1; n <= ROUNDS; n++) {
    let ms = 0;
    try {
      const res = await send("Runtime.evaluate", { expression: `${ROUND}(${n})`, awaitPromise: true, returnByValue: true });
      if (res.exceptionDetails) say({ type: "error", text: `${n}바퀴: ` + (res.exceptionDetails.exception?.description?.split("\n")[0] || res.exceptionDetails.text) });
      ms = res.result?.value ?? 0;
    } catch (error) {
      say({ type: "error", text: `${n}바퀴: ${error.message}` });
    }
    await send("HeapProfiler.collectGarbage");
    await sleep(300);
    const metrics = Object.fromEntries((await send("Performance.getMetrics")).metrics.map((m) => [m.name, m.value]));
    say({ type: "round", round: n, ms, heapMB: Math.round(metrics.JSHeapUsedSize / 1e5) / 10, nodes: metrics.Nodes, listeners: metrics.JSEventListeners });
    if (PAUSE && n < ROUNDS) await sleep(PAUSE);
  }
  ws.close();
}

main().catch((error) => say({ type: "error", text: "도우미: " + error.message })).finally(() => { edge.kill(); process.exit(0); });
