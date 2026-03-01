"""
Step 3: 메트릭 계산

step2 evidence를 읽어 4개 메트릭을 계산하고 결과를 출력합니다.

실행:
    uv run python evaluation/step3_metrics.py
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

OUTPUT_DIR = Path(__file__).parent / "outputs"


def run_step3():
    step2_path = OUTPUT_DIR / "step2_evidence.json"
    if not step2_path.exists():
        print("❌ step2_evidence.json 없음. 먼저 step2를 실행하세요.")
        return

    with open(step2_path, encoding="utf-8") as f:
        step2_data = json.load(f)

    tc_map = {tc.id: tc for tc in TEST_CASES}
    all_metrics = []

    for item in step2_data:
        tc = tc_map[item["tc_id"]]

        # evidence_pack 재조립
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

        print(f"\n{'='*60}")
        print(f"[TC{tc.id}] {tc.name}")
        print(f"{'='*60}")

        # Evidence Coverage
        ec_pass = "✅ PASS" if ec["passed"] else "❌ FAIL"
        print(f"\n  [1] Evidence Coverage   {ec['overall_score']:5.1f}%  {ec_pass}  (기준 {ec['threshold']}%)")
        for p in ec["per_influencer"]:
            if not p["found_in_db"]:
                print(f"      ✗ {p['name']}  DB 없음")
                continue
            flags = "  ".join(f"{'✓' if v else '✗'}{k}" for k, v in p["checks"].items())
            print(f"      • {p['name']:<18} {p['coverage_score']:5.1f}%  {flags}")

        # Semantic Relevance
        sr_pass = "✅ PASS" if sr["passed"] else "❌ FAIL"
        print(f"\n  [2] Semantic Relevance  {sr['average_score']:.3f}   {sr_pass}  (기준 {sr['threshold']})")
        for p in sr["per_influencer"]:
            kws = ", ".join(p["matched_keywords"][:4]) or "없음"
            print(f"      • {p['name']:<18} {p['similarity_score']:.3f}  키워드: [{kws}]")

        # Groundedness
        gr_pass = "✅ PASS" if gr["passed"] else "❌ FAIL"
        print(f"\n  [3] Groundedness        {gr['overall_score']:5.1f}%  {gr_pass}  (기준 {gr['threshold']}%)")
        for p in gr["per_influencer"]:
            flags = "  ".join(f"{'✓' if v else '✗'}{k}" for k, v in p["checks"].items())
            print(f"      • {p['name']:<18} {p['groundedness_score']:5.1f}%  {flags}")

        # Competitor Check
        cc_pass = "✅ PASS" if cc["passed"] else "❌ FAIL"
        print(f"\n  [4] Competitor Check    {cc_pass}  ({cc['summary']})")
        risk_icon = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}
        for p in cc["per_influencer"]:
            icon = risk_icon.get(p["risk_level"], "⚪")
            print(f"      {icon} {p['name']:<18}  {p['risk_level']}")
            for ca in p["competitor_ads"]:
                print(f"          └ {ca['brand']} / {ca['product']} (좋아요 {ca['likes']})")

        # Overall
        print(f"\n  {'─'*50}")
        print(f"  종합: {overall['passed_count']}/{overall['total_count']} 통과  →  {overall['overall_percentage']}%  [{overall['grade']}] {overall['verdict']}")

        # 직렬화용 딕셔너리
        all_metrics.append({
            "tc_id":    tc.id,
            "tc_name":  tc.name,
            "evidence_coverage":  {k: v for k, v in ec.items() if k != "per_influencer"},
            "semantic_relevance": {k: v for k, v in sr.items() if k != "per_influencer"},
            "groundedness":       {k: v for k, v in gr.items() if k != "per_influencer"},
            "competitor_check":   {k: v for k, v in cc.items() if k != "per_influencer"},
            "overall":            overall,
        })

    out_path = OUTPUT_DIR / "step3_metrics.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_metrics, f, ensure_ascii=False, indent=2)
    print(f"\n\n💾 결과 저장: {out_path}")
    print("다음 단계: uv run python evaluation/step4_report.py")


if __name__ == "__main__":
    run_step3()
