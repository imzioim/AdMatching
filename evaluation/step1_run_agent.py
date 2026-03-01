"""
Step 1: 에이전트 실행 및 추천 결과 확인

- 3개 테스트 케이스를 순서대로 에이전트에 투입합니다.
- 각 케이스마다 추천 인플루언서 이름을 파싱하여 출력합니다.
- 결과는 evaluation/outputs/step1_results.json 에 저장됩니다.

실행:
    uv run python evaluation/step1_run_agent.py
    uv run python evaluation/step1_run_agent.py --tc 1    # 특정 케이스만 실행
"""
import sys
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from infrastructure.container import Container
from evaluation.test_cases import TEST_CASES
from evaluation.runner import run_test_case
from evaluation.evidence_collector import parse_recommended_names


OUTPUT_DIR = Path(__file__).parent / "outputs"


def run_step1(tc_ids: list[int] | None = None):
    OUTPUT_DIR.mkdir(exist_ok=True)

    container = Container.get_instance()
    repo = container.influencer_repository()
    print(f"\nDB 인플루언서 수: {repo.count()}명\n")

    targets = [tc for tc in TEST_CASES if tc_ids is None or tc.id in tc_ids]
    all_outputs = []

    for tc in targets:
        # ── 에이전트 실행 ──────────────────────────────────────────────
        run_result = run_test_case(tc, container)
        agent_out  = run_result["agent_output"]

        # ── 추천 이름 파싱 ─────────────────────────────────────────────
        names = parse_recommended_names(agent_out.final_answer) if agent_out.success else []

        # ── 출력 ───────────────────────────────────────────────────────
        print(f"\n{'─'*60}")
        print(f"[TC{tc.id}] {tc.name}")
        print(f"{'─'*60}")

        if not agent_out.success:
            print(f"  ❌ 에이전트 오류: {agent_out.error}")
        else:
            print(f"  ✅ 성공  (도구 호출 {len(agent_out.intermediate_steps)}회)\n")

            # 도구 호출 흐름
            print("  [도구 호출 흐름]")
            for i, step in enumerate(agent_out.intermediate_steps, 1):
                args_preview = str(step.get("tool_input", {}))[:80]
                print(f"    {i}. {step['tool']}  →  {args_preview}")

            # 추천 결과
            print(f"\n  [파싱된 추천 인플루언서]")
            if names:
                for i, name in enumerate(names, 1):
                    print(f"    {i}. {name}")
            else:
                print("    ⚠️  이름 파싱 실패 — 원본 응답 확인:")
                print()
                for line in agent_out.final_answer.split("\n")[:30]:
                    print(f"    {line}")

        # ── 저장용 직렬화 ──────────────────────────────────────────────
        all_outputs.append({
            "tc_id":              tc.id,
            "tc_name":            tc.name,
            "success":            agent_out.success,
            "error":              agent_out.error,
            "final_answer":       agent_out.final_answer,
            "recommended_names":  names,
            "intermediate_steps": agent_out.intermediate_steps,
        })

    # JSON 저장
    out_path = OUTPUT_DIR / "step1_results.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_outputs, f, ensure_ascii=False, indent=2)
    print(f"\n\n💾 결과 저장: {out_path}")
    print("─" * 60)
    print("다음 단계: uv run python evaluation/step2_collect_evidence.py")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tc", type=int, nargs="+", help="실행할 테스트 케이스 번호 (예: --tc 1 2)")
    args = parser.parse_args()
    run_step1(tc_ids=args.tc)
