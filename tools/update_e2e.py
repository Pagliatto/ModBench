"""실제 exe 자동 업데이트 시험 (배포 전 필수. RaidBriefer tools/update_e2e.py 를 이름만 바꿔 가져옴, 2026-12-01)

배포할 zip 을 시험 폴더에 설치 → 이 PC 안의 가짜 '최신 릴리스'(v9.9.9, 같은 빌드 + 표식 파일)를 알려 줌
→ 설치된 exe 에서 실제 '지금 업데이트' → 그 버전의 도우미(update_helper.cmd)가 파일을 바꾸고 다시 켜는지 확인.

  .venv\\Scripts\\python.exe -X utf8 tools\\update_e2e.py build\\ModBench-v1.0.11-windows.zip

확인: 새 파일로 바뀜(표식) · installed.ok · update_failed.txt 없음 · user_data 보존 · 다시 켜짐.
옛 버전에서 새 버전으로의 시험이 필요하면 --from 에 옛 zip 을 주면 됨 (옛 버전의 도우미로 새 zip 설치).
"""
import argparse
import contextlib
import hashlib
import http.server
import json
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST_DIR = ROOT / "build" / "UPDATE-E2E"
RESULT_FILE = ROOT / "build" / "UPDATE-E2E-last.txt"
APP_PORT = 8791
MARKER = "ModBench/_internal/UPDATE_E2E_MARKER.txt"
CHECK_NAMES = (
    "옛 버전이 켜지고 새 버전(9.9.9)을 찾음",
    "업데이트 누르면 프로그램이 닫힘",
    "도우미가 바꾼 뒤 다시 켜짐",
    "새 파일로 바뀜 (표식 파일)",
    "설치 완료 표식 installed.ok",
    "실패 표시 없음 (update_failed.txt)",
    "되돌리기 없음 (rollback.ok)",
    "user_data 보존",
)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get_json(url: str, method: str = "GET", timeout: float = 3):
    req = urllib.request.Request(url, method=method, data=b"{\"confirm\": true}" if method == "POST" else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read() or b"{}")


def wait_until(fn, seconds: float, step: float = 0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            value = fn()
            if value:
                return value
        except Exception:
            pass
        time.sleep(step)
    return None


def kill_test_processes() -> None:
    # 끝의 구분자로 UPDATE-E2E-other 같은 이웃 폴더가 선택되지 않게 함.
    # EncodedCommand는 한글·공백·따옴표 경로를 보존하고 조회 프로세스의
    # 명령줄 자체가 시험 경로에 일치하는 것도 막음.
    import base64

    folder = (str(TEST_DIR.resolve()).rstrip("\\/") + "\\").replace("'", "''")
    ps = f"""
$ErrorActionPreference = 'Stop'
$folder = '{folder}'
$targets = @(Get-CimInstance Win32_Process | Where-Object {{
    $_.ProcessId -ne $PID -and (
        ([string]$_.ExecutablePath).Replace('/', '\\').IndexOf($folder, [StringComparison]::OrdinalIgnoreCase) -ge 0 -or
        ([string]$_.CommandLine).Replace('/', '\\').IndexOf($folder, [StringComparison]::OrdinalIgnoreCase) -ge 0
    )
}})
$failures = @()
foreach ($target in $targets) {{
    try {{ Stop-Process -Id $target.ProcessId -Force -ErrorAction Stop }}
    catch {{
        if (Get-Process -Id $target.ProcessId -ErrorAction SilentlyContinue) {{
            $failures += [string]$_
        }}
    }}
}}
if ($failures.Count) {{ throw ($failures -join '; ') }}
"""
    encoded = base64.b64encode(ps.encode("utf-16le")).decode("ascii")
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        capture_output=True, text=True, errors="replace", timeout=30,
    )
    if result.returncode:
        raise RuntimeError("시험 프로세스 종료 실패: " + result.stderr.strip())


def remove_test_dir() -> None:
    for attempt in range(5):
        try:
            if TEST_DIR.exists():
                shutil.rmtree(TEST_DIR)
            return
        except OSError as exc:
            if attempt == 4:
                raise RuntimeError(
                    f"시험 폴더 삭제 실패: 잠금 또는 접근 권한을 확인하세요. 파일: {exc.filename or TEST_DIR} ({exc})"
                ) from None
            time.sleep(0.5)


def run_checks(completed: dict) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("new_zip", help="배포할 zip (새 버전)")
    ap.add_argument("--from", dest="old_zip", help="설치해 둘 옛 버전 zip (없으면 new_zip 자체로 시험)")
    ap.add_argument("--plain", action="store_true", help="띄어쓰기·한글 없는 설치 경로로 시험")
    args = ap.parse_args()
    new_zip = Path(args.new_zip).resolve()
    old_zip = Path(args.old_zip).resolve() if args.old_zip else new_zip

    remove_test_dir()
    install = TEST_DIR / ("plain" if args.plain else "설치 폴더")  # 기본은 한글·공백 경로 일부러 (어느 PC에서나 같은 동작)
    serve = TEST_DIR / "release"
    serve.mkdir(parents=True)
    with zipfile.ZipFile(old_zip) as z:
        z.extractall(install)
    app_dir = install / "ModBench"
    exe = app_dir / "ModBench.exe"
    (app_dir / "user_data").mkdir(exist_ok=True)
    (app_dir / "user_data" / "e2e_keep.txt").write_text("keep", encoding="utf-8")

    # 가짜 새 버전: 배포 zip + 표식 파일
    fake = serve / "ModBench-v9.9.9-windows.zip"
    with zipfile.ZipFile(new_zip) as src, zipfile.ZipFile(fake, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            dst.writestr(item, src.read(item.filename))
        dst.writestr(MARKER, "updated")
    data = fake.read_bytes()
    port = free_port()
    (serve / "latest.json").write_text(json.dumps({
        "tag_name": "v9.9.9", "html_url": f"http://127.0.0.1:{port}/",
        "assets": [{"name": fake.name, "size": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                    "browser_download_url": f"http://127.0.0.1:{port}/{fake.name}"}],
    }), encoding="utf-8")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(serve), **kw)

        def log_message(self, *a):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), Quiet)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    env = dict(**__import__("os").environ, MODBENCH_UPDATE_API=f"http://127.0.0.1:{port}/latest.json")
    base = f"http://127.0.0.1:{APP_PORT}"
    results = []

    def check(name, ok, detail=""):
        results.append(ok)
        completed[name] = bool(ok)
        print(("OK  " if ok else "실패 ") + name + (f" ({detail})" if detail else ""))

    try:
        # 사용자가 켜는 것처럼 Windows(WMI)로 실행: 시험 도구의 프로세스 묶음(job)에 들어가면
        # 프로그램이 꺼질 때 도우미까지 같이 꺼져 실제와 다르게 실패함 (2026-11-21 확인)
        launcher = TEST_DIR / "launch.cmd"
        launcher.write_text("@echo off\r\nchcp 65001 >nul\r\n"
                            f'set "MODBENCH_UPDATE_API={env["MODBENCH_UPDATE_API"]}"\r\n'
                            f'start "" /D "{app_dir}" "{exe}" --port {APP_PORT}\r\n', encoding="utf-8")
        ps = (f"Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{{"
              f"CommandLine='cmd.exe /c \"\"{launcher}\"\"'; CurrentDirectory='{TEST_DIR}'}} | Out-Null")
        launched = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                                  capture_output=True, text=True, errors="replace")
        if launched.stdout:
            print(launched.stdout, end="")
        if launched.stderr:
            print(launched.stderr, end="", file=sys.stderr)
        launched.check_returncode()
        state = wait_until(lambda: (s := get_json(base + "/api/update")) and s.get("available") and s, 90)
        check("옛 버전이 켜지고 새 버전(9.9.9)을 찾음", bool(state), str(state and state.get("current")))
        if not state:
            return 1
        get_json(base + "/api/update/apply", "POST")
        # 프로그램이 꺼졌다가 → 도우미가 바꾸고 → 다시 켜짐
        # 도우미는 --port 없이 다시 켜므로 포트가 아니라 '시험 폴더 exe 프로세스'로 확인
        went_down = wait_until(lambda: not _running(exe), 60)
        check("업데이트 누르면 프로그램이 닫힘", bool(went_down))
        back = wait_until(lambda: _running(exe), 120)
        check("도우미가 바꾼 뒤 다시 켜짐", bool(back))
        time.sleep(3)
        work = app_dir / "_update"
        check("새 파일로 바뀜 (표식 파일)", (install / MARKER).exists())
        check("설치 완료 표식 installed.ok", (work / "installed.ok").exists())
        check("실패 표시 없음 (update_failed.txt)", not (app_dir / "user_data" / "update_failed.txt").exists(),
              (app_dir / "user_data" / "update_failed.txt").read_text(encoding="utf-8").strip()
              if (app_dir / "user_data" / "update_failed.txt").exists() else "")
        check("되돌리기 없음 (rollback.ok)", not (work / "rollback.ok").exists())
        check("user_data 보존", (app_dir / "user_data" / "e2e_keep.txt").exists())
    finally:
        httpd.shutdown()
    print(f"\n{'모두 통과' if all(results) else '실패 있음'} ({sum(results)}/{len(results)})")
    return 0 if all(results) else 1


class Tee:
    def __init__(self, console, log):
        self.console = console
        self.log = log

    def write(self, text):
        self.log.write(text)
        self.log.flush()
        self.console.write(text)
        return len(text)

    def flush(self):
        self.log.flush()
        self.console.flush()


def main() -> int:
    completed = {}
    status = 1
    try:
        RESULT_FILE.parent.mkdir(parents=True, exist_ok=True)
        with RESULT_FILE.open("w", encoding="utf-8") as log:
            with contextlib.redirect_stdout(Tee(sys.stdout, log)), contextlib.redirect_stderr(Tee(sys.stderr, log)):
                try:
                    kill_test_processes()
                    status = run_checks(completed)
                except (Exception, KeyboardInterrupt) as exc:
                    print(f"시험 중단: {type(exc).__name__}: {exc}")
                    status = 1
                finally:
                    try:
                        kill_test_processes()
                    except (Exception, KeyboardInterrupt) as exc:
                        print(f"종료 정리 실패: {type(exc).__name__}: {exc}")
                        status = 1
                    for name in CHECK_NAMES:
                        if name not in completed:
                            print(f"미실행 {name} (시험이 완료되기 전에 중단됨)")
                    print(f"최종 결과: {'통과' if status == 0 else '실패'} "
                          f"({sum(completed.values())}/{len(CHECK_NAMES)}), 결과 파일: {RESULT_FILE}")
    except OSError as exc:
        print(f"결과 파일 기록 실패: {RESULT_FILE} ({exc})", file=sys.stderr)
        return 1
    return status


def _running(exe: Path) -> bool:
    ps = f"@(Get-Process | Where-Object {{ $_.Path -eq '{exe}' }}).Count"
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
    return out.isdigit() and int(out) > 0


def _alive(base: str) -> bool:
    try:
        get_json(base + "/api/update", timeout=1.5)
        return True
    except Exception:
        return False


if __name__ == "__main__":
    sys.exit(main())
