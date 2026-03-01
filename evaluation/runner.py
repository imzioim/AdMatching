"""
에이전트 실행 모듈: 각 테스트 케이스를 AgentService에 투입하고 결과를 반환합니다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from application.services.agent_service import AgentInput, AgentOutput
from evaluation.test_cases import TestCase


def run_test_case(test_case: TestCase, container) -> dict:
    """단일 테스트 케이스 실행"""
    print(f"\n{'='*60}")
    print(f"[TC{test_case.id}] {test_case.name}")
    print(f"{'='*60}")
    print(f"  광고 컨셉  : {test_case.ad_concept}")
    print(f"  광고 아이템: {test_case.ad_item}")
    print(f"  광고주     : {test_case.advertiser}")
    print(f"  에이전트 실행 중...")

    agent_input = AgentInput(
        ad_concept=test_case.ad_concept,
        ad_item=test_case.ad_item,
        advertiser=test_case.advertiser,
    )

    agent_service = container.agent_service()
    result: AgentOutput = agent_service.run_matching(agent_input)

    if result.success:
        print(f"  ✅ 에이전트 완료 (단계 수: {len(result.intermediate_steps)})")
    else:
        print(f"  ❌ 에이전트 실패: {result.error}")

    return {
        "test_case": test_case,
        "agent_output": result,
    }


def run_all_test_cases(container) -> list[dict]:
    """전체 테스트 케이스 실행"""
    from evaluation.test_cases import TEST_CASES

    results = []
    for tc in TEST_CASES:
        result = run_test_case(tc, container)
        results.append(result)
    return results
