"""
Step 4: 최종 리포트 생성

step2(evidence) + step3(metrics) 를 합쳐 최종 리포트를 생성합니다.

실행:
    uv run python evaluation/step4_report.py
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from evaluation.test_cases import TEST_CASES
from evaluation.metrics import (
    calculate_evidence_coverage,
    calculate_semantic_relevance,
    calculate_groundedness,
    calculate_competitor_check,
    calculate_overall_score,
)
from evaluation.report import generate_report, save_report

OUTPUT_DIR = Path(__file__).parent / "outputs"


def run_step4():
    step2_path = OUTPUT_DIR / "step2_evidence.json"
    if not step2_path.exists():
        print("❌ step2_evidence.json 없음. 먼저 step2를 실행하세요.")
        return

    with open(step2_path, encoding="utf-8") as f:
        step2_data = json.load(f)

    tc_map = {tc.id: tc for tc in TEST_CASES}
    all_results = []

    for item in step2_data:
        tc = tc_map[item["tc_id"]]
        evidence_pack = {
            "test_case":         tc,
            "recommended_names": item["recommended_names"],
            "final_answer":      item["final_answer"],
            "evidences":         item["evidences"],
        }

        ec = calculate_evidence_coverage(evidence_pack)
        sr = calculate_semantic_relevance(evidence_pack)
        gr = calculate_groundedness(evidence_pack)
        cc = calculate_competitor_check(evidence_pack)
        overall = calculate_overall_score([ec, sr, gr, cc])

        all_results.append({
            "test_case":     tc,
            "evidence_pack": evidence_pack,
            "metrics": {
                "evidence_coverage":  ec,
                "semantic_relevance": sr,
                "groundedness":       gr,
                "competitor_check":   cc,
            },
            "overall": overall,
        })

    report_str = generate_report(all_results)
    print(report_str)
    save_report(report_str)


if __name__ == "__main__":
    run_step4()
