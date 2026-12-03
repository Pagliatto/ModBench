"""사용자 설정 저장 (user_data/settings.json, 사람마다 다름 → 깃·배포에 넣지 않음).

- playerLevel : 캐릭터 레벨 (1 ~ dev 최고 레벨)
- traders     : 상인별 레벨 {"상인id": 레벨}  (없으면 1)
- recent      : 최근 본 총 id (새것이 앞, 최대 RECENT_MAX개)
- favorites   : 즐겨찾기한 총 id (누른 순서, 최대 FAVORITES_MAX개)
- partFavorites : 즐겨찾기한 부품 id (조립 화면 부품 고르기의 별, 최대 PART_FAVORITES_MAX개)
- gameDir     : 게임 설치 폴더 (로그를 읽어 끝낸 퀘스트를 앎). 비어 있으면 흔한 위치를 자동으로 찾음
- builds      : 저장한 조립 [{"id", "name", "gun", "code", "saved"}] (최대 BUILDS_MAX개, 새것이 앞).
                code 는 화면이 만든 공유 코드 (builder.js buildCode). 서버는 모양만 확인하고 풀지 않음
- mode        : 게임 모드 "pve"·"pvp"·"season" (위쪽 줄 버튼으로 고름, 사용자 2026-12-01: 로그로 자동 고르지 않음)
- modeLevels  : PvP·시즌 캐릭터의 {"playerLevel", "traders"} (모드마다 캐릭터가 따로). PvE 는 맨 위 playerLevel·traders 그대로
                → load() 등이 돌려주는 값의 playerLevel·traders 는 '지금 모드'의 것 (_view)
- setupModes  : 처음 설정(캐릭터·상인 레벨)을 마친 모드 목록 (사용자 2026-12-01, RaidBriefer 처음 설정처럼)
- lang        : 화면 언어 ("ko"·"en"). 비어 있으면 윈도우 언어를 따름 (i18n.current_lang)
- lastSeenVersion : '새로 바뀐 점' 창을 마지막으로 본 버전 ("0.1.2"). 비어 있으면 아직 안 봄 (server.api_whats_new)

- 파일이 없으면 기본값으로 시작
- 내용이 망가졌으면(JSON·글자 깨짐) 원본 그대로 옆에 settings.broken-<시각>.json 으로 보관한 뒤 기본값 (데이터를 버리지 않는 쪽)
- 파일이 있는데 **읽지 못하면**(백신·권한 잠금) 기본값으로 덮어쓰지 않도록 SettingsReadError → 화면에 안내, 저장도 안 함
- 레벨이 실제 게임 범위를 넘는지는 데이터를 아는 catalog.user_levels() 가 다시 맞춤
"""

import json
import os
import re
import string
import tempfile
import threading
import time
from pathlib import Path

from app import paths

SETTINGS_FILE = paths.USER_DIR / "settings.json"
DEFAULT_PLAYER_LEVEL = 15  # 플리마켓이 열리는 레벨 (시제품과 같음). 처음 한 번만 쓰임
RECENT_MAX = 6
FAVORITES_MAX = 500  # 이상한 파일로 끝없이 커지지 않게 (총은 200개 정도)
PART_FAVORITES_MAX = 3000  # 부품은 2,300개 정도
MAX_LEVEL_GUARD = 1000  # 데이터가 없을 때 받아들이는 최대값 (이상한 숫자 거르기용)

LANG_CODE = re.compile("[a-z]{2}")
VERSION_TEXT = re.compile(r"\d{1,4}(\.\d{1,4}){1,3}")  # 버전 모양 "0.1.2" (lastSeenVersion)
MODES = ("pve", "pvp", "season")
BUILDS_MAX = 200
BUILD_NAME_MAX = 40
BUILD_CODE = re.compile(r"MB\d-[A-Za-z0-9_-]{1,6000}")  # 공유 코드 모양 (builder.js buildCode)
HEX_ID = re.compile(r"[0-9a-f]{1,64}")
CONTROL = re.compile("[%s-%s%s]" % (chr(0), chr(31), chr(127)))  # 줄바꿈·탭 같은 조절 글자

_lock = threading.Lock()


class SettingsReadError(Exception):
    """설정 파일이 있는데 읽지 못함 (잠김 등). 기본값으로 덮어쓰면 기록을 잃으므로 멈춤"""


class BuildsFullError(Exception):
    """저장한 조립이 BUILDS_MAX 개라 새로 저장할 수 없음 (옛 조립을 말없이 지우지 않음)"""


class SettingsWriteError(Exception):
    """설정을 저장하지 못함 (폴더 권한·읽기 전용·잠금). 바꾼 내용은 저장되지 않음"""


# 알림함(alerts.py)용: 마지막으로 읽기·쓰기를 했을 때 실패했는지 (성공하면 다시 False)
_problems = {"read": False, "write": False}


def file_problems() -> dict:
    return dict(_problems)


def _whole(value, low: int, high: int):
    """정상 범위의 정수면 그 값, 아니면 None (참/거짓·소수·문자열·아주 큰 값 모두 거름)"""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if low <= value <= high else None


def _levels(raw) -> dict:
    """캐릭터 레벨·상인 레벨 한 벌 (모드 하나)"""
    raw = raw if isinstance(raw, dict) else {}
    level = _whole(raw.get("playerLevel"), 1, MAX_LEVEL_GUARD)
    traders = raw.get("traders") if isinstance(raw.get("traders"), dict) else {}
    return {
        "playerLevel": level if level is not None else DEFAULT_PLAYER_LEVEL,
        "traders": {
            tid: lv for tid, lv in ((t, _whole(v, 1, 10)) for t, v in traders.items())
            if isinstance(tid, str) and 0 < len(tid) <= 64 and lv is not None
        },
    }


def _clean(raw) -> dict:
    """어떤 값이 와도 올바른 모양의 설정으로 (모르는 칸은 버림). 저장 모양 (PvE 레벨이 맨 위)"""
    raw = raw if isinstance(raw, dict) else {}
    seen = _id_list(raw.get("recent"))
    mode_levels = raw.get("modeLevels") if isinstance(raw.get("modeLevels"), dict) else {}
    return {
        **_levels(raw),
        "mode": raw["mode"] if raw.get("mode") in MODES else "pve",
        "modeLevels": {mode: _levels(mode_levels[mode]) for mode in MODES[1:] if isinstance(mode_levels.get(mode), dict)},
        # 처음 설정(캐릭터·상인 레벨)을 마친 모드 (모드마다 캐릭터가 따로라 처음 들어갈 때 한 번씩 물어봄)
        "setupModes": [m for m in MODES if m in (raw.get("setupModes") if isinstance(raw.get("setupModes"), list) else [])],
        "recent": seen[:RECENT_MAX],
        "favorites": _id_list(raw.get("favorites"))[:FAVORITES_MAX],
        "partFavorites": _id_list(raw.get("partFavorites"))[:PART_FAVORITES_MAX],
        "gameDir": raw["gameDir"] if isinstance(raw.get("gameDir"), str) and len(raw["gameDir"]) <= 500 else "",
        # 어떤 언어가 있는지는 i18n 이 앎 → 여기서는 모양만 (영문 소문자 2글자), 사전에 없는 언어면 i18n 이 윈도우 언어로
        "lang": raw["lang"] if isinstance(raw.get("lang"), str) and LANG_CODE.fullmatch(raw["lang"]) else "",
        "builds": _build_list(raw.get("builds")),
        "lastSeenVersion": raw["lastSeenVersion"] if isinstance(raw.get("lastSeenVersion"), str)
                           and VERSION_TEXT.fullmatch(raw["lastSeenVersion"]) else "",
    }


def build_name(value) -> str | None:
    """조립 이름: 앞뒤 공백·줄바꿈 같은 조절 글자를 빼고 1~BUILD_NAME_MAX 글자. 아니면 None"""
    if not isinstance(value, str):
        return None
    name = CONTROL.sub(" ", value).strip()
    return name[:BUILD_NAME_MAX] if name else None


def valid_build(entry) -> dict | None:
    """저장한 조립 하나를 올바른 모양으로. 이상하면 None (그 조립만 버림)"""
    if not isinstance(entry, dict):
        return None
    name = build_name(entry.get("name"))
    ok = (name and all(isinstance(entry.get(k), str) and HEX_ID.fullmatch(entry[k]) for k in ("id", "gun"))
          and isinstance(entry.get("code"), str) and BUILD_CODE.fullmatch(entry["code"]))
    saved = entry.get("saved")
    if not ok:
        return None
    return {"id": entry["id"], "name": name, "gun": entry["gun"], "code": entry["code"],
            "saved": saved if isinstance(saved, (int, float)) and not isinstance(saved, bool) and saved > 0 else 0}


def _build_list(value) -> list:
    out, seen = [], set()
    for entry in value if isinstance(value, list) else []:
        clean = valid_build(entry)
        if clean and clean["id"] not in seen:
            seen.add(clean["id"])
            out.append(clean)
    return out[:BUILDS_MAX]


def _id_list(value) -> list:
    """총 id 목록 정리: 글자만, 겹치면 하나만, 순서 유지"""
    out = []
    for gun_id in value if isinstance(value, list) else []:
        if isinstance(gun_id, str) and 0 < len(gun_id) <= 64 and gun_id not in out:
            out.append(gun_id)
    return out


def _view(stored: dict) -> dict:
    """밖으로 주는 모양: playerLevel·traders 를 지금 모드의 것으로 (modeLevels 는 빼고)"""
    view = {k: v for k, v in stored.items() if k != "modeLevels"}
    if stored["mode"] != "pve":
        view.update(stored["modeLevels"].get(stored["mode"]) or _levels({}))
    return view


def load() -> dict:
    with _lock:
        return _view(_load_unlocked())


def _load_unlocked() -> dict:
    try:
        value = _read_unlocked()
    except SettingsReadError:
        _problems["read"] = True
        raise
    _problems["read"] = False
    return value


def _read_unlocked() -> dict:
    raw = None
    for attempt in range(3):
        try:
            raw = SETTINGS_FILE.read_bytes()
            break
        except FileNotFoundError:
            return _clean({})
        except OSError as error:
            if attempt == 2:
                raise SettingsReadError(str(SETTINGS_FILE.name)) from error
            time.sleep(0.2)  # 백신 등의 잠깐 잠금이면 조금 뒤 다시
    try:
        # utf-8-sig: 메모장 등이 앞에 붙이는 BOM 도 받아 줌. 글자가 깨졌으면 UnicodeDecodeError(ValueError)
        return _clean(json.loads(raw.decode("utf-8-sig")))
    except ValueError:
        _keep_broken(raw)
        return _clean({})


def _keep_broken(raw: bytes) -> None:
    """망가진 설정 파일을 원본 바이트 그대로 옆에 보관. 보관을 못 하면 덮어쓰지 않게 멈춤.
    같은 내용을 이미 보관했으면 또 만들지 않음 (설정은 몇 초마다 읽혀서, 안 그러면 보관본이 끝없이 쌓였음 2026-12-02)"""
    target = SETTINGS_FILE.with_name(f"settings.broken-{time.strftime('%Y%m%d-%H%M%S')}.json")
    try:
        for old in SETTINGS_FILE.parent.glob("settings.broken-*.json"):
            try:
                if old.stat().st_size == len(raw) and old.read_bytes() == raw:
                    return
            except OSError:
                continue
        if not target.exists():
            target.write_bytes(raw)
    except OSError as error:
        raise SettingsReadError(str(SETTINGS_FILE.name)) from error


def update(changes: dict) -> dict:
    """바뀐 칸만 받아 합친 뒤 저장. 돌려주는 값은 저장된 설정 전체"""
    with _lock:
        current = _load_unlocked()
        merged = dict(current)
        if "mode" in changes:
            merged["mode"] = changes["mode"]
        # 레벨은 지금 모드 칸에 (PvE = 맨 위, PvP·시즌 = modeLevels)
        levels = _view(current) if "mode" not in changes else _view({**current, "mode": merged["mode"]})
        level_changes = {}
        if "playerLevel" in changes:
            level_changes["playerLevel"] = changes["playerLevel"]
        if isinstance(changes.get("traders"), dict):
            level_changes["traders"] = {**levels["traders"], **changes["traders"]}
        if level_changes:
            new_levels = {"playerLevel": levels["playerLevel"], "traders": levels["traders"], **level_changes}
            if merged["mode"] == "pve":
                merged.update(new_levels)
            else:
                merged["modeLevels"] = {**current["modeLevels"], merged["mode"]: new_levels}
        if "recent" in changes:
            merged["recent"] = changes["recent"]
        if "gameDir" in changes:
            merged["gameDir"] = changes["gameDir"]
        if "lang" in changes:
            merged["lang"] = changes["lang"]
        if changes.get("setupDone") in MODES:
            merged["setupModes"] = [*current["setupModes"], changes["setupDone"]]
        if "lastSeenVersion" in changes:
            merged["lastSeenVersion"] = changes["lastSeenVersion"]
        cleaned = _clean(merged)
        _write(cleaned)
        return _view(cleaned)


def save_build(entry: dict) -> dict:
    """조립 저장: 같은 id 가 있으면 그 자리를 바꾸고 맨 앞으로, 없으면 맨 앞에 새로. entry 는 valid_build 를 거친 것"""
    with _lock:
        current = _load_unlocked()
        is_new = all(b["id"] != entry["id"] for b in current["builds"])
        if is_new and len(current["builds"]) >= BUILDS_MAX:
            raise BuildsFullError()
        current["builds"] = [entry] + [b for b in current["builds"] if b["id"] != entry["id"]]
        cleaned = _clean(current)
        _write(cleaned)
        return _view(cleaned)


def delete_build(build_id: str) -> dict:
    with _lock:
        current = _load_unlocked()
        current["builds"] = [b for b in current["builds"] if b["id"] != build_id]
        cleaned = _clean(current)
        _write(cleaned)
        return _view(cleaned)


def add_recent(gun_id: str) -> dict:
    with _lock:
        current = _load_unlocked()
        current["recent"] = [gun_id] + [g for g in current["recent"] if g != gun_id]
        cleaned = _clean(current)
        _write(cleaned)
        return _view(cleaned)


def set_favorite(gun_id: str, on: bool, key: str = "favorites") -> dict:
    """즐겨찾기 켜기/끄기 (켜면 맨 뒤에 붙음). key: favorites(총) / partFavorites(부품)"""
    with _lock:
        current = _load_unlocked()
        favorites = [g for g in current[key] if g != gun_id]
        if on:
            favorites.append(gun_id)
        current[key] = favorites
        cleaned = _clean(current)
        _write(cleaned)
        return _view(cleaned)


def _write(value: dict) -> None:
    """저장. 실패하면 SettingsWriteError (화면에 안내, 알림함 SAVE-02)"""
    try:
        _write_file(value)
    except OSError as error:
        _problems["write"] = True
        raise SettingsWriteError(SETTINGS_FILE.name) from error
    _problems["write"] = False


def _write_file(value: dict) -> None:
    """임시 파일에 쓰고 바꿔치기 (쓰는 도중 꺼져도 옛 파일이 안 깨짐)"""
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=SETTINGS_FILE.parent,
                                         prefix="settings.", suffix=".tmp", delete=False) as stream:
            temp = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=2)
        for attempt in range(5):
            try:
                temp.replace(SETTINGS_FILE)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.2)  # 백신 등의 잠깐 잠금
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass


# ---------- 게임 폴더 (로그 읽기, RaidBriefer settings.py 방식) ----------

_found_game_dir: list = []  # 자동으로 찾은 결과를 기억 (드라이브를 매번 뒤지지 않게). [] = 아직 안 찾음


def find_game_dir() -> str | None:
    """모든 드라이브(C:, D:, E: …)에서 흔한 설치 위치를 찾아봄"""
    for letter in string.ascii_uppercase:
        candidate = Path(f"{letter}:\\") / "Battlestate Games" / "Escape from Tarkov"
        try:
            if (candidate / "Logs").is_dir():
                return str(candidate)
        except OSError:  # 빈 CD 드라이브 등
            continue
    return None


def game_dir() -> str | None:
    """저장한 게임 폴더, 없으면 자동으로 찾은 폴더 (못 찾으면 None)"""
    saved = load()["gameDir"]
    if saved:
        return saved
    if not _found_game_dir:
        _found_game_dir.append(find_game_dir())
    return _found_game_dir[0]


def logs_dir() -> Path:
    """게임 로그 폴더 = 설치 폴더 안의 Logs (게임 폴더를 모르면 없는 경로 → 로그 0개로 처리)"""
    folder = game_dir()
    return Path(folder) / "Logs" if folder else paths.USER_DIR / "no-game-folder" / "Logs"


def check_game_dir(folder: str) -> int | None:
    """그 폴더의 Logs 안에 있는 로그 폴더 개수. 0 = 게임 폴더가 아님(Logs 없음·비었음),
    None = 있긴 한데 지금 못 읽음(권한·잠금) → 부르는 쪽이 지난 결과를 지우지 않게"""
    logs = Path(folder) / "Logs"
    try:
        with os.scandir(logs) as entries:
            return sum(1 for e in entries if e.name.lower().startswith("log_") and e.is_dir())
    except (FileNotFoundError, NotADirectoryError):
        return 0
    except OSError:
        return None


def forget_found_game_dir() -> None:
    """'자동 찾기'를 다시 누르면 처음부터 다시 찾음 (그 사이 게임을 깔았거나 드라이브를 연결했을 수 있음)"""
    _found_game_dir.clear()
