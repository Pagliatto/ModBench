// 화면(자바스크립트) 오류 기록 (RaidBriefer errors.js 방식, report_log.py)
// 다른 화면 파일보다 먼저 읽혀서 모든 화면 오류를 잡는다.
// 서버에는 '우리 화면 파일 이름·줄·오류 종류'만 보낸다. 오류 문장·주소·화면 내용은 보내지 않음
// (문장에 아이템 이름이나 경로가 섞일 수 있음). 서버가 ERR-js-<파일>-<줄> 코드로 report.txt 에 적는다.
// 우리 파일이 아닌 곳에서 난 오류는 종류만: browser = 오류 내용 없이 브라우저가 알린 것, unknown = 그 밖
// 같이 보내는 것: 그때 보던 화면(home·build·settings), 미리 정해 둔 문장과 같을 때만 그 짧은 이름(hint)
(() => {
  const sent = new Map(); // 오류 → 마지막으로 보낸 시각
  let count = 0;
  const OUR_FRAME = /\/static\/(\w+)\.js(?:\?[^:\s)]*)?:(\d+):\d+/;
  const OUR_FILE = /\/static\/(\w+)\.js(?:\?.*)?$/;
  // 문장은 여기서만 보고, 맞으면 짧은 이름만 보낸다 (문장 자체는 보내지 않음)
  const HINTS = [[/^Script error\.?$/, "script-error"]];
  // 이 화면이 실제로 읽은 우리 파일 이름만 보낸다 (오류 문장에 섞인 이름이 나가지 않게)
  const ours = (name) => [...document.scripts].some((s) => OUR_FILE.exec(s.src)?.[1] === name);
  // 연결이 끊겼을 때 브라우저가 내는 문장 (WebView2·Chrome / Safari / Firefox)
  const NETWORK_FAIL = /^(Failed to fetch|Load failed|NetworkError when attempting to fetch resource\.?)$/;

  // 오류에 가장 가까운 우리 파일 줄 (스택 맨 위부터). 우리 파일이 없으면 난 곳의 종류
  function place(error, file, line, noObject) {
    const stack = error && typeof error.stack === "string" ? error.stack : "";
    for (const row of stack.split("\n")) {
      if (!/^\s+at\s/.test(row)) continue; // 첫 줄(오류 문장)은 건너뛰고 실제 호출 위치 줄만 본다
      const found = OUR_FRAME.exec(row);
      if (found && ours(found[1])) return [found[1], Number(found[2])];
    }
    const found = typeof file === "string" ? OUR_FILE.exec(file) : null;
    if (found && ours(found[1]) && Number.isInteger(line)) return [found[1], line];
    if (noObject) return ["browser", 0];
    return ["unknown", 0];
  }

  function screen() {
    try {
      if (document.getElementById("settings")?.open) return "settings";
      return document.getElementById("build")?.hidden === false ? "build" : "home";
    } catch (_) {
      return null;
    }
  }

  function hintOf(text) {
    const clean = String(text ?? "").replace(/^Uncaught\s+(?:\w+:\s+)?/, "");
    const found = HINTS.find(([rule]) => rule.test(clean));
    return found ? found[1] : null;
  }

  // message: 오류 내용 없이 브라우저가 알린 경우의 문장 (error 가 없을 때만 씀)
  function report(error, file, line, message, noObject) {
    try {
      const type = error && typeof error.name === "string" && /^[A-Za-z_]\w{0,59}$/.test(error.name) ? error.name : "Error";
      if (type === "AbortError") return; // 일부러 취소한 요청
      // 프로그램이 꺼지거나 다시 켜지는 중의 연결 실패는 오류가 아님 (문장은 여기서만 보고 보내지 않음)
      if (type === "TypeError" && NETWORK_FAIL.test(String(error && error.message))) return;
      // 서버가 이미 기록한 오류(서버 응답 문장으로 만든 오류)는 다시 보내지 않음 (home.js api)
      if (error && error.fromServer) return;
      const hint = hintOf(error && typeof error.message === "string" ? error.message : message);
      const [name, row] = place(error, file, line, noObject);
      const key = `${name}:${row}:${type}`;
      // 같은 오류는 1분에 한 번만 보냄 (서버도 1분에 한 번만 적음). 보내지 못하면 다음에 다시 보냄.
      // [확인했어요] 뒤에 같은 화면에서 또 나면 1분 뒤부터는 다시 알림함에 뜸. 한 화면에서 많아야 20번
      const now = Date.now();
      if (now - (sent.get(key) || -Infinity) < 60000 || count >= 20) return;
      sent.set(key, now);
      count++;
      const body = { file: name, line: row, type };
      // 자세한 오류 기록용 원문 (이 PC 의 user_data/error_detail.log 에만, report.txt 에는 안 들어감)
      const detail = [error && error.message ? String(error.message) : String(message || ""), error && error.stack ? String(error.stack) : ""].join("\n");
      body.detail = detail.slice(0, 4000);
      const where = screen();
      if (where) body.screen = where;
      if (hint) body.hint = hint;
      fetch("/api/report/js-error", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }).then((res) => { if (!res.ok) sent.delete(key); }).catch(() => sent.delete(key));
    } catch (_) {
      // 기록하다 생긴 문제로 화면을 더 망가뜨리지 않음
    }
  }

  window.addEventListener("error", (event) => {
    if (event.target && event.target !== window) return; // 그림·파일 못 받음은 화면 코드 오류가 아님
    report(event.error, event.filename, event.lineno, event.message, event.error == null);
  });
  window.addEventListener("unhandledrejection", (event) => report(event.reason, null, null, null, false));
})();
