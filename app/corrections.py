"""우리가 직접 적는 게임 사실 (data/corrections.json, 공식 위키 출처·확인 날짜와 함께).

dev 에 없거나 dev 와 다른 것만: 끝난 이벤트 교환 빼기, 인레이드에서 구하는 곳(보스·맵), 기본 조립에 빠진 부품.
파일이 망가져도 프로그램은 켜지고 보정만 빠진다 (dev 데이터만으로 동작).
"""

import json
import threading

from app import paths

CORRECTIONS_FILE = paths.DATA_DIR / "corrections.json"

_lock = threading.Lock()
_cache: dict | None = None


def _load() -> dict:
    global _cache
    with _lock:
        if _cache is None:
            try:
                data = json.loads(CORRECTIONS_FILE.read_text(encoding="utf-8"))
                _cache = data if isinstance(data, dict) else {}
            except (OSError, ValueError):
                _cache = {}
        return _cache


def _entries(section: str) -> list:
    block = _load().get(section)
    items = block.get("items") if isinstance(block, dict) else None
    return [e for e in items if isinstance(e, dict)] if isinstance(items, list) else []


def raid_sources() -> dict:
    """총 id → 인레이드 출처 [{who|map, wiki}] (위키 Location 절)"""
    out = {}
    for e in _entries("raidSources"):
        if isinstance(e.get("item"), str) and (isinstance(e.get("who"), str) or isinstance(e.get("map"), str)):
            out.setdefault(e["item"], []).append({k: e[k] for k in ("who", "map", "wiki") if isinstance(e.get(k), str)})
    return out


def preset_parts(gun_id: str) -> list:
    """dev 기본 조립에 빠진 부품 id 목록 (위키 정보 상자의 기본 부품, 예 RPK-16 기본 탄창)"""
    return [e["add"] for e in _entries("presetParts") if e.get("item") == gun_id and isinstance(e.get("add"), str)]


def excluded_barter(barter: dict) -> bool:
    """보정 파일에 적어 둔 '뺄 교환'인지 (상인·받는 것·내는 것이 같으면)"""
    offered = (barter.get("offeredItem") or {}).get("item")
    required = barter.get("requiredItems") if isinstance(barter.get("requiredItems"), list) else []
    needs = sorted(r["item"] for r in required if isinstance(r, dict) and isinstance(r.get("item"), str))
    for e in _entries("excludeBarters"):
        requires = e.get("requires")
        if not (isinstance(requires, list) and all(isinstance(x, str) for x in requires)):
            continue  # 모양이 틀린 항목은 무시 (보정이 화면을 멈추지 않게)
        if e.get("trader") == barter.get("trader") and e.get("offered") == offered and sorted(requires) == needs:
            return True
    return False
