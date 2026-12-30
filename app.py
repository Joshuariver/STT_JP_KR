"""subtitle.py를 브라우저에서 실행하는 로컬 서버. 실행: python app.py"""
import hashlib
import json
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "web_output"  # <내용 해시>/<원래 이름>.mp3 와 SRT. 이름이 같은 다른 파일과 섞이지 않는다
PORT = 8765
RUNNING = threading.Lock()


def stored(key):
    """'해시/파일이름'을 OUTPUT 안의 경로로. 밖을 가리키면 ValueError."""
    folder, _, name = key.partition("/")
    if not (folder.isalnum() and name and name == Path(name).name and "\\" not in name and ":" not in name):
        raise ValueError("잘못된 파일 이름")
    return OUTPUT / folder / name


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body=b"", kind="text/plain; charset=utf-8", headers=()):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def allowed(self, post=False):
        # 다른 웹사이트가 이 서버를 부르지 못하게: Host 확인(DNS rebinding), POST는 전용 헤더(CSRF)
        ok = self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
        if ok and (not post or self.headers.get("X-App") == "subtitle"):
            return True
        self.reply(403)
        return False

    def do_GET(self):
        if not self.allowed():
            return
        url = urlparse(self.path)
        if url.path == "/":
            return self.reply(200, (ROOT / "app.html").read_bytes(), "text/html; charset=utf-8")
        try:
            path = stored(parse_qs(url.query)["key"][0])
            if url.path != "/file" or path.suffix != ".srt" or not path.is_file():
                raise ValueError
        except (KeyError, ValueError):
            return self.reply(404)
        self.reply(200, path.read_bytes(), "application/x-subrip; charset=utf-8",
                   [("Content-Disposition", f"attachment; filename*=UTF-8''{quote(path.name)}")])

    def do_POST(self):
        if not self.allowed(post=True):
            return
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        if url.path == "/upload":
            return self.upload(parse_qs(url.query).get("name", [""])[0], length)
        if url.path == "/run":
            return self.run(json.loads(self.rfile.read(length)))
        self.reply(404)

    def upload(self, name, length):
        name = Path(name.replace("\\", "/")).name
        if not name.lower().endswith(".mp3") or ":" in name:
            self.close_connection = True
            return self.reply(400, "MP3 파일만 받습니다.".encode())
        OUTPUT.mkdir(exist_ok=True)
        part = OUTPUT / f"{threading.get_ident()}.part"
        digest = hashlib.sha256()
        with open(part, "wb") as out:
            while length > 0:
                chunk = self.rfile.read(min(length, 1 << 20))
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                length -= len(chunk)
        folder = OUTPUT / digest.hexdigest()[:12]
        folder.mkdir(exist_ok=True)
        part.replace(folder / name)
        self.reply(200, f"{folder.name}/{name}".encode())

    def run(self, job):
        try:
            paths = [stored(key) for key in job["files"]]
        except (KeyError, ValueError):
            return self.reply(400)
        if not paths or not RUNNING.acquire(blocking=False):
            return self.reply(409, "다른 작업이 실행 중입니다.".encode())
        try:
            flags = [f"--{flag}" for flag in ("local", "force") if job.get(flag)]
            command = [sys.executable, "-u", str(ROOT / "subtitle.py"), *flags, "--", *map(str, paths)]
            # 길이를 모르는 응답: 출력이 나오는 대로 보내고 연결을 닫아 끝을 알린다
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as process:
                try:
                    for line in process.stdout:
                        self.wfile.write(line)
                        self.wfile.flush()
                except OSError:  # 브라우저를 닫으면 작업도 멈춘다
                    process.kill()
        finally:
            RUNNING.release()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    address = f"http://127.0.0.1:{PORT}"
    print(f"{address} 에서 실행 중 (끄려면 Ctrl+C)")
    webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
