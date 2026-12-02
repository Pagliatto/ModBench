"""dev 데이터를 화면에 쓰기 좋은 모양으로 바꾸는 곳 (총 목록·상인 목록·구하는 법).

이름은 모두 dev 에 나오는 그대로 (dev 한국어 → 없으면 영어, 우리가 번역하지 않음).
구하는 법 (design.md 2-3): 상인 돈 · 플리마켓 · 상인 교환 · 은신처 제작 · 퀘스트 보상 · 인레이드(위키 보정)
"""

import json
import math
import threading
import time

from app import corrections, settings, tarkov_api

WEAPON_CATEGORY = "5422acb9af1c889c16000029"  # dev 종류 나무의 '무기'. 그 바로 아래 종류로 총을 나눔
NOW_KINDS = ("trader", "flea", "barter")  # 레벨이 되면 지금 바로 구할 수 있는 방법 (이 순서로 앞에)
OTHER_KINDS = ("craft", "quest", "raid")  # 은신처·퀘스트 진행·운에 달린 방법 (회색, 맨 뒤)


def _data():
    return tarkov_api.load("items")


def _optional(name: str):
    """없어도 되는 파일 (교환·제작·퀘스트 보상 등). 없으면 None → 그 방법만 빠짐"""
    try:
        return tarkov_api.load(name)
    except tarkov_api.DataError:
        return None


# ---------- 끝낸 퀘스트 (게임 로그, quest_log.py) ----------
# 첫 읽기는 로그가 많으면 10초쯤 걸려서 뒤에서 읽고, 화면은 마지막 결과를 씀. 결과가 바뀌면 rev 가 올라감 → 화면이 다시 받음
QUEST_RECHECK_SECONDS = 60  # 게임을 하는 동안 새로 끝낸 퀘스트를 이 간격으로 다시 확인 (색인 덕분에 빠름)
_quest_lock = threading.Lock()
_quest = {"done": frozenset(), "state": "idle", "folders": 0, "rev": 0, "checked": 0.0, "mode": "pve",
          "running": False, "gen": 0, "again": False}
# gen: 게임 폴더·게임 모드를 바꿀 때마다 1씩 (읽는 중에 바뀌면 그 결과는 버리고 다시)
# mode: 그 결과가 어느 모드의 로그인지 (로그는 모드마다 따로 셈, quest_log GAME_MODES)


def quest_snapshot() -> tuple[frozenset, dict]:
    """끝낸 퀘스트와 화면용 상태를 **같은 순간**에 함께 (목록 계산과 rev 가 어긋나지 않게)"""
    with _quest_lock:
        return _quest["done"], {"state": _quest["state"], "done": len(_quest["done"]),
                                "folders": _quest["folders"], "rev": _quest["rev"]}


def done_quests() -> frozenset:
    """끝낸 퀘스트 id (마지막으로 읽은 결과). 아직 못 읽었거나 로그가 없으면 비어 있음 → 퀘스트 조건은 '조건 필요'"""
    return quest_snapshot()[0]


def quest_status() -> dict:
    """화면 위쪽 줄용: state = idle/reading/ok/noFolder/error, done = 끝낸 수, folders = 로그 폴더 수, rev"""
    return quest_snapshot()[1]


def game_dir_changed() -> None:
    """게임 폴더를 바꿨을 때: 세대를 올리고 바로 다시 읽기 (읽는 중이면 끝난 뒤 다시)"""
    with _quest_lock:
        _quest["gen"] += 1
    refresh_quests(force=True)


def mode_changed() -> None:
    """게임 모드를 바꿨을 때: 다른 모드의 끝낸 퀘스트를 쓰지 않도록 비우고 그 모드 로그를 다시 읽음"""
    with _quest_lock:
        _quest["gen"] += 1
        _quest.update(done=frozenset(), state="reading", folders=0)
        _quest["rev"] += 1
    refresh_quests(force=True)


def _current_mode() -> str:
    try:
        mode = settings.load()["mode"]
    except settings.SettingsReadError:
        mode = "pve"
    return mode if mode in settings.MODES else "pve"


def refresh_quests(force: bool = False) -> None:
    """뒤에서 로그를 다시 읽음. 이미 읽는 중이면: force 는 '끝나면 한 번 더'로 예약, 아니면 건너뜀"""
    with _quest_lock:
        if _quest["running"]:
            if force:
                _quest["again"] = True
            return
        if not force and time.monotonic() - _quest["checked"] < QUEST_RECHECK_SECONDS and _quest["state"] != "idle":
            return
        _quest["running"] = True
        if _quest["state"] in ("idle", "noFolder", "error"):
            _quest["state"] = "reading"
    threading.Thread(target=_read_quests, name="quest-log", daemon=True).start()


def _read_quests() -> None:
    from app import quest_log  # 로그를 안 쓰는 시험·도구에서는 불러오지 않게
    while True:
        with _quest_lock:
            gen = _quest["gen"]
            _quest["again"] = False
        mode = _current_mode()
        try:
            folder = settings.game_dir()
            count = settings.check_game_dir(folder) if folder else 0
            if count is None:
                # 폴더를 잠깐 못 읽음(권한·잠금): 지난 결과를 지우지 않고 상태만 오류 (데이터를 버리지 않는 쪽)
                result = {"done": _quest["done"], "state": "error", "folders": _quest["folders"]}
            elif not count:
                result = {"done": frozenset(), "state": "noFolder", "folders": 0}
            else:
                result = {"done": quest_log.done_quest_ids(mode), "state": "ok", "folders": count}
        except Exception:
            # 로그를 못 읽어도 화면은 그대로 (지난 결과 유지, 상태만 오류)
            result = {"done": _quest["done"], "state": "error", "folders": _quest["folders"]}
        with _quest_lock:
            if gen != _quest["gen"] or _quest["again"]:
                continue  # 읽는 동안 게임 폴더·모드가 바뀌었거나 다시 읽기 요청 → 이 결과는 버리고 다시
            changed = result["done"] != _quest["done"] or result["state"] != _quest["state"]
            _quest.update(result, mode=mode, running=False, checked=time.monotonic())
            if changed:
                _quest["rev"] += 1
            return


def _int(value, default: int) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def _round(value):
    """dev 수치의 소수 오차 정리 (예 63.599999999999994 → 63.6). 숫자가 아니면 그대로"""
    return round(value, 2) if isinstance(value, (int, float)) and not isinstance(value, bool) else value


def _cost(row: dict) -> list:
    """교환·제작에 내야 하는 것 [{item, count}] (이름은 화면용 names 사전에서)"""
    required = row.get("requiredItems")
    if not isinstance(required, list):  # 모양이 이상한 데이터는 '내는 것 없음'으로 (화면이 멈추지 않게)
        return []
    out = []
    for r in required:
        if isinstance(r, dict) and isinstance(r.get("item"), str):
            count = r.get("count", 1)
            out.append({"item": r["item"], "count": count if isinstance(count, (int, float)) and not isinstance(count, bool) else 1})
    return out


# ---------- 원본 정리 (이벤트 교환 빼기·중복 빼기) ----------

def barter_index() -> dict | None:
    """교환으로 받는 아이템 id → 지금 유효한 교환 목록.
    - 퀘스트 아이템을 내야 하는 교환은 끝난 이벤트 교환이라 뺌 (할로윈 2026 백신 등, design.md 2-3)
    - 보정 파일(data/corrections.json)에 적은 교환도 뺌
    - 완전히 같은 교환이 두 번 있으면 하나만
    교환 파일이 아직 없으면 None"""
    data = _optional("barters")
    if data is None:
        return None
    quest_items = set(_data().get("questItems") or ())
    index, seen = {}, set()
    for barter in data["barters"]:
        if not isinstance(barter, dict):
            continue
        offered = barter.get("offeredItem") if isinstance(barter.get("offeredItem"), dict) else {}
        if not (isinstance(offered.get("item"), str) and isinstance(barter.get("trader"), str)):
            continue
        cost = _cost(barter)
        if any(c["item"] in quest_items for c in cost) or corrections.excluded_barter(barter):
            continue
        key = json.dumps([barter["trader"], barter.get("minTraderLevel"), barter.get("taskUnlock"), offered, cost], sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        index.setdefault(offered["item"], []).append(barter)
    return index


def craft_index() -> dict:
    """제작으로 만드는 아이템 id → 제작 목록"""
    data = _optional("crafts") or {"crafts": []}
    index = {}
    for craft in data["crafts"]:
        if not isinstance(craft, dict):
            continue
        product = craft.get("productItem") if isinstance(craft.get("productItem"), dict) else {}
        if isinstance(product.get("item"), str) and isinstance(craft.get("station"), str):
            index.setdefault(product["item"], []).append(craft)
    return index


def reward_index() -> dict:
    """퀘스트 보상으로 받는 아이템 id → [(퀘스트 id, 상인 id)]"""
    data = _optional("tasks") or {"tasks": {}}
    index = {}
    for task_id, task in data["tasks"].items():
        rewards = task.get("rewards") if isinstance(task, dict) else None
        for reward in rewards if isinstance(rewards, list) else ():
            if isinstance(reward, dict) and isinstance(reward.get("item"), str):
                index.setdefault(reward["item"], []).append((task_id, task.get("trader")))
    return index


# ---------- 구하는 법 ----------

def obtain_routes(sources: list, barters: list, crafts: list, rewards: list, raids: list,
                  flea_item: dict, user: dict, flea: dict, quests: frozenset) -> list:
    """구하는 법 전부. 각 방법: {"kind", "ready": True(지금 됨)/False(조건 필요)/None(레벨로 판단 못 함), …}

    sources : 돈으로 사는 후보 (총이면 기본 프리셋·다른 프리셋·총몸)   barters·crafts·rewards : 같은 후보를 주는 것
    - 상인 돈·교환: 상인마다 하나 (지금 되는 것 중 가장 낮은 레벨, 없으면 가장 쉬운 조건)
    - 플리: 켜짐 + 캐릭터 레벨 ≥ max(플리 최소 레벨, 아이템 minLevelForFlea), noFlea 아님. 정보가 없으면 넣지 않음
    - 제작(시설마다 가장 낮은 레벨)·퀘스트 보상·인레이드: 은신처·진행·운에 달려 ready 는 None
    순서: 지금 됨(상인→플리→교환) → 조건 필요(쉬운 순) → 제작·퀘스트·인레이드
    """
    levels = user["traders"]

    def check(offer):
        need_quest = bool(offer.get("taskUnlock")) and offer["taskUnlock"] not in quests
        level = _int(offer.get("minTraderLevel"), 1)
        return level, need_quest, level <= levels.get(offer["trader"], 1) and not need_quest

    def best_per_trader(kind, pairs):
        chosen = {}
        for item_id, offer in pairs:
            level, need_quest, ready = check(offer)
            route = {"kind": kind, "trader": offer["trader"], "level": level, "item": item_id, "ready": ready}
            if kind == "trader" and _price(offer.get("priceRUB")):
                route["price"] = offer["priceRUB"]  # 루블 환산 (달러·유로 상인도)
            if need_quest:
                route["quest"] = offer["taskUnlock"]
            if kind == "barter":
                route["cost"] = _cost(offer)
            # 같은 상인의 여러 판매(총의 프리셋들·레벨별 판매): 지금 되는 것 중에는 싼 것 (가격 모르는 것은 뒤),
            # 아직 안 되는 것 중에는 가장 쉬운 조건 (검수 15: 레벨만 보면 더 싼 판매를 버림)
            price = route.get("price")
            rank = (False, price is None, price or 0, level) if ready else (True, level, need_quest)
            old = chosen.get(offer["trader"])
            if old is None or rank < old[0]:
                chosen[offer["trader"]] = (rank, route)
        return [route for _, route in chosen.values()]

    money = [(src["id"], o) for src in sources for o in src.get("buyFromTrader") or ()
             if isinstance(o, dict) and isinstance(o.get("trader"), str)]
    routes = best_per_trader("trader", money)
    routes += best_per_trader("barter", [(b["offeredItem"]["item"], b) for b in barters])

    base = flea.get("minPlayerLevel")
    if flea.get("enabled") is True and isinstance(base, int) and not isinstance(base, bool) \
            and "noFlea" not in (flea_item.get("types") or ()):
        level = max(base, _int(flea_item.get("minLevelForFlea"), 0))
        route = {"kind": "flea", "level": level, "ready": user["playerLevel"] >= level}
        if _price(flea_item.get("avg24hPrice")):
            route["price"] = flea_item["avg24hPrice"]  # 24시간 평균 (사용자 2026-12-01)
        routes.append(route)

    stations = {}
    for craft in crafts:
        level = _int(craft.get("level"), 1)
        if craft["station"] not in stations or level < stations[craft["station"]]["level"]:
            stations[craft["station"]] = {"kind": "craft", "station": craft["station"], "level": level,
                                          "item": craft["productItem"]["item"], "cost": _cost(craft), "ready": None}
    routes += stations.values()
    seen_tasks = set()
    for task_id, trader_id in rewards:
        if task_id not in seen_tasks:
            seen_tasks.add(task_id)
            routes.append({"kind": "quest", "task": task_id, "trader": trader_id, "ready": None})
    routes += [{"kind": "raid", **raid, "ready": None} for raid in raids]

    def order(route):
        if route["ready"] is True:
            # 지금 되는 것은 싼 것부터 (가격 모르는 것은 뒤) → 첫 배지 = 가장 싼 곳 (사용자 2026-12-01)
            price = route.get("price")
            return 0, price is None, price or 0, NOW_KINDS.index(route["kind"]), route.get("level", 0)
        if route["ready"] is False:
            return 1, route.get("level", 0), "quest" in route, NOW_KINDS.index(route["kind"])
        return 2, OTHER_KINDS.index(route["kind"]), route.get("level", 0)
    return sorted(routes, key=order)


def _price(value) -> bool:
    """쓸 수 있는 가격인지 (양의 정수·소수, 참/거짓 아님)"""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value < 1e12  # 무한대·터무니없는 값 거름


def best_price(routes: list) -> dict | None:
    """지금 살 수 있는 가장 싼 값 {"price", "kind", "trader"?}. 상인 돈·플리만 (교환은 값을 못 매김). 없으면 None"""
    best = None
    for r in routes:  # 원래 값으로 비교하고 마지막에 반올림 (먼저 반올림하면 더 비싼 곳이 고를 수 있음, 검수 15)
        if r["ready"] is True and r["kind"] in ("trader", "flea") and _price(r.get("price")):
            if best is None or r["price"] < best["price"]:
                best = r
    if best is None:
        return None
    out = {"price": round(best["price"]), "kind": best["kind"]}
    if best.get("trader"):
        out["trader"] = best["trader"]
    return out


def summary(routes: list) -> str:
    """카드 정렬·거르기에 쓰는 한 단어: 지금 되는 가장 좋은 방법 / locked / other(제작·퀘스트·인레이드뿐) / none"""
    if not routes:
        return "none"
    first = routes[0]
    if first["ready"] is True:
        return first["kind"]
    return "locked" if first["ready"] is False else "other"


def user_levels(user: dict, traders_list: list, max_level: int) -> dict:
    """저장된 레벨을 지금 데이터 범위 안으로 (설정 파일을 손으로 고쳤거나 게임이 바뀐 경우).
    화면 표시와 구하는 법 판단 모두 이 값을 씀"""
    trader_max = {t["id"]: t["maxLevel"] for t in traders_list}
    return {
        **user,
        "playerLevel": min(max(user["playerLevel"], 1), max_level),
        "traders": {tid: min(lv, trader_max[tid]) for tid, lv in user["traders"].items() if tid in trader_max},
    }


# ---------- 목록 ----------

def _weapon_type(item: dict, categories: dict) -> str | None:
    """'무기' 바로 아래 종류 (돌격소총·기관총 등). 작은 종류(L M G 등)보다 이 단계가 게임 화면과 가깝다"""
    for cat_id in item.get("categories") or ():
        cat = categories.get(cat_id)
        if isinstance(cat, dict) and cat.get("parent") == WEAPON_CATEGORY:
            return cat_id
    return None


def guns(lang: str | None = None) -> dict:
    """홈 화면 총 목록. 기본 프리셋이 없는 것(신호탄 권총·신호탄 등)은 모딩할 게 없어 뺌"""
    data = _data()
    items, categories = data["items"], data.get("itemCategories") or {}
    names = tarkov_api.Translator("items", lang)
    trader_list = traders(lang)
    user = user_levels(settings.load(), trader_list, max_player_level())
    flea = data.get("fleaMarket") or {}
    quests, quest_state = quest_snapshot()  # 이 목록 계산에 쓴 끝낸 퀘스트와 그 rev 를 함께 돌려줌
    trades = barter_index()
    barters_missing = trades is None
    trades = trades or {}
    crafts, rewards, raids = craft_index(), reward_index(), corrections.raid_sources()
    presets_of = {}  # 총 id → 그 총의 완성 총(프리셋)들
    for other in items.values():
        base = (other.get("properties") or {}).get("baseItem") if "preset" in (other.get("types") or ()) else None
        if isinstance(base, str):
            presets_of.setdefault(base, []).append(other)
    out, type_count = [], {}
    for item in items.values():
        if "gun" not in (item.get("types") or ()):
            continue
        props = item.get("properties") or {}
        preset = items.get(props.get("defaultPreset") or "")
        if not preset:
            continue
        cat = _weapon_type(item, categories)
        type_count[cat] = type_count.get(cat, 0) + 1
        stats = preset.get("properties") or {}
        # 같은 총으로 치는 것: 기본 프리셋 · 다른 프리셋 · 총몸 (교환·보상이 다른 프리셋으로 나오는 경우가 많음)
        group = [preset] + [p for p in presets_of.get(item["id"], []) if p["id"] != preset["id"]] + [item]
        routes = obtain_routes(
            sources=group,
            barters=[b for src in group for b in trades.get(src["id"], [])],
            crafts=[c for src in group for c in crafts.get(src["id"], [])],
            rewards=[r for src in group for r in rewards.get(src["id"], [])],
            raids=raids.get(item["id"], []),
            flea_item=preset, user=user, flea=flea, quests=quests)
        out.append({
            "id": item["id"],
            "name": names(item.get("name", "")),
            "nameEn": names.en.get(item.get("name", ""), ""),
            "shortName": names(item.get("shortName", "")),
            "type": cat,
            **_card_stats(item, preset, items),
            "image": preset.get("image512pxLink") or preset.get("gridImageLink") or item.get("gridImageLink"),
            "routes": routes,
            "buy": summary(routes),
        })
    types = [{"id": cid, "name": names(categories[cid].get("name", "")), "count": n}
             for cid, n in sorted(type_count.items(), key=lambda kv: -kv[1]) if cid in categories]
    return {"guns": out, "types": types, "traders": trader_list, "names": route_names(out, names, lang),
            "settings": user, "bartersMissing": barters_missing,  # 교환 정보가 없으면 '교환 없음'이라고 단정하지 않게
            "quests": quest_state}


def route_names(gun_list: list, item_names, lang: str | None) -> dict:
    """구하는 법에 나온 이름들 (dev 그대로): 아이템·퀘스트·상인·은신처 시설·보스/세력·맵"""
    routes = [r for g in gun_list for r in g["routes"]]
    items = {r["item"] for r in routes if r.get("item")} | {c["item"] for r in routes for c in r.get("cost", [])}
    quests = {r["quest"] for r in routes if r.get("quest")} | {r["task"] for r in routes if r.get("task")}
    out = {"items": {iid: item_names(f"{iid} Name") for iid in items}, "quests": {},
           "traders": trader_names(lang), "stations": {}, "raid": {}}
    if quests:
        task_names = tarkov_api.Translator("tasks", lang)
        out["quests"] = {qid: task_names(f"{qid} name") for qid in quests}
    hideout = _optional("hideout")
    if hideout:
        try:
            station_names = tarkov_api.Translator("hideout", lang)
            out["stations"] = {sid: station_names(st.get("name") or sid) for sid, st in hideout.items()}
        except tarkov_api.DataError:
            pass
    try:
        map_names = tarkov_api.Translator("maps", lang)
        keys = {r["who"] for r in routes if r.get("who")} | {f"{r['map']} Name" for r in routes if r.get("map")}
        out["raid"] = {k: map_names(k) for k in keys}
    except tarkov_api.DataError:
        pass
    return out


# 상인 순서 = 게임 상인 아이콘 순서 (사용자 2026-12-02, 위키 Traders 문서 순서와 같음). 목록에 없는 상인은 뒤에 dev 순서대로
TRADER_ORDER = ("prapor", "therapist", "fence", "skier", "peacekeeper", "mechanic", "ragman", "jaeger", "ref",
                "lightkeeper", "btr-driver")


def _trader_rank(trader: dict) -> int:
    name = trader.get("normalizedName")
    return TRADER_ORDER.index(name) if name in TRADER_ORDER else len(TRADER_ORDER)


def traders(lang: str | None = None) -> list:
    """레벨 창에 보일 상인: 우리 아이템(총·부품·완성 총)을 팔거나 교환해 주는 상인만, 게임 아이콘 순서로
    (레프처럼 돈 판매는 없고 교환만 있는 상인도 들어감)"""
    data = _data()
    selling = {o.get("trader") for item in data["items"].values() for o in item.get("buyFromTrader") or ()
               if isinstance(o, dict)}
    selling |= {b.get("trader") for item_id, trades in (barter_index() or {}).items() if item_id in data["items"] for b in trades}
    names = tarkov_api.Translator("traders", lang)
    out = []
    all_traders = tarkov_api.load("traders")
    # sorted 는 같은 순위끼리 원래(dev) 순서를 지킴
    for tid, trader in sorted(all_traders.items(), key=lambda kv: _trader_rank(kv[1])):
        if tid not in selling:
            continue
        levels = [lv for lv in trader.get("levels") or () if isinstance(lv, dict)]
        out.append({
            "id": tid,
            "name": names(trader.get("name", "")),
            "maxLevel": max([lv.get("level", 1) for lv in levels] or [1]),
            # 상인 레벨마다 필요한 캐릭터 레벨 (레벨 창에 참고로 보여 줌)
            "playerLevels": {str(lv.get("level")): lv.get("requiredPlayerLevel") for lv in levels},
        })
    return out


def trader_names(lang: str | None = None) -> dict:
    """모든 상인 이름 (퀘스트 보상의 상인처럼 레벨 창에 없는 상인도)"""
    names = tarkov_api.Translator("traders", lang)
    return {tid: names(t.get("name", "")) for tid, t in tarkov_api.load("traders").items()}


def max_player_level() -> int:
    value = _data().get("maxPlayerLevel")
    return value if isinstance(value, int) and value > 0 else settings.MAX_LEVEL_GUARD


# ---------- 조립 화면: 총 하나 ----------

def _slots(item: dict, names, items: dict) -> list:
    """부품 자리 목록 (dev 자리 이름 그대로, 끼울 수 있는 부품은 우리 아이템 목록에 있는 것만)"""
    out = []
    for slot in (item.get("properties") or {}).get("slots") or ():
        if not isinstance(slot, dict) or not isinstance(slot.get("id"), str):
            continue
        allowed = ((slot.get("filters") or {}).get("allowedItems") or []) if isinstance(slot.get("filters"), dict) else []
        out.append({
            "id": slot["id"],
            "name": names(slot.get("name") or slot.get("nameId") or ""),
            "required": slot.get("required") is True,
            "allowed": [iid for iid in allowed if isinstance(iid, str) and iid in items and "mods" in (items[iid].get("types") or ())],
        })
    return out


def _list(value) -> list:
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _preset_contents(gun_id: str, preset: dict) -> list:
    """기본 프리셋에 든 부품 id (같은 부품이 여러 개면 그 수만큼, 총몸 빼고)"""
    out = []
    for c in preset.get("containsItems") or ():
        iid = c.get("item", {}).get("id") if isinstance(c.get("item"), dict) else c.get("item")
        count = c.get("count", 1)
        count = count if isinstance(count, int) and not isinstance(count, bool) and 1 <= count <= 10 else 1
        if isinstance(iid, str) and iid != gun_id:
            out += [iid] * count
    return out


def _preset_additions(gun: dict, contents: list, items: dict) -> list:
    """보정으로 기본 조립에 더할 부품 중 **실제로 끼워지는 것만** (조립 화면과 카드가 같은 기준을 씀, 검수 22):
    총몸이나 프리셋 부품의 자리 중 그 부품을 받는 자리가 있고, 그 자리가 프리셋 부품으로 아직 비어 있을 때만. 같은 부품은 한 번"""
    holders = [gun] + [items[i] for i in dict.fromkeys(contents) if i in items]
    out = []
    for add in dict.fromkeys(corrections.preset_parts(gun["id"])):
        if add not in items or add in contents:
            continue
        for holder in holders:
            slot = next((s for s in ((holder.get("properties") or {}).get("slots") or ())
                         if isinstance(s, dict) and add in (((s.get("filters") or {}).get("allowedItems")) or ())), None)
            if slot is not None:
                taken = set(((slot.get("filters") or {}).get("allowedItems")) or ()) & set(contents + out)
                if not taken:
                    out.append(add)
                break
    return out


def _card_stats(gun: dict, preset: dict, items: dict) -> dict:
    """총 목록 카드의 에르고·반동 = dev 기본 프리셋 값. 보정으로 기본 조립에 부품을 더한 총(예 RPK-16 탄창)만
    조립 화면과 같은 식으로 다시 계산 (조립 화면 첫 수치와 카드가 같게)"""
    stats = preset.get("properties") or {}
    contents = _preset_contents(gun["id"], preset)
    added = _preset_additions(gun, contents, items)
    if not added:
        return {"ergo": _round(stats.get("ergonomics")), "recoilV": _round(stats.get("recoilVertical")),
                "recoilH": _round(stats.get("recoilHorizontal"))}
    gp = gun.get("properties") or {}
    parts = contents + added
    ergo = _num(gp.get("ergonomics")) + sum(_num((items.get(i) or {}).get("ergonomicsModifier")) for i in parts)
    recoil = sum(_num((items.get(i) or {}).get("recoilModifier")) for i in parts)
    half_up = lambda x: math.floor(x + 0.5)  # 화면(builder.js)의 Math.round 와 같게
    return {"ergo": _round(ergo), "recoilV": half_up(_num(gp.get("recoilVertical")) * (1 + recoil / 100)),
            "recoilH": half_up(_num(gp.get("recoilHorizontal")) * (1 + recoil / 100))}


def _num(value, default=0):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else default


def gun_detail(gun_id: str, lang: str | None = None) -> dict | None:
    """조립 화면에 필요한 것 전부: 총 기본 수치·자리, 끼울 수 있는 부품(자리 나무를 따라 닿는 것만)과
    부품마다 수치·같이 못 씀·구하는 법, 기본 프리셋의 부품 목록. 총이 아니거나 기본 프리셋이 없으면 None"""
    data = _data()
    items = data["items"]
    gun = items.get(gun_id)
    preset = items.get(((gun or {}).get("properties") or {}).get("defaultPreset") or "")
    if not gun or "gun" not in (gun.get("types") or ()) or not preset:
        return None
    names = tarkov_api.Translator("items", lang)
    trader_list = traders(lang)
    user = user_levels(settings.load(), trader_list, max_player_level())
    flea = data.get("fleaMarket") or {}
    quests, quest_state = quest_snapshot()
    trades = barter_index() or {}
    crafts, rewards = craft_index(), reward_index()

    parts, queue = {}, [gun_id]
    seen = {gun_id}
    gun_slots = None
    while queue:  # 자리 나무를 따라 닿는 부품만 모음 (M4A1 은 약 600개)
        item_id = queue.pop()
        slots = _slots(items[item_id], names, items)
        if item_id == gun_id:
            gun_slots = slots
        else:
            part = items[item_id]
            routes = obtain_routes(sources=[part], barters=trades.get(item_id, []), crafts=crafts.get(item_id, []),
                                   rewards=rewards.get(item_id, []), raids=[], flea_item=part, user=user, flea=flea,
                                   quests=quests)
            props = part.get("properties") or {}
            parts[item_id] = {
                "id": item_id,
                "name": names(part.get("name", "")),
                "shortName": names(part.get("shortName", "")),
                "icon": part.get("iconLink") or part.get("gridImageLink"),
                # 마우스를 올렸을 때 크게 보여 줄 사진 (사용자 2026-12-01). 512px 사진 → 없으면 격자 사진
                "image": part.get("image512pxLink") or part.get("gridImageLink") or part.get("iconLink"),
                # 원래 값 그대로 (더한 뒤 화면에서 반올림: 먼저 반올림하면 합계가 틀림, 예 0.064kg)
                "ergo": _num(part.get("ergonomicsModifier")),
                "recoil": _num(part.get("recoilModifier")),  # % 숫자 (예 -5 = -5%)
                "weight": _num(part.get("weight")),
                "capacity": props.get("capacity") if isinstance(props.get("capacity"), int) else None,
                "categories": _list(part.get("categories")),
                "conflicts": {"items": _list(part.get("conflictingItems")),
                              "slots": _list(part.get("conflictingSlotIds")),
                              "categories": _list(part.get("conflictingCategories"))},
                "slots": slots,
                "routes": routes,
                "buy": summary(routes),
                "price": best_price(routes),
            }
        for slot in slots:
            for iid in slot["allowed"]:
                if iid not in seen:
                    seen.add(iid)
                    queue.append(iid)

    # 같은 부품이 여러 개면 그 수만큼 (예: MPX 레일 덮개 2개, T-5000M 3개). 하나만 넣으면 무게 등이 모자람 (2026-12-01 확인)
    default = _preset_contents(gun_id, preset)
    # dev 기본 조립에 빠진 부품 (보정 파일, 예 RPK-16 기본 탄창): 받는 자리가 비어 있을 때만, 맨 뒤에 (카드와 같은 기준)
    default += [iid for iid in _preset_additions(gun, default, items) if iid in parts]
    gp = gun.get("properties") or {}
    stats = preset.get("properties") or {}
    return {
        "gun": {
            "id": gun_id,
            "name": names(gun.get("name", "")),
            "image": preset.get("image512pxLink") or preset.get("gridImageLink") or gun.get("gridImageLink"),
            "ergo": _num(gp.get("ergonomics")),
            "recoilV": _num(gp.get("recoilVertical")),
            "recoilH": _num(gp.get("recoilHorizontal")),
            "weight": _num(gun.get("weight")),
            "fireRate": gp.get("fireRate") if isinstance(gp.get("fireRate"), int) else None,
            "slots": gun_slots or [],
            # 총몸만의 가장 싼 값 (조립 합계 = 총몸 + 끼운 부품). 기본 프리셋 값이 아님
            "price": best_price(obtain_routes(sources=[gun], barters=[], crafts=[], rewards=[], raids=[],
                                              flea_item=gun, user=user, flea=flea, quests=quests)),
            # dev 기본 프리셋 수치 (계산이 맞는지 화면에서 비교·시험용)
            "presetStats": {"ergo": stats.get("ergonomics"), "recoilV": stats.get("recoilVertical"),
                            "recoilH": stats.get("recoilHorizontal")},
        },
        "parts": parts,
        "defaultParts": default,
        "traders": trader_list,
        "names": route_names([{"routes": p["routes"]} for p in parts.values()], names, lang),
        "settings": user,
        "bartersMissing": barter_index() is None,
        "quests": quest_state,
    }
