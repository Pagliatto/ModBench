r"""README 화면 사진 다시 찍기 (RaidBriefer tools/readme_screenshots.mjs 방식). 이 PC 에서만, 인터넷 없이.

  .venv\Scripts\python.exe -X utf8 tools\readme_screenshots.py

- 이 파이썬 안에서 ModBench 서버를 따로 켬 (포트 8786). 설정은 임시 폴더의 **깨끗한 시험 설정**
  (내 레벨·즐겨찾기·저장한 조립이 사진에 나오지 않게), tarkov.dev 데이터는 cache/ 의 **복사본**
- 인터넷에 묻지 않음 (데이터 확인은 '그대로' 로 바꿈)
- 화면은 tools/readme_screenshots.mjs (Node 22 + Microsoft Edge, 화면 없이) 가 1920x1080 으로 찍음
  → docs/screenshots/<ko|en>/home.png · build.png · recommend.png
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PORT = 8786
EDGE = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe"
# 사진용 시험 설정: 중간쯤 진행한 사람 (상인 레벨이 섞여 있어 '지금 살 수 있음 / 조건 필요'가 같이 보이게)
SETTINGS = {"playerLevel": 30, "traders": {}, "setupModes": ["pve", "pvp", "season"], "mode": "pve"}
TRADER_LEVELS = {"prapor": 3, "therapist": 2, "skier": 2, "peacekeeper": 3, "mechanic": 2, "ragman": 2, "jaeger": 2, "ref": 1}


def prepare(work: Path) -> None:
    src = ROOT / "cache"
    if not (src / "pve_items.json").exists():
        sys.exit("[!] cache/ 에 데이터가 없어요. 프로그램을 한 번 켜서 데이터를 받은 뒤 다시 실행하세요.")
    shutil.copytree(src, work / "cache", ignore=shutil.ignore_patterns("log_index.json", "*.tmp"))
    (work / "user_data").mkdir()
    (work / "no_game").mkdir()
    traders = json.loads((src / "pve_traders.json").read_text(encoding="utf-8"))
    traders = traders.get("traders", traders) if isinstance(traders, dict) else traders
    rows = traders.values() if isinstance(traders, dict) else traders
    levels = {t["id"]: TRADER_LEVELS[t.get("normalizedName")] for t in rows
              if isinstance(t, dict) and t.get("normalizedName") in TRADER_LEVELS}
    settings = dict(SETTINGS, traders=levels, gameDir=str(work / "no_game"))
    (work / "user_data" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    for meta in (work / "cache").glob("_meta*.json"):  # 확인 시각을 지금으로 (켜자마자 받으러 가지 않게)
        data = json.loads(meta.read_text(encoding="utf-8"))
        data["checked_at"] = time.time()
        meta.write_text(json.dumps(data), encoding="utf-8")


def start_server(work: Path):
    from app import paths
    paths.HOME_DIR = work
    paths.USER_DIR = work / "user_data"
    paths.CACHE_DIR = work / "cache"
    from app import report_log, settings, tarkov_api, updater  # 위에서 바꾼 경로를 쓰도록 이 순서로
    settings.SETTINGS_FILE = paths.USER_DIR / "settings.json"
    report_log.USER_DIR = paths.USER_DIR
    report_log.JSON_FILE = paths.USER_DIR / "report.json"
    report_log.TEXT_FILE = paths.USER_DIR / "report.txt"
    report_log.DETAIL_FILE = paths.USER_DIR / "error_detail.log"
    tarkov_api.CACHE_DIR = paths.CACHE_DIR
    tarkov_api.META_FILE = paths.CACHE_DIR / "_meta.json"
    tarkov_api._fetch_if_changed = lambda name, etag, src: (None, etag or "shot")  # 인터넷 대신 '그대로'
    updater.check_in_background = lambda *a, **k: None  # 새 버전 띠가 사진에 나오지 않게
    import logging
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    from werkzeug.serving import make_server
    from app import server
    srv = make_server(server.HOST, PORT, server.app, threaded=True)
    threading.Thread(target=srv.serve_forever, name="shot-server", daemon=True).start()
    server.tarkov_api.update_in_background()
    return srv


def main() -> None:
    node = shutil.which("node")
    if not node or not EDGE.exists():
        sys.exit("[!] Node.js 와 Microsoft Edge 가 있어야 해요 (설치는 하지 않음)")
    work = Path(tempfile.mkdtemp(prefix="modbench-shot-"))
    try:
        prepare(work)
        srv = start_server(work)
        for lang in ("ko", "en"):
            out = ROOT / "docs" / "screenshots" / lang
            out.mkdir(parents=True, exist_ok=True)
            result = subprocess.run([node, str(ROOT / "tools" / "readme_screenshots.mjs"), "--url", f"http://127.0.0.1:{PORT}/",
                                     "--out", str(out), "--lang", lang, "--edge", str(EDGE),
                                     "--profile", str(work / f"edge-{lang}")], cwd=ROOT)
            if result.returncode:
                sys.exit(f"[!] {lang} 사진을 찍지 못했어요")
        srv.shutdown()
        print("끝: docs/screenshots/ko · en")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
