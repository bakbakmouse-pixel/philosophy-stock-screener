# outcome 레코드 (2단계 전용)

B 판정을 파일·커밋으로 고정한 **뒤에** 후속 4개 분기(또는 다음 연차공시) 실적을 여기에 넣는다.

- 파일명: `<SYMBOL>.json` (예: `HD.json`)
- 형식: `src/screen/outcome.py: outcome_template()` 참고
- 읽는 방법: `python -m screen.cli replay --with-outcomes --outcome-dir data/outcomes`
- **규칙**: 이 폴더의 내용은 어떤 스크리닝 판정에도 입력으로 쓰이지 않는다.
  파일을 지우거나 비워도 A·B 판정은 같다(테스트 ⑥).
- 1단계에서는 비어 있다(아직 후속 실적을 붙이지 않음).
