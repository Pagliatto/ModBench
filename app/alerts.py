"""알림함: 사용자가 알아야 할 문제를 고정 코드로 모은다 (RaidBriefer alerts.py 방식, 2026-12-01 사용자).

화면에는 코드만 보낸다 (뜻·문장은 화면 사전 alerts.codes). 오류 원문·경로·로그 내용은 보내지 않는다.
- DATA-01 tarkov.dev 새로 받기 실패      (저장해 둔 데이터로 동작 중)
- LOG-01  게임 로그를 읽지 못함          (끝낸 퀘스트 읽기 오류. 폴더를 못 찾은 것은 위쪽 줄 칩이 알려 줌)
- SAVE-01 설정 파일을 읽지 못함          (settings.SettingsReadError)
- SAVE-02 설정을 저장하지 못함           (settings.SettingsWriteError, 권한·읽기 전용 등)
- UPD-01  새 버전 확인 실패             (깃허브에 연결 못 함, 다시 시도까지 모두 실패했을 때만)
예상 못 한 오류(ERR-…)는 report_log 가 따로 모음
"""

import platform

from app import catalog, settings, tarkov_api, updater
from app.version import VERSION


def collect() -> list[str]:
    """지금 켜진 알림 코드 목록 (순서 = 화면 순서). 디스크를 읽지 않는다 (화면이 5초마다 물음)"""
    codes = []
    if tarkov_api.update_failed():
        codes.append("DATA-01")
    if catalog.quest_status().get("state") == "error":
        codes.append("LOG-01")
    problems = settings.file_problems()
    if problems["read"]:
        codes.append("SAVE-01")
    if problems["write"]:
        codes.append("SAVE-02")
    update = updater.state()
    if update.get("check_finished") and update.get("check_error") and not update.get("latest"):
        codes.append("UPD-01")  # 다시 시도까지 모두 실패했을 때만
    return codes


def report_info() -> dict:
    """신고용 정보. 버전 숫자만: 사용자 이름·폴더 경로·로그 내용은 넣지 않는다"""
    try:
        windows = f"Windows {platform.release()} ({platform.version()})"
    except Exception:
        windows = ""
    return {"version": VERSION, "windows": windows}
