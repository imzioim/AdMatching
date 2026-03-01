"""
Step 2: Evidence Pack 수집

step1 결과를 읽어 각 추천 인플루언서의 실제 DB·CSV 데이터를 수집합니다.

실행:
    uv run python evaluation/step2_collect_evidence.py
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from infrastructure.container import Container
from evaluation.test_cases import TEST_CASES
from evaluation.evidence_collector import collect_evidence

OUTPUT_DIR = Path(__file__).parent / "outputs"


def run_step2():
    step1_path = OUTPUT_DIR / "step1_results.json"
    if not step1_path.exists():
        print("❌ step1_results.json 없음. 먼저 step1을 실행하세요.")
        return

    with open(step1_path, encoding="utf-8") as f:
        step1_data = json.load(f)

    container = Container.get_instance()
    repo = container.influencer_repository()
    tc_map = {tc.id: tc for tc in TEST_CASES}

    all_evidence = []

    for item in step1_data:
        tc = tc_map[item["tc_id"]]

        # runner 형식으로 재조립
        from application.services.agent_service import AgentOutput
        agent_out = AgentOutput(
            final_answer=item["final_answer"],
            intermediate_steps=item["intermediate_steps"],
            success=item["success"],
            error=item["error"],
        )
        run_result = {"test_case": tc, "agent_output": agent_out}

        evidence_pack = collect_evidence(run_result, repo)

        print(f"\n[TC{tc.id}] {tc.name}")
        print(f"  추천 이름 : {evidence_pack['recommended_names']}")
        for ev in evidence_pack["evidences"]:
            db_ok = "✅ DB 있음" if ev["found_in_db"] else "❌ DB 없음"
            csv_n = len(ev["csv_records"])
            cats  = ev["db_data"]["categories"] if ev["db_data"] else []
            followers = ev["db_data"]["total_followers"] if ev["db_data"] else 0
            print(f"  • {ev['name']:<20}  {db_ok}  CSV 이력 {csv_n}건  카테고리 {cats}  팔로워 {followers:,}")

        # 직렬화 (platform_dict 키 문자열 변환)
        serializable = {
            "tc_id": tc.id,
            "tc_name": tc.name,
            "recommended_names": evidence_pack["recommended_names"],
            "final_answer": evidence_pack["final_answer"],
            "evidences": [
                {
                    "name": ev["name"],
                    "found_in_db": ev["found_in_db"],
                    "db_data": ev["db_data"],
                    "csv_records": ev["csv_records"],
                }
                for ev in evidence_pack["evidences"]
            ],
        }
        all_evidence.append(serializable)

    out_path = OUTPUT_DIR / "step2_evidence.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_evidence, f, ensure_ascii=False, indent=2)
    print(f"\n💾 결과 저장: {out_path}")
    print("다음 단계: uv run python evaluation/step3_metrics.py")


if __name__ == "__main__":
    run_step2()
