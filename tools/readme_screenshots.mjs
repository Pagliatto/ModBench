// README 화면 사진 찍기 도우미 (tools/readme_screenshots.py 가 부름). Node 22 (내장 WebSocket) + Microsoft Edge (화면 없이)
//   --url <시험 서버> --out <폴더> --lang ko|en --edge <msedge.exe> --profile <임시 폴더>
// 화면 글자가 아니라 앱의 함수(state, builder, openRecommend …)로 조작해 언어와 상관없이 같음. 다운로드·설치는 하지 않음

import { spawn } from "node:child_process";
import { writeFileSync } from "node:fs";
import { setTimeout as sleep } from "node:timers/promises";

const args = Object.fromEntries(process.argv.slice(2).reduce((acc, v, i, all) => (v.startsWith("--") ? [...acc, [v.slice(2), all[i + 1]]] : acc), []));
const DEBUG_PORT = 9334;
const edge = spawn(args.edge, [
  "--headless=new", "--hide-scrollbars", `--remote-debugging-port=${DEBUG_PORT}`, `--user-data-dir=${args.profile}`,
  "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--window-size=1920,1080", "about:blank",
], { stdio: "ignore" });

let target;
for (let i = 0; i < 50 && !target; i++) {
  await sleep(200);
  try { target = (await (await fetch(`http://127.0.0.1:${DEBUG_PORT}/json`)).json()).find((t) => t.type === "page"); } catch {}
}
if (!target) { console.error("Edge DevTools 에 연결하지 못함"); edge.kill(); process.exit(1); }
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let nextId = 0;
const waiting = new Map();
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (waiting.has(d.id)) { waiting.get(d.id)(d); waiting.delete(d.id); } };
const send = (method, params = {}) => new Promise((r) => { const id = ++nextId; waiting.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
async function js(expression) {
  const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || "화면 코드 오류");
  return r.result?.result?.value;
}
const UNTIL = `const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (ok, ms = 30000) => { const t = Date.now(); while (!ok()) { if (Date.now() - t > ms) throw new Error("기다림 시간 초과"); await wait(100); } };`;

await send("Emulation.setDeviceMetricsOverride", { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url: `${args.url}?lang=${args.lang}` });

const shots = [
  // 홈: 총 목록 (돌격소총 종류를 골라 사진이 큰 총이 위에 오게)
  ["home", `(async () => { ${UNTIL}
    await until(() => typeof state !== "undefined" && state.data && !document.getElementById("home").hidden);
    await wait(1500); })()`],
  // 조립: M4A1, 조준경 자리를 골라 오른쪽에 부품 목록
  ["build", `(async () => { ${UNTIL}
    const gun = state.data.guns.find((g) => g.id === "5447a9cd4bdc2dbd208b4567") || state.data.guns[0];
    location.hash = "gun/" + gun.id; await until(() => typeof builder !== "undefined" && builder.data && builder.data.gun.id === gun.id);
    const row = treeRows(builder.build).find((r) => r.slot.allowed.length > 20 && !r.partId) || treeRows(builder.build)[3];
    builder.selPath = row.path; builder.centerCurrent = true; renderTree(); renderPick();
    await wait(2500); })()`],
  // 조건 맞춤 추천: 창 열기 → 만들기 → 후보 3개
  ["recommend", `(async () => { ${UNTIL}
    await openRecommend(); await until(() => document.querySelector("#recBody .rec-make"));
    document.querySelector("#recBody .rec-make").click();
    await until(() => document.querySelector("#recBody .rec-card"), 60000); await wait(800); })()`],
];

let failed = false;
for (const [name, code] of shots) {
  try {
    await js(code);
    if (name !== "recommend") await js(`document.querySelectorAll("dialog[open]").forEach((d) => d.close())`);
    await sleep(300);
    const r = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(`${args.out}/${name}.png`, Buffer.from(r.result.data, "base64"));
    console.log("saved", args.lang, name);
  } catch (e) {
    console.error(`${name}: ${e.message}`);
    failed = true;
  }
}
ws.close();
edge.kill();
process.exit(failed ? 1 : 0);
