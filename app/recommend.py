"""조건 맞춤 추천 (사용자 2026-12-01, design.md 2-11): 에르고 최소·수직 반동 최대(·예산)를 만족하는 조합 중
가장 싼 것 / 반동 가장 낮은 것 / 에르고 가장 높은 것. **정확한 최고**를 찾는다 (사용자: 수학적으로 최고).

방법 (모든 조합은 총마다 최대 10^40 개라 하나씩 볼 수 없음):
1. 자리 나무 동적 계획법: 에르고·반동 %는 부품 값을 더하기만 하면 됨 (design.md 4번 계산식) → 가지마다
   '더 나은 것이 없는 후보'(파레토: 에르고↑ 반동↓ 가격↓)만 남겨 위로 올리며 합침. 빠뜨리는 답이 없음
2. 조건으로 가지치기: 다른 자리들의 최선을 더해도 조건을 못 맞추는 후보는 중간에 버림 (답은 그대로, 빨라짐)
3. 같이 못 쓰는 부품: 나무 밖 관계라 1·2 로는 못 다룸 → 답에 충돌(A·B)이 있으면 'A 없이'·'B 없이' 둘로 나눠
   다시 풂. 최고 답은 둘 중 하나에 꼭 들어 있으므로 정확함. 그 갈래의 최선이 지금 답보다 못하면 더 안 나눔
4. 시간 제한(TIME_LIMIT, 목표마다 나눔): 넘으면 그때까지 찾은 가장 좋은 '충돌 없는' 답을 '최고가 아닐 수 있음' 표시와 함께.
   같이 못 쓰는 관계가 아주 많은 총(AR-15 계열: 부품 587개 중 337개)은 정확한 최고를 몇 초 안에 보장하기 어려움
   (2026-12-01 시험: 관계를 후보마다 들고 다니는 방법은 후보가 수만 개로 불어나 더 느렸음 → 사용자와 이 방식으로 정함)
3-1. 가까운 충돌은 계산 안에서: 한 부품의 서로 다른 자리 사이의 충돌(예: 권총 손잡이 자리의 '개머리판 달린 손잡이' ↔
   개머리판 자리의 개머리판)은 후보마다 '그런 부품을 골랐는지'를 묶음으로 들고 다니다 그 부품에서 다 합칠 때 정리.
   충돌 상대가 같은 부품들은 한 묶음 칸으로 (개머리판 30개 → 칸 1개) → 후보가 크게 늘지 않음. 나머지 충돌만 3번 나누기로
5. 빠른 첫 답: 나누기 전에, 충돌을 무시한 순위에서 충돌 없는 첫 조합(QUICK_SCAN 개까지)을 먼저 잡아 둠
   → 시간이 모자라도 답이 있고, 더 나은 답이 없는 갈래를 일찍 버릴 수 있음

수치는 0.05 단위라 20 을 곱해 정수로 계산 (소수 오차 없이 비교). 가격 모르는 부품(교환만 등)은 아주 비싼 값으로 봐서
가장 싼 조합에는 되도록 안 들어가고, 들어가면 개수를 알려 줌.
"""

import bisect
import math
import time

U = 20                    # 0.05 단위 → 정수
UNKNOWN_PRICE = 10 ** 9   # 가격 모르는 부품 (교환만·아직 못 삼). 가장 싼 조합에서 피하게
TIME_LIMIT = 6.0          # 초 (목표 3개가 나눠 씀). 같이 못 쓰는 부품 때문에 여러 번 다시 풀 때의 안전장치
QUICK_SCAN = 3000         # 빠른 첫 답: 충돌 무시 순위에서 이만큼까지 충돌 없는 조합을 찾아 봄
NOW_KINDS = ("trader", "flea", "barter")
GOALS = ("cheap", "recoil", "ergo")


def _units(value) -> int:
    return round((value or 0) * U)


def _staircase(points: list, keep) -> list:
    """에르고 큰 순으로 보며 지금까지의 (반동, 최소 가격) 계단과 비교 → 지배당하지 않은 점 중 keep(p) 인 것.
    keep 이 False 인 점은 계단에만 쓰임 (다른 묶음의 점을 지우는 데만)"""
    points.sort(key=lambda p: (-p[0], p[1], p[2], keep(p)))
    rs, cs, kept = [], [], []  # rs 오름차순, cs 내림차순
    for p in points:
        i = bisect.bisect_right(rs, p[1])
        if i and cs[i - 1] <= p[2]:
            continue  # 에르고가 같거나 크고, 반동·가격도 같거나 작은 후보가 이미 있음
        if keep(p):
            kept.append(p)
        j = i
        while j < len(rs) and cs[j] >= p[2]:
            j += 1
        rs[i:j] = [p[1]]
        cs[i:j] = [p[2]]
    return kept


def _prune(points: list) -> list:
    """더 나은 것이 있는 후보 지우기 (에르고↑ 반동↓ 가격↓). 점 = (에르고, 반동, 가격, 묶음, 고른 것).
    묶음(가까운 충돌 칸)이 같거나 더 작은 점만 다른 점을 지울 수 있음 (덜 막혀 있으니까)"""
    groups = {}
    for p in points:
        groups.setdefault(p[3], []).append(p)
    if len(groups) == 1:
        return _staircase(points, lambda p: True)
    for mask in groups:
        groups[mask] = _staircase(groups[mask], lambda p: True)
    out = []
    for mask in groups:
        subs = [q for m in groups if len(m) < len(mask) and m < mask for q in groups[m]]
        if not subs:
            out += groups[mask]
            continue
        mine = set(map(id, groups[mask]))
        out += _staircase(subs + groups[mask], lambda p, mine=mine: id(p) in mine)
    return out


class _Solver:
    """총 하나에 대한 풀이. parts·자리는 catalog.gun_detail 모양"""

    def __init__(self, detail: dict, locks: dict, only_buyable: bool, forbid: frozenset, use_price: bool, deadline=None):
        self.parts = detail["parts"]
        self.locks = locks            # 경로 → 부품 id (None = 빈 자리로 고정)
        self.only_buyable = only_buyable
        self.forbid = forbid          # 이 갈래에서 쓰지 않는 부품 (같이 못 씀 나누기)
        self.use_price = use_price
        self.deadline = deadline  # 이 시각(monotonic)을 넘으면 _Timeout (계산 도중에도 멈춤)
        self.best = {}
        self.inside = {}  # 자리 경로 → {부품: 그 자리(아래 포함)에 올 수 있는 곳 수}
        self.partners = conflict_partners(detail)
        self.total = self.count_paths(detail["gun"]["slots"], detail["gun"]["id"])
        self.cls, self.strip_at, self.cls_conflict = {}, {}, {}
        self.find_local(detail["gun"]["slots"], detail["gun"]["id"])

    def options(self, slot: dict, path: str) -> list:
        """이 자리에 올 수 있는 것: (부품 id 또는 None=빈 자리)"""
        if path in self.locks:
            lock = self.locks[path]
            # 고정이 이 자리에 맞을 때만 (게임 업데이트·잘못된 요청이면 고정 없이). 고정한 부품은 '지금 살 수 있는 것만'과 상관없이
            if (lock is None and not slot.get("required")) or (lock in slot["allowed"] and lock in self.parts):
                return [lock]
        out = [] if slot.get("required") else [None]
        for pid in slot["allowed"]:
            part = self.parts.get(pid)
            if not part or pid in self.forbid:
                continue
            if self.only_buyable and part.get("buy") not in NOW_KINDS:
                continue
            out.append(pid)
        return out

    def cost(self, pid: str) -> int:
        if not self.use_price:
            return 0
        price = self.parts[pid].get("price")
        return price["price"] if price else UNKNOWN_PRICE

    # 가지치기용: 이 자리(아래 포함)에서 낼 수 있는 가장 큰 에르고·가장 작은 반동 (따로따로)
    def slot_best(self, slot: dict, path: str):
        if path in self.best:
            return self.best[path]
        es, rs = [], []
        for pid in self.options(slot, path):
            if pid is None:
                es.append(0)
                rs.append(0)
                continue
            part = self.parts[pid]
            se, sr = self.item_best(part["slots"], path)
            es.append(_units(part["ergo"]) + se)
            rs.append(_units(part["recoil"]) + sr)
        # 넣을 수 있는 것이 없으면 (필수 자리인데 후보 없음) 불가능 → 아주 나쁜 값
        self.best[path] = (max(es), min(rs)) if es else (-10 ** 9, 10 ** 9)
        return self.best[path]

    def item_best(self, slots: list, path: str):
        e = r = 0
        for slot in slots:
            se, sr = self.slot_best(slot, path + "/" + slot["id"])
            e += se
            r += sr
        return e, r

    def count_paths(self, slots: list, path: str) -> dict:
        total = {}
        for slot in slots:
            for pid, n in self.slot_inside(slot, path + "/" + slot["id"]).items():
                total[pid] = total.get(pid, 0) + n
        return total

    def check_time(self) -> None:
        if self.deadline is not None and time.monotonic() > self.deadline:
            raise _Timeout()

    def slot_inside(self, slot: dict, path: str) -> dict:
        if path not in self.inside:
            self.check_time()
            count = {}
            for pid in self.options(slot, path):
                if pid is None:
                    continue
                count[pid] = count.get(pid, 0) + 1
                for x, n in self.count_paths(self.parts[pid]["slots"], path).items():
                    count[x] = count.get(x, 0) + n
            self.inside[path] = count
        return self.inside[path]

    def find_local(self, slots: list, path: str, seen=None) -> None:
        """가까운 충돌 찾기 (3-1): 이 부품의 서로 다른 자리에만 각각 나오는 두 부품이 같이 못 쓰면, 그 둘은 이 부품에서 따짐.
        부품마다 칸(cls) = (정리할 경로, 가까운 상대들). 상대가 같은 부품은 같은 칸 → 충돌 여부도 같음"""
        seen = set() if seen is None else seen
        self.check_time()
        # 아래 부품부터 (가장 가까운 부품에서 따지게): 먼저 아래로 내려감
        for slot in slots:
            spath = path + "/" + slot["id"]
            for pid in self.options(slot, spath):
                if pid is not None and (spath, pid) not in seen:
                    seen.add((spath, pid))
                    self.find_local(self.parts[pid]["slots"], spath, seen)
        insides = [self.slot_inside(s, path + "/" + s["id"]) for s in slots]
        item_in = {}
        for ins in insides:
            for pid, n in ins.items():
                item_in[pid] = item_in.get(pid, 0) + n
        where = {}  # 부품 → 자리 번호 (이 부품 아래에만, 한 자리에만 나오는 것)
        for pid, n in item_in.items():
            if pid in self.partners and self.total.get(pid) == n:
                idx = [i for i, ins in enumerate(insides) if pid in ins]
                if len(idx) == 1:
                    where[pid] = idx[0]
        for x, i in where.items():
            if x in self.cls:
                continue  # 더 아래 부품에서 이미 정함 (아래부터 보므로) — 덮어쓰지 않음
            mates = frozenset(y for y in self.partners[x] if y in where and where[y] != i)
            if mates:
                self.cls[x] = (path, mates)

    def cls_clash(self, a, b) -> bool:
        """두 칸이 같이 못 쓰는지 (칸의 상대 목록에 다른 칸의 부품이 있으면)"""
        key = (a, b)
        if key not in self.cls_conflict:
            members_b = [x for x, c in self.cls.items() if c == b]
            self.cls_conflict[key] = any(x in a[1] for x in members_b)
        return self.cls_conflict[key]

    def join(self, a: frozenset, b: frozenset):
        if not a:
            return b
        if not b:
            return a
        for x in a:
            for y in b:
                if self.cls_clash(x, y):
                    return None
        return a | b

    # 후보 모음: (에르고, 반동, 가격, 묶음, 고른 것) — 고른 것은 (경로, 부품, 아래) 를 이어 붙인 묶음
    def item_front(self, slots: list, path: str, need_e, allow_r) -> list:
        paths = [path + "/" + s["id"] for s in slots]
        bests = [self.slot_best(s, p) for s, p in zip(slots, paths)]
        front = [(0, 0, 0, frozenset(), None)]
        for k, (slot, spath) in enumerate(zip(slots, paths)):
            after_e = sum(b[0] for b in bests[k + 1:])
            after_r = sum(b[1] for b in bests[k + 1:])
            s_need = None if need_e is None else need_e - max(x[0] for x in front) - after_e
            s_allow = None if allow_r is None else allow_r - min(x[1] for x in front) - after_r
            sf = self.slot_front(slot, spath, s_need, s_allow)
            out = []
            for x in front:
                for y in sf:
                    e, r = x[0] + y[0], x[1] + y[1]
                    if need_e is not None and e + after_e < need_e:
                        continue
                    if allow_r is not None and r + after_r > allow_r:
                        continue
                    mask = self.join(x[3], y[3])
                    if mask is None:
                        continue  # 가까운 충돌 (3-1)
                    out.append((e, r, x[2] + y[2], mask, (x[4], y[4])))
            front = _prune(out)
            if not front:
                return []
        # 이 부품에서 따지기로 한 칸은 다 합쳤으니 묶음에서 뺌
        done = [p for p in front if any(c[0] == path for c in p[3])]
        if done:
            front = _prune([(p[0], p[1], p[2], frozenset(c for c in p[3] if c[0] != path), p[4]) for p in front])
        return front

    def slot_front(self, slot: dict, path: str, need_e, allow_r) -> list:
        self.check_time()
        pts = []
        for pid in self.options(slot, path):
            if pid is None:
                pts.append((0, 0, 0, frozenset(), None))
                continue
            part = self.parts[pid]
            e, r = _units(part["ergo"]), _units(part["recoil"])
            sub = self.item_front(part["slots"], path,
                                  None if need_e is None else need_e - e, None if allow_r is None else allow_r - r)
            c = self.cost(pid)
            own = frozenset([self.cls[pid]]) if pid in self.cls else frozenset()
            for s in sub:
                mask = self.join(own, s[3])
                if mask is not None:
                    pts.append((e + s[0], r + s[1], c + s[2], mask, (path, pid, s[4])))
        if need_e is not None:
            pts = [p for p in pts if p[0] >= need_e]
        if allow_r is not None:
            pts = [p for p in pts if p[1] <= allow_r]
        return _prune(pts)


def _flatten(choice) -> dict:
    """고른 것 묶음 → {경로: 부품 id}"""
    build, stack = {}, [choice]
    while stack:
        c = stack.pop()
        if c is None:
            continue
        if len(c) == 3 and isinstance(c[0], str):
            build[c[0]] = c[1]
            stack.append(c[2])
        else:
            stack.extend(c)
    return build


def conflict_partners(detail: dict) -> dict:
    """부품끼리 같이 못 쓰는 관계 {부품: {상대들}} (conflicts 와 같은 규칙). 자리를 막는 관계는 그 자리에 올 수 있는 부품 전부와"""
    if "_partners" in detail:
        return detail["_partners"]
    parts = detail["parts"]
    by_cat, slot_parts = {}, {}
    for pid, p in parts.items():
        for c in p["categories"]:
            by_cat.setdefault(c, set()).add(pid)
    for item in [detail["gun"], *parts.values()]:
        for slot in item["slots"]:
            slot_parts.setdefault(slot["id"], set()).update(x for x in slot["allowed"] if x in parts)
    partners = {}

    def link(a, b):
        if a != b:
            partners.setdefault(a, set()).add(b)
            partners.setdefault(b, set()).add(a)

    for pid, p in parts.items():
        c = p["conflicts"]
        for other in c["items"]:
            if other in parts:
                link(pid, other)
        for cat in c["categories"]:
            for other in by_cat.get(cat, ()):
                link(pid, other)
        for sid in c["slots"]:
            for other in slot_parts.get(sid, ()):
                link(pid, other)
    detail["_partners"] = {k: frozenset(v) for k, v in partners.items()}
    return detail["_partners"]


def conflicts(detail: dict, build: dict) -> list:
    """같이 못 쓰는 부품 쌍 [(a, b)] (조립 화면 builder.js clash·conflictWith 와 같은 규칙)"""
    parts = detail["parts"]
    installed = [(path, pid, parts[pid]) for path, pid in build.items() if pid in parts]
    out = []
    for i, (pa, ia, a) in enumerate(installed):
        for pb, ib, b in installed[i + 1:]:
            ca, cb = a["conflicts"], b["conflicts"]
            clash = (ib in ca["items"] or ia in cb["items"]
                     or any(c in b["categories"] for c in ca["categories"])
                     or any(c in a["categories"] for c in cb["categories"])
                     or pb.rsplit("/", 1)[-1] in ca["slots"] or pa.rsplit("/", 1)[-1] in cb["slots"])
            if clash:
                out.append((ia, ib))
    return out


def _round(x: float) -> int:
    """화면(builder.js Math.round)과 같은 반올림: .5 는 위로 (파이썬 round 는 짝수 쪽이라 80.5 → 80, 화면은 81)"""
    return math.floor(x + 0.5)


def _stats(detail: dict, e: int, r: int) -> tuple:
    gun = detail["gun"]
    ergo = round((gun["ergo"] or 0) + e / U, 2)
    factor = 1 + r / U / 100
    return ergo, _round((gun["recoilV"] or 0) * factor), _round((gun["recoilH"] or 0) * factor)


def _gun_price(detail: dict):
    """총몸 가격 (조립 합계·예산에 들어감, builder.js buildTotal 과 같음). 모르면 None"""
    price = detail["gun"].get("price")
    return price["price"] if price else None


def _goal_key(goal: str):
    if goal == "cheap":
        return lambda p: (p[2], p[1], -p[0])
    if goal == "recoil":
        return lambda p: (p[1], p[2], -p[0])
    return lambda p: (-p[0], p[2], p[1])


def _with_parent_locks(locks: dict, current) -> dict:
    """고정한 자리의 위쪽 자리도 지금 부품으로 고정 (위 부품을 바꾸면 고정한 자리 자체가 사라지므로).
    예: 총열 아래 총구만 고정 → 총열도 지금 것 그대로"""
    out = dict(locks)
    if not isinstance(current, dict):
        return out
    for path in locks:
        parts = path.split("/")
        for n in range(2, len(parts)):
            parent = "/".join(parts[:n])
            if parent not in out and parent in current:
                out[parent] = current[parent]
    return out


def _magazine_locks(detail: dict, locks: dict, current) -> dict:
    """탄창 자리는 추천이 바꾸지 않음 (사용자 2026-12-01: 탄창은 취향) → 지금 탄창으로 고정 (비어 있으면 빈 채로).
    탄창 자리 = 들어갈 수 있는 부품이 모두 탄창 용량(capacity)이 있는 자리 (dev 159개 총 모두 총에 바로 붙은 자리).
    수치에는 그대로 들어감 (총에 실제로 끼워진 탄창이니까). 필수 자리인데 비어 있으면(모두 비우기 뒤) 고정하지 않음"""
    out = dict(locks)
    current = current if isinstance(current, dict) else {}
    gun = detail["gun"]
    for slot in gun["slots"]:
        allowed = [detail["parts"][x] for x in slot["allowed"] if x in detail["parts"]]
        if not allowed or any(p.get("capacity") is None for p in allowed):
            continue
        path = gun["id"] + "/" + slot["id"]
        if path in out:
            continue
        if current.get(path):
            out[path] = current[path]
        elif not slot.get("required"):
            out[path] = None
    return out


def _tree_ok(detail: dict, build: dict, locks: dict) -> bool:
    """조립이 실제로 끼울 수 있는 모양인지: 모든 경로가 총에서 이어지고, 그 자리에 맞는 부품이고, 필수 자리가 다 찼고,
    고정을 지킴 (부품 고정은 그 자리에 그 부품, 빈 자리 고정은 빈 채로, 필수 자리의 빈 고정은 무시)"""
    parts = detail["parts"]
    seen = set()

    def walk(slots, path):
        for slot in slots:
            spath = path + "/" + slot["id"]
            pid = build.get(spath)
            lock = locks.get(spath, "-")
            if lock is None and not slot.get("required") and pid is not None:
                return False
            if lock not in ("-", None) and pid != lock:
                return False
            if pid is None:
                if slot.get("required"):
                    return False
                continue
            if pid not in slot["allowed"] or pid not in parts:
                return False
            seen.add(spath)
            if not walk(parts[pid]["slots"], spath):
                return False
        return True

    if not walk(detail["gun"]["slots"], detail["gun"]["id"]) or len(seen) != len(build):
        return False
    # 닿지 않는 자리의 부품 고정 = 위 부품이 바뀌어 고정한 부품이 사라짐
    return all(lock is None or path in seen for path, lock in locks.items())


def _point(detail: dict, build: dict) -> tuple:
    parts = detail["parts"]
    e = sum(_units(parts[pid]["ergo"]) for pid in build.values())
    r = sum(_units(parts[pid]["recoil"]) for pid in build.values())
    c = sum(parts[pid]["price"]["price"] if parts[pid].get("price") else UNKNOWN_PRICE for pid in build.values())
    return (e, r, c, frozenset(), None)


class _Timeout(Exception):
    """계산 시간 다 씀"""


def _search(detail, front_for, key, accept, start, deadline, locks):
    """정확한 최고 찾기 (3번 나누기 포함). (가장 좋은 (점, 조립) 또는 None, 다 확인했는지)"""
    best = start
    locked = set(locks.values())
    try:
        # 빠른 첫 답 (5번)
        for p in sorted(front_for(frozenset(), deadline), key=key)[:QUICK_SCAN]:
            if best is not None and key(p) >= key(best[0]):
                break
            build = _flatten(p[4])
            if accept(p, build) and not conflicts(detail, build):
                best = (p, build)
                break
        queue = [frozenset()]
        while queue:
            if time.monotonic() > deadline:
                return best, False
            forbid = queue.pop()
            pts = sorted(front_for(forbid, deadline), key=key)
            for p in pts:
                if best is not None and key(p) >= key(best[0]):
                    break  # 이 갈래에 남은 것은 지금 답보다 못함
                build = _flatten(p[4])
                if not accept(p, build):
                    continue
                clash = conflicts(detail, build)
                if not clash:
                    best = (p, build)
                    break
                # 둘 중 하나는 빠져야 함 → 두 갈래. 고정한 부품은 뺄 수 없으니 갈래에서 뺌 (둘 다 고정이면 이 갈래는 답 없음)
                for x in clash[0]:
                    if x not in locked and x not in forbid:
                        queue.append(forbid | {x})
                break
        return best, True
    except _Timeout:
        return best, False


def recommend(detail: dict, ergo_min=None, recoil_max=None, budget=None, locks=None, only_buyable=True,
              current=None) -> dict:
    """후보 3개 (가장 싼·반동 가장 낮은·에르고 가장 높은). 조건을 만족하는 것이 없으면 가장 가까운 것 하나.
    current: 지금 조립 {경로: 부품 id}. 끼울 수 있는 모양이고 조건을 만족하면 첫 답 → 적어도 지금보다 못한 답은 안 나옴.
    고정한 자리의 위쪽 자리도 current 의 부품으로 고정함 (_with_parent_locks)"""
    locks = _magazine_locks(detail, _with_parent_locks(locks or {}, current), current)
    gun = detail["gun"]
    g_r = gun["recoilV"] or 0
    gun_price = _gun_price(detail)
    # 화면 수치 → 정수 단위. 반동은 반올림해 보이는 값이 조건 이하인지가 기준 → 가지치기는 1단위 넉넉히, 끝에서 정확히 확인
    need_e = None if ergo_min is None else -(-round((ergo_min - (gun["ergo"] or 0)) * U * 1000) // 1000)
    allow_r = None
    if recoil_max is not None and g_r > 0:
        allow_r = int(((recoil_max + 0.5) / g_r - 1) * 100 * U) + 1

    def ok(p):
        ergo, rv, _ = _stats(detail, p[0], p[1])
        return ((ergo_min is None or ergo >= ergo_min - 1e-9) and (recoil_max is None or rv <= recoil_max)
                and (budget is None or p[2] + (gun_price or 0) <= budget))

    def accept(p, build):
        return ok(p) and _tree_ok(detail, build, locks)

    fronts = {}

    def front_for(forbid, deadline):
        if forbid not in fronts:
            solver = _Solver(detail, locks, only_buyable, forbid, use_price=True, deadline=deadline)
            fronts[forbid] = [p for p in solver.item_front(gun["slots"], gun["id"], need_e, allow_r) if ok(p)]
        return fronts[forbid]

    start = None
    if isinstance(current, dict) and all(pid in detail["parts"] for pid in current.values()):
        build = dict(current)
        pnt = _point(detail, build)
        bought = not only_buyable or all(detail["parts"][pid].get("buy") in NOW_KINDS or locks.get(path) == pid
                                         for path, pid in build.items())
        if bought and accept(pnt, build) and not conflicts(detail, build):
            start = (pnt, build)

    started = time.monotonic()
    results, exact = {}, True
    for n, goal in enumerate(GOALS):
        deadline = started + TIME_LIMIT * (n + 1) / len(GOALS)  # 앞 목표가 남긴 시간은 뒤 목표가 씀
        best, done = _search(detail, front_for, _goal_key(goal), accept, start, deadline, locks)
        exact = exact and done
        if best:
            results[goal] = best
    if results:
        out = [_candidate(detail, goal, *results[goal]) for goal in GOALS if goal in results]
        return {"found": True, "exact": exact, "candidates": out}
    closest, done = _closest(detail, ergo_min, recoil_max, locks, only_buyable, current)
    return {"found": False, "exact": exact and done, "candidates": closest}


def _candidate(detail: dict, goal: str, p: tuple, build: dict) -> dict:
    """화면에 보낼 후보. 가격 = 총몸 + 부품 (builder.js buildTotal 과 같음), 모르는 것은 개수로"""
    ergo, rv, rh = _stats(detail, p[0], p[1])
    parts = detail["parts"]
    gun_price = _gun_price(detail)
    unknown = sum(1 for pid in build.values() if not parts[pid].get("price")) + (gun_price is None)
    known = sum(parts[pid]["price"]["price"] for pid in build.values() if parts[pid].get("price")) + (gun_price or 0)
    return {"goal": goal, "build": build, "ergo": ergo, "recoilV": rv, "recoilH": rh, "price": known, "unknownPrices": unknown}


RANGE_LIMIT = 5.0  # 초. 막대 범위 계산 (보통 0.1초 아래)


def front_2d(detail: dict, locks=None, only_buyable=True, current=None) -> list:
    """가능한 (에르고, 수직 반동) 끝선 [[에르고, 반동], …] (가격 무시) — 화면 막대의 범위·가능 여부 표시용.
    같이 못 쓰는 부품은 따지지 않음 (빠르게 보여 주는 범위라서. 실제 추천은 따짐). 시간이 넘으면 빈 목록"""
    locks = _magazine_locks(detail, _with_parent_locks(locks or {}, current), current)
    solver = _Solver(detail, locks, only_buyable, frozenset(), use_price=False,
                     deadline=time.monotonic() + RANGE_LIMIT)
    try:
        pts = solver.item_front(detail["gun"]["slots"], detail["gun"]["id"], None, None)
    except _Timeout:
        return []
    out = sorted({_stats(detail, p[0], p[1])[:2] for p in pts})
    return [list(x) for x in out]


CLOSEST_LIMIT = 3.0  # 초


def _closest(detail, ergo_min, recoil_max, locks, only_buyable, current):
    """조건을 만족하는 조합이 없을 때: 모자란 정도(범위 대비)가 가장 작은 조합 하나. 같이 못 쓰는 부품·고정도 따짐
    (나누기까지 하므로 '충돌 없는 대안이 있는데 없다'고 하지 않음). (후보 목록, 다 확인했는지)"""
    gun = detail["gun"]
    deadline = time.monotonic() + CLOSEST_LIMIT
    fronts = {}

    def front_for(forbid, dl):
        if forbid not in fronts:
            solver = _Solver(detail, locks, only_buyable, forbid, use_price=True, deadline=dl)
            fronts[forbid] = solver.item_front(gun["slots"], gun["id"], None, None)
        return fronts[forbid]

    try:
        base = front_for(frozenset(), deadline)
    except _Timeout:
        return [], False
    if not base:
        return [], True
    stats = [_stats(detail, p[0], p[1]) for p in base]
    e_span = (max(s[0] for s in stats) - min(s[0] for s in stats)) or 1
    r_span = (max(s[1] for s in stats) - min(s[1] for s in stats)) or 1

    def gap(p):
        ergo, rv, _ = _stats(detail, p[0], p[1])
        short_e = max(0, (ergo_min if ergo_min is not None else ergo) - ergo) / e_span
        over_r = max(0, rv - (recoil_max if recoil_max is not None else rv)) / r_span
        return (max(short_e, over_r), short_e + over_r, p[2])

    best, done = _search(detail, front_for, gap, lambda p, b: _tree_ok(detail, b, locks), None, deadline, locks)
    return ([_candidate(detail, "closest", *best)] if best else []), done
