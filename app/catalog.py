"""dev 데이터를 화면에 쓰기 좋은 모양으로 바꾸는 곳 (총 목록·상인 목록·살 수 있나).

이름은 모두 dev 에 나오는 그대로 (dev 한국어 → 없으면 영어, 우리가 번역하지 않음).
"""

from app import settings, tarkov_api

WEAPON_CATEGORY = "5422acb9af1c889c16000029"  # dev 종류 나무의 '무기'. 그 바로 아래 종류로 총을 나눔


def _data():
    return tarkov_api.load("items")


def done_quests() -> frozenset:
    """끝낸 퀘스트 id. 게임 로그 읽기가 생기기 전까지는 비어 있음 → 퀘스트로 풀리는 판매는 '아직 못 삼'"""
    return frozenset()


# ---------- 살 수 있나 ----------

def buy_status(item: dict, user: dict, flea: dict, quests: frozenset) -> dict:
    """그 아이템을 지금 살 수 있는지 (시제품 규칙, design.md 5번)

    - 상인: 상인 레벨 ≥ minTraderLevel 이고 (퀘스트 조건 없음 또는 끝낸 퀘스트) → {"state": "trader"}
    - 아니면 플리: noFlea 아님 + 플리 켜짐 + 캐릭터 레벨 ≥ max(플리 최소 레벨, 아이템 minLevelForFlea) → {"state": "flea"}
    - 아니면 {"state": "locked", "needs": [가장 쉬운 조건 …]} / 살 방법이 아예 없으면 {"state": "none"}
    """
    trader_levels = user["traders"]
    offers = [o for o in item.get("buyFromTrader") or [] if isinstance(o, dict) and isinstance(o.get("trader"), str)]

    def level_of(offer):
        value = offer.get("minTraderLevel")
        return value if isinstance(value, int) else 1

    ready = [o for o in offers
             if level_of(o) <= trader_levels.get(o["trader"], 1) and (not o.get("taskUnlock") or o["taskUnlock"] in quests)]
    if ready:
        best = min(ready, key=level_of)
        return {"state": "trader", "trader": best["trader"], "level": level_of(best)}

    # 플리: 켜짐(enabled 가 true)과 최소 레벨을 데이터로 확인할 수 있을 때만. 모르면 '살 수 있음'으로 단정하지 않음
    flea_level = None
    base = flea.get("minPlayerLevel")
    if (flea.get("enabled") is True and isinstance(base, int) and not isinstance(base, bool)
            and "noFlea" not in (item.get("types") or ())):
        own = item.get("minLevelForFlea")
        flea_level = max(base, own if isinstance(own, int) and not isinstance(own, bool) else 0)
        if user["playerLevel"] >= flea_level:
            return {"state": "flea", "level": flea_level}

    # 가장 쉬운 조건: 상인마다 (낮은 레벨, 같으면 퀘스트 없는 것) 하나씩 → 그중 쉬운 순
    def need_of(offer):
        need = {"kind": "trader", "trader": offer["trader"], "level": level_of(offer)}
        if offer.get("taskUnlock") and offer["taskUnlock"] not in quests:
            need["quest"] = offer["taskUnlock"]
        return need

    best_per_trader = {}
    for need in map(need_of, offers):
        key = (need["level"], "quest" in need)
        old = best_per_trader.get(need["trader"])
        if old is None or key < (old["level"], "quest" in old):
            best_per_trader[need["trader"]] = need
    trader_needs = sorted(best_per_trader.values(), key=lambda n: (n["level"], "quest" in n))
    # 배지에는 두 개까지: 플리 조건이 있으면 '가장 쉬운 상인 + 플리', 없으면 쉬운 상인 둘 (플리가 잘리지 않게)
    if flea_level is not None:
        needs = trader_needs[:1] + [{"kind": "flea", "level": flea_level}]
    else:
        needs = trader_needs[:2]
    return {"state": "locked", "needs": needs} if needs else {"state": "none"}


def user_levels(user: dict, traders_list: list, max_level: int) -> dict:
    """저장된 레벨을 지금 데이터 범위 안으로 (설정 파일을 손으로 고쳤거나 게임이 바뀐 경우).
    화면 표시와 살 수 있나 판단 모두 이 값을 씀"""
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
    quests = done_quests()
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
        out.append({
            "id": item["id"],
            "name": names(item.get("name", "")),
            "nameEn": names.en.get(item.get("name", ""), ""),
            "shortName": names(item.get("shortName", "")),
            "type": cat,
            "ergo": stats.get("ergonomics"),
            "recoilV": stats.get("recoilVertical"),
            "recoilH": stats.get("recoilHorizontal"),
            "image": preset.get("image512pxLink") or preset.get("gridImageLink") or item.get("gridImageLink"),
            "buy": buy_status(preset, user, flea, quests),
        })
    types = [{"id": cid, "name": names(categories[cid].get("name", "")), "count": n}
             for cid, n in sorted(type_count.items(), key=lambda kv: -kv[1]) if cid in categories]
    return {"guns": out, "types": types, "traders": trader_list, "quests": quest_names(out, lang), "settings": user}


def quest_names(gun_list: list, lang: str | None) -> dict:
    """목록에 나온 퀘스트 조건의 이름 (dev 그대로)"""
    ids = {need["quest"] for g in gun_list for need in g["buy"].get("needs", []) if need.get("quest")}
    if not ids:
        return {}
    names = tarkov_api.Translator("tasks", lang)
    return {qid: names(f"{qid} name") for qid in ids}


def traders(lang: str | None = None) -> list:
    """레벨 창에 보일 상인: 우리 아이템(총·부품)을 파는 상인만, dev 순서대로"""
    data = _data()
    selling = {o.get("trader") for item in data["items"].values() for o in item.get("buyFromTrader") or ()
               if isinstance(o, dict)}
    names = tarkov_api.Translator("traders", lang)
    out = []
    for tid, trader in tarkov_api.load("traders").items():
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


def max_player_level() -> int:
    value = _data().get("maxPlayerLevel")
    return value if isinstance(value, int) and value > 0 else settings.MAX_LEVEL_GUARD
