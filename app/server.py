"""ModBench 화면 서버 (Flask). 이 PC 안에서만 열리는 작은 웹 서버.

- 프로그램 창(app/window.py)도, 브라우저 방식(run-in-browser.bat)도 이 서버의 화면을 보여 줌
- 주소: http://127.0.0.1:8775  (RaidBriefer 8765 와 겹치지 않게 다른 번호)

실행: python -m app.server [--open] [--port 번호]
"""

import atexit
import json
import platform
import re
import secrets
import threading
import time

from flask import Flask, abort, g, jsonify, render_template, request, url_for
from werkzeug.exceptions import HTTPException

from app import alerts, catalog, i18n, paths, recommend, report_log, settings, tarkov_api, updater
from app.version import VERSION

HOST = "127.0.0.1"  # 이 PC 에서만 열림
PORT = 8775
APP_NAME = "ModBench"  # /api/state 대답으로 '우리 서버'인지 알아봄

app = Flask(__name__)
# 화면 파일(JS·CSS)은 매번 바뀌었는지 확인 (안 바뀌었으면 304 로 가볍게). 업데이트 뒤 옛 화면이 남지 않게
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

LOCAL_HOSTS = ("127.0.0.1", "localhost")


@app.context_processor
def static_versions():
    """화면 파일 주소 끝에 ?v=<바뀐 시각> 을 붙임 → 파일이 바뀌면 주소가 달라져 브라우저가 옛 저장본을 못 씀
    (프로그램 창 WebView2 도 화면 파일을 저장해 두기 때문, 업데이트 뒤 옛 화면 방지)"""
    def static_url(filename: str) -> str:
        try:
            version = int((paths.APP_DIR / "static" / filename).stat().st_mtime)
        except OSError:
            version = 0
        return url_for("static", filename=filename, v=version)
    return {"static_url": static_url}


@app.before_request
def require_local_page():
    """이 PC 의 우리 화면에서 온 요청만 받는다 (모든 주소).
    다른 웹사이트가 자기 도메인을 127.0.0.1 로 바꿔(DNS 리바인딩) 우리 서버를 부르지 못하게
    Host 는 127.0.0.1·localhost 만(포트는 상관없음), Origin 은 없거나 자기 주소만"""
    if request.remote_addr not in ("127.0.0.1", "::1") or request.host.split(":")[0].lower() not in LOCAL_HOSTS:
        abort(403)
    if request.headers.get("Origin") not in (None, request.host_url.rstrip("/")):
        abort(403)


class _ModeLock:
    """모드 바꾸기(쓰기)와 화면용 응답 만들기(읽기)가 겹치지 않게 (검수 12).
    응답을 만드는 동안 모드가 바뀌면 PvE 총 정보에 PvP 상인 정보가 섞일 수 있음 → 모드 바꾸기는 진행 중인 응답이 끝나길 기다림.
    응답끼리는 동시에 됨. 바꾸기를 기다리는 동안 새 응답은 바꾼 뒤로 미룸 (바꾸기가 계속 밀리지 않게)"""

    def __init__(self):
        self._cond = threading.Condition()
        self._readers = 0
        self._writing = False
        self._waiting_writers = 0

    def read_acquire(self):
        with self._cond:
            while self._writing or self._waiting_writers:
                self._cond.wait()
            self._readers += 1

    def read_release(self):
        with self._cond:
            self._readers -= 1
            if not self._readers:
                self._cond.notify_all()

    def write_acquire(self):
        with self._cond:
            self._waiting_writers += 1
            while self._writing or self._readers:
                self._cond.wait()
            self._waiting_writers -= 1
            self._writing = True

    def write_release(self):
        with self._cond:
            self._writing = False
            self._cond.notify_all()


_mode_lock = _ModeLock()
MODE_FREE_PATHS = ("/api/mode", "/static/")  # 모드 바꾸기 자신, 화면 파일은 잠그지 않음


@app.before_request
def hold_mode():
    """응답을 만드는 동안 게임 모드를 고정 (짝: release_mode)"""
    if not request.path.startswith(MODE_FREE_PATHS):
        _mode_lock.read_acquire()
        g.mode_held = True


@app.teardown_request
def release_mode(error=None):
    if g.pop("mode_held", False):
        _mode_lock.read_release()


def _page_lang() -> str:
    """화면 언어. 화면은 늘 ?lang=… 을 붙여 부름 (시험용으로 주소에 직접 붙여도 됨). 없으면 설정 → 윈도우 언어"""
    lang = request.args.get("lang")
    return lang if lang in i18n.LANGS else i18n.current_lang()


@app.route("/")
def home():
    lang = _page_lang()
    return render_template("index.html", lang=lang, i18n=i18n.bundle(lang),
                           t=lambda key, **v: i18n.t(key, lang, **v))


@app.route("/api/state")
def api_state():
    """서버가 켜져 있는지 확인용 (창이 '이미 켜진 서버'를 알아볼 때 씀)"""
    return jsonify({"app": APP_NAME, "status": "ok"})


@app.route("/api/data")
def api_data():
    """tarkov.dev 데이터 상태 (화면 아래 줄) + 끝낸 퀘스트 상태 (위쪽 줄). 화면이 몇 초마다 부름 → 로그도 가끔 다시 확인"""
    catalog.refresh_quests()
    tarkov_api.auto_update()  # 켜 둔 동안 한 시간마다 dev 데이터(가격 등)도 새로 확인
    # 화면이 실제로 뜬 뒤의 요청 = 정상 시작 → 업데이트 직후라면 옛 버전 백업 정리 (updater.cleanup)
    updater.cleanup(started=True)
    return jsonify({**tarkov_api.status(_page_lang()), "quests": catalog.quest_status(), "update": updater.state()})


@app.post("/api/data/refresh")
def api_data_refresh():
    """'다시 받기' 버튼: 시간 간격을 무시하고 지금 확인 (끝날 때까지 기다림)"""
    _json_body()
    try:
        tarkov_api.update_all(force=True)
    except tarkov_api.DataError:
        return jsonify(tarkov_api.status(_page_lang())), 503  # 안내 문장은 status 가 화면 언어로 만듦
    return jsonify(tarkov_api.status(_page_lang()))


def _json_body() -> dict:
    """POST 본문은 JSON 사전만 (다른 사이트의 단순 폼 전송 막기)"""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        abort(400)
    return body


@app.errorhandler(tarkov_api.DataError)
def data_error(error):
    """데이터가 없을 때: 안내는 화면 언어로 (DataError 문장은 윈도우 언어라 쓰지 않음)"""
    status = tarkov_api.status(_page_lang())
    return jsonify({"error": status["message"], "data": status}), 503


@app.errorhandler(settings.SettingsReadError)
def settings_error(error):
    """설정 파일이 잠겨 못 읽음: 기본값으로 덮어쓰지 않고 안내만"""
    return jsonify({"error": i18n.t("settings.readFailed", _page_lang())}), 503


@app.errorhandler(settings.SettingsWriteError)
def settings_write_error(error):
    """설정을 저장하지 못함 (폴더 권한·읽기 전용): 안내 + 알림함 SAVE-02"""
    return jsonify({"error": i18n.t("settings.writeFailed", _page_lang())}), 503


@app.errorhandler(settings.BuildsFullError)
def builds_full(error):
    """저장한 조립이 가득 참: 옛 조립을 지우지 않고 안내"""
    return jsonify({"error": i18n.t("builds.full", _page_lang(), n=settings.BUILDS_MAX)}), 409


@app.errorhandler(Exception)
def unexpected_error(error):
    """예상 못 한 오류: 원문 대신 코드만 화면에 (RaidBriefer 방식, report_log)"""
    if isinstance(error, HTTPException):
        return error  # 400·403·404 같은 정상 응답은 그대로
    code = report_log.record_error(error)
    return jsonify({"error": i18n.t("common.errorCode", _page_lang(), code=code)}), 500


@app.route("/api/home")
def api_home():
    """홈 화면 한 번에: 총 목록·종류·상인·내 설정(데이터 범위로 맞춘 값)·데이터·퀘스트 상태"""
    lang = _page_lang()
    home_data = catalog.guns(lang)
    quests = home_data.pop("quests")  # 목록 계산에 쓴 것과 같은 순간의 퀘스트 상태
    return jsonify({**home_data, "maxPlayerLevel": catalog.max_player_level(),
                    "data": {**tarkov_api.status(lang), "quests": quests},
                    "gameDir": settings.game_dir() or ""})


@app.post("/api/game-dir")
def api_game_dir():
    """게임 폴더 저장 {"path": "…"} (빈 글자 = 자동 찾기로 되돌림). Logs 안에 로그 폴더가 있어야 받음"""
    path = _json_body().get("path")
    if not isinstance(path, str) or len(path) > 500:
        abort(400)
    path = path.strip().strip('"')
    if path and not settings.check_game_dir(path):  # 0(게임 폴더 아님)·None(못 읽음) 모두 거절
        return jsonify({"error": i18n.t("quests.badFolder", _page_lang())}), 400
    settings.update({"gameDir": path})
    if not path:
        settings.forget_found_game_dir()  # 자동 찾기: 처음부터 다시 찾기
    catalog.game_dir_changed()
    return jsonify({"gameDir": settings.game_dir() or "", "quests": catalog.quest_status()})


@app.route("/api/gun/<gun_id>")
def api_gun(gun_id):
    """조립 화면: 총 하나의 자리·부품·구하는 법"""
    if not (0 < len(gun_id) <= 64 and gun_id.isalnum()):
        abort(404)
    detail = catalog.gun_detail(gun_id, _page_lang())
    if detail is None:
        abort(404)
    return jsonify({**detail, "maxPlayerLevel": catalog.max_player_level(), "data": tarkov_api.status(_page_lang())})


def _levels_view(saved: dict) -> dict:
    """저장 결과를 화면에 돌려줄 때도 데이터 범위로 맞춘 값으로 (홈 응답과 같게)"""
    return catalog.user_levels(saved, catalog.traders(_page_lang()), catalog.max_player_level())


@app.post("/api/settings")
def api_settings():
    """레벨·언어 저장. 레벨은 데이터의 범위(최고 레벨·상인 레벨 수) 안으로만 받음

    언어만 바꿀 때는 게임 데이터를 묻지 않음 (데이터가 없는 오프라인 첫 실행에서도 언어는 바꿀 수 있게)
    """
    body = _json_body()
    if set(body) == {"setupDone"}:
        # 처음 설정을 마침 (그 모드). 데이터를 묻지 않음
        if body["setupDone"] not in settings.MODES:
            abort(400)
        changes = {"setupDone": body["setupDone"]}
        before = settings.load()
        if not before["setupModes"] and not before["lastSeenVersion"]:
            # 처음 설치한 사람: 이번 버전의 '새로 바뀐 점'은 띄우지 않음 (사용자 2026-12-03, 다음 업데이트부터)
            changes["lastSeenVersion"] = PLAIN_VERSION
        return jsonify(_levels_view(settings.update(changes)))
    lang = body.get("lang")
    if set(body) == {"lang"}:
        if not (isinstance(lang, str) and (lang == "" or lang in i18n.LANGS)):
            return jsonify({"error": i18n.t("common.unknownError", _page_lang())}), 400
        settings.update({"lang": lang})  # "" = 자동 (윈도우 언어)
        return jsonify({"ok": True})
    changes = {}
    # 어느 모드의 레벨인지 (화면이 고친 그 순간의 모드). 지금 모드와 다르면 저장하지 않음:
    # 모드를 바꾸기 직전에 고친 값이 다른 모드 칸에 들어가거나, 다른 모드 데이터 범위로 잘리지 않게 (검수 12)
    level_mode = body.get("mode")
    if level_mode is not None and level_mode != settings.load()["mode"]:
        return jsonify({"error": i18n.t("modes.changedWhileSaving", _page_lang())}), 409
    max_level = catalog.max_player_level()
    trader_max = {t["id"]: t["maxLevel"] for t in catalog.traders()}
    level = body.get("playerLevel")
    if isinstance(level, int) and not isinstance(level, bool) and 1 <= level <= max_level:
        changes["playerLevel"] = level
    if isinstance(body.get("traders"), dict):
        changes["traders"] = {
            tid: lv for tid, lv in body["traders"].items()
            if tid in trader_max and isinstance(lv, int) and not isinstance(lv, bool) and 1 <= lv <= trader_max[tid]
        }
    return jsonify(_levels_view(settings.update(changes)))


def _recommend_input(body: dict):
    """추천 요청 확인: 총 id, 고정 {경로: 부품 id 또는 null}, 지금 살 수 있는 것만. 틀리면 400"""
    gun_id, locks, only = body.get("gun"), body.get("locks", {}), body.get("onlyBuyable", True)
    if not (isinstance(gun_id, str) and 0 < len(gun_id) <= 64 and isinstance(locks, dict) and len(locks) <= 300
            and isinstance(only, bool)):
        abort(400)
    for path, pid in locks.items():
        if not (isinstance(path, str) and len(path) <= 2000 and (pid is None or (isinstance(pid, str) and len(pid) <= 64))):
            abort(400)
    detail = catalog.gun_detail(gun_id, _page_lang())
    if detail is None:
        abort(404)
    return detail, locks, only


def _current_input(body: dict):
    """지금 조립 {경로: 부품 id} (고정한 자리의 위 부품 고정·첫 답용). 없으면 None, 모양이 틀리면 400"""
    current = body.get("current")
    if current is not None and not (isinstance(current, dict) and len(current) <= 300
                                    and all(isinstance(k, str) and len(k) <= 2000 and isinstance(v, str) and len(v) <= 64
                                            for k, v in current.items())):
        abort(400)
    return current


def _number(value, low, high):
    """추천 조건 숫자 (없으면 None). 숫자가 아니거나 범위 밖이면 400"""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not (low <= value <= high):
        abort(400)
    return value


@app.post("/api/recommend/range")
def api_recommend_range():
    """추천 창 막대의 범위: 만들 수 있는 (에르고, 수직 반동) 끝선 (같이 못 쓰는 부품은 안 따진 빠른 범위)"""
    body = _json_body()
    detail, locks, only = _recommend_input(body)
    return jsonify({"front": recommend.front_2d(detail, locks, only, _current_input(body))})


@app.post("/api/recommend")
def api_recommend():
    """조건 맞춤 추천 (design.md 2-11): 에르고 최소·수직 반동 최대(·예산) → 후보 3개 (가장 싼·반동 낮은·에르고 높은)"""
    body = _json_body()
    detail, locks, only = _recommend_input(body)
    return jsonify(recommend.recommend(detail, _number(body.get("ergoMin"), -1000, 1000), _number(body.get("recoilMax"), 0, 100000),
                                       _number(body.get("budget"), 0, 10 ** 10), locks, only, _current_input(body)))


# ---------- 자동 업데이트 (RaidBriefer 와 같은 방식, app/updater.py) ----------

@app.get("/api/update")
def api_update():
    """새 버전 안내용: 지금 버전·최신 버전·진행 상태"""
    return jsonify(updater.state())


@app.post("/api/update/apply")
def api_update_apply():
    """[지금 업데이트]: 받아서 확인하고 도우미를 켠 뒤 프로그램을 닫음 (exe 일 때만)"""
    if _json_body().get("confirm") is not True:  # 정확히 true 일 때만 (실수로 온 요청이 설치를 시작하지 않게)
        abort(400)
    # 수동 확인이 깃허브 답을 기다리는 중이면 끝날 때까지 (받기 시작한 뒤에 받을 파일 정보가 바뀌지 않게). 10초까지만
    if not _manual_check_lock.acquire(timeout=10):
        return jsonify(updater.state())
    try:
        return jsonify(updater.apply())
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 400
    finally:
        _manual_check_lock.release()


MANUAL_CHECK_GAP = 60  # 초. 깃허브는 로그인 없이 시간당 60번만 받아 줌 → 연타해도 1분에 한 번만 물어봄
MANUAL_CHECK_RETRY_GAP = 10  # 초. 실패했을 때는 인터넷을 고치고 금방 다시 눌러 볼 수 있게 짧게
_manual_check_lock = threading.Lock()
_manual_check = {"at": 0.0, "ok": None}


@app.post("/api/update/check")
def api_update_check():
    """설정 → 정보·신고의 [최신 버전 확인]: 깃허브에 지금 다시 물어봄.
    result: ok / failed(인터넷 등) / busy(켤 때 확인·받는 중·바꾸는 중이라 건너뜀)"""
    _json_body()
    current = updater.state()
    if not current["check_finished"] or current["status"] in ("downloading", "installing"):
        return jsonify({**current, "result": "busy"})
    if not _manual_check_lock.acquire(blocking=False):
        return jsonify({**current, "result": "busy"})
    try:
        current = updater.state()
        if current["status"] in ("downloading", "installing"):
            return jsonify({**current, "result": "busy"})
        last_ok = _manual_check["ok"]
        gap = MANUAL_CHECK_GAP if last_ok else MANUAL_CHECK_RETRY_GAP
        if last_ok is not None and time.monotonic() - _manual_check["at"] < gap:
            return jsonify({**current, "result": "ok" if last_ok else "failed"})
        updater._set(check_error=None)
        current = updater.check()
        ok = current["check_error"] is None
        _manual_check.update(at=time.monotonic(), ok=ok)
        return jsonify({**current, "result": "ok" if ok else "failed"})
    finally:
        _manual_check_lock.release()


# ---------- 업데이트 뒤 '새로 바뀐 점' 창·설정 업데이트 기록 (RaidBriefer 방식, data/release_notes.json) ----------

PLAIN_VERSION = ".".join(str(n) for n in updater._ver(VERSION))  # "0.1.2-dev" → "0.1.2" (저장·비교용)
HISTORY_MAX = 5  # 설정 '업데이트 기록'에 보여 줄 수 (더 옛 기록은 깃허브 배포 페이지)


def _release_notes(lang: str) -> list[dict]:
    """지금 버전까지의 바뀐 점을 새 버전부터 [{"version", "date", "lines"}]. 그 언어 줄이 없으면 en → ko.
    파일이 없거나 망가졌으면 빈 목록 (창을 안 띄울 뿐, 프로그램은 그대로)"""
    try:
        data = json.loads((paths.DATA_DIR / "release_notes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict):
        return []
    result = []
    for version, notes in data.items():
        if not (settings.VERSION_TEXT.fullmatch(version) and isinstance(notes, dict)):
            continue
        if updater._ver(version) > updater._ver(VERSION):
            continue
        lines = []
        for key in dict.fromkeys((lang, "en", "ko")):
            values = notes.get(key)
            if isinstance(values, list):
                lines = [line.strip() for line in values if isinstance(line, str) and line.strip()]
                if lines:
                    break
        if not lines:
            continue
        entry = {"version": version, "lines": lines}
        if isinstance(notes.get("date"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", notes["date"]):
            entry["date"] = notes["date"]
        result.append(entry)
    return sorted(result, key=lambda entry: updater._ver(entry["version"]), reverse=True)


@app.route("/api/whats-new")
def api_whats_new():
    """show: 업데이트 뒤 처음 켰으면 True → versions(안 본 버전들, 새것부터)를 창으로.
    처음 설치한 사람(처음 설정 전)은 안 띄움. 본 기록이 없는 옛 사용자(v0.1.1 이하에서 업데이트)는 지금 버전만"""
    current = settings.load()
    notes = _release_notes(_page_lang())
    last_seen = current["lastSeenVersion"]
    if last_seen:
        versions = [entry for entry in notes if updater._ver(entry["version"]) > updater._ver(last_seen)]
    elif current["setupModes"]:
        versions = [entry for entry in notes if entry["version"] == PLAIN_VERSION]
    else:
        versions = []
    return jsonify({"version": PLAIN_VERSION, "show": bool(versions), "versions": versions,
                    "history": notes[:HISTORY_MAX]})


@app.post("/api/whats-new/seen")
def api_whats_new_seen():
    """'새로 바뀐 점' 창을 닫음 → 지금 버전을 본 것으로 저장 (다음에 켤 때 다시 안 뜸)"""
    if _json_body().get("version") != PLAIN_VERSION:
        abort(400)
    settings.update({"lastSeenVersion": PLAIN_VERSION})
    return jsonify({"version": PLAIN_VERSION, "seen": True})


@app.post("/api/mode")
def api_mode():
    """게임 모드 바꾸기 {"mode": "pve"|"pvp"|"season"} (위쪽 줄 버튼, 사용자 2026-12-01: 눌러서 바꿈).
    데이터를 묻지 않음 (PvP 데이터를 아직 안 받았어도 바꿀 수 있게) → 그 모드 데이터는 뒤에서 받기 시작"""
    mode = _json_body().get("mode")
    if not (isinstance(mode, str) and mode in settings.MODES):
        abort(400)
    _mode_lock.write_acquire()  # 만들고 있던 화면 응답이 끝난 뒤에 바꿈 (모드가 섞인 응답이 나가지 않게)
    try:
        before = settings.load()["mode"]
        settings.update({"mode": mode})
        if mode != before:
            tarkov_api.bump_revision()  # 화면이 새 모드 데이터로 다시 받게
            catalog.mode_changed()      # 끝낸 퀘스트도 그 모드 로그로
    finally:
        _mode_lock.write_release()
    if mode != before:
        tarkov_api.update_in_background(tarkov_api.MODE_SOURCE[mode])
    return jsonify({"ok": True, "mode": mode})


@app.route("/api/about")
def api_about():
    """설정 창 '정보·신고' 탭: 버전·언어·신고 내용에 넣을 안전한 정보만 (경로·사용자 이름 없음)"""
    lang = _page_lang()
    data = tarkov_api.status(lang)
    return jsonify({
        "version": VERSION,
        "langs": list(i18n.LANGS.items()),  # [[코드, 이름], …] 순서 유지 (사전으로 보내면 JSON 이 abc 순으로 바뀜)
        "chosenLang": i18n.chosen_lang(),
        "systemLang": i18n.system_lang(),
        "windows": platform.version(),
        "dataChecked": data["checked_at"],
        "quests": catalog.quest_status()["state"],
        "mode": settings.load()["mode"],
    })


@app.post("/api/recent")
def api_recent():
    """최근 본 총에 넣기 (홈의 '최근 본 총' 줄)"""
    gun_id = _json_body().get("id")
    if not isinstance(gun_id, str) or not 0 < len(gun_id) <= 64:
        abort(400)
    return jsonify(_levels_view(settings.add_recent(gun_id)))


@app.post("/api/favorite")
def api_favorite():
    """즐겨찾기 켜기/끄기 {"id": 총id, "on": true/false}"""
    body = _json_body()
    gun_id, on = body.get("id"), body.get("on")
    if not isinstance(gun_id, str) or not 0 < len(gun_id) <= 64 or not isinstance(on, bool):
        abort(400)
    return jsonify(_levels_view(settings.set_favorite(gun_id, on)))


@app.post("/api/builds")
def api_build_save():
    """조립 저장 {"id"?: 고칠 조립, "name", "gun", "code"}. id 가 없으면 새 id. 돌려주는 값 = 설정 전체"""
    body = _json_body()
    build_id = body.get("id") or secrets.token_hex(8)
    entry = settings.valid_build({"id": build_id, "name": body.get("name"), "gun": body.get("gun"),
                                  "code": body.get("code"), "saved": time.time()})
    if entry is None:
        abort(400)
    return jsonify(_levels_view(settings.save_build(entry)))


@app.post("/api/builds/delete")
def api_build_delete():
    build_id = _json_body().get("id")
    if not (isinstance(build_id, str) and settings.HEX_ID.fullmatch(build_id)):
        abort(400)
    return jsonify(_levels_view(settings.delete_build(build_id)))


@app.post("/api/part-favorite")
def api_part_favorite():
    """부품 즐겨찾기 켜기/끄기 {"id": 부품id, "on": true/false}"""
    body = _json_body()
    part_id, on = body.get("id"), body.get("on")
    if not isinstance(part_id, str) or not 0 < len(part_id) <= 64 or not isinstance(on, bool):
        abort(400)
    return jsonify(_levels_view(settings.set_favorite(part_id, on, key="partFavorites")))


RECENT_LINES = 30  # 신고 내용에 붙이는 report.txt 최근 줄 수


@app.route("/api/alerts")
def api_alerts():
    """알림함: 켜진 알림 코드 + 확인 안 한 예상 못 한 오류 (뜻·문장은 화면 사전)"""
    codes = alerts.collect()
    report_log.note_alerts(codes)
    return jsonify({"codes": codes, "errors": report_log.unacked_errors()})


@app.route("/api/report-info")
def api_report_info():
    """[내용 복사]용: 버전·Windows·report.txt 최근 기록 (안전한 내용만, report_log 참고)"""
    return jsonify({**alerts.report_info(), "recent": report_log.render(limit=RECENT_LINES)})


@app.post("/api/report/ack")
def api_report_ack():
    """알림함 [확인했어요]: 화면이 본 오류(순번 upto 까지)를 알림함에서 지움 (report.txt 기록은 남김)"""
    upto = _json_body().get("upto")
    if upto is not None and not (isinstance(upto, int) and not isinstance(upto, bool) and upto >= 0):
        abort(400)
    return jsonify({"ok": True, "acked": report_log.ack(upto)})


@app.post("/api/report/js-error")
def api_report_js_error():
    """화면 오류: 우리 화면 파일 이름·줄·오류 종류만 (errors.js)"""
    body = _json_body()
    code = report_log.record_js_error(body.get("file"), body.get("line"), body.get("type"), body.get("screen"), body.get("hint"),
                                      body.get("detail"))
    if code is None:
        abort(400)
    return jsonify({"code": code})


@app.post("/api/report/open-folder")
def api_report_open_folder():
    """알림함 [파일 위치 열기]: 탐색기에서 report.txt 를 골라 둔 채로 연다"""
    _json_body()
    return jsonify({"ok": report_log.open_folder()})


def serve(port: int = PORT) -> None:
    """서버 켜기 (브라우저 방식·프로그램 창 방식이 같이 씀). 끝날 때까지 돌아오지 않음"""
    report_log.install_hooks()
    report_log.started()
    atexit.register(report_log.stopped)
    tarkov_api.update_in_background()  # 화면을 막지 않고 뒤에서 데이터 확인
    catalog.refresh_quests(force=True)  # 게임 로그도 뒤에서 읽기 시작 (첫 읽기는 10초쯤)
    updater.check_in_background()  # 새 버전이 있는지 깃허브에 한 번 물어봄 (보내는 건 '최신 버전 알려 줘' 뿐)
    app.run(host=HOST, port=port, debug=False)


if __name__ == "__main__":
    import sys
    import threading
    import webbrowser

    port = PORT
    if "--port" in sys.argv:  # 예: --port 8776 (시험용으로 다른 번호에서 켤 때)
        port = int(sys.argv[sys.argv.index("--port") + 1])

    url = f"http://{HOST}:{port}"
    print(f"브라우저에서 {url} 를 열어 주세요. (끝내려면 Ctrl+C)")  # i18n-ok: 개발용 콘솔
    if "--open" in sys.argv:
        # 서버가 켜질 시간을 1.5초 준 뒤 브라우저 열기
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    serve(port)
