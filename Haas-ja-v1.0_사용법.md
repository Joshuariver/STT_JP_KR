# Haas-ja-v1.0 사용법

출처: <https://huggingface.co/third-intelligence/Haas-ja-v1.0> (2026-12-29 확인, 리비전 `7287c52`)

> 이 문서는 모델 카드를 정리한 것이며, 코드를 직접 실행해 확인하지는 않았습니다.

## 개요

- **일본어 음성 인식(STT/ASR) 모델**입니다. 음성을 텍스트로 바꾸며, TTS(음성 합성) 모델이 아닙니다.
- NVIDIA Parakeet-TDT 구조(FastConformer 인코더 + TDT 디코더)이며, 예측 네트워크는 LSTM 대신 Kimi Delta Attention(KDA)을 씁니다.
- 파라미터 615.8M, 입력은 16 kHz 모노 오디오, 라이선스는 Apache 2.0입니다.

## 요구 사항

- Linux + NVIDIA GPU
- Python 3.11 이상
- NeMo 2.7

**CPU와 macOS는 지원하지 않습니다** (`flash-linear-attention` 커널에 Triton과 CUDA가 필요).
Windows 지원 여부는 모델 카드에 없습니다. 요구 사항이 Linux이므로 WSL2 + NVIDIA GPU를 시도해 볼 수 있지만 검증되지 않았습니다.

## 설치

### A. 저장소에서 바로 실행 (테스트된 의존성 버전, [uv](https://docs.astral.sh/uv/) 필요)

```bash
git clone https://github.com/third-intelligence/Haas-ASR.git
cd Haas-ASR
uv sync
uv run python examples/quickstart.py --model third-intelligence/Haas-ja-v1.0 example.wav
```

### B. 내 프로젝트에 설치

```bash
pip install "haas-asr @ git+https://github.com/third-intelligence/Haas-ASR.git"
```

## 기본 사용

```python
import haas_asr

model = haas_asr.load_model("third-intelligence/Haas-ja-v1.0")
audio = haas_asr.load_audio("example.wav")
output = model.transcribe([audio])
print(output[0].text)
```

- `load_model`: 일반 NeMo `ASRModel`을 반환하며, GPU에서 bfloat16으로 실행합니다.
- `load_audio`: WAV, FLAC, MP3, OGG를 읽고 스테레오는 모노로 평균한 뒤 16 kHz로 리샘플링합니다.

## 긴 음성 (30초 초과)

음량 기준으로 조용한 지점에서 잘라 배치로 인식합니다.

```python
audio = haas_asr.load_audio("example.flac")
text = haas_asr.transcribe_longform(model, audio, batch_size=64)
```

## 사용자 사전 (고유명사·전문 용어)

`{"원하는 표기": ["읽는 법", ...]}` 형태로 지정합니다.

```python
vocabulary = haas_asr.Vocabulary(
    {"Haas": ["ハース"], "Third Intelligence": ["サードインテリジェンス"]}
)
texts = haas_asr.transcribe(model, [audio], vocabulary=vocabulary)  # 짧은 클립
text = haas_asr.transcribe_longform(model, audio, vocabulary=vocabulary)  # 긴 음성
```

- "읽는 법"은 Haas가 그 단어를 받아쓸 법한 형태(보통 가나)입니다. 여러 개를 넣을 수 있고, 이미 원하는 표기대로 쓴다면 비워 둡니다.
- 디코딩 중 읽는 법을 부스팅(NeMo GPU phrase boosting)하고, 발견되면 원하는 표기로 바꿉니다.
- 오인식을 줄이기 위해 음성이 없는 구간은 부스팅하지 않으며, 사전 없이도 함께 디코딩해 등록 단어 전체가 포함된 변경만 채택합니다.
- 처리 시간은 약 1.3배가 됩니다.
- 자세한 내용: <https://github.com/third-intelligence/Haas-ASR#custom-vocabulary>

## 화자 구분

NVIDIA [Nemotron-3-Diarization](https://huggingface.co/nvidia/Nemotron-3-Diarization)(OpenMDW-1.1 라이선스)과 결합하면 화자 라벨이 붙은 전사가 가능합니다.
예제 코드: <https://github.com/third-intelligence/Haas-ASR#speaker-labels-with-nemotron-3-diarization>

## 제한 사항

- **스트리밍**: 오프라인 전사용으로 학습되었습니다. 현재 구절을 반복 전사해 실시간 자막을 만들 수는 있지만(저장소 데모), 저지연 스트리밍에는 추가 튜닝이 필요할 수 있습니다.
- **비언어 정보**: 화자, 감정 등은 인식하지 않습니다.
- **출력 형식**: 필러 포함 여부 같은 스타일은 제어할 수 없습니다. 필러는 생략하는 경향이 있고, 한자·가나·숫자 선택은 학습 데이터를 따릅니다. 사용자 사전으로는 개별 단어의 표기만 고정할 수 있습니다.

## 성능 (모델 카드 발표값)

| 항목 | 값 |
|---|---|
| CER strict (asr-ja-bench v1.1, 가중 평균) | 6.12% (평가한 공개 모델 중 최고) |
| 속도 RTFx (H200, 배치 512) | 3,236 (Parakeet 3,407) |
| 추정 비용 | 음성 1시간당 약 $0.003–0.004 (GPU 상시 가동 가정, 운영비 제외) |

## 링크

- 코드: <https://github.com/third-intelligence/Haas-ASR>
- 데모: <https://third-intelligence-haas-ja-v1-5.hf.space/longform>
- 블로그: <https://third-intelligence.com/ja/posts/haas-ja-v1-release>
- 벤치마크: <https://huggingface.co/datasets/third-intelligence/asr-ja-bench>
