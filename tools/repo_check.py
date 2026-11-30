r"""저장소 모양 검사.

- .bat·.cmd 파일은 줄바꿈이 윈도우식(CRLF)이어야 함. 리눅스식(LF)이면 cmd 가 줄을 잘못 읽어 실행이 안 됨
  1) .gitattributes 규칙으로 CRLF 가 정해져 있는지 (깃에서 받을 때·배포 압축 때 CRLF 로 나가게)
  2) 지금 폴더의 파일이 실제로 CRLF 인지 (내 PC 에서 복사·편집하다 LF 가 된 경우)

사용: .venv\Scripts\python.exe tools\repo_check.py
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def tracked(*patterns: str) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z", "--", *patterns], cwd=ROOT, capture_output=True, check=True).stdout
    return [f for f in out.decode("utf-8", "replace").split("\0") if f]


def main() -> int:
    problems = 0
    scripts = tracked("*.bat", "*.cmd")
    if scripts:
        attrs = subprocess.run(["git", "check-attr", "eol", "--", *scripts], cwd=ROOT,
                               capture_output=True, text=True, check=True).stdout
        for line in attrs.splitlines():
            path, _, value = line.rpartition(": ")
            if value.strip() != "crlf":
                problems += 1
                print(f"[!] .gitattributes 에 CRLF 규칙 없음: {path.removesuffix(': eol')}")
    for name in scripts:
        data = (ROOT / name).read_bytes()
        if data.replace(b"\r\n", b"").count(b"\n"):
            problems += 1
            print(f"[!] 줄바꿈이 LF 인 줄이 있음 (CRLF 여야 함): {name}")
    print(f"OK: 실행 파일(.bat/.cmd) {len(scripts)}개" if not problems else f"문제 {problems}개")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
