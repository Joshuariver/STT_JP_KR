# STT_JP_KR

일본어 MP3를 넣으면 **일본어 SRT**와 **한국어 SRT**를 만든다.

```text
MP3 → (FFmpeg) WAV → (Silero VAD + Kanaria) 일본어 SRT → (Gemini 또는 로컬 LLM) 한국어 SRT
```

- 음성 인식은 항상 로컬에서 한다 ([Kanaria](https://huggingface.co/Parakeet-Inc/kanaria), [speech.cpp](https://github.com/nyosegawa/speech.cpp)).
- 번역은 기본이 Gemini API이고, `--local`이면 로컬 모델([Hy-MT2 7B](https://huggingface.co/tencent/Hy-MT2-7B-GGUF))을 쓴다.
- 결과는 **검수용 초벌 자막**이다. 고유명사 오류와 오역이 있을 수 있다.

## 설치 (Windows)

Python 3이 필요하다. PowerShell에서 실행한다.

```powershell
winget install Gyan.FFmpeg
irm https://raw.githubusercontent.com/nyosegawa/speech.cpp/main/install.ps1 | iex
git clone https://github.com/Joshuariver/STT_JP_KR.git
cd STT_JP_KR
```

설치 후 터미널을 새로 연다. 음성 인식 모델은 처음 실행할 때 자동으로 받는다. Python 패키지는 따로 설치하지 않는다.

### Gemini 번역 (기본)

```powershell
powershell -ExecutionPolicy Bypass -File .\set_gemini_key.ps1
```

키를 입력하면 사용자 환경 변수 `GEMINI_API_KEY`에 저장한다. 저장 후 터미널을 새로 연다. 모델은 `gemini-4-neon`이며 `GEMINI_MODEL`로 바꿀 수 있다.

### 로컬 번역 (`--local`을 쓸 때만)

```powershell
winget install ggml.llamacpp
mkdir "$env:LOCALAPPDATA\hy-mt2"
curl.exe -L -o "$env:LOCALAPPDATA\hy-mt2\Hy-MT2-7B-Q4_K_M.gguf" https://huggingface.co/tencent/Hy-MT2-7B-GGUF/resolve/main/Hy-MT2-7B-Q4_K_M.gguf
```

모델은 약 4.6GB다. 다른 GGUF 모델은 `--model` 또는 `SUBTITLE_MODEL`로 지정한다.

## 사용법

```powershell
python subtitle.py 파일.mp3                  # 파일.ja.srt, 파일.ko.srt 생성
python subtitle.py 하나.mp3 둘.mp3           # 여러 파일을 순서대로
python subtitle.py --local 파일.mp3          # 자막을 밖으로 보내지 않고 번역
python subtitle.py --force 파일.mp3          # 있는 SRT를 덮어쓰기
```

- `ko.srt`가 있으면 그 파일은 건너뛴다. `ja.srt`만 있으면 번역만 한다.
- `ja.srt`를 고친 뒤 다시 번역하려면 `ko.srt`를 지우고 실행한다. `--force`는 손으로 고친 내용도 덮어쓴다.
- 번역에 실패한 자막은 `(불명확)`과 일본어 원문을 남기고, 끝에 번호를 출력한다.
- 번역 도중 오류로 멈추면 `ko.srt`는 저장되지 않는다.

## 웹 화면

```powershell
python app.py
```

브라우저에서 `http://127.0.0.1:8765`가 열린다. MP3를 올리고 로컬 번역, 덮어쓰기를 고른 뒤 SRT를 내려받는다. 올린 파일과 결과는 `web_output/`에 남으며 자동으로 지우지 않는다. 이 PC에서만 접속할 수 있다.

## 개인정보

- 기본 실행은 **일본어 자막 본문을 Google로 보낸다.** `gemini-4-neon`은 유료 전용이다. 무료 등급이 있는 모델로 바꾸면, 무료 등급에서 보낸 내용은 Google 제품 개선에 쓰인다.
- 성인물, 회의 녹음처럼 밖으로 보낼 수 없는 파일은 `--local`을 쓴다.

## 측정값

Intel Core Ultra 5 125H, RAM 16GB, Intel Arc 내장 GPU에서 뉴스 음성으로 측정했다.

| 항목 | 결과 |
| --- | --- |
| 3분 38초 뉴스, 인식 + Gemini 번역 (`gemini-4-neon`) | 약 250초 |
| 같은 파일, `gemini-3.5-flash-lite` | 약 22초 |
| 로컬 번역(GPU) | 자막당 약 5.5초 |

## 개발

```powershell
python -m unittest -q test_subtitle
```

| 경로 | 내용 |
| --- | --- |
| `subtitle.py` | 프로그램 |
| `app.py`, `app.html` | 웹 화면 |
| `AGENTS.md` | 코딩 에이전트(Claude Code, Codex, Antigravity)용 안내 |
| `GLOSSARY.md`, `docs/adr/` | 용어와 결정 기록 |
| `Kanaria_사용법.md` | Kanaria 사용법 |
