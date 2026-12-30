"""MP3 → 일본어 SRT(Kanaria) → 한국어 SRT(Gemini, --local이면 로컬 LLM). 사용법은 AGENTS.md."""
import argparse
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import textwrap
import time
import urllib.error
import urllib.request
from pathlib import Path

DIGITS = {c: i for i, c in enumerate("〇一二三四五六七八九")}
SMALL = {"十": 10, "百": 100, "千": 1000}
BIG = {"万": 10**4, "億": 10**8, "兆": 10**12}
# 앞이 数·何·아라비아 숫자·小数점이면(5千万, 数千二百) 일부만 바꾸게 되므로 건드리지 않는다
NUMERAL = re.compile("(?<![数何点0-9０-９〇一二三四五六七八九十百千万億兆])[〇一二三四五六七八九十百千万億兆]{2,}")


def _number(match):
    run = match.group()
    # 단위가 없거나(二〇二六), 숫자가 겹치거나(二三百), 万·億으로 시작하거나(万一, 億万), 관용어면 그대로 둔다
    if run[0] in BIG or run in ("千万", "十万億") or not any(c in SMALL or c in BIG for c in run) or re.search("[一二三四五六七八九]{2}", run):
        return run
    total = section = digit = 0
    for c in run:
        if c in DIGITS:
            digit = DIGITS[c]
        elif c in SMALL:
            section += (digit or 1) * SMALL[c]
            digit = 0
        else:
            total += (section + digit or 1) * BIG[c]
            section = digit = 0
    n = total + section + digit
    return f"{n:,}" if n >= 10000 else str(n)


def kanji_to_digits(text):
    return NUMERAL.sub(_number, text)


def failed_translation(source, korean):
    refused = re.search(r"번역(할|해 ?드릴|해 ?줄) ?수가? ?없", korean) and "訳" not in source
    if not korean or refused or re.search("[ぁ-ゖァ-ヺ一-龯]", korean):
        return True
    if len(korean) > 4 * len(source) + 40:
        return True
    return not re.search("[가-힣0-9]", korean) and bool(re.search("[ぁ-ゖァ-ヺ一-龯]", source))


def _write(path, text):
    part = path.with_name(path.name + ".part")
    part.write_text(text, encoding="utf-8")
    part.replace(path)  # 중간에 끊겨도 반쪽 파일이 "이미 있음"으로 건너뛰어지지 않게


def process(mp3, transcribe, translate, force=False, progress=lambda done, total: None):
    """자막 파일을 만들고, 번역에 실패한 자막 번호를 돌려준다."""
    ja, ko = mp3.with_suffix(".ja.srt"), mp3.with_suffix(".ko.srt")
    if ko.exists() and not force:  # 있는 한국어 자막과 어긋나는 일본어 자막을 새로 만들지 않는다
        return []
    if force or not ja.exists():
        _write(ja, transcribe(mp3))
    blocks = [b.split("\n") for b in re.split(r"\n\s*\n", ja.read_text(encoding="utf-8-sig").strip())]
    for i, block in enumerate(blocks):
        if len(block) < 2 or not block[0].strip().isdigit() or "-->" not in block[1]:
            raise RuntimeError(f"{ja.name}의 {i + 1}번째 블록이 SRT 형식이 아닙니다.")
    out, failed = [], []
    for i, (number, times, *lines) in enumerate(blocks):
        source = "".join(lines)
        text = kanji_to_digits(source)
        for attempt in range(2):
            korean = " ".join(translate(text, attempt).split())
            if not failed_translation(source, korean):
                korean = textwrap.fill(korean, 24)
                break
        else:
            korean = "(불명확) " + source
            failed.append(int(number))
        out.append(f"{number}\n{times}\n{korean}\n")
        progress(i + 1, len(blocks))
    _write(ko, "\n".join(out))
    return failed


def _program(name, fallback):
    found = shutil.which(name) or next(iter(glob.glob(os.path.expandvars(fallback))), None)
    if not found:
        raise RuntimeError(f"{name}을(를) 찾을 수 없습니다. 설치 방법은 AGENTS.md를 보세요.")
    return found


def _stamp(sec):
    ms = round(float(sec) * 1000)
    s, ms = divmod(ms, 1000)
    return f"{s // 3600:02}:{s % 3600 // 60:02}:{s % 60:02},{ms:03}"


def recognize(mp3):
    speech = _program("speech", r"%LOCALAPPDATA%\Programs\speech.cpp\current\speech.exe")
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "audio.wav"
        subprocess.run([_program("ffmpeg", ""), "-loglevel", "error", "-i", str(mp3), str(wav)], check=True)
        tsv = subprocess.run(
            [speech, "asr", "kanaria-v1.0", "--device", "cpu", "--vad", "silero-vad", "--timestamps", str(wav)],
            check=True, stdout=subprocess.PIPE, encoding="utf-8").stdout
    blocks = []
    for line in filter(str.strip, tsv.splitlines()):
        _, start, end, text = line.split("\t", 3)
        if not start or not end:
            raise RuntimeError(f"{len(blocks) + 1}번 구간에 타임스탬프가 없습니다.")
        blocks.append(f"{len(blocks) + 1}\n{_stamp(start)} --> {_stamp(end)}\n{textwrap.fill(text.strip(), 20)}\n")
    if not blocks:
        raise RuntimeError("인식된 음성이 없습니다.")
    return "\n".join(blocks)


# 시스템 프록시를 타면 자막이 PC 밖으로 나갈 수 있다 (ADR 0002, --local)
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


ASK = ("Translate the following text into Korean. Note that you should only output "
       "the translated result without any additional explanation:\n\n")


# 실측: 지시가 없으면 自民党의 党을 한자로 남기고 秋田市를 "가을시"로 옮겼다
GEMINI_RULES = ("Write the translation entirely in Hangul: leave no Chinese characters or kana. "
                "Render Japanese place, person and company names by their Japanese pronunciation, not their meaning.")


class GeminiTranslator:
    """기본 번역기. 자막 본문을 Google로 보낸다. 거부된 자막은 빈 문자열을 돌려줘 실패로 표시되게 한다."""

    def __init__(self, model):
        self.model = model

    def __enter__(self):
        return self

    def __exit__(self, *error):
        pass

    def __call__(self, text, attempt):
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY가 없습니다. 키를 설정하거나 --local을 쓰세요.")
        body = {"systemInstruction": {"parts": [{"text": GEMINI_RULES}]},
                "contents": [{"role": "user", "parts": [{"text": ASK + text}]}]}
        request = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
        for wait in (5, 15, 30, 60, 60, None):
            try:
                with urllib.request.urlopen(request, timeout=120) as response:
                    reply = json.load(response)
                break
            except urllib.error.HTTPError as error:
                if error.code not in (429, 500, 502, 503, 504) or wait is None:
                    # 응답 본문에는 자막이 섞일 수 있어 상태 코드만 알린다
                    hint = " (결제 또는 크레딧 확인 필요. --local로는 바로 번역할 수 있습니다)" if error.code == 402 else ""
                    raise RuntimeError(f"Gemini 요청 실패: HTTP {error.code}{hint}") from None
                print(f"  Gemini HTTP {error.code}, {wait}초 뒤 다시 시도", flush=True)
                time.sleep(wait)
        candidate = (reply.get("candidates") or [{}])[0]
        if candidate.get("finishReason") != "STOP":  # 거부(promptFeedback만 옴)나 잘린 응답
            return ""
        return "".join(part.get("text", "") for part in candidate.get("content", {}).get("parts", []))


class Translator:
    """llama-server를 처음 번역할 때 켜고, with 블록이 끝나면 끈다."""

    def __init__(self, model):
        self.model, self.server = model, None

    def __enter__(self):
        return self

    def __exit__(self, *error):
        if self.server:
            self.server.terminate()
            self.server.wait()

    def _start(self):
        if not Path(self.model).is_file():
            raise RuntimeError(f"번역 모델이 없습니다: {self.model}")
        exe = _program("llama-server", r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\ggml.llamacpp*\llama-server.exe")
        with socket.socket() as sock:  # 다른 서버에 말을 걸지 않도록 빈 포트를 고른다
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        log = Path(tempfile.gettempdir()) / "subtitle-llama-server.log"
        with open(log, "w") as out:
            self.server = subprocess.Popen(
                [exe, "-m", str(self.model), "--host", "127.0.0.1", "--port", str(port),
                 "-ngl", "99", "-c", "4096", "--jinja"], stdout=out, stderr=out)
        deadline = time.time() + 300
        while time.time() < deadline and self.server.poll() is None:
            try:
                LOCAL.open(self.url + "/health", timeout=5)
                return
            except OSError:
                time.sleep(1)
        raise RuntimeError(f"llama-server가 시작되지 않았습니다. 로그: {log}")

    def __call__(self, text, attempt):
        if not self.server:
            self._start()
        body = {"messages": [{"role": "user", "content": ASK + text}], "temperature": 0.7, "top_p": 0.6,
                "top_k": 20, "repeat_penalty": 1.05, "max_tokens": 512, "seed": 1 + attempt}
        request = urllib.request.Request(self.url + "/v1/chat/completions", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        try:
            with LOCAL.open(request, timeout=300) as response:
                return json.load(response)["choices"][0]["message"]["content"] or ""
        except urllib.error.HTTPError:  # 이 자막만의 문제(너무 긴 입력 등). 연결이 끊긴 오류는 그대로 올린다
            return ""


def _progress(done, total):
    if done % 20 == 0 or done == total:
        print(f"  번역 {done}/{total}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="MP3 → 일본어 SRT → 한국어 SRT (번역: Gemini, --local이면 로컬)")
    parser.add_argument("mp3", nargs="+", type=Path)
    parser.add_argument("--force", action="store_true", help="있는 SRT를 덮어쓴다")
    parser.add_argument("--local", action="store_true", help="자막을 밖으로 보내지 않고 로컬 모델로 번역한다")
    parser.add_argument("--model", default=os.environ.get("SUBTITLE_MODEL") or os.path.expandvars(
        r"%LOCALAPPDATA%\hy-mt2\Hy-MT2-7B-Q4_K_M.gguf"), help="--local의 GGUF 모델 (환경 변수 SUBTITLE_MODEL)")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        # 콘솔에는 그 인코딩(cp949)대로, 파이프(CLI 에이전트)에는 UTF-8로. 일본어 파일명이 있어도 죽지 않게
        stream.reconfigure(encoding=None if stream.isatty() else "utf-8", errors="replace")
    errors = 0
    translator = (Translator(args.model) if args.local
                  else GeminiTranslator(os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite"))
    print("번역: 로컬" if args.local else f"번역: Gemini ({translator.model}), 자막 본문이 Google로 전송됩니다")
    with translator as translate:
        for mp3 in args.mp3:
            print(mp3, flush=True)
            try:
                if not mp3.is_file():
                    raise RuntimeError("파일이 없습니다.")
                failed = process(mp3, recognize, translate, args.force, _progress)
            except (OSError, RuntimeError, ValueError, KeyError, subprocess.CalledProcessError) as error:
                errors += 1
                print(f"  실패: {error}", file=sys.stderr)
                continue
            print(f"  완료: {mp3.with_suffix('.ko.srt')}")
            if failed:
                print("  번역 실패한 자막 번호:", ", ".join(map(str, failed)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
