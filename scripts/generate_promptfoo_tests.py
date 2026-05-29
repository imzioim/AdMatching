"""evaluation/test_cases.py의 TestCase들을 promptfoo tests YAML로 변환한다.

생성 결과: promptfoo/tests/test_cases.yaml

LLM-as-judge assertion은 promptfoo/promptfooconfig.yaml의 defaultTest에서 일괄 적용되므로
이 파일은 케이스별 ``description`` + ``vars``만 포함한다.
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import yaml  # noqa: E402  PyYAML은 streamlit 의존으로 이미 설치되어 있음

from evaluation.test_cases import TEST_CASES, TEST_SET  # noqa: E402

OUTPUT_PATH = PROJECT_ROOT / "promptfoo" / "tests" / "test_cases.yaml"


def main() -> int:
    cases = []
    for tc in [*TEST_CASES, *TEST_SET]:
        cases.append(
            {
                "description": f"#{tc.id} {tc.name}",
                "vars": {
                    "ad_concept": tc.ad_concept,
                    "ad_item": tc.ad_item,
                    "advertiser": tc.advertiser,
                },
            }
        )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    header = (
        "# Auto-generated from evaluation/test_cases.py — DO NOT EDIT BY HAND.\n"
        "# Regenerate: uv run python scripts/generate_promptfoo_tests.py\n"
        f"# Source: {len(cases)} cases (TEST_CASES + TEST_SET)\n"
    )
    body = yaml.safe_dump(cases, allow_unicode=True, sort_keys=False)
    OUTPUT_PATH.write_text(header + body, encoding="utf-8")

    print(f"[generate] wrote {len(cases)} test cases → {OUTPUT_PATH.relative_to(PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
