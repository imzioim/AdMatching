"""
AI 인플루언서 매칭 에이전트 평가 실행 스크립트

사용법:
    uv run python evaluation/run_evaluation.py

흐름:
  1. 3개 테스트 케이스 순차 실행 (runner)
  2. Evidence Pack 수집 (evidence_collector)
  3. 4개 메트릭 계산 (metrics)
  4. 최종 리포트 생성 + 저장 (report)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from infrastructure.container import Container
from evaluation.test_cases import TEST_CASES
from evaluation.runner import run_test_case
from evaluation.evidence_collector import collect_evidence
from evaluation.metrics import (
    calculate_evidence_coverage,
    calculate_semantic_relevance,
    calculate_groundedness,
    calculate_competitor_check,
    calculate_overall_score,
)
from evaluation.report import generate_report, save_report


def run_evaluation():
    print("\n" + "=" * 60)
    print("  AI 인플루언서 매칭 에이전트 — 평가 시작")
    print("=" * 60)
    print(f"  총 테스트 케이스: {len(TEST_CASES)}개\n")

    container = Container.get_instance()
    repo = container.influencer_repository()

    # DB 확인
    count = repo.count()
    print(f"  DB 인플루언서 수: {count}명")
    if count == 0:
        print("  ❌ DB가 비어 있습니다. 먼저 데이터를 임포트하세요.")
        print("     uv run python scripts/import_notion_data_sqlite.py")
        return

    all_results = []

    for tc in TEST_CASES:
        # ── Step 1: 에이전트 실행 ──────────────────────────────────────
        run_result = run_test_case(tc, container)

        # ── Step 2: Evidence 수집 ──────────────────────────────────────
        print(f"\n  [TC{tc.id}] Evidence 수집 중...")
        evidence_pack = collect_evidence(run_result, repo)
        found = sum(1 for ev in evidence_pack["evidences"] if ev["found_in_db"])
        total_rec = len(evidence_pack["recommended_names"])
        print(f"  → 추천 {total_rec}명 / DB 확인 {found}명")

        # ── Step 3: 메트릭 계산 ────────────────────────────────────────
        print(f"  [TC{tc.id}] 메트릭 계산 중...")
        ec = calculate_evidence_coverage(evidence_pack)
        sr = calculate_semantic_relevance(evidence_pack)
        gr = calculate_groundedness(evidence_pack)
        cc = calculate_competitor_check(evidence_pack)

        metrics = {
            "evidence_coverage":  ec,
            "semantic_relevance": sr,
            "groundedness":       gr,
            "competitor_check":   cc,
        }

        # ── Step 4: 종합 점수 ──────────────────────────────────────────
        overall = calculate_overall_score(list(metrics.values()))
        print(
            f"  [TC{tc.id}] 종합: {overall['passed_count']}/{overall['total_count']} 통과"
            f"  → {overall['overall_percentage']}% [{overall['grade']}] {overall['verdict']}"
        )

        all_results.append({
            "test_case":    tc,
            "run_result":   run_result,
            "evidence_pack": evidence_pack,
            "metrics":      metrics,
            "overall":      overall,
        })

    # ── Step 5: 리포트 생성 ────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("  리포트 생성 중...")
    print("=" * 60)

    report_str = generate_report(all_results)
    print(report_str)
    save_report(report_str)


if __name__ == "__main__":
    run_evaluation()
