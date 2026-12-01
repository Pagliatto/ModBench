"""ModBench 화면 서버 (Flask). 이 PC 안에서만 열리는 작은 웹 서버.

- 프로그램 창(app/window.py)도, 브라우저 방식(run-in-browser.bat)도 이 서버의 화면을 보여 줌
- 주소: http://127.0.0.1:8775  (RaidBriefer 8765 와 겹치지 않게 다른 번호)

실행: python -m app.server [--open] [--port 번호]
"""

from flask import Flask, abort, jsonify, render_template, request

from app import i18n, tarkov_api

HOST = "127.0.0.1"  # 이 PC 에서만 열림
PORT = 8775
APP_NAME = "ModBench"  # /api/state 대답으로 '우리 서버'인지 알아봄

app = Flask(__name__)

LOCAL_HOSTS = ("127.0.0.1", "localhost")


@app.before_request
def require_local_page():
    """이 PC 의 우리 화면에서 온 요청만 받는다 (모든 주소).
    다른 웹사이트가 자기 도메인을 127.0.0.1 로 바꿔(DNS 리바인딩) 우리 서버를 부르지 못하게
    Host 는 127.0.0.1·localhost 만(포트는 상관없음), Origin 은 없거나 자기 주소만"""
    if request.remote_addr not in ("127.0.0.1", "::1") or request.host.split(":")[0].lower() not in LOCAL_HOSTS:
        abort(403)
    if request.headers.get("Origin") not in (None, request.host_url.rstrip("/")):
        abort(403)


def _page_lang() -> str:
    """화면 언어. 시험용으로 주소 뒤에 ?lang=en 을 붙이면 그 언어 (설정 화면이 생기기 전까지)"""
    lang = request.args.get("lang")
    return lang if lang in i18n.LANGS else i18n.current_lang()


@app.route("/")
def home():
    lang = _page_lang()
    return render_template("index.html", lang=lang, i18n=i18n.bundle(lang),
                           t=lambda key, **v: i18n.t(key, lang, **v))


@app.route("/api/state")
def api_state():
    """서버가 켜져 있는지 확인용 (창이 '이미 켜진 서버'를 알아볼 때 씀)"""
    return jsonify({"app": APP_NAME, "status": "ok"})


@app.route("/api/data")
def api_data():
    """tarkov.dev 데이터 상태 (화면 아래 줄: 언제 받았나·받는 중·실패 안내)"""
    return jsonify(tarkov_api.status())


@app.post("/api/data/refresh")
def api_data_refresh():
    """'다시 받기' 버튼: 시간 간격을 무시하고 지금 확인 (끝날 때까지 기다림)"""
    if request.get_json(silent=True) is None:  # 다른 사이트의 단순 폼 전송은 JSON 이 아님 → 거절
        abort(400)
    try:
        message = tarkov_api.update_all(force=True)
    except tarkov_api.DataError as error:
        return jsonify({**tarkov_api.status(), "message": str(error)}), 503
    return jsonify({**tarkov_api.status(), "message": message})


def serve(port: int = PORT) -> None:
    """서버 켜기 (브라우저 방식·프로그램 창 방식이 같이 씀). 끝날 때까지 돌아오지 않음"""
    tarkov_api.update_in_background()  # 화면을 막지 않고 뒤에서 데이터 확인
    app.run(host=HOST, port=port, debug=False)


if __name__ == "__main__":
    import sys
    import threading
    import webbrowser

    port = PORT
    if "--port" in sys.argv:  # 예: --port 8776 (시험용으로 다른 번호에서 켤 때)
        port = int(sys.argv[sys.argv.index("--port") + 1])

    url = f"http://{HOST}:{port}"
    print(f"브라우저에서 {url} 를 열어 주세요. (끝내려면 Ctrl+C)")  # i18n-ok: 개발용 콘솔
    if "--open" in sys.argv:
        # 서버가 켜질 시간을 1.5초 준 뒤 브라우저 열기
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    serve(port)
