"""tarkov.dev 공개 데이터(json.tarkov.dev)를 받아서 저장해 두는 파일 (RaidBriefer tarkov_api.py 방식).

동작 방식
1. 저장해 둔 파일(cache/)이 있으면 그걸 바로 쓴다 → 프로그램이 빨리 켜짐
2. 한 시간(CHECK_HOURS)마다 "바뀐 게 있나요?"만 물어본다 (ETag 확인)
   - 안 바뀌었으면 서버가 "그대로예요(304)"라고만 답함 → 거의 0바이트
   - 바뀐 파일만 새로 받는다
3. 확인에 실패하면 저장본을 계속 쓰고, 언제 정보인지 안내한다
4. 실패한 뒤에는 바로 또 시도하지 않고 점점 오래 기다린다 (1분 → 2분 → … 최대 60분, 서버 배려)
5. 받은 데이터가 저장본의 절반도 안 되면 서버 장애로 보고 받지 않는다 (좋은 저장본을 지키기)

저장 파일 (cache/, 깃에 안 올림)
- pve_items.json  : 총·부품·완성 총(프리셋)만, 쓰는 칸만 남김 (원본 약 17MB → 수 MB)
- pve_items_ko/en : 아이템·종류 이름 (Name·ShortName 만)
- pve_traders(+_ko/en) : 상인 레벨 조건·이름
- pve_tasks_ko/en : 퀘스트 이름 (퀘스트로 풀리는 부품 표시용, name 만)
- pve_barters     : 상인 교환 목록 {"barters": [...]} (dev 는 목록 그대로 줌 → 사전으로 감쌈)
- pve_crafts      : 은신처 제작 {"crafts": [...]} (만드는 것·시설·레벨)
- pve_tasks       : 퀘스트 보상 아이템만 {"tasks": {id: {name, trader, rewards}}} (원본은 커서 줄임)
- pve_hideout(+_ko/en) : 은신처 시설 이름 (제작 표시용)
- pve_maps_ko/en  : 보스·세력·맵 이름 (인레이드 표시용, 설명 글은 뺌)
- _meta.json      : 파일별 ETag(버전 표시)와 마지막 확인 시각

모드별 데이터 (사용자 2026-12-01, design.md 2-9): PvE 는 `/pve/…` (파일 앞머리 pve_, 메타 _meta.json),
PvP·시즌은 `/regular/…` (앞머리 regular_, 메타 _meta_regular.json. dev 에 시즌 데이터는 없음 → PvP 것을 씀).
지금 고른 모드는 settings.json mode. 함수마다 src 를 안 주면 지금 모드의 데이터
"""

import json
import math
import re
import tempfile
import threading
import time
from pathlib import Path

import requests

from app import i18n, paths

BASE_URL = "https://json.tarkov.dev"
SOURCES = ("pve", "regular")  # dev 주소 앞머리 = 저장 파일 앞머리
MODE_SOURCE = {"pve": "pve", "pvp": "regular", "season": "regular"}  # 게임 모드 → 데이터 (시즌은 PvP 데이터)
CACHE_DIR = paths.CACHE_DIR
META_FILE = CACHE_DIR / "_meta.json"  # PvE (옛 이름 그대로). PvP 는 _meta_regular.json
CHECK_HOURS = 1  # 이 시간마다 바뀐 게 있는지 확인
# 저장 모양 번호: 남기는 칸(KEEP_ITEM_FIELDS 등)을 바꾸면 1 올림 → 옛 저장본은 ETag 없이 한 번 새로 받음
# (안 올리면 서버는 '그대로예요(304)'라고 해서 새 칸이 영영 안 들어옴)
CACHE_VERSION = 7  # 3: maxPlayerLevel / 4: barters / 5: crafts·tasks·hideout·maps 이름·questItems / 6: 자리 이름 / 7: 플리 가격
TIMEOUT_SECONDS = 60

DATA_FILES = [
    "items", "items_ko", "items_en",
    "traders", "traders_ko", "traders_en",
    "tasks_ko", "tasks_en",
    "barters",  # 상인 교환 (물물교환). 돈으로 못 사는 총·부품도 교환으로 나오는 경우가 많음
    "crafts", "tasks", "hideout", "hideout_ko", "hideout_en", "maps_ko", "maps_en",  # 다른 구하는 법(제작·퀘스트 보상·인레이드)
]
# 없어도 화면은 열리는 파일 (예: 예전 버전에서 넘어와 아직 못 받았고 인터넷도 없을 때). 받기는 똑같이 시도함
OPTIONAL_FILES = {"barters", "crafts", "tasks", "hideout", "hideout_ko", "hideout_en", "maps_ko", "maps_en"}
LIST_FILES = {"barters", "crafts"}  # dev 가 목록으로 주는 파일 → {"이름": 목록} 으로 감싸 저장
KEEP_CRAFT_FIELDS = ("station", "level", "productItem", "requiredItems")
KEEP_BARTER_FIELDS = ("trader", "minTraderLevel", "taskUnlock", "requiredItems", "offeredItem", "buyLimit")

# items 에서 남길 것: 이 종류(types)가 하나라도 있는 아이템, 그리고 아래 칸만
KEEP_TYPES = {"gun", "mods", "preset"}
KEEP_ITEM_FIELDS = (
    "id", "name", "shortName", "types", "categories", "properties",
    # 부품 수치: 반동·정확도는 맨 위 칸이 % 숫자(예 -5 = -5%)로 계산식(design.md 4번)이 쓰는 값.
    # properties 안의 recoilModifier 는 같은 값의 소수(-0.05)라 헷갈리지 않게 맨 위 칸을 씀
    "ergonomicsModifier", "recoilModifier", "accuracyModifier", "weight", "velocity",
    "conflictingItems", "conflictingSlotIds", "conflictingCategories",
    "buyFromTrader", "minLevelForFlea", "containsItems",
    # 가격 (사용자 2026-12-01: 플리는 24시간 평균). 상인 가격은 buyFromTrader 의 priceRUB (루블 환산)
    "avg24hPrice",
    "iconLink", "gridImageLink", "baseImageLink", "image512pxLink", "wikiLink",
)
KEEP_NAME_SUFFIXES = {"items": (" Name", " ShortName"), "tasks": (" name",), "traders": None, "hideout": None}  # None = 다 남김

RETRY_START_SECONDS = 60
RETRY_MAX_SECONDS = 60 * 60


class DataError(Exception):
    """새로 받지도 못했고 저장본도 없을 때 쓰는 오류."""


class PartialDataError(ValueError):
    """받은 데이터 항목 수가 저장본의 절반 미만 (서버 장애로 일부만 온 것으로 보고 받지 않음)."""


# ---------- 저장 파일 다루기 ----------

def current_source() -> str:
    """지금 고른 게임 모드의 데이터 (설정을 못 읽으면 PvE)"""
    from app import settings  # settings 는 이 파일을 부르지 않지만, 시작 순서와 상관없게 여기서 가져옴

    try:
        mode = settings.load()["mode"]
    except settings.SettingsReadError:
        mode = "pve"
    return MODE_SOURCE.get(mode, "pve")


def _src(src: str | None) -> str:
    return src if src in SOURCES else current_source()


def _meta_path(src: str) -> Path:
    return META_FILE if src == "pve" else CACHE_DIR / f"_meta_{src}.json"


def _cache_path(name: str, src: str) -> Path:
    return CACHE_DIR / f"{src}_{name}.json"


def _write_json(path: Path, value) -> None:
    """임시 파일에 먼저 쓰고 바꿔치기 → 쓰는 도중 꺼져도 기존 파일이 안 깨짐"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", suffix=".tmp", delete=False) as stream:
            temp = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, separators=(",", ":"))
        for attempt in range(5):
            try:
                temp.replace(path)
                return
            except PermissionError:
                # Windows: 백신·다른 읽기의 잠깐 잠금. 원본을 지우지 않고 바꿔치기만 다시 해 봄
                if attempt == 4:
                    raise
                time.sleep(0.2)
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass


def _compact(name: str, data):
    """쓰는 칸만 남긴다 (모양은 dev 그대로: 다른 곳에서 dev 칸 이름으로 읽을 수 있게)"""
    if name == "items":
        items = {
            item_id: {key: item[key] for key in KEEP_ITEM_FIELDS if key in item}
            for item_id, item in data["items"].items()
            if isinstance(item, dict) and KEEP_TYPES & set(item.get("types") or ())
        }
        flea = data.get("fleaMarket") if isinstance(data.get("fleaMarket"), dict) else {}
        return {
            "items": items,
            "itemCategories": data.get("itemCategories") or {},
            "fleaMarket": {key: flea.get(key) for key in ("minPlayerLevel", "enabled")},
            # 캐릭터 최고 레벨 (레벨 입력 칸의 끝). 경험치 표 길이 = 레벨 수
            "maxPlayerLevel": len(data.get("playerLevels") or []) or None,
            # 퀘스트 아이템 id: 이것을 내야 하는 교환은 끝난 이벤트 교환 (design.md 2-3, 할로윈 2026 백신 등)
            "questItems": sorted(_quest_item_ids(data)),
        }
    if name in LIST_FILES:
        fields = KEEP_BARTER_FIELDS if name == "barters" else KEEP_CRAFT_FIELDS
        return {name: [{key: row[key] for key in fields if key in row} for row in data if isinstance(row, dict)]}
    if name == "tasks":
        return {"tasks": {
            task_id: {"name": task.get("name"), "trader": task.get("trader"),
                      "rewards": [{"item": r.get("item"), "count": r.get("count", 1)}
                                  for r in ((task.get("finishRewards") or {}).get("items") or ()) if isinstance(r, dict)]}
            for task_id, task in (data.get("tasks") or {}).items() if isinstance(task, dict)
        }}
    if name == "hideout":
        return {station_id: {"name": st.get("name"), "normalizedName": st.get("normalizedName")}
                for station_id, st in data.items() if isinstance(st, dict)}
    if name in ("maps_ko", "maps_en"):
        return {key: value for key, value in data.items() if not key.endswith("Description")}
    kind, _, lang = name.partition("_")
    suffixes = KEEP_NAME_SUFFIXES.get(kind)
    if lang and suffixes:
        # 아이템 이름 + (items 만) 부품 자리 이름 키(MOD_PISTOL_GRIP 처럼 띄어쓰기 없는 키)
        return {key: value for key, value in data.items()
                if key.endswith(suffixes) or (kind == "items" and " " not in key)}
    return data


def _quest_item_ids(data: dict) -> set:
    """dev 종류 나무에서 normalizedName 이 quest-item 인 종류에 든 아이템"""
    categories = data.get("itemCategories") or {}
    quest_cats = {cid for cid, c in categories.items() if isinstance(c, dict) and c.get("normalizedName") == "quest-item"}
    return {iid for iid, item in (data.get("items") or {}).items()
            if isinstance(item, dict) and quest_cats & set(item.get("categories") or ())}


def _validate(name: str, data) -> None:
    """모양이 맞는지. 빈 데이터도 실패로 본다 (서버 장애 때 빈 응답이 좋은 저장본을 덮지 않게)"""
    bad = ValueError(i18n.t("data.notSaved", name=name))
    if name in LIST_FILES:  # 받은 그대로는 목록, 저장 모양은 {"이름": 목록}
        entries = data.get(name) if isinstance(data, dict) else data
        if not isinstance(entries, list) or not entries or not all(isinstance(v, dict) for v in entries):
            raise bad
        return
    if not isinstance(data, dict) or not data:
        raise bad
    if name in ("items", "tasks"):
        entries = data.get(name)
    elif name in ("traders", "hideout"):
        entries = data
    else:  # 번역: "<id> Name" → 글자 (없으면 null)
        if not all(value is None or isinstance(value, str) for value in data.values()):
            raise bad
        return
    if not isinstance(entries, dict) or not entries or not all(isinstance(v, dict) for v in entries.values()):
        raise bad


def _entry_count(name: str, data) -> int:
    """비교할 항목 수 (저장 모양 기준): items 는 아이템 수, 나머지는 사전 크기"""
    entries = data.get(name) if name in ("items", "tasks") or name in LIST_FILES else data
    return len(entries) if isinstance(entries, (dict, list)) else 0


def _check_not_partial(name: str, compact, src: str) -> None:
    """저장본이 있으면 새 항목 수가 절반 미만일 때 거절 (첫 실행이면 검사 안 함)"""
    try:
        saved = _read_saved(name, src)
    except DataError:
        return
    if _entry_count(name, compact) * 2 < _entry_count(name, saved):
        raise PartialDataError(i18n.t("data.notSaved", name=name))


def _read_meta(src: str) -> dict:
    """{"files": {이름: {"etag": ...}}, "checked_at": 시각, "retry_wait": 초, "next_try": 시각}
    파일이 없거나 망가져도 오류 없이 빈 값으로"""
    try:
        meta = json.loads(_meta_path(src).read_text(encoding="utf-8"))
    except (ValueError, OSError):
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    # 옛 저장 모양이면 ETag 를 버리고 한 시간 안이어도 바로 확인 (stale). 확인 시각은 안내 문장용으로 남김
    meta["stale"] = meta.get("version") != CACHE_VERSION
    files = None if meta["stale"] else meta.get("files")
    meta["version"] = CACHE_VERSION
    meta["files"] = {
        name: {"etag": entry.get("etag") if isinstance(entry.get("etag"), str) else None}
        for name, entry in (files.items() if isinstance(files, dict) else [])
        if isinstance(entry, dict)
    }
    for key in ("checked_at", "retry_wait", "next_try"):
        value = meta.get(key)
        # 범위를 먼저 봄: 아주 큰 정수는 isfinite 가 소수로 바꾸다 OverflowError 를 냄
        if type(value) not in (int, float) or not 0 <= value <= 253402300799 or not math.isfinite(value):
            value = 0
        meta[key] = value
    # PC 시계가 뒤로 바뀌어도 미래 시각 때문에 계속 확인을 건너뛰지 않게
    now = time.time()
    if meta["checked_at"] > now:
        meta["checked_at"] = 0
    if meta["next_try"] > now + RETRY_MAX_SECONDS:
        meta["next_try"] = 0
    return meta


def _meta_to_save(meta: dict) -> dict:
    """저장할 메타. 옛 모양 저장본을 아직 못 바꿨으면(stale) 버전을 비워 둠 → 다음에도 다시 확인"""
    saved = {key: value for key, value in meta.items() if key != "stale"}
    saved["version"] = None if meta.get("stale") else CACHE_VERSION
    return saved


def _time_text(when: float) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(when))
    except (OSError, OverflowError, ValueError):
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(0))


# ---------- 확인하고 받아오기 ----------

def _fetch_if_changed(name: str, etag: str | None, src: str):
    """바뀌었으면 (줄인 새 데이터, 새 ETag), 안 바뀌었으면 (None, 기존 ETag)"""
    headers = {"If-None-Match": etag} if etag else {}
    with requests.get(f"{BASE_URL}/{src}/{name}", headers=headers, timeout=TIMEOUT_SECONDS) as response:
        if response.status_code == 304:
            if not etag:
                raise ValueError(i18n.t("data.notSaved", name=name))
            return None, etag
        response.raise_for_status()
        data = response.json()
        data = data.get("data") if isinstance(data, dict) else None
        _validate(name, data)
        compact = _compact(name, data)
        _validate(name, compact)  # 줄인 뒤에도 비면(dev 칸 이름이 바뀐 경우 등) 받지 않음
        return compact, response.headers.get("ETag")


def _error_summary(error: Exception) -> str:
    """화면에 보일 실패 이유: 오류 종류 + HTTP 번호만 (원문에는 경로·프록시 주소가 섞일 수 있음)"""
    status = getattr(getattr(error, "response", None), "status_code", None)
    name = type(error).__name__
    return f"{name} {status}" if isinstance(status, int) else name


class _State:
    """데이터(pve / regular)마다 따로: 받는 중인지·마지막 실패·다시 시도 시각"""

    def __init__(self):
        self.lock = threading.Lock()
        self.last_error: str | None = None  # 마지막 실패 이유 (성공하면 None)
        self.retry_after = 0.0               # 실행 중 다시 시도할 시각 (monotonic: PC 시계를 바꿔도 영향 없음)
        self.updating = False
        self.finished_at = 0.0               # 마지막 받기 시도가 끝난 시각 (monotonic). 기다리던 요청이 결과를 같이 씀
        self.next_auto = 0.0                 # 켜 둔 동안 저절로 확인할지 다음에 따져 볼 시각 (monotonic, auto_update)


_state = {src: _State() for src in SOURCES}
_revision = 0                   # 데이터가 바뀌거나 모드를 바꿀 때마다 1씩 (화면이 다시 읽을지 판단)
_loaded: dict = {}               # (데이터, 파일 이름) → ((수정 시각, 크기), 내용). 같은 파일을 여러 번 읽지 않게


def revision() -> int:
    return _revision


def bump_revision() -> None:
    """모드를 바꿨을 때: 화면이 새 모드 데이터로 다시 읽게"""
    global _revision
    _revision += 1


def is_updating(src: str | None = None) -> bool:
    return _state[_src(src)].updating


def update_failed(src: str | None = None) -> bool:
    return _state[_src(src)].last_error is not None


def _all_saved(src: str) -> bool:
    """꼭 있어야 하는 파일이 다 있는지 (교환처럼 없어도 화면을 열 수 있는 파일은 빼고)"""
    return all(_usable(name, src) for name in DATA_FILES if name not in OPTIONAL_FILES)


def _usable(name: str, src: str) -> bool:
    try:
        _read_saved(name, src)
        return True
    except DataError:
        return False


def status(lang: str | None = None, src: str | None = None) -> dict:
    """화면 아래 줄용 상태: 안내 문장(화면 언어)·받는 중인지·실패했는지·마지막 확인 시각"""
    src = _src(src)
    meta = _read_meta(src)
    return {"message": data_message(lang, src), "updating": _state[src].updating, "failed": update_failed(src),
            "checked_at": meta["checked_at"] or None, "revision": _revision}


def data_message(lang: str | None = None, src: str | None = None) -> str:
    src = _src(src)
    st = _state[src]
    meta = _read_meta(src)
    if st.updating:
        return i18n.t("data.updating", lang)
    if not _all_saved(src):
        return i18n.t("data.noData", lang, error=st.last_error or i18n.t("common.unknownError", lang))
    if st.last_error:
        return i18n.t("data.checkFailed", lang, error=st.last_error, time=_time_text(meta["checked_at"]))
    if time.time() < meta["next_try"]:
        minutes = int((meta["next_try"] - time.time()) // 60) + 1
        return i18n.t("data.retryLater", lang, minutes=minutes, time=_time_text(meta["checked_at"]))
    return i18n.t("data.usingSaved", lang, time=_time_text(meta["checked_at"]))


def update_all(force: bool = False, src: str | None = None) -> str:
    """필요하면 받는다 (끝날 때까지 기다림). force=True 는 '다시 받기' 버튼: 시간 간격·실패 대기를 무시

    - 다른 곳에서 이미 받는 중이면 끝나길 기다렸다가 그 결과를 같이 씀 (다시 받지 않음)
    - 저장본이 하나도 없고 받기도 실패하면 DataError
    """
    src = _src(src)
    st = _state[src]
    asked_at = time.monotonic()
    with st.lock:
        if st.finished_at > asked_at:
            # 기다리는 동안 다른 요청이 막 확인을 끝냄 → 같은 결과를 씀 ('다시 받기'를 여러 번 눌러도 한 번만)
            return _result_message(src)
        meta = _read_meta(src)
        if not force:
            # 이번 실행에서 실패한 뒤 기다리는 중이면 건너뜀 (저장본이 없어도: 화면이 여러 번 불러도 서버를 두드리지 않게).
            # 첫 시도는 파일의 next_try 를 따르지 않음 (인터넷을 고치고 다시 켰을 때 최대 60분 기다리지 않게)
            if st.retry_after and time.monotonic() < st.retry_after:
                return _result_message(src)
            # 한 시간 안에 확인했어도 빠진 파일(교환 등 없어도 되는 파일 포함)이 있으면 받으러 감
            if (not meta["stale"] and all(_usable(name, src) for name in DATA_FILES)
                    and 0 <= time.time() - meta["checked_at"] < CHECK_HOURS * 3600):
                return data_message(src=src)
        return _update(meta, src)


def _result_message(src: str) -> str:
    """받기를 새로 하지 않을 때의 안내. 저장본이 없으면 load() 가 알 수 있게 DataError"""
    if not _all_saved(src):
        raise DataError(i18n.t("data.noData", error=_state[src].last_error or i18n.t("common.unknownError")))
    return data_message(src=src)


def update_in_background(src: str | None = None) -> None:
    """프로그램을 켤 때·모드를 바꿨을 때: 화면을 막지 않고 뒤에서 확인"""
    src = _src(src)
    threading.Thread(target=_quiet_update, args=(src,), name=f"tarkov-data-{src}", daemon=True).start()


AUTO_LOOK_SECONDS = 5 * 60  # 켜 둔 동안 '확인할 때가 됐나'를 따져 보는 간격 (실제 확인은 CHECK_HOURS 마다)


def auto_update(src: str | None = None) -> None:
    """켜 둔 동안 저절로 새로 받기 (사용자 2026-12-01: 플리 가격이 계속 바뀜). 화면이 몇 초마다 부름.
    5분에 한 번만 따져 보고, 받기는 update_all 규칙대로 (마지막 확인 뒤 CHECK_HOURS 지났을 때만, 실패하면 기다림).
    물어보기만 하고 바뀐 파일만 받음 (ETag) → 거의 0바이트. 새로 받으면 revision 이 올라 화면이 다시 그림"""
    src = _src(src)
    st = _state[src]
    now = time.monotonic()
    if st.updating or now < st.next_auto:
        return
    st.next_auto = now + AUTO_LOOK_SECONDS
    update_in_background(src)


def _quiet_update(src: str) -> None:
    try:
        update_all(src=src)
    except Exception:
        pass  # 실패 이유·재시도 시각은 _update 가 남김 → 화면이 status() 로 안내


def _update(meta: dict, src: str) -> str:
    global _revision
    st = _state[src]
    st.updating = True
    try:
        results, optional_failed = {}, []
        for name in DATA_FILES:
            # 저장본이 망가졌으면 옛 ETag 를 보내지 않음 (304 를 받고 망가진 파일을 계속 쓰지 않게)
            etag = meta["files"].get(name, {}).get("etag") if _usable(name, src) else None
            try:
                results[name] = _fetch_if_changed(name, etag, src)
                if results[name][0] is not None:
                    # 일부만 온 데이터는 아무 파일도 쓰기 전에 실패 처리 → 옛 저장본·ETag·확인 시각 그대로
                    _check_not_partial(name, results[name][0], src)
            except Exception:
                if name not in OPTIONAL_FILES:
                    raise
                # 없어도 되는 파일만 실패: 그 파일은 옛 저장본(없으면 없음) 그대로 두고 나머지는 저장
                results[name] = (None, etag)
                optional_failed.append(name)
        changed = []
        for name, (data, etag) in results.items():
            if data is not None:
                _write_json(_cache_path(name, src), data)
                _loaded.pop((src, name), None)
                changed.append(name)
            meta["files"][name] = {"etag": etag}
        # 마지막 확인 시각은 본문과 메타를 모두 저장했을 때만 갱신
        _write_json(_meta_path(src), _meta_to_save({**meta, "checked_at": time.time(), "retry_wait": 0, "next_try": 0,
                                                     "stale": False}))
        st.last_error = None
        # 없어도 되는 파일이 실패했으면 조금 뒤에 다시 (화면이 부를 때마다 서버를 두드리지 않게)
        st.retry_after = time.monotonic() + RETRY_START_SECONDS if optional_failed else 0.0
        if changed:
            _revision += 1
        return i18n.t("data.updated", names=", ".join(changed)) if changed else i18n.t("data.upToDate")
    except Exception as error:  # 인터넷 끊김, 서버 장애, 이상한 데이터 등
        st.updating = False  # 아래 안내 문장이 '받는 중'으로 나오지 않게 먼저 내림
        st.last_error = _error_summary(error)
        meta["retry_wait"] = min(max(meta["retry_wait"] * 2, RETRY_START_SECONDS), RETRY_MAX_SECONDS)
        meta["next_try"] = time.time() + meta["retry_wait"]
        st.retry_after = time.monotonic() + meta["retry_wait"]
        try:
            _write_json(_meta_path(src), _meta_to_save(meta))
        except Exception:
            pass  # 쓰기 금지·잠금이어도 기존 저장본은 계속 씀
        if _all_saved(src):
            return data_message(src=src)
        raise DataError(i18n.t("data.noData", error=st.last_error)) from error
    finally:
        st.updating = False
        st.finished_at = time.monotonic()


# ---------- 읽기 ----------

def load(name: str, src: str | None = None):
    """저장본 읽기. 없으면 받아 본 뒤 다시 읽음 (그래도 없으면 DataError)"""
    src = _src(src)
    try:
        return _read_saved(name, src)
    except DataError:
        update_all(src=src)
        return _read_saved(name, src)


def _read_saved(name: str, src: str):
    path = _cache_path(name, src)
    key = (src, name)
    for attempt in range(3):
        try:
            stat = path.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
            hit = _loaded.get(key)
            if hit and hit[0] == stamp:
                return hit[1]
            data = json.loads(path.read_text(encoding="utf-8"))
            _validate(name, data)
            _loaded[key] = (stamp, data)
            return data
        except PermissionError as error:
            hit = _loaded.get(key)
            if hit:
                return hit[1]  # 백신의 잠깐 잠금 동안은 이미 읽어 둔 내용
            if attempt == 2:
                raise DataError(i18n.t("data.notSaved", name=name)) from error
            time.sleep(0.2)  # Windows: 막 새 파일로 바꾸는 중이면 잠깐 못 읽음
        except (ValueError, OSError) as error:
            raise DataError(i18n.t("data.notSaved", name=name)) from error
    raise DataError(i18n.t("data.notSaved", name=name))


_CONTROL = re.compile("[\x00-\x1f\x7f]")  # 보이지 않는 제어 문자 (줄바꿈·탭 등 포함)


class Translator:
    """'<id> Name' 같은 번역 키를 고른 언어로. 그 언어에 없으면 영어, 영어도 없으면 키 그대로
    (아이템·상인·퀘스트 이름은 dev 에 나오는 그대로: 우리가 번역하지 않음)"""

    def __init__(self, kind: str, lang: str | None = None):
        self.lang = lang if lang in i18n.LANGS else i18n.current_lang()
        # 한쪽 언어 파일만 없으면 있는 쪽을 씀 (둘 다 없을 때만 DataError)
        self.main = self._try_load(f"{kind}_{self.lang}")
        self.en = self.main if self.lang == "en" else self._try_load(f"{kind}_en")
        if self.main is None and self.en is None:
            raise DataError(i18n.t("data.notSaved", name=f"{kind}_{self.lang}"))
        self.main = self.main or {}
        self.en = self.en or {}

    @staticmethod
    def _try_load(name: str):
        try:
            return load(name)
        except DataError:
            return None

    def __call__(self, key: str) -> str:
        text = self.main.get(key) or self.en.get(key) or key
        # dev 이름에 가끔 섞인 보이지 않는 제어 문자(예 백스페이스)만 지움 (글자는 dev 그대로)
        return _CONTROL.sub("", text) if isinstance(text, str) else key


# 직접 실행하면 받아 보고 개수를 보여 줌 (개발용)
if __name__ == "__main__":
    import sys

    try:
        print(update_all(force="--force" in sys.argv))  # i18n-ok: 개발용 콘솔
    except DataError as error:
        print(f"[!] {error}")  # i18n-ok: 개발용 콘솔
        raise SystemExit(1)
    items = load("items")["items"]
    guns = [i for i in items.values() if "gun" in i["types"]]
    names = Translator("items")
    print(f"items {len(items)} / guns {len(guns)} / e.g. {names(guns[0]['name'])}")  # i18n-ok: 개발용 콘솔
    for name in DATA_FILES:
        print(f"  {_cache_path(name).name}: {_cache_path(name).stat().st_size // 1024} KB")  # i18n-ok: 개발용 콘솔
