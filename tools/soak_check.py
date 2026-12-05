r"""오래 켜 두는 시험 (soak, RaidBriefer tools/soak_check.py 방식을 ModBench 에 맞게). 이 PC 에서만, 인터넷 없이.

  .venv\Scripts\python.exe -X utf8 tools\soak_check.py --quick             (10바퀴, 쉬지 않음: 몇 분)
  .venv\Scripts\python.exe -X utf8 tools\soak_check.py --rounds 60 --pause 120   (약 2~3시간)

하는 일
- 이 파이썬 안에서 ModBench 서버를 따로 켬 (포트 8785). 설정·기록은 임시 폴더, tarkov.dev 데이터는 cache/ 의 **복사본**
  → 내 실제 설정·조립·신고 기록·캐시는 건드리지 않음
- 인터넷에 묻지 않음: 데이터 '바뀐 게 있나' 확인을 가짜로 바꿈 (보통 '그대로', DATA_CHANGE_EVERY 번째마다 '새 데이터' → 화면 새로 그리기 시험).
  켜 둔 동안 한 시간마다 확인하는 것도 몇 분마다로 줄여서 그 길을 자주 지나가게 함
- 게임 로그: 기본은 빈 폴더 (어느 PC 에서나 같게). --real-logs 면 이 PC 의 게임 로그를 읽기만 함
- 화면은 tools/soak_driver.mjs (Node 22 + Microsoft Edge, 화면 없이) 가 사람처럼 누름:
  홈 → 총 열기 → 부품 바꾸기·사진 크게·구하는 법 팝업 → 추천 만들기·적용 → 저장·코드 불러오기 → 모드 바꾸기 → 설정 창 → 홈 검색
- 바퀴마다 잼: 화면 메모리(JS heap, 쓰레기 치운 뒤)·DOM 수·서버 메모리(RSS)·서버 스레드 수·바퀴 시간·화면 오류·🔔 알림
- 끝에 판정: 마지막 5바퀴 가운데 값이 그 전 최고값 이하 = 오르다 멈춤 → 통과,
  넘으면 계속 오름 → 확인 필요. 서버 메모리 300MB 넘음·오류 1개라도 → 확인 필요
- 지난 기록 다시 판정: --judge build\soak\<시각>\rounds.json (메모리만, 오류는 그때 summary.txt)

결과: build/soak/<시각>/ (rounds.json, summary.txt). 다운로드·설치는 하지 않음 (Node·Edge 가 없으면 안내만)
"""

import argparse
import ctypes
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PORT = 8785
DATA_CHANGE_EVERY = 3        # 데이터 확인 N 번째마다 '새 데이터'로 (화면 새로 그리기 길)
CHECK_MINUTES = 3            # 켜 둔 동안 데이터 다시 확인 간격 (실제는 60분). --quick 은 20초
EDGE = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe"


def rss_mb() -> float:
    """이 프로세스(= 시험 서버)가 쓰는 메모리 (Working Set, MB)"""
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]
    c = Counters()
    c.cb = ctypes.sizeof(c)
    get_info = ctypes.windll.psapi.GetProcessMemoryInfo
    get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]  # 64비트에서 핸들이 잘리지 않게
    current = ctypes.windll.kernel32.GetCurrentProcess
    current.restype = wintypes.HANDLE
    get_info(current(), ctypes.byref(c), c.cb)
    return c.WorkingSetSize / 1e6


def prepare(work: Path, real_logs: bool) -> None:
    """임시 폴더: 데이터 복사본 + 빈 설정 (게임 폴더는 빈 폴더 또는 자동 찾기)"""
    src = ROOT / "cache"
    if not (src / "pve_items.json").exists():
        sys.exit("[!] cache/ 에 데이터가 없어요. 프로그램을 한 번 켜서 데이터를 받은 뒤 다시 실행하세요.")
    shutil.copytree(src, work / "cache", ignore=shutil.ignore_patterns("log_index.json", "*.tmp"))
    (work / "user_data").mkdir()
    (work / "no_game").mkdir()
    settings = {"playerLevel": 30, "gameDir": "" if real_logs else str(work / "no_game")}
    (work / "user_data" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    # 확인 시각을 지금으로 (복사본이 오래돼도 켜자마자 받으러 가지 않게, 확인은 아래 가짜가 함)
    for meta in (work / "cache").glob("_meta*.json"):
        data = json.loads(meta.read_text(encoding="utf-8"))
        data["checked_at"] = time.time()
        meta.write_text(json.dumps(data), encoding="utf-8")


def start_server(work: Path, check_minutes: float):
    """임시 폴더를 쓰도록 바꾼 뒤 서버를 이 프로세스의 스레드로 켬. (서버 모듈, 바퀴 기록용 상태) 를 돌려줌"""
    from app import paths
    paths.HOME_DIR = work
    paths.USER_DIR = work / "user_data"
    paths.CACHE_DIR = work / "cache"
    from app import report_log, settings, tarkov_api  # 위에서 바꾼 경로를 쓰도록 이 순서로
    settings.SETTINGS_FILE = paths.USER_DIR / "settings.json"
    report_log.USER_DIR = paths.USER_DIR
    report_log.JSON_FILE = paths.USER_DIR / "report.json"
    report_log.TEXT_FILE = paths.USER_DIR / "report.txt"
    tarkov_api.CACHE_DIR = paths.CACHE_DIR
    tarkov_api.META_FILE = paths.CACHE_DIR / "_meta.json"
    tarkov_api.CHECK_HOURS = check_minutes / 60
    tarkov_api.AUTO_LOOK_SECONDS = min(30, check_minutes * 60 / 4)
    import logging
    logging.getLogger("werkzeug").setLevel(logging.ERROR)  # 요청마다 찍히는 줄은 숨김 (오류만)

    calls = {"n": 0, "changed": 0}

    def fake_fetch(name, etag, src):
        """인터넷 대신: 보통 '그대로(304)', DATA_CHANGE_EVERY 번째 확인마다 items 를 '새 데이터'로 (내용은 같음)"""
        if name == "items":
            calls["n"] += 1
            if calls["n"] % DATA_CHANGE_EVERY == 0:
                calls["changed"] += 1
                data = json.loads(tarkov_api._cache_path(name, src).read_text(encoding="utf-8"))
                return data, f"soak-{calls['n']}"
        return None, etag or "soak"

    tarkov_api._fetch_if_changed = fake_fetch
    from werkzeug.serving import make_server
    from app import server
    server.report_log.install_hooks()
    server.report_log.started()
    srv = make_server(server.HOST, PORT, server.app, threaded=True)
    threading.Thread(target=srv.serve_forever, name="soak-server", daemon=True).start()
    server.tarkov_api.update_in_background()
    server.catalog.refresh_quests(force=True)
    return srv, calls


LAST = 5          # 마지막 몇 바퀴를 볼지
RSS_LIMIT = 300   # 서버 메모리가 한 번이라도 이걸 넘으면 실패 (MB)
# 이만큼은 흔들림으로 봄 (--quick 은 비교할 앞 바퀴가 3개뿐이라 0.1MB 차이에도 걸렸음)
NOISE = {"heapMB": 0.5, "nodes": 100, "rssMB": 5.0, "threads": 0, "ms": 500}


def summarize(rows: list, errors: list) -> tuple[str, bool]:
    """판정: 오르다 멈추면 통과, 계속 오르면 실패.
    마지막 LAST 바퀴의 가운데 값이 그 전 바퀴들(예열 제외)의 최고값 이하면 OK.
    계단처럼 올랐다가 머물거나 내려오는 것은 통과 (화면·데이터 캐시가 한 번 차는 것)"""
    lines, ok = [], True
    n = len(rows)
    warm = 2 if n > LAST + 3 else 0  # 처음 2바퀴는 화면 캐시가 차는 중이라 뺌
    before, last = rows[warm:-LAST], rows[-LAST:]
    if not before:
        lines.append(f"바퀴 {n}개: 비교하려면 {LAST + 1}바퀴 이상 필요 (오류만 봄)")
    else:
        lines.append(f"바퀴 {n}개: 마지막 {len(last)}바퀴 가운데 값 vs 그 전 {len(before)}바퀴 최고값 (처음 {warm}개는 예열로 뺌)")
        for key, noise in NOISE.items():
            top = max(r[key] for r in before)
            mid = statistics.median(r[key] for r in last)
            bad = mid > top + noise
            ok &= not bad
            lines.append(f"  {key:8} 전 최고 {top:10.1f}  마지막 가운데 {mid:10.1f}  {'⚠ 계속 오름' if bad else 'OK'}")
    peak = max(r["rssMB"] for r in rows)
    over = peak > RSS_LIMIT
    ok &= not over
    lines.append(f"  서버 메모리 최고 {peak:.1f}MB (한계 {RSS_LIMIT}MB) {'⚠ 넘음' if over else 'OK'}")
    if errors:
        ok = False
        lines.append(f"  화면·서버 오류 {len(errors)}개:")
        lines += [f"    - {e}" for e in errors[:20]]
    else:
        lines.append("  화면·서버 오류 0개 OK")
    lines.append("결과: " + ("통과" if ok else "확인 필요"))
    return "\n".join(lines), ok


def remove_work(work: Path) -> None:
    """임시 폴더 지우기. Edge 는 본 프로그램을 끈 뒤에도 도우미 프로세스가 잠깐 캐시 파일을 잡고 있음
    (2026-12-05: 바로 지우다 'WinError 32' 로 멈춰 결과를 못 남김) → 몇 초 기다리며 다시, 끝내 안 되면 남겨 두고 안내만"""
    for _ in range(20):
        try:
            shutil.rmtree(work)
            return
        except FileNotFoundError:
            return
        except OSError:
            time.sleep(0.5)
    shutil.rmtree(work, ignore_errors=True)
    if work.exists():
        print(f"  [i] 임시 폴더 일부를 못 지웠어요 (Edge 가 아직 잡고 있음, 시험 결과와 상관없음): {work}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=30)
    ap.add_argument("--pause", type=int, default=60, help="바퀴 사이 쉬는 초 (화면이 5초마다 묻는 길·한 시간마다 확인 길을 지나가게)")
    ap.add_argument("--quick", action="store_true", help="10바퀴, 쉬지 않음")
    ap.add_argument("--real-logs", action="store_true", help="이 PC 의 게임 로그를 읽기만 함 (기본은 빈 폴더)")
    ap.add_argument("--judge", type=Path, help="시험은 하지 않고 지난 rounds.json 을 지금 기준으로 다시 판정")
    args = ap.parse_args()
    if args.judge:
        text, ok = summarize(json.loads(args.judge.read_text(encoding="utf-8")), [])
        print(text + "\n(오류 수는 이 기록에 없음: 같은 폴더 summary.txt 를 보세요)")
        sys.exit(0 if ok else 1)
    if args.quick:
        args.rounds, args.pause = 10, 0
    if not EDGE.exists():
        sys.exit(f"[!] Microsoft Edge 가 없어요: {EDGE}")
    if subprocess.run(["node", "--version"], capture_output=True).returncode != 0:
        sys.exit("[!] Node.js 22 이상이 필요해요")

    out = ROOT / "build" / "soak" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    work = Path(tempfile.mkdtemp(prefix="modbench-soak-"))
    try:
        prepare(work, args.real_logs)
        srv, calls = start_server(work, 1 / 3 if args.quick else CHECK_MINUTES)
        from app import report_log
        print(f"시험 서버 http://127.0.0.1:{PORT}  임시 폴더 {work}")
        driver = subprocess.Popen(
            ["node", str(ROOT / "tools" / "soak_driver.mjs"), "--url", f"http://127.0.0.1:{PORT}/",
             "--rounds", str(args.rounds), "--pause", str(args.pause), "--edge", str(EDGE), "--profile", str(work / "edge")],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        rows, errors = [], []
        started = time.time()
        for line in driver.stdout:
            line = line.strip()
            if not line.startswith("{"):
                print("  [화면]", line)
                continue
            msg = json.loads(line)
            if msg.get("type") == "error":
                errors.append(msg["text"])
                print("  [화면 오류]", msg["text"])
                continue
            if msg.get("type") != "round":
                continue
            server_errors = report_log.unacked_errors()
            for e in server_errors:
                text = f"서버 {e['code']} ({e['type']})"
                if text not in errors:
                    errors.append(text)
            row = {**msg, "rssMB": round(rss_mb(), 1), "threads": threading.active_count(),
                   "dataChecks": calls["n"], "dataChanged": calls["changed"], "elapsedMin": round((time.time() - started) / 60, 1)}
            rows.append(row)
            print(f"  {row['round']:3}바퀴 {row['ms']:6}ms  화면 {row['heapMB']:6.1f}MB DOM {row['nodes']:5}  "
                  f"서버 {row['rssMB']:6.1f}MB 스레드 {row['threads']:2}  데이터 확인 {row['dataChecks']}(새 {row['dataChanged']})")
        driver.wait()
        srv.shutdown()
        # 몇 시간 도는 동안 build/ 가 지워질 수 있음 (exe 만들기·업데이트 시험이 build/ 를 비움) → 저장 직전에 다시 만듦
        out.mkdir(parents=True, exist_ok=True)
        report = (work / "user_data" / "report.txt")
        if report.exists():
            shutil.copy(report, out / "report.txt")
    finally:
        remove_work(work)
    (out / "rounds.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    if not rows:
        sys.exit("[!] 바퀴 기록이 없어요 (화면 조작 도우미가 시작하지 못함). 위 [화면] 줄을 보세요.")
    text, ok = summarize(rows, errors)
    (out / "summary.txt").write_text(text, encoding="utf-8")
    print("\n" + text + f"\n기록: {out}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
