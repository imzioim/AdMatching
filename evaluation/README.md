# evaluation/ — 레거시 평가 파이프라인 (Deprecated)

> **이 디렉토리는 단계적으로 폐기될 예정입니다.**
>
> 새 평가는 [`promptfoo/`](../promptfoo/)의 LLM-as-judge rubric 기반 파이프라인을 사용합니다.

## 현재 상태

- `test_cases.py` — **유지**. promptfoo가 [`scripts/generate_promptfoo_tests.py`](../scripts/generate_promptfoo_tests.py)를 통해 Single-Source-Of-Truth(SSOT)으로 활용합니다.
- `step1_run_agent.py` ~ `step4_report.py` — **레거시**. 신규 케이스/실험은 promptfoo로 옮기세요.
- `metrics.py`, `evidence_collector.py` — **레거시**. precision/recall/경쟁사 회피 지표는 후속 PR에서 promptfoo deterministic assertion으로 이식 예정.

자세한 사용법은 [`promptfoo/README.md`](../promptfoo/README.md)를 참고하세요.
