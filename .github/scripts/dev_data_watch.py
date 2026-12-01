"""tarkov.dev 공개 데이터가 지난번과 달라졌는지 보고, 달라졌으면 디스코드 데이터-알림 채널에 요약을 보낸다.
(RaidBriefer .github/scripts/dev_data_watch.py 방식을 ModBench 가 쓰는 칸에 맞게 줄임)

깃허브 Actions(.github/workflows/dev-data-watch.yml)가 하루 한 번, PvE(pve)와 PvP(regular) 데이터를 따로 실행한다.
보는 것 = 프로그램이 쓰는 칸만:
  카드 위쪽 (우리 할 일이 생길 수 있는 것)
    - 계산식 재검증: dev 기본 프리셋(완성 총) 전부를 우리 식(design.md 4번)으로 다시 계산해 dev 값과 비교.
      안 맞는 총 목록이 지난번과 달라지면 알림 (2026-12-01 알려진 차이 4개: MPX·P90·RPK-16 은 dev 가 같은 부품을 한 번만 셈,
      VSK-94 수직 반동은 60.5 를 게임이 60 으로 보임 — 0.5 올림 규칙이 328개 중 327개 맞고 이것만 다름)
    - 총이 생기거나 없어짐, 총 기본 수치(에르고·반동·무게·연사 속도·기본 프리셋)
    - 부품이 생기거나 없어짐, 부품 수치(에르고·반동·무게·탄창 용량)
    - 우리 보정(data/corrections.json)이 가리키는 아이템이 dev 에서 없어짐
  카드 아래 '참고' (프로그램이 저절로 따라가는 것)
    - 부품 자리(끼울 수 있는 부품 목록), 같이 못 씀 규칙
    - 상인 판매(상인·레벨·퀘스트 잠금. 가격은 매일 바뀌어서 안 봄), 플리마켓 레벨(기본·아이템별)
    - 이름 (영어)
가격(플리·상인 값)은 보지 않는다: 매일 바뀌고, 프로그램이 한 시간마다 새로 받음.

지난 상태는 요약본(snapshot-<pve|regular>.json) 하나로 둔다. Actions 가 전용 가지(dev-data-snapshot)에 보관한다.

쓰는 법
  python .github/scripts/dev_data_watch.py --mode pve --snapshot <요약본 경로> [--dry-run] [--from-dir <폴더>]
  python .github/scripts/dev_data_watch.py --test [--dry-run]
    --snapshot   지난 요약본을 읽고, 끝나면 새 요약본으로 덮어씀 (없으면 새로 만들고 알림은 안 보냄)
    --dry-run    디스코드로 보내지 않고 보낼 내용만 출력 (요약본은 덮어씀)
    --test       연결 확인용 시험 카드 한 장만 보냄 (dev 데이터를 받지 않고 요약본도 건드리지 않음)
    --from-dir   인터넷 대신 폴더의 items.json · items_en.json · traders_en.json 을 읽음 (내 PC 시험용)
    --corrections  보정 파일 경로 (기본: 이 저장소의 data/corrections.json, 시험용)

환경 변수
  WEBHOOK   알림을 보낼 디스코드 웹훅 (깃허브 Secrets). --dry-run 이 아니고 바뀐 것이 있을 때만 씀

끝날 때 표준 출력 마지막 줄: changed=true / changed=false (Actions 가 요약본을 올릴지 정함)
"""
import argparse
import hashlib
import math
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

MODE = "pve"
MODE_NAMES = {"pve": "PvE", "regular": "PvP·시즌"}
BASE_URL = "https://json.tarkov.dev"
USER_AGENT = "ModBench-dev-data-watch (github actions)"
REFERENCE = "참고 · "  # 이 머리말로 시작하는 묶음은 '저절로 반영되는 변화' (카드 아래쪽, 줄 수 적게)
LINES_PER_GROUP = 12   # 한 묶음에서 보여 줄 줄 수 (넘으면 '외 N개')
LINES_PER_REFERENCE = 5
SNAPSHOT_VERSION = 1
COLOR = 0x72E4D3       # 카드 왼쪽 세로줄 색 (ModBench 민트)
DESC_LIMIT = 4096      # 디스코드 카드 본문 최대 글자 수
LINE_LIMIT = 300       # 한 줄 최대 글자 (넘으면 '…')
MIN_KEEP_RATIO = 0.7   # 총·부품 수가 지난번의 이 비율 아래로 줄면 dev 쪽 고장으로 보고 요약본을 덮어쓰지 않음
ERGO_TOLERANCE = 0.011 # 에르고는 소수 둘째 자리까지 맞으면 같음 (반동은 반올림한 정수가 같아야 함)
CORRECTIONS = Path(__file__).resolve().parents[2] / "data" / "corrections.json"
FORMULA_TITLE = "⚠ 계산식이 dev 완성 총과 다름"
OVERLAP_TITLE = "⚠ 우리 보정과 겹치는 변경"


# ---------- 받기 ----------

def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as res:
        return json.loads(res.read().decode("utf-8"))


def load_all(from_dir):
    """items(본 데이터)·items_en·traders_en. 이름 파일은 못 받아도 계속 (이름 대신 id)."""
    def read(name, required):
        try:
            if from_dir:
                return json.loads((Path(from_dir) / f"{name}.json").read_text(encoding="utf-8"))["data"]
            return _get(f"{BASE_URL}/{MODE}/{name}")["data"]
        except (OSError, ValueError, KeyError, urllib.error.URLError) as e:
            if required:
                raise SystemExit(f"{name} 를 받지 못함: {e}")
            print(f"{name} 를 받지 못함 (이름 대신 id 로 씀): {e}")
            return {}
    return read("items", True), read("items_en", False), read("traders_en", False)


def carry_names(old, new, items_ok, traders_ok):
    """이름 파일을 못 받은 날: 이름이 id 로 바뀐 것처럼 알리지 않게 지난 이름을 이어 씀. 못 받은 것 목록을 돌려줌"""
    missing = []
    if not items_ok:
        missing.append("아이템 이름(items_en)")
        for kind in ("guns", "parts"):
            for iid, row in new[kind].items():
                if iid in (old or {}).get(kind, {}):
                    row["name"] = old[kind][iid].get("name", row["name"])
    if not traders_ok:
        missing.append("상인 이름(traders_en)")
        new["traders"] = dict((old or {}).get("traders", {}))
    return missing


# ---------- 요약본 만들기 ----------

def _js_round(x):
    """앱(builder.js)의 Math.round 와 같게: .5 는 위로 (파이썬 round 는 짝수 쪽으로 가서 72.5 → 72 가 됨)"""
    return math.floor(x + 0.5)


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def _hash(value):
    return hashlib.sha1(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def _slots(item):
    """부품 자리: 자리 이름 → [꼭 끼워야 하는지, 끼울 수 있는 부품 id 목록 (정렬)]"""
    out = {}
    for s in ((item.get("properties") or {}).get("slots") or ()):
        if isinstance(s, dict):
            allowed = ((s.get("filters") or {}).get("allowedItems") or ())
            out[str(s.get("nameId") or s.get("id"))] = [bool(s.get("required")), sorted(a for a in allowed if isinstance(a, str))]
    return out


def _sales(item, tag=""):
    """상인 판매: '상인 id:레벨:퀘스트:완성 총 표시' 목록 (가격 빼고)"""
    rows = []
    for o in item.get("buyFromTrader") or ():
        if isinstance(o, dict):
            rows.append(f"{o.get('trader')}:{o.get('minTraderLevel')}:{o.get('taskUnlock') or ''}:{tag}")
    return sorted(set(rows))


def _contains(preset, gun_id):
    out = []
    for c in preset.get("containsItems") or ():
        iid = c.get("item", {}).get("id") if isinstance(c.get("item"), dict) else c.get("item")
        count = c.get("count", 1)
        count = count if isinstance(count, int) and not isinstance(count, bool) and 1 <= count <= 10 else 1
        if isinstance(iid, str) and iid != gun_id:
            out.append((iid, count))
    return out


def formula_check(items):
    """dev 기본 프리셋 전부를 우리 식으로 계산 → 안 맞는 총만 {총 id: [우리 에르고, dev, 우리 수직, dev, 우리 수평, dev]}.
    식 (design.md 4번, 앱 builder.js computeStats 와 같음): 에르고 = 총 + Σ 부품, 반동 = 총 × (1 + Σ 부품 % / 100)"""
    out = {}
    for gun in items.values():
        if "gun" not in (gun.get("types") or ()):
            continue
        gp = gun.get("properties") or {}
        preset = items.get(gp.get("defaultPreset") or "")
        if not preset:
            continue
        ergo, recoil = _num(gp.get("ergonomics")), 0
        for iid, count in _contains(preset, gun["id"]):
            part = items.get(iid) or {}
            ergo += count * _num(part.get("ergonomicsModifier"))
            recoil += count * _num(part.get("recoilModifier"))
        ps = preset.get("properties") or {}
        mine = [round(ergo, 2), _js_round(_num(gp.get("recoilVertical")) * (1 + recoil / 100)),
                _js_round(_num(gp.get("recoilHorizontal")) * (1 + recoil / 100))]
        dev = [round(_num(ps.get("ergonomics")), 2), _num(ps.get("recoilVertical")), _num(ps.get("recoilHorizontal"))]
        if abs(mine[0] - dev[0]) > ERGO_TOLERANCE or mine[1] != dev[1] or mine[2] != dev[2]:
            out[gun["id"]] = [mine[0], dev[0], mine[1], dev[1], mine[2], dev[2]]
    return out


def build_snapshot(data):
    items, items_en, traders_en = data
    items = items.get("items") or {}
    if isinstance(items, list):
        items = {i["id"]: i for i in items if isinstance(i, dict) and "id" in i}
    name = lambda iid: items_en.get(f"{iid} Name") or iid
    presets_of = {}  # 총 id → 그 총의 완성 총들 (앱 catalog.py 와 같게: 완성 총으로 사고파는 경우가 많음)
    for other in items.values():
        base = (other.get("properties") or {}).get("baseItem") if "preset" in (other.get("types") or ()) else None
        if isinstance(base, str):
            presets_of.setdefault(base, []).append(other)
    guns, parts = {}, {}
    for iid, item in items.items():
        types = item.get("types") or ()
        if "gun" in types:
            gp = item.get("properties") or {}
            guns[iid] = {"name": name(iid), "ergo": _num(gp.get("ergonomics")), "recoilV": _num(gp.get("recoilVertical")),
                         "recoilH": _num(gp.get("recoilHorizontal")), "weight": _num(item.get("weight")),
                         "fireRate": _num(gp.get("fireRate")), "preset": gp.get("defaultPreset") or "",
                         "slots": _hash(_slots(item)),
                         "sales": sorted(set(_sales(item)).union(*(_sales(p, "p") for p in presets_of.get(iid, ())))),
                         # 플리는 기본 완성 총 값으로 봄 (앱 flea_item=preset)
                         "flea": _num((items.get(gp.get("defaultPreset") or "") or item).get("minLevelForFlea"))}
        elif "mods" in types:
            props = item.get("properties") or {}
            parts[iid] = {"name": name(iid), "ergo": _num(item.get("ergonomicsModifier")),
                          "recoil": _num(item.get("recoilModifier")), "weight": _num(item.get("weight")),
                          "capacity": _num(props.get("capacity")), "slots": _hash(_slots(item)),
                          "conflicts": _hash([sorted(item.get(k) or []) for k in
                                              ("conflictingItems", "conflictingSlotIds", "conflictingCategories")]),
                          "sales": _sales(item), "flea": _num(item.get("minLevelForFlea"))}
    traders = {k[: -len(" Nickname")]: v for k, v in traders_en.items() if k.endswith(" Nickname")}
    flea = (data[0].get("fleaMarket") or {}) if isinstance(data[0], dict) else {}
    return {"version": SNAPSHOT_VERSION, "mode": MODE, "guns": guns, "parts": parts,
            "fleaLevel": _num(flea.get("minPlayerLevel")), "formula": formula_check(items),
            "traders": traders, "ids": sorted(items)}


# ---------- 비교 ----------

STAT_LABELS = {"ergo": "에르고", "recoilV": "수직 반동", "recoilH": "수평 반동", "recoil": "반동 %", "weight": "무게",
               "fireRate": "연사 속도", "preset": "기본 프리셋", "capacity": "탄창 용량"}


def _sale_text(rows, traders):
    def one(row):
        trader, level, task, preset = (row.split(":") + ["", "", "", ""])[:4]
        return f"{traders.get(trader, trader)} {level}" + (" (퀘스트)" if task else "") + (" (완성 총)" if preset else "")
    return ", ".join(one(r) for r in rows) or "없음"


def diff(old, new):
    groups = []
    traders = {**old.get("traders", {}), **new.get("traders", {})}

    # 계산식: 안 맞는 총 목록이 바뀐 것만
    before, after = old.get("formula", {}), new.get("formula", {})
    lines = []
    for gid, v in after.items():
        if before.get(gid) != v:
            gname = new["guns"].get(gid, {}).get("name", gid)
            lines.append(f"{gname}: 에르고 {v[0]} (dev {v[1]}) · 수직 {v[2]} (dev {v[3]}) · 수평 {v[4]} (dev {v[5]})")
    for gid in before:
        if gid not in after:
            lines.append(f"{old['guns'].get(gid, {}).get('name', gid)}: 이제 dev 와 맞아요")
    if lines:
        groups.append((FORMULA_TITLE, lines))

    for kind, label, fields in (("guns", "총", ("ergo", "recoilV", "recoilH", "weight", "fireRate", "preset")),
                                ("parts", "부품", ("ergo", "recoil", "weight", "capacity"))):
        o, n = old.get(kind, {}), new.get(kind, {})
        added = [n[i]["name"] for i in n if i not in o]
        removed = [o[i]["name"] for i in o if i not in n]
        if added:
            groups.append((f"새 {label}", sorted(added)))
        if removed:
            groups.append((f"없어진 {label}", sorted(removed)))
        stats, slots, sales, flea = [], [], [], []
        for i in n:
            if i not in o:
                continue
            a, b = o[i], n[i]
            changes = [f"{STAT_LABELS[f]} {a.get(f)} → {b.get(f)}" for f in fields if a.get(f) != b.get(f)]
            if changes:
                stats.append(f"{b['name']}: " + ", ".join(changes))
            if a.get("slots") != b.get("slots") or a.get("conflicts") != b.get("conflicts"):
                what = [w for w, f in (("자리", "slots"), ("같이 못 씀", "conflicts")) if a.get(f) != b.get(f)]
                slots.append(f"{b['name']}: " + "·".join(what))
            if a.get("sales") != b.get("sales"):
                sales.append(f"{b['name']}: {_sale_text(a.get('sales', []), traders)} → {_sale_text(b.get('sales', []), traders)}")
            if a.get("flea") != b.get("flea"):
                flea.append(f"{b['name']}: 플리 레벨 {a.get('flea') or '-'} → {b.get('flea') or '-'}")
        if stats:
            groups.append((f"{label} 수치", stats))
        if slots:
            groups.append((f"{REFERENCE}{label} 자리·같이 못 씀", slots))
        if sales:
            groups.append((f"{REFERENCE}{label} 상인 판매", sales))
        if flea:
            groups.append((f"{REFERENCE}{label} 플리마켓 레벨", flea))

    if old.get("fleaLevel") != new.get("fleaLevel"):
        groups.append(("플리마켓 기본 레벨", [f"{old.get('fleaLevel')} → {new.get('fleaLevel')}"]))
    names = [f"{o['name']} → {new[k][i]['name']}" for k in ("guns", "parts") for i, o in old.get(k, {}).items()
             if i in new.get(k, {}) and o.get("name") != new[k][i].get("name")]
    if names:
        groups.append((REFERENCE + "이름 (영어)", names))
    return groups


def read_corrections(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def overlap(new, corrections):
    """보정 파일이 가리키는 아이템이 dev 에 없으면 알림 (그 보정은 화면에 안 나옴)"""
    ids = set(new.get("ids", ()))
    lines = []
    for section, rows in corrections.items():
        if not isinstance(rows, dict):
            continue
        for e in rows.get("items") or ():
            if not isinstance(e, dict):
                continue
            for field in ("item", "add"):  # add = 기본 조립에 더하는 부품 (presetParts)
                iid = e.get(field)
                if isinstance(iid, str) and iid not in ids:
                    lines.append(f"{section}: {iid} 가 dev 에 없어요 ({e.get('wiki', '')})")
    return lines


def looks_broken(old, new):
    for field, label in (("guns", "총"), ("parts", "부품")):
        before, after = len(old.get(field) or {}), len(new.get(field) or {})
        if before and after < before * MIN_KEEP_RATIO:
            return f"{label} 수가 {before} → {after} 로 크게 줄었어요. dev 쪽 문제일 수 있어 기준은 그대로 둡니다."
    return ""


# ---------- 알림 ----------

SHRINK_STEPS = ((LINES_PER_GROUP, LINES_PER_REFERENCE), (LINES_PER_GROUP, 0), (LINES_PER_GROUP, None),
                (6, None), (3, None), (1, None), (0, None))


def _short(line):
    return line if len(line) <= LINE_LIMIT else line[: LINE_LIMIT - 1].rstrip() + "…"


def _render(warning, important, reference, limit, reference_limit):
    parts = [f"⚠ {warning}"] if warning else []
    for title, lines in important:
        shown = [f"• {_short(line)}" for line in lines[:limit]]
        if len(lines) > limit:
            shown.append(f"…외 {len(lines) - limit}개")
        parts.append(f"**{title} {len(lines)}**" + ("\n" + "\n".join(shown) if shown else ""))
    if reference:
        parts.append("── 참고: 프로그램이 저절로 따라가는 변화 ──")
        if reference_limit is None:
            parts.append(" · ".join(f"{title[len(REFERENCE):]} {len(lines)}" for title, lines in reference))
        else:
            for title, lines in reference:
                shown = [f"• {_short(line)}" for line in lines[:reference_limit]]
                if len(lines) > reference_limit and reference_limit:
                    shown.append(f"…외 {len(lines) - reference_limit}개")
                parts.append(f"**{title[len(REFERENCE):]} {len(lines)}**" + ("\n" + "\n".join(shown) if shown else ""))
    return "\n\n".join(parts)


def build_payload(groups, warning=""):
    important = [g for g in groups if not g[0].startswith(REFERENCE)]
    reference = [g for g in groups if g[0].startswith(REFERENCE)]
    for limit, reference_limit in SHRINK_STEPS:
        description = _render(warning, important, reference, limit, reference_limit)
        if len(description) <= DESC_LIMIT:
            break
    if len(description) > DESC_LIMIT:
        description = description[: DESC_LIMIT - 1].rstrip() + "…"
    title = f"[ModBench · {MODE_NAMES[MODE]}] tarkov.dev 데이터가 바뀌었어요" + (
        " (참고만)" if groups and not important and not warning else "")
    return {"embeds": [{"title": title, "description": description, "color": COLOR,
                        "footer": {"text": f"ModBench · dev data watch ({MODE})"}}],
            "allowed_mentions": {"parse": []}}  # @everyone 같은 멘션이 울리지 않게


def test_payload():
    return {"embeds": [{"title": "[ModBench] 연결 확인 (시험 카드)",
                        "description": "tarkov.dev 데이터(총·부품 수치, 계산식)가 바뀌면 이 채널에 알림이 와요. 지금은 시험으로 보낸 카드예요.",
                        "color": COLOR, "footer": {"text": "ModBench · dev data watch"}}],
            "allowed_mentions": {"parse": []}}


def deliver(payload, dry_run):
    if dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    webhook = (os.environ.get("WEBHOOK") or "").strip()
    if not webhook:
        raise SystemExit("WEBHOOK 이 비어 있음 (깃허브 Secrets 확인)")
    req = urllib.request.Request(webhook, data=json.dumps(payload).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            print(f"보냄: HTTP {res.status}")
    except urllib.error.HTTPError as e:  # 웹훅 주소는 출력하지 않음
        raise SystemExit(f"디스코드가 거절함: HTTP {e.code} {e.read().decode('utf-8', 'replace')[:500]}")


def read_snapshot(path):
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ok = (isinstance(old, dict) and old.get("version") == SNAPSHOT_VERSION and old.get("mode") == MODE
          and all(isinstance(old.get(k), dict) for k in ("guns", "parts", "formula", "traders"))
          and isinstance(old.get("overlap", []), list))
    return old if ok else None


def main():
    global MODE
    parser = argparse.ArgumentParser(description="tarkov.dev 데이터 변경 알림 (ModBench)")
    parser.add_argument("--mode", choices=sorted(MODE_NAMES), default="pve")
    parser.add_argument("--snapshot")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--from-dir")
    parser.add_argument("--corrections", default=str(CORRECTIONS))
    args = parser.parse_args()
    MODE = args.mode
    if args.test:
        deliver(test_payload(), args.dry_run)
        print("changed=false")
        return
    if not args.snapshot:
        parser.error("--snapshot 이 필요함")

    path = Path(args.snapshot)
    data = load_all(args.from_dir)
    new = build_snapshot(data)
    old = read_snapshot(path)
    missing = carry_names(old, new, bool(data[1]), bool(data[2]))
    if missing:
        print("받지 못함 (지난 이름을 그대로 씀): " + ", ".join(missing))
    corrections = read_corrections(args.corrections)
    new["overlap"] = overlap(new, corrections) if corrections is not None else ["보정 파일(data/corrections.json)을 읽지 못했어요"]

    def save():
        path.parent.mkdir(parents=True, exist_ok=True)
        # 줄을 나눠 저장: 가지 기록(git diff)에서 무엇이 바뀌었는지 읽을 수 있게
        path.write_text(json.dumps(new, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")

    if old is None:
        save()
        print(f"기준 요약본을 새로 만듦: 총 {len(new['guns'])}개, 부품 {len(new['parts'])}개, "
              f"계산식 차이 {len(new['formula'])}개 (알림 없음)")
        print("changed=true")
        return

    warning = looks_broken(old, new)
    groups = [] if warning else diff(old, new)
    lines = new["overlap"]
    # 보정 문제는 그 자체로는 매일 알리지 않음: 다른 변화가 있거나, 보정 문제가 새로 생겼을 때만
    if not warning and lines and (groups or set(lines) != set(old.get("overlap", []))):
        groups.insert(0, (OVERLAP_TITLE, lines))
    if missing and groups:
        groups.append((REFERENCE + "받지 못한 데이터", [f"{m}: 오늘은 지난 이름을 그대로 썼어요" for m in missing]))
    if not warning and not groups:
        if new != old:
            save()
            print("바뀐 것 없음 (요약본만 갱신: 가격 아닌 작은 칸)")
            print("changed=true")
            return
        print("바뀐 것 없음")
        print("changed=false")
        return

    deliver(build_payload(groups, warning), args.dry_run)
    # 알림을 보낸 뒤에만 기준을 바꿈 (보내기에 실패하면 내일 다시 알림). 고장으로 보이는 날은 기준을 그대로
    if warning:
        print("changed=false")
        return
    save()
    print("changed=true")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
