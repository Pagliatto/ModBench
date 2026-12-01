"""ModBench 프로그램 창 (pywebview).

브라우저 대신 프로그램 창 하나로 띄운다. 창을 닫으면 서버도 같이 꺼진다.
- 화면 그리기는 윈도우에 들어 있는 WebView2(엣지와 같은 엔진)가 함
- 창 크기·위치는 user_data/window.json 에 기억 (처음엔 960×1080 = FHD 모니터 반쪽)
- 이미 켜져 있으면 서버를 또 켜지 않고 켜져 있는 서버에 창만 붙임

실행: python -m app.window   (보통은 'run.bat')
"""

import json
import math
import os
import shutil
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

import webview

from app import paths, server, updater

USER_DIR = paths.USER_DIR
WINDOW_FILE = USER_DIR / "window.json"
ICON_FILE = Path(__file__).resolve().parent / "static" / "icons" / "ModBench.ico"

DEFAULT_SIZE = (960, 1080)  # FHD(1920×1080) 모니터의 반쪽, 세로로 긴 창
MIN_SIZE = (840, 760)  # 너무 작으면 화면이 깨짐 (화면이 생기면 다시 재 보기)


def _url(port: int) -> str:
    return f"http://{server.HOST}:{port}"


def _is_our_server(port: int) -> bool:
    """그 번호에 ModBench 서버가 이미 켜져 있는지 (/api/state 가 우리 이름으로 대답하는지)"""
    try:
        with urllib.request.urlopen(_url(port) + "/api/state", timeout=1) as res:
            return json.loads(res.read().decode("utf-8")).get("app") == server.APP_NAME
    except Exception:
        return False


def _start_server(port: int) -> None:
    """서버를 뒤에서 켜고, 대답할 때까지 잠깐 기다림"""
    threading.Thread(target=server.serve, args=(port,), name="server", daemon=True).start()
    for _ in range(100):  # 최대 10초
        if _is_our_server(port):
            return
        time.sleep(0.1)


def _whole(value, low: int, high: int):
    """정상 범위의 숫자면 정수로, 아니면 None (참/거짓·무한대·NaN·문자열·아주 큰 값 모두 거름)"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or not low <= value <= high:
        return None
    return int(value)


def _load_geometry() -> dict:
    """창 크기·위치. 파일이 없거나 망가져도 절대 오류를 내지 않고 기본 크기로"""
    default = {"width": DEFAULT_SIZE[0], "height": DEFAULT_SIZE[1]}
    try:
        saved = json.loads(WINDOW_FILE.read_text(encoding="utf-8"))
        if not isinstance(saved, dict):
            return default
        w = _whole(saved.get("width"), MIN_SIZE[0], 20000)
        h = _whole(saved.get("height"), MIN_SIZE[1], 20000)
        if w is None or h is None:
            return default
        geo = {"width": w, "height": h}
        # 위치는 모니터를 뺐을 때 화면 밖으로 나갈 수 있어서, 아주 이상한 값이면 버림
        x = _whole(saved.get("x"), -10000, 20000)
        y = _whole(saved.get("y"), -1000, 10000)
        if x is not None and y is not None:
            geo.update(x=x, y=y)
        return geo
    except Exception:
        return default


def _save_geometry(window) -> None:
    try:
        geo = {"x": window.x, "y": window.y, "width": window.width, "height": window.height}
        if geo["width"] >= MIN_SIZE[0] and geo["height"] >= MIN_SIZE[1]:  # 최소화 상태 값은 저장 안 함
            USER_DIR.mkdir(exist_ok=True)
            WINDOW_FILE.write_text(json.dumps(geo), encoding="utf-8")
    except Exception:
        pass  # 창 위치를 못 남겨도 프로그램 사용에는 문제없음


def _prepare_webview() -> None:
    # 영상 DRM·광고 필터·음성·하이픈 사전은 쓰지 않으므로 구성 요소 다운로드를 막는다 (RaidBriefer 와 같음)
    key = "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"
    existing = os.environ.get(key, "")
    flag = "--disable-component-update"
    if flag not in existing.split():
        os.environ[key] = (existing + " " + flag).strip()

    # 그래도 받아진 구성 요소 폴더만 정리. Default(화면 저장소)에는 손대지 않음
    try:
        root = USER_DIR.resolve() / "webview" / "EBWebView"
        if root.resolve() != root:
            return  # 링크로 다른 위치에 연결된 저장소는 정리하지 않는다
        for name in ("WidevineCdm", "component_crx_cache", "Subresource Filter",
                     "Speech Recognition", "hyphen-data"):
            target = root / name
            try:
                if (target.resolve() == target and target.is_dir()
                        and not target.is_symlink() and not target.is_junction()):
                    shutil.rmtree(target, ignore_errors=True)
            except (OSError, RuntimeError):
                pass  # 사용 중이거나 접근할 수 없는 폴더는 남겨 둔다
    except (OSError, RuntimeError):
        pass


def _user_dir_writable() -> bool:
    """기록 폴더(user_data)를 만들고 파일을 쓸 수 있는지. Program Files·압축 파일 안 등 쓰기가 막힌 곳이면 False"""
    # 실행마다 다른 이름: 두 창을 동시에 켜도 서로의 시험 파일을 지우지 않게 (검수 21)
    probe = USER_DIR / f".write-test-{os.getpid()}-{time.time_ns()}"
    for attempt in range(3):  # 백신·동기화 프로그램의 잠깐 잠금이면 조금 뒤 다시
        try:
            USER_DIR.mkdir(exist_ok=True)
            probe.write_bytes(b"")
            break
        except OSError:
            if attempt == 2:
                return False
            time.sleep(0.3)
    try:
        probe.unlink()
    except OSError:
        pass  # 쓰기는 됐음. 지우기만 못 한 것은 실행을 막을 이유가 아님
    return True


def _show_message(title: str, text: str) -> None:
    """창이 뜨기 전에 알릴 것: Windows 기본 알림 창 (검은 창 없이 켜도 보임)"""
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)  # 0x10 = 빨간 ✕ 아이콘
    except Exception:
        print(title, text, sep="\n", file=sys.stderr)


def main() -> None:
    # 쓰기가 막힌 폴더면 개발자용 오류 창 대신 쉬운 안내 후 끝냄 (2026-12-02 exe 시험: 'Unhandled exception' 창이 떴음)
    if not _user_dir_writable():
        from app import i18n
        lang = i18n.system_lang()  # 설정 파일도 못 읽을 수 있으니 윈도우 언어로
        _show_message(i18n.t("start.noWriteTitle", lang), i18n.t("start.noWrite", lang, folder=str(paths.HOME_DIR)))
        return
    port = server.PORT
    if "--port" in sys.argv:  # 시험용: 이미 켜 둔 프로그램과 겹치지 않게 다른 번호로
        port = int(sys.argv[sys.argv.index("--port") + 1])
    updater.cleanup()  # 업데이트 직후라면 작업 폴더 정리 (실제 정리는 화면이 뜬 뒤 cleanup(started=True))
    if not _is_our_server(port):
        _start_server(port)
    # 이미 켜져 있으면(브라우저 방식으로 켰거나 창을 하나 더 열었을 때) 그 서버를 같이 씀

    _prepare_webview()
    window = webview.create_window(
        "ModBench",
        _url(port),
        **_load_geometry(),
        min_size=MIN_SIZE,
        background_color="#0f1114",  # 화면이 뜨기 전 하얗게 번쩍이지 않게 (앱 배경색)
        text_select=True,  # 부품 이름 복사 등 브라우저처럼 글자 선택 가능
    )
    window.events.closing += lambda: _save_geometry(window)
    updater.set_exit_handler(window.destroy)  # 업데이트할 때 창을 닫아서 도우미가 파일을 바꿀 수 있게

    USER_DIR.mkdir(exist_ok=True)
    webview.start(private_mode=False, storage_path=str(USER_DIR / "webview"),
                  icon=str(ICON_FILE) if ICON_FILE.exists() else None)
    # 창을 닫으면 여기로 옴 → 서버는 daemon 이라 프로그램과 함께 끝남


def run() -> None:
    """프로그램 시작점 (python -m app.window, exe 모두 여기로)"""
    try:
        main()
    except Exception:
        # 검은 창 없이(pythonw·exe) 켜면 오류가 안 보이므로 파일로 남김 (남기지 못해도 원래 오류를 가리지 않게)
        try:
            USER_DIR.mkdir(exist_ok=True)
            (USER_DIR / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        except OSError:
            pass
        raise
    sys.exit(0)


if __name__ == "__main__":
    run()
