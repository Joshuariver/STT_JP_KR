# Kanaria v1.0 사용법: MP3 → 일본어 SRT (Windows)

Kanaria(`kanaria-v1.0`, [Parakeet-Inc/kanaria](https://huggingface.co/Parakeet-Inc/kanaria))는 일본어 전용 음성 인식 모델이다. [speech.cpp](https://github.com/nyosegawa/speech.cpp)로 GPU 없이 로컬에서 실행할 수 있다.

**처리 흐름:** MP3 → (FFmpeg) WAV → (Silero VAD + Kanaria) 시간 정보가 붙은 일본어 텍스트 → (Python) SRT

- speech.cpp는 **SRT를 직접 출력하지 못한다.** 변환 스크립트가 필요하다.
- speech.cpp는 **MP3를 직접 읽지 못한다.** WAV로 바꿔야 한다.

## 1. 준비

| 구성 요소 | 역할 | 필수 여부 |
| --- | --- | --- |
| speech.cpp + Kanaria v1.0 | 일본어 음성 인식 | 필수 |
| FFmpeg | MP3 → WAV | 필수 (WAV 입력만 쓰면 불필요) |
| Python 3 | SRT 생성 | 필수 (SRT가 필요할 때) |
| Silero VAD | 발화 구간 검출 | 권장 (speech.cpp의 `--vad` 옵션) |
| 번역 엔진 | 한국어 자막 | 선택 |

PowerShell에서 설치한다.

```powershell
irm https://raw.githubusercontent.com/nyosegawa/speech.cpp/main/install.ps1 | iex
winget install Gyan.FFmpeg
winget install Python.Python.3.12
```

설치 후 터미널을 새로 연다. 모델은 처음 실행할 때 자동으로 받는다.

## 2. 수동 실행

```powershell
ffmpeg -i meeting.mp3 meeting.wav
speech asr kanaria-v1.0 --device cpu --vad silero-vad --timestamps meeting.wav
```

출력은 세그먼트마다 한 줄이며 탭으로 구분된다. 시간은 원본 파일 기준의 초 단위다.

```text
파일 <TAB> 시작 <TAB> 끝 <TAB> 텍스트
```

## 3. SRT 자동 생성

`mp3_to_srt.py`로 저장한다.

```python
import subprocess, sys, tempfile, textwrap
from pathlib import Path

WIDTH = 20  # 자막 한 줄의 글자 수

def stamp(sec):
    ms = round(float(sec) * 1000)
    s, ms = divmod(ms, 1000)
    return f"{s // 3600:02}:{s % 3600 // 60:02}:{s % 60:02},{ms:03}"

def to_srt(tsv):
    blocks = []
    for line in tsv.splitlines():
        if not line.strip():
            continue
        _, start, end, text = line.split("\t", 3)
        if not start or not end:
            sys.exit("타임스탬프가 없습니다: " + text)
        body = textwrap.fill(text.strip(), WIDTH)
        blocks.append(f"{len(blocks) + 1}\n{stamp(start)} --> {stamp(end)}\n{body}\n")
    return "\n".join(blocks)

def main(src):
    src = Path(src)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "audio.wav"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(src), str(wav)], check=True)
        tsv = subprocess.run(
            ["speech", "asr", "kanaria-v1.0", "--device", "cpu", "--vad", "silero-vad", "--timestamps", str(wav)],
            check=True, stdout=subprocess.PIPE, encoding="utf-8",
        ).stdout
    out = src.with_suffix(".ja.srt")
    out.write_text(to_srt(tsv), encoding="utf-8")
    print(out)

if __name__ == "__main__":
    main(sys.argv[1])
```

실행:

```powershell
python mp3_to_srt.py meeting.mp3    # meeting.ja.srt 생성
```

M4A, MP4도 FFmpeg가 읽으므로 같은 방식으로 넣을 수 있다. UTF-8 SRT는 VLC, PotPlayer, Premiere Pro, DaVinci Resolve 등에서 쓸 수 있다.

### 실측 (2026-12-30, 이 PC, speech.cpp 0.20.3)

| 입력 | 장치 | 인식 시간 | RTFx |
| --- | --- | --- | --- |
| 3분 클립 | CPU | 2.4초 | 73.5 |
| 3분 클립 | Vulkan GPU | 9.9초 | 18.3 |
| 2시간 32분 전체 | Vulkan GPU | 249초 | 36.9 |

이 PC에서는 CPU가 더 빨라서 `--device cpu`를 지정했다. 빠른 GPU가 있으면 빼고 비교해 본다.

## 4. 자막 조정

- **한 줄 길이:** 스크립트의 `WIDTH`. 글자 수로만 자르므로 단어 중간에서 끊길 수 있다.
- **자막 구간:** `--max-speech-duration-s`(기본 10초), `--min-silence-duration-ms`(기본 500), `--speech-pad-ms`(기본 300), `--threshold`(기본 0.5).
- **한계:** 긴 세그먼트는 세 줄 이상이 될 수 있다. 단어 단위의 정밀한 자막에는 별도의 정렬 처리가 필요하다.

## 5. 주요 옵션

| 옵션 | 기본값 | 설명 |
| --- | --- | --- |
| `--language` | `auto` | `ja` 또는 `auto` |
| `--timestamps` | 꺼짐 | 세그먼트 시간 출력. `。` `？` `！`에서 끊는다 |
| `--decoding` | `greedy` | `beam`은 조금 더 정확하고 더 느리다 |
| `--format` | `text` | `json`도 가능 |
| `--device` | `auto` (GPU가 있으면 GPU) | `cpu`, `gpu` 등 |
| `--threads` | 성능 코어 수 | CPU 스레드 수 |

VAD 없이 30초가 넘는 오디오를 넣으면 30초 이하 조각으로 나눠 인식하며, 경계의 단어가 중복되거나 빠질 수 있다.

## 6. 양자화 타입

기본은 Q8_0이다. 다른 타입은 `kanaria-v1.0:q4_k`처럼 지정한다.

| 타입 | 파일 | CER (greedy) | CER (beam) | 메모리 (M5) |
| --- | --- | --- | --- | --- |
| F16 | 0.53 GB | 6.19% | 6.19% | 0.64 GiB |
| **Q8_0** | 0.28 GB | 6.28% | 6.21% | 0.41 GiB |
| Q6_K | 0.23 GB | 6.24% | 6.20% | 0.35 GiB |
| Q5_K | 0.20 GB | 6.32% | 6.22% | 0.33 GiB |
| Q4_K | 0.17 GB | 6.55% | 6.35% | 0.30 GiB |

CER은 asr-ja-bench 기준이다.

## 7. 다른 사용 방식

```powershell
speech worker kanaria-v1.0    # stdin/stdout, JSON Lines
speech serve kanaria-v1.0     # POST /v1/audio/transcriptions (127.0.0.1, 인증 없음)
```

서버도 WAV만 받으며 `response_format=srt`, `vtt`는 거부한다. 시간 정보는 `verbose_json`으로 받는다.

## 8. 확장: 한국어 자막과 앱

- **한국어·한일 병기 SRT:** Kanaria는 번역을 하지 않는다. `.ja.srt`의 본문만 번역 엔진에 넘기고 번호와 시간은 그대로 둔다.
- **Windows 앱:** 파일 드래그 앤 드롭, 모델 선택(Kanaria / Whisper Turbo), 출력 선택(일본어 SRT·TXT, 한국어 SRT, 병기 SRT, JSON) 구성이 가능하다. 엔진을 모듈로 분리하면 교체가 쉽다.
- **모델 선택:** 자막 도구가 이미 갖춰진 Whisper Turbo가 구현은 더 편하다. Kanaria의 장점은 작은 크기와 빠른 CPU 처리다.

## 출처

- [docs/models/kanaria.md](https://github.com/nyosegawa/speech.cpp/blob/main/docs/models/kanaria.md), [docs/cli.md](https://github.com/nyosegawa/speech.cpp/blob/main/docs/cli.md), [docs/server.md](https://github.com/nyosegawa/speech.cpp/blob/main/docs/server.md), [README.md](https://github.com/nyosegawa/speech.cpp/blob/main/README.md)
- 8절은 첨부 자료의 제안을 옮긴 것이며 검증하지 않았다.
