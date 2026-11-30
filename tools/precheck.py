r"""커밋 전 내 PC 검사 한 번에 (깃허브 자동 검사 checks 와 같은 내용).

사용: .venv\Scripts\python.exe tools\precheck.py
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable


def js_files() -> list[str]:
    return [str(p) for p in sorted((ROOT / "app" / "static").rglob("*.js"))]


STEPS = [
    ("Forbidden files", [PY, ".github/scripts/forbidden_files.py"]),
    ("Python syntax", [PY, "-m", "compileall", "-q", "app", "tools", ".github/scripts", "ModBench.py"]),
    ("Screen text dictionaries (i18n)", [PY, "tools/i18n_check.py"]),
    ("Repository shape", [PY, "tools/repo_check.py"]),
]


def main() -> int:
    env = dict(os.environ, PYTHONUTF8="1")
    failed = []
    steps = list(STEPS)
    node = shutil.which("node")
    if node:
        steps.insert(2, ("JavaScript syntax", None))
    else:
        print("note: node 가 없어 JavaScript 문법 검사는 건너뜀")  # i18n-ok: 개발용 콘솔
    for name, cmd in steps:
        print(f"== {name}")
        if cmd is None:  # JS 파일마다 node --check
            ok = all(subprocess.run([node, "--check", f], cwd=ROOT, env=env).returncode == 0 for f in js_files())
        else:
            ok = subprocess.run(cmd, cwd=ROOT, env=env).returncode == 0
        if not ok:
            failed.append(name)
    print("\n모두 통과" if not failed else f"\n실패: {', '.join(failed)}")  # i18n-ok: 개발용 콘솔
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
