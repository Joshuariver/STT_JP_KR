# AGENTS.md

## Project

An agent that takes an MP3, writes a Japanese SRT with Kanaria (speech.cpp), then translates it into a Korean SRT and saves both.
It must run under Claude Code, Codex CLI and Antigravity CLI, so do not depend on features only one of them has.
How to run Kanaria: `Kanaria_사용법.md`.
Spec: `.scratch/subtitle-agent/spec.md`.

## Run

```sh
python subtitle.py FILE.mp3 [FILE2.mp3 ...]   # writes FILE.ja.srt and FILE.ko.srt next to each MP3
python subtitle.py --force FILE.mp3           # overwrite existing SRT files (discards manual edits)
python -m unittest -q test_subtitle           # tests
```

An existing `.ja.srt` is reused and an existing `.ko.srt` is skipped. To retranslate after editing `.ja.srt`, delete `.ko.srt`.
Long files take up to an hour; run them in the background.

Needs (Windows): Python 3, FFmpeg, speech.cpp, llama.cpp (`winget install ggml.llamacpp`) and
`Hy-MT2-7B-Q4_K_M.gguf` from https://huggingface.co/tencent/Hy-MT2-7B-GGUF in `%LOCALAPPDATA%\hy-mt2\`
(or set `SUBTITLE_MODEL`). speech.cpp: see `Kanaria_사용법.md`.

## Subtitle contents stay local

Recognition and translation run locally (`docs/adr/0001-local-only-processing.md`).
Run the program; do not open or print `.srt` files unless the user asks, because reading them sends their contents to a cloud model.

## Agent skills

### Issue tracker

Issues and specs are local markdown files under `.scratch/<feature>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Default labels: needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
