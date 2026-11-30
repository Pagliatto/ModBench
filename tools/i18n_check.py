r"""화면 글자 사전 검사 (RaidBriefer tools/i18n_check.py 를 바탕으로).

문제(실패):
1) 코드에서 쓰는 이름표 t("...") 가 기준 사전(app/i18n/ko.json)에 없음
2) 다른 언어 사전(en.json 등)과 이름표가 서로 다름 (한쪽에만 있음)
3) 같은 이름표의 {값} 이름이 언어마다 다름
4) 코드에 직접 적힌 한국어 (주석·파이썬 설명 글·i18n-ok 표시 줄 제외)
알림(실패 아님):
- 사전에만 있고 아무 데서도 안 쓰는 이름표

사용: .venv\Scripts\python.exe tools\i18n_check.py
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
I18N = ROOT / "app" / "i18n"
BASE_LANG = "ko"
KO = re.compile(r"[가-힣]")
USE = re.compile(r"""\bt\(\s*['"]([\w.]+)['"]""")
QUOTED = re.compile(r"""['"]([a-zA-Z]+\.[\w.]+)['"]""")  # t(조건 ? "a.b" : "a.c") 처럼 따로 적힌 이름표
PREFIX = re.compile(r"""\bt\(\s*`([\w.]+)\$\{|\bt\(\s*f["']([\w.]+)\{""")  # t(`slot.${...}`) → 그 묶음은 모두 씀


def code_files() -> list[Path]:
    app = ROOT / "app"
    return (sorted(app.glob("*.py")) + sorted((app / "static").rglob("*.js"))
            + sorted((app / "templates").rglob("*.html")) + [ROOT / "ModBench.py"])


def flatten(d, prefix=""):
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            yield from flatten(v, key + ".")
        else:
            yield key, v


def load(path: Path) -> dict:
    return dict(flatten(json.loads(path.read_text(encoding="utf-8"))))


def strip_comments(line: str, suffix: str) -> str:
    if suffix == ".js":
        line = re.sub(r"/\*.*?\*/", "", line)
        return re.sub(r"(^|\s)//.*$", "", line)
    if suffix == ".py":
        return re.sub(r"(^|\s)#.*$", "", line)
    return re.sub(r"<!--.*?-->", "", line)


def main() -> int:
    problems = 0
    try:
        base = load(I18N / f"{BASE_LANG}.json")
    except (OSError, ValueError) as e:
        print(f"[!] {BASE_LANG}.json 을 읽지 못함: {e}")
        return 1

    # 다른 언어 사전과 비교
    for other in sorted(I18N.glob("*.json")):
        if other.stem == BASE_LANG:
            continue
        try:
            tr = load(other)
        except (OSError, ValueError) as e:
            problems += 1
            print(f"[!] {other.name} 을 읽지 못함: {e}")
            continue
        for key in sorted(set(base) - set(tr)):
            problems += 1
            print(f"[!] {other.name} 에 없는 이름표: {key}")
        for key in sorted(set(tr) - set(base)):
            problems += 1
            print(f"[!] {other.name} 에만 있는 이름표: {key}")
        for key in sorted(set(base) & set(tr)):
            if set(re.findall(r"\{(\w+)\}", str(base[key]))) != set(re.findall(r"\{(\w+)\}", str(tr[key]))):
                problems += 1
                print(f"[!] {other.name} {key}: {{값}} 이름이 {BASE_LANG} 와 다름")

    # 코드 훑기: 쓰는 이름표, 남은 한국어
    used, quoted, prefixes = set(), set(), set()
    for f in code_files():
        if not f.exists():
            continue
        in_doc = False
        for no, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            used.update(USE.findall(line))
            quoted.update(QUOTED.findall(line))
            prefixes.update(a or b for a, b in PREFIX.findall(line))
            s = line.strip()
            if f.suffix == ".py":  # 파이썬 설명 글("""...""")은 화면 글자가 아님
                quotes = line.count('"""')
                if in_doc or quotes:
                    if quotes % 2:
                        in_doc = not in_doc
                    continue
            if s.startswith(("//", "#", "*", "<!--")) or "i18n-ok" in line:  # i18n-ok = 화면 글자가 아님 (개발용 출력 등)
                continue
            if KO.search(strip_comments(line, f.suffix)):
                problems += 1
                print(f"[!] 코드에 한국어: {f.relative_to(ROOT).as_posix()}:{no}  {s[:100]}")

    for key in sorted(used - set(base)):
        problems += 1
        print(f"[!] 사전에 없는 이름표: {key}")
    seen = used | (quoted & set(base)) | {k for k in base for pre in prefixes if k.startswith(pre)}
    unused = sorted(set(base) - seen)
    if unused:
        print(f"[i] 아직 안 쓰는 이름표 {len(unused)}개 (실패 아님)")

    print(f"OK: 사전 이름표 {len(base)}개" if not problems else f"문제 {problems}개")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
