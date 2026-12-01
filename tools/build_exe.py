r"""ModBench exe 만들기 → build/ModBench-vX.Y.Z-windows.zip  (RaidBriefer tools/build_exe.py 방식)

사용법 (프로젝트 폴더에서):  .venv\Scripts\python.exe tools\build_exe.py
필요한 것: PyInstaller (개발용, requirements.txt 에는 넣지 않음)  →  .venv\Scripts\python.exe -m pip install pyinstaller==6.22.3

⚠ 내 기록이 섞이지 않게 '커밋된 파일만' 깨끗하게 꺼내서(git archive) 그걸로 만든다.
   user_data(설정·조립·신고 기록), cache, 개발 메모 같은 건 커밋에 없으니 들어갈 수 없음.
   → 고친 내용은 먼저 커밋한 뒤에 만들 것.
시험용 옵션: --test (커밋 안 한 변경까지, 배포에 쓰지 말 것) / --version 0.0.1 (버전 번호만 바꿔서, 자동 업데이트 시험용)
"""

import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
SRC = BUILD / "src"
DIST = BUILD / "dist"
NAME = "ModBench"

# 배포 폴더에 들어가면 안 되는 것 (혹시 몰라 한 번 더 검사)
FORBIDDEN = ("user_data", "cache", ".env", "settings.json", "window.json", "report.json", "report.txt", "log_index.json",
             "CLAUDE.md", "AGENTS.md")

README_TXT = """ModBench — Escape from Tarkov 비공식 총기 모딩 미리 보기 (Windows)

실행: ModBench.exe 를 더블클릭하세요.
  - 처음 실행할 때 'Windows의 PC 보호' 창이 뜨면 [추가 정보] → [실행] 을 누르세요.
    (개인이 만든 무료 프로그램이라 유료 인증서가 없어서 뜨는 안내예요)
  - 처음 켤 때 tarkov.dev 에서 게임 데이터를 받아요 (인터넷 필요, 수십 초).
  - 언어: 오른쪽 위 톱니바퀴 → 일반 → 언어.

기록 저장 위치: 이 폴더 안의 user_data 폴더 (설정·내 조립. 폴더째로 옮기면 기록도 같이 옮겨져요)
새 버전으로 바꿀 때: 새 폴더의 내용을 덮어쓰되 user_data 폴더는 그대로 두세요.
끝낸 퀘스트는 게임 로그 파일을 읽기만 해요 (게임 메모리·파일은 건드리지 않아요).

설명·문제 신고: https://github.com/Pagliatto/ModBench  (디스코드: 프로그램 안 🔔 알림함)
비공식 팬 도구이며 Battlestate Games 와 관련이 없습니다.

--- English ---
Run: double-click ModBench.exe.
  - If "Windows protected your PC" appears, click More info -> Run anyway
    (a free program by an individual, without a paid code-signing certificate).
  - On first start it downloads game data from tarkov.dev (internet needed, a few dozen seconds).
  - Language: gear icon (top right) -> General -> Language.
Records: the user_data folder in this folder (settings and saved builds; move the whole folder to keep them).
Updating: copy the new files over this folder but keep the user_data folder.
Finished quests are read from the game's log files only (no game memory or game files are touched).
Info and bug reports: https://github.com/Pagliatto/ModBench  (Discord: the bell icon in the program)
Unofficial fan tool, not affiliated with Battlestate Games.
"""


def version_file(version: str) -> Path:
    """exe 파일 속성(오른쪽 클릭 → 속성 → 자세히)에 보이는 버전 정보"""
    nums = [int("".join(c for c in part if c.isdigit()) or 0) for part in version.split(".")][:4]
    nums += [0] * (4 - len(nums))
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={tuple(nums)}, prodvers={tuple(nums)}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Pagliatto'),
      StringStruct('FileDescription', 'ModBench {version} - Escape from Tarkov weapon modding planner (unofficial)'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', 'ModBench'),
      StringStruct('LegalCopyright', 'MIT License - github.com/Pagliatto/ModBench'),
      StringStruct('OriginalFilename', 'ModBench.exe'),
      StringStruct('ProductName', 'ModBench'),
      StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    out = BUILD / "version_info.txt"
    out.write_text(text, encoding="utf-8")
    return out


def run(cmd, **kw):
    print(">", " ".join(str(c) for c in cmd))
    subprocess.run(cmd, check=True, **kw)


def main() -> None:
    dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True).stdout
    if dirty.strip():
        print("[!] 커밋 안 한 변경이 있어요. exe 에는 '마지막 커밋' 내용만 들어가요:\n" + dirty)

    # 1) 깨끗한 복사본
    shutil.rmtree(BUILD, ignore_errors=True)
    SRC.mkdir(parents=True)
    archive = BUILD / "src.tar"
    ref = "HEAD"
    if "--test" in sys.argv:  # 시험용: 커밋하지 않은 변경까지 (새 파일은 git add 해 둬야 들어감). 배포에는 쓰지 말 것
        ref = subprocess.run(["git", "stash", "create"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or "HEAD"
        print("[시험용 빌드] 커밋 안 한 변경 포함:", ref)
    run(["git", "archive", "--format=tar", "-o", str(archive), ref], cwd=ROOT)
    shutil.unpack_archive(archive, SRC)
    archive.unlink()
    if "--version" in sys.argv:  # 시험용: 버전 번호를 바꿔서 빌드 (자동 업데이트 시험)
        fake = sys.argv[sys.argv.index("--version") + 1]
        (SRC / "app" / "version.py").write_text(f'VERSION = "{fake}"' + chr(10), encoding="utf-8")
        print("[시험용 빌드] 버전:", fake)
    # 개발용 메모는 exe 에 넣지 않음 (데이터 폴더 안의 설명 문서)
    for memo in SRC.joinpath("data").rglob("*.md"):
        memo.unlink()

    # 2) PyInstaller (폴더 방식: 켜지는 속도가 빠르고 백신 오탐이 적음)
    sep = ";"
    app_version = re.search(r'VERSION = "([^"]+)"', (SRC / "app" / "version.py").read_text(encoding="utf-8")).group(1)
    print("버전:", app_version)
    add = [("app/templates", "app/templates"), ("app/static", "app/static"), ("app/i18n", "app/i18n"), ("data", "data")]
    if (SRC / "app" / "update_helper.cmd").exists():  # 자동 업데이트 도우미 (만들면 같이 넣음)
        add.append(("app/update_helper.cmd", "app"))
    run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--name", NAME, "--windowed",
        "--icon", str(SRC / "app/static/icons/ModBench.ico"),
        "--version-file", str(version_file(app_version)),
        *[arg for src, dst in add for arg in ("--add-data", f"{SRC / src}{sep}{dst}")],
        "--distpath", str(DIST), "--workpath", str(BUILD / "work"), "--specpath", str(BUILD / "work"),
        str(SRC / "ModBench.py"),
    ], cwd=SRC)

    out = DIST / NAME
    for f in ("LICENSE", "NOTICE.md"):
        shutil.copy(SRC / f, out / f)
    (out / "README.txt").write_text(f"ModBench v{app_version}\n\n" + README_TXT, encoding="utf-8-sig")

    # 3) 기록이 섞이지 않았는지 검사
    bad = [p for p in out.rglob("*") if p.name in FORBIDDEN]
    if bad:
        sys.exit(f"[!] 들어가면 안 되는 파일이 있어요: {bad}")

    # 4) 압축 (안에 ModBench 폴더 하나). 받는 사람이 버전을 알 수 있게 이름에 버전을 넣음
    zip_path = BUILD / f"ModBench-v{app_version}-windows.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(out.rglob("*")):
            z.write(p, Path(NAME) / p.relative_to(out))
    print(f"\n완료: {zip_path.name}  ({zip_path.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
