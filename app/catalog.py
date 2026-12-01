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

def _level(offer: dict) -> int:
    value = offer.get("minTraderLevel")
    return value if isinstance(value, int) and not isinstance(value, bool) else 1


def barter_index() -> dict | None:
    """교환으로 받는 아이템 id → 그 교환 목록 (dev barters 의 offeredItem).
    교환 파일이 아직 없으면(예전 버전에서 넘어와 인터넷이 없을 때) None → 나머지 화면은 그대로 보여 줌"""
    try:
        barters = tarkov_api.load("barters")["barters"]
    except tarkov_api.DataError:
        return None
    index = {}
    for barter in barters:
        offered = barter.get("offeredItem") if isinstance(barter.get("offeredItem"), dict) else {}
        if isinstance(offered.get("item"), str) and isinstance(barter.get("trader"), str):
            index.setdefault(offered["item"], []).append(barter)
    return index


def buy_status(sources: list, barters: list, flea_item: dict, user: dict, flea: dict, quests: frozenset) -> dict:
    """그것을 지금 구할 수 있는지 (design.md 5번 규칙 + 교환, 2026-12-01)

    sources : 돈으로 사는 후보 아이템들 (총이면 기본 프리셋·다른 프리셋·총몸, 부품이면 그 부품 하나)
    barters : 같은 후보들을 주는 교환 목록
    flea_item : 플리마켓 판단에 쓰는 아이템 (총이면 기본 프리셋)

    순서: 상인에게 돈으로 → 플리마켓 → 상인 교환 → 아직 안 됨(가장 쉬운 조건 둘) → 방법 없음
    - 상인·교환: 상인 레벨 ≥ minTraderLevel 이고 (퀘스트 조건 없음 또는 끝낸 퀘스트)
    - 플리: 켜짐 + 캐릭터 레벨 ≥ max(플리 최소 레벨, 아이템 minLevelForFlea), noFlea 아님. 정보가 없으면 플리로 단정 안 함
    """
    trader_levels = user["traders"]

    def ready(offer):
        return _level(offer) <= trader_levels.get(offer["trader"], 1) and (not offer.get("taskUnlock") or offer["taskUnlock"] in quests)

    money = [(src["id"], o) for src in sources for o in src.get("buyFromTrader") or ()
             if isinstance(o, dict) and isinstance(o.get("trader"), str)]
    trades = [b for b in barters if isinstance(b, dict) and isinstance(b.get("trader"), str)]

    now = [(item_id, o) for item_id, o in money if ready(o)]
    if now:
        item_id, best = min(now, key=lambda pair: _level(pair[1]))
        return {"state": "trader", "trader": best["trader"], "level": _level(best), "item": item_id}

    flea_level = None
    base = flea.get("minPlayerLevel")
    if (flea.get("enabled") is True and isinstance(base, int) and not isinstance(base, bool)
            and "noFlea" not in (flea_item.get("types") or ())):
        own = flea_item.get("minLevelForFlea")
        flea_level = max(base, own if isinstance(own, int) and not isinstance(own, bool) else 0)
        if user["playerLevel"] >= flea_level:
            return {"state": "flea", "level": flea_level}

    trade_now = [b for b in trades if ready(b)]
    if trade_now:
        best = min(trade_now, key=_level)
        return {"state": "barter", "trader": best["trader"], "level": _level(best),
                "item": best["offeredItem"]["item"], "cost": _cost(best)}

    # 가장 쉬운 조건: (종류·상인)마다 (낮은 레벨, 같으면 퀘스트 없는 것) 하나씩 → 쉬운 순 (같으면 돈 구매가 앞)
    best = {}
    for kind, item_id, offer in [("trader", i, o) for i, o in money] + [("barter", b["offeredItem"]["item"], b) for b in trades]:
        need = {"kind": kind, "trader": offer["trader"], "level": _level(offer), "item": item_id}
        if offer.get("taskUnlock") and offer["taskUnlock"] not in quests:
            need["quest"] = offer["taskUnlock"]
        if kind == "barter":
            need["cost"] = _cost(offer)
        key = (kind, offer["trader"])
        if key not in best or _need_key(need) < _need_key(best[key]):
            best[key] = need
    candidates = sorted(best.values(), key=_need_key)
    # 배지에는 두 개까지: 플리 조건이 있으면 '가장 쉬운 상인 조건 + 플리', 없으면 쉬운 조건 둘
    needs = candidates[:1] + [{"kind": "flea", "level": flea_level}] if flea_level is not None else candidates[:2]
    return {"state": "locked", "needs": needs} if needs else {"state": "none"}


def _need_key(need: dict) -> tuple:
    return need["level"], "quest" in need, need["kind"] == "barter"


def _cost(barter: dict) -> list:
    """교환에 내야 하는 것 [{item, count}] (이름은 화면용 names 사전에서)"""
    return [{"item": r["item"], "count": r.get("count", 1)} for r in barter.get("requiredItems") or ()
            if isinstance(r, dict) and isinstance(r.get("item"), str)]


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
    trades = barter_index()
    barters_missing = trades is None
    trades = trades or {}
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
            # 구하는 방법: 기본 프리셋뿐 아니라 같은 총의 다른 프리셋·총몸도 (교환이 다른 프리셋으로 나오는 경우가 많음)
            "buy": buy_status(
                sources=[preset] + [p for p in presets_of.get(item["id"], []) if p["id"] != preset["id"]] + [item],
                barters=[b for src in [item] + presets_of.get(item["id"], []) for b in trades.get(src["id"], [])],
                flea_item=preset, user=user, flea=flea, quests=quests),
        })
    types = [{"id": cid, "name": names(categories[cid].get("name", "")), "count": n}
             for cid, n in sorted(type_count.items(), key=lambda kv: -kv[1]) if cid in categories]
    return {"guns": out, "types": types, "traders": trader_list, "quests": quest_names(out, lang),
            "itemNames": item_names(out, names), "settings": user,
            "bartersMissing": barters_missing}  # 교환 정보가 없으면 '판매·교환 없음' 이라고 단정하지 않게


def _statuses(gun_list: list):
    for gun in gun_list:
        yield gun["buy"]
        yield from gun["buy"].get("needs", [])


def quest_names(gun_list: list, lang: str | None) -> dict:
    """목록에 나온 퀘스트 조건의 이름 (dev 그대로)"""
    ids = {s["quest"] for s in _statuses(gun_list) if s.get("quest")}
    if not ids:
        return {}
    names = tarkov_api.Translator("tasks", lang)
    return {qid: names(f"{qid} name") for qid in ids}


def item_names(gun_list: list, names) -> dict:
    """구하는 방법에 나온 아이템(받는 것·교환에 내는 것) 이름 (dev 그대로, 화면 설명용)"""
    ids = set()
    for s in _statuses(gun_list):
        if s.get("item"):
            ids.add(s["item"])
        ids.update(c["item"] for c in s.get("cost", []))
    return {iid: names(f"{iid} Name") for iid in ids}


def traders(lang: str | None = None) -> list:
    """레벨 창에 보일 상인: 우리 아이템(총·부품·완성 총)을 팔거나 교환해 주는 상인만, dev 순서대로
    (레프처럼 돈 판매는 없고 교환만 있는 상인도 들어감)"""
    data = _data()
    selling = {o.get("trader") for item in data["items"].values() for o in item.get("buyFromTrader") or ()
               if isinstance(o, dict)}
    selling |= {b.get("trader") for item_id, trades in (barter_index() or {}).items() if item_id in data["items"] for b in trades}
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
