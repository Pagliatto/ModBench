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

# 화면 기준 FHD 1920×1080 (사용자 2026-12-02). 처음 켤 때는 화면 가득(최대화), 최대화를 풀면 이 크기
# 크기는 모두 '논리 픽셀' (pywebview 가 화면 배율을 곱함). 화면이 더 작으면(배율 150% 노트북 등) 작업 영역에 맞춰 줄임 (검수 23)
DEFAULT_SIZE = (1600, 900)
MIN_SIZE = (960, 720)  # 반쪽 화면(Win+←)도 되게 (사용자 2026-12-02). 960 에서 홈 3칸·조립 2칸(예전 배치) 확인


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


def _monitors() -> list:
    """모니터마다 (작업 영역(작업 표시줄 뺀 곳) 실제 픽셀 (왼, 위, 오른, 아래), 화면 배율). 주 모니터가 맨 앞. 못 재면 []
    잠깐 '실제 픽셀로 재기'(이 스레드만, 끝나면 되돌림). 실제 픽셀은 모니터끼리 겹치지 않음
    (배율로 나눈 좌표는 배율이 다른 모니터끼리 겹치거나 틈이 생겨서 위치 판단에 쓰지 않음, RaidBriefer 검수 133)"""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32

        class MonitorInfo(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                        ("dwFlags", wintypes.DWORD)]

        try:
            dpi_for = ctypes.windll.shcore.GetDpiForMonitor  # Windows 8.1 이상
        except Exception:
            dpi_for = None
        found = []
        with _physical_pixels() as aware:
            proc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                      ctypes.POINTER(wintypes.RECT), ctypes.c_void_p)

            def each(handle, _dc, _rect, _data):
                info = MonitorInfo()
                info.cbSize = ctypes.sizeof(MonitorInfo)
                if user32.GetMonitorInfoW(ctypes.c_void_p(handle), ctypes.byref(info)):
                    dpi_x, dpi_y = wintypes.UINT(96), wintypes.UINT(96)
                    if dpi_for is not None and aware:
                        dpi_for(ctypes.c_void_p(handle), 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y))
                    r = info.rcWork
                    found.append((bool(info.dwFlags & 1), (r.left, r.top, r.right, r.bottom), max(dpi_x.value, 96) / 96))
                return 1

            user32.EnumDisplayMonitors.argtypes = [ctypes.c_void_p, ctypes.c_void_p, proc, ctypes.c_void_p]
            user32.EnumDisplayMonitors(None, None, proc(each), None)
        return [(work, scale) for _primary, work, scale in sorted(found, key=lambda m: not m[0])
                if (work[2] - work[0]) / scale >= 200 and (work[3] - work[1]) / scale >= 200]
    except Exception:
        return []


class _physical_pixels:
    """with 안에서만 이 스레드를 '실제 픽셀로 재기'로 (Windows 10 1607 이상). 끝나면 꼭 되돌림. 값: 바꿨는지"""

    def __enter__(self):
        self.old = None
        try:
            import ctypes

            set_ctx = getattr(ctypes.windll.user32, "SetThreadDpiAwarenessContext", None)
            if set_ctx is not None:
                set_ctx.argtypes = [ctypes.c_void_p]
                set_ctx.restype = ctypes.c_void_p
                self.set_ctx = set_ctx
                self.old = set_ctx(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
        except Exception:
            self.old = None
        return bool(self.old)

    def __exit__(self, *_):
        if self.old:
            self.set_ctx(self.old)
        return False


def _logical(monitor) -> tuple:
    """그 모니터 작업 영역의 논리 크기 (가로, 세로)"""
    (left, top, right, bottom), scale = monitor
    return int((right - left) / scale), int((bottom - top) / scale)


def _limits(monitors: list) -> tuple:
    """(기본 크기, 최소 크기). 기본은 주 모니터보다 크지 않게, 최소는 가장 작은 모니터보다 크지 않게
    (배율 150% FHD 노트북 = 논리 1280×약 690. 창이 어느 모니터에 뜰지는 뜬 뒤에야 확실히 알 수 있어서
    어느 모니터에서도 되는 값으로, RaidBriefer 검수 133)"""
    if not monitors:
        return DEFAULT_SIZE, MIN_SIZE
    pw, ph = _logical(monitors[0])
    sizes = [_logical(m) for m in monitors]
    small_w, small_h = min(w for w, _h in sizes), min(h for _w, h in sizes)
    return (min(DEFAULT_SIZE[0], pw), min(DEFAULT_SIZE[1], ph)), (min(MIN_SIZE[0], small_w), min(MIN_SIZE[1], small_h))


def _load_geometry(monitors: list | None = None) -> tuple:
    """(창 크기·위치·최대화, 최소 크기). 파일이 없거나 망가져도 절대 오류를 내지 않고 기본(주 모니터, 최대화)으로.
    위치가 화면 밖이거나(모니터를 빼거나 바꾼 경우) 창이 모니터보다 크면 창이 뜬 뒤 _fit_on_screen 이 화면 안으로 옮김"""
    default_size, min_size = _limits(monitors or [])
    default = {"width": default_size[0], "height": default_size[1], "maximized": True}  # 처음·옛 반쪽 크기 기록이면 화면 가득
    try:
        saved = json.loads(WINDOW_FILE.read_text(encoding="utf-8"))
        if not isinstance(saved, dict):
            return default, min_size
        w = _whole(saved.get("width"), min_size[0], 20000)  # 배율 150% 노트북이면 높이 688 도 정상
        h = _whole(saved.get("height"), min_size[1], 20000)
        if w is None or h is None:
            return default, min_size
        geo = {"width": w, "height": h, "maximized": saved.get("maximized") is True}
        # 아주 이상한 위치만 여기서 버림 (모니터를 뺀 경우 등은 뜬 뒤 옮김)
        x = _whole(saved.get("x"), -20000, 20000)
        y = _whole(saved.get("y"), -20000, 20000)
        if x is not None and y is not None:
            geo.update(x=x, y=y)
        return geo, min_size
    except Exception:
        return default, min_size


def _fit(rect: tuple, monitors: list) -> tuple:
    """창의 보이는 테두리 (왼, 위, 오른, 아래, 실제 픽셀) → (화면 안에 들어오게 옮기고 줄인 값, 주 모니터로 옮겼는지)
    창 머리(제목 줄)가 들어 있는 모니터 기준, 어느 모니터에도 없으면 주 모니터 가운데로. 이미 들어 있으면 그대로"""
    left, top, right, bottom = rect
    width, height = right - left, bottom - top
    head_x, head_y = left + min(width, 200) // 2, top + 15
    area = next((work for work, _scale in monitors
                 if work[0] <= head_x < work[2] and work[1] <= head_y < work[3]), None)
    centre = area is None
    area = area or monitors[0][0]
    aw, ah = area[2] - area[0], area[3] - area[1]
    width, height = min(width, aw), min(height, ah)
    if centre:
        left, top = area[0] + (aw - width) // 2, area[1] + (ah - height) // 2
    left = min(max(left, area[0]), area[2] - width)
    top = min(max(top, area[1]), area[3] - height)
    return (left, top, left + width, top + height), centre


def _fit_on_screen(window) -> None:
    """창이 뜬 뒤·최대화를 푼 뒤: 화면 밖에 있거나(모니터를 뺀 뒤 옛 위치) 작업 영역보다 크면 그 모니터 안으로 (실제 픽셀로 직접 잼)
    RaidBriefer window.py 와 같은 코드 (RB 717e000, MB 검수 30·31·32)"""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        hwnd = ctypes.c_void_p(window.native.Handle.ToInt64())
        if user32.IsZoomed(hwnd) or user32.IsIconic(hwnd):
            return  # 최대화·최소화 창은 Windows 가 알아서 맞춤
        monitors = _monitors()
        if not monitors:
            return
        # 실제 픽셀로 잴 수 없는 옛 Windows(10 1607 미만)도 그대로 맞춤: 창·모니터를 같은 좌표(그 Windows 기본)로 재므로
        # 서로 맞음. 위치는 뜬 뒤에만 고치므로 여기서 그만두면 화면 밖에 남음
        with _physical_pixels():
            # 옮긴 뒤 다시 재서 확인 (다른 모니터로 옮길 때는 ① 위치만 옮겨 배율을 맞춘 뒤 ② 그 모니터에서 크기를 맞춤.
            # 배율 다른 모니터에서는 Windows 가 크기를 바꿔 한 번에 안 맞을 수 있음)
            tried = None  # 이미 해 본 크기 (같은 크기를 또 시도하며 맴돌지 않게)
            for _step in range(4):
                outer = wintypes.RECT()
                if not user32.GetWindowRect(hwnd, ctypes.byref(outer)):
                    return
                seen = wintypes.RECT()  # 보이는 테두리 (Windows 10 이상은 바깥에 안 보이는 끌기 여백이 있음)
                if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(seen), ctypes.sizeof(seen)) != 0:
                    seen = outer  # 9 = DWMWA_EXTENDED_FRAME_BOUNDS
                now = (seen.left, seen.top, seen.right, seen.bottom)
                pad = (seen.left - outer.left, seen.top - outer.top, outer.right - seen.right, outer.bottom - seen.bottom)
                # 안 보이는 바깥 여백까지 그 모니터 안에 들게 (여백이 옆 모니터에 걸치면 Windows 가 옆 모니터 배율로 크기를 바꿈)
                inset = [((a[0] + pad[0], a[1] + pad[1], a[2] - pad[2], a[3] - pad[3]), sc) for a, sc in monitors]
                fitted, moved = _fit(now, inset)
                if fitted == now:
                    return
                x, y = fitted[0] - pad[0], fitted[1] - pad[1]
                if moved:  # 어느 모니터에도 없음 → 크기는 그대로 주 모니터 왼쪽 위로 옮긴 뒤 다음 바퀴에서 크기를 맞춤
                    area = inset[0][0]
                    user32.SetWindowPos(hwnd, None, area[0] - pad[0], area[1] - pad[1], 0, 0, 0x0001 | 0x0004 | 0x0010)  # NOSIZE
                    continue
                w = fitted[2] - fitted[0] + pad[0] + pad[2]
                h = fitted[3] - fitted[1] + pad[1] + pad[3]
                if (w, h) != (outer.right - outer.left, outer.bottom - outer.top) and tried != (w, h):
                    # 크기 먼저 (제자리에서): 위치와 같이 바꾸면 창 바깥 여백이 옆 모니터에 걸쳐
                    # Windows 가 옆 모니터 배율로 크기를 바꿔 버림 (배율 다른 두 모니터에서 실제로 봄)
                    tried = (w, h)
                    user32.SetWindowPos(hwnd, None, 0, 0, w, h, 0x0002 | 0x0004 | 0x0010)  # NOMOVE
                elif (x, y) != (outer.left, outer.top):
                    # 같은 크기를 한 번 해 봤는데 안 바뀜(창 최소 크기에 막힘 등) → 크기는 두고 위치라도 맞춤 (RB 검수 135)
                    user32.SetWindowPos(hwnd, None, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010)  # NOSIZE
                else:
                    return  # 더 할 수 있는 것 없음
    except Exception:
        pass  # 못 옮겨도 프로그램 사용에는 문제없음 (Windows 가 정한 자리에 뜸)


def _normal_now(window) -> bool:
    """창이 최대화·최소화가 아닌 '일반' 상태인지 (Windows 에 직접 물음). 못 물으면 False"""
    try:
        import ctypes

        hwnd = ctypes.c_void_p(window.native.Handle.ToInt64())
        return not ctypes.windll.user32.IsZoomed(hwnd) and not ctypes.windll.user32.IsIconic(hwnd)
    except Exception:
        return False


def _remember_normal(window, state: dict) -> None:
    """일반 창일 때 크기·위치를 기억 (최대화 → 닫기 → 다시 켜서 최대화를 풀면 이 크기·위치로, 검수 24)"""
    try:
        if _normal_now(window):
            state["normal"] = {"x": window.x, "y": window.y, "width": window.width, "height": window.height}
    except Exception:
        pass


def _save_geometry(window, state: dict) -> None:
    """닫을 때: 최대화였으면 '최대화' + 마지막 일반 창 크기·위치, 아니면 지금 크기·위치. 최소화 상태로 닫으면 마지막 일반 값"""
    try:
        if _normal_now(window):
            state["maximized"] = False
            _remember_normal(window, state)
        geo = dict(state.get("normal") or {}, maximized=bool(state.get("maximized")))
        if not geo.get("width") or not geo.get("height"):
            geo.update(width=DEFAULT_SIZE[0], height=DEFAULT_SIZE[1])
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
    geo, min_size = _load_geometry(_monitors())
    window = webview.create_window(
        "ModBench",
        _url(port),
        **geo,
        min_size=min_size,
        background_color="#0f1114",  # 화면이 뜨기 전 하얗게 번쩍이지 않게 (앱 배경색)
        text_select=True,  # 부품 이름 복사 등 브라우저처럼 글자 선택 가능
    )
    # 최대화 여부와 최대화 전 일반 창 크기·위치를 따로 기억 (최대화로 닫아도 다음엔 최대화로, 풀면 원래 크기로)
    state = {"maximized": geo.get("maximized", False),
             "normal": {k: geo[k] for k in ("x", "y", "width", "height") if k in geo}}

    def on_maximized():
        state["maximized"] = True

    def on_restored():
        state["maximized"] = False
        _fit_on_screen(window)  # 최대화로 켠 뒤 풀면 저장된 일반 창 위치가 빼 버린 모니터일 수 있음
        _remember_normal(window, state)

    window.events.shown += lambda: _fit_on_screen(window)
    window.events.maximized += on_maximized
    window.events.restored += on_restored
    window.events.resized += lambda *_: _remember_normal(window, state)  # 일반 창일 때만 기억 (최대화 크기는 안 남김)
    window.events.moved += lambda *_: _remember_normal(window, state)
    window.events.closing += lambda: _save_geometry(window, state)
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
