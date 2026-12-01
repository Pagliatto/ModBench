"""로그 파일에 새로 추가된 줄만 읽는 도구 (RaidBriefer app/map_watch.py 의 LogTail 에서 가져옴, 2026-12-01).

ModBench 는 서버 요청 로그(backend_*.log)만 읽어 PvE/PvP 와 프레스티지 초기화를 판단함 (quest_log.py).
게임 파일은 읽기만 하고 고치지 않음 (BattlEye 규칙).
"""

import os
from pathlib import Path


class LogTail:
    """로그 파일에 새로 추가된 줄만 읽어 온다 (tail 처럼)."""

    def __init__(self, folder: Path, backend_only: bool = False):
        self.folder = folder
        self.backend_only = backend_only
        self.identities = {}
        self.file_stats = {}
        self.reset_paths = set()
        self.read_errors = set()
        self.lines_by_file = {}
        self.positions: dict[Path, int] = {}
        self.leftover: dict[Path, str] = {}

    def _files(self) -> list[Path]:
        return ([] if self.backend_only else sorted(self.folder.glob("*application_*.log"))) + sorted(self.folder.glob("*backend_*.log"))

    def new_lines(self) -> list[str]:
        lines = []
        files = self._files()
        self.read_errors = set()
        self.reset_paths = set(self.positions) - set(files)
        self.lines_by_file = {}
        for path in self.reset_paths:
            self.positions.pop(path, None)
            self.leftover.pop(path, None)
            self.identities.pop(path, None)
            self.file_stats.pop(path, None)
        for path in files:
            start = self.positions.get(path, 0)
            try:
                with path.open("rb") as fh:
                    stat = os.fstat(fh.fileno())
                    identity = (stat.st_dev, stat.st_ino, getattr(stat, "st_birthtime_ns", None))
                    previous = self.file_stats.get(path)
                    if (stat.st_size < start or self.identities.get(path, identity) != identity
                            or previous is not None and previous[0] == stat.st_size
                            and previous[1] != stat.st_mtime_ns):
                        start = 0
                        self.leftover.pop(path, None)
                        self.reset_paths.add(path)
                    self.identities[path] = identity
                    fh.seek(start)
                    chunk = fh.read()
                    self.positions[path] = fh.tell()
                    # 읽는 사이에 게임이 쓴 부분까지 읽었을 수 있음 → 수정 시각은 읽은 '뒤'에 다시 잰다
                    # (읽기 전 시각을 저장하면 다음 확인에서 '같은 크기 덮어쓰기'로 오해해 처음부터 다시 읽음)
                    after = os.fstat(fh.fileno())
                    self.file_stats[path] = (self.positions[path], after.st_mtime_ns)
            except OSError:
                self.read_errors.add(path)
                continue  # 게임이 파일을 쓰는 중이면 다음에 다시
            text = self.leftover.pop(path, "") + chunk.decode("utf-8", errors="replace")
            parts = text.split("\n")
            if parts and not text.endswith("\n"):
                self.leftover[path] = parts.pop()  # 아직 덜 써진 마지막 줄은 다음에
            self.lines_by_file[path] = [p.rstrip("\r") for p in parts if p]
            lines.extend(self.lines_by_file[path])
        # application, backend 두 파일의 줄을 시간 순서로 섞기
        lines.sort(key=lambda l: l[:23])
        return lines
