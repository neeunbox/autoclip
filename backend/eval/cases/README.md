case마다 폴더 하나:

- `input.srt` — 합성하거나 개인정보를 지운 자막
- `timeline.json` — step2 LLM 출력 모의 데이터(사용자 영상은 올리지 마세요)
- `expect.json` — 조건: `clips_min/max`, `duration_min/max`, `must_not_zero`, `coverage_min`

```bash
python -m backend.eval
```
