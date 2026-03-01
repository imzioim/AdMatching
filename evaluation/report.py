"""
리포트 생성 모듈: 전체 평가 결과를 읽기 쉬운 텍스트 리포트로 출력하고 파일로 저장합니다.
"""
from datetime import datetime
from pathlib import Path


def generate_report(all_results: list[dict]) -> str:
    """전체 평가 결과 → 리포트 문자열 생성"""
    lines = []
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines += [
        "=" * 80,
        "  AI 인플루언서 매칭 에이전트 — 평가 리포트",
        f"  생성일시: {now}",
        "=" * 80,
    ]

    for r in all_results:
        tc       = r["test_case"]
        evidence = r["evidence_pack"]
        mets     = r["metrics"]
        overall  = r["overall"]

        lines += [
            "",
            f"┌{'─'*58}┐",
            f"│ [TC{tc.id}] {tc.name:<52}│",
            f"└{'─'*58}┘",
            f"  광고 컨셉  : {tc.ad_concept}",
            f"  광고 아이템: {tc.ad_item}",
            f"  광고주     : {tc.advertiser}",
        ]

        # ── 추천 인플루언서 ──────────────────────────────────────────────
        names = evidence.get("recommended_names", [])
        lines.append(f"\n  ▶ 에이전트 추천 인플루언서 ({len(names)}명)")
        for i, name in enumerate(names, 1):
            lines.append(f"     {i}. {name}")
        if not names:
            lines.append("     (파싱 실패 — 에이전트 응답을 확인하세요)")

        lines.append("")

        # ── [1] Evidence Coverage ────────────────────────────────────────
        ec = mets["evidence_coverage"]
        pass_str = "✅ PASS" if ec["passed"] else "❌ FAIL"
        lines += [
            f"  [1] Evidence Coverage  →  {ec['overall_score']}%  {pass_str}  (임계값 {ec['threshold']}%)",
        ]
        for p in ec["per_influencer"]:
            if not p["found_in_db"]:
                lines.append(f"      ✗ {p['name']}  DB 미존재 (0%)")
                continue
            chk = p["checks"]
            flags = "  ".join(
                f"{'✓' if v else '✗'}{k.replace('has_','').replace('_fit','fit')}"
                for k, v in chk.items()
            )
            lines.append(f"      • {p['name']:<20}  {p['coverage_score']:5.1f}%  [{flags}]")

        # ── [2] Semantic Relevance ───────────────────────────────────────
        sr = mets["semantic_relevance"]
        pass_str = "✅ PASS" if sr["passed"] else "❌ FAIL"
        lines += [
            "",
            f"  [2] Semantic Relevance  →  평균 {sr['average_score']:.3f}  {pass_str}  (임계값 {sr['threshold']})",
        ]
        for p in sr["per_influencer"]:
            kws = ", ".join(p["matched_keywords"][:5]) if p["matched_keywords"] else "없음"
            lines.append(
                f"      • {p['name']:<20}  유사도 {p['similarity_score']:.3f}"
                f"  매칭 키워드: [{kws}]"
            )

        # ── [3] Groundedness ─────────────────────────────────────────────
        gr = mets["groundedness"]
        pass_str = "✅ PASS" if gr["passed"] else "❌ FAIL"
        lines += [
            "",
            f"  [3] Groundedness  →  {gr['overall_score']}%  {pass_str}  (임계값 {gr['threshold']}%)",
        ]
        for p in gr["per_influencer"]:
            chk = p["checks"]
            flags = "  ".join(
                f"{'✓' if v else '✗'}{k}" for k, v in chk.items()
            )
            lines.append(
                f"      • {p['name']:<20}  {p['groundedness_score']:5.1f}%  [{flags}]"
            )

        # ── [4] Competitor Check ─────────────────────────────────────────
        cc = mets["competitor_check"]
        pass_str = "✅ PASS" if cc["passed"] else "❌ FAIL"
        lines += [
            "",
            f"  [4] Competitor Check  →  {pass_str}  ({cc['summary']})",
        ]
        risk_icon = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}
        for p in cc["per_influencer"]:
            icon = risk_icon.get(p["risk_level"], "⚪")
            lines.append(f"      {icon} {p['name']:<20}  리스크: {p['risk_level']}")
            for ca in p["competitor_ads"]:
                lines.append(
                    f"          └ 경쟁사 광고: {ca['brand']} / {ca['product']}"
                    f" (좋아요 {ca['likes']})"
                )
            for sa in p["same_category_ads"][:2]:   # 최대 2개만 표시
                lines.append(
                    f"          └ 동일 카테고리: {sa['advertiser']} / {sa['product']}"
                    f" ({sa['product_category']})"
                )

        # ── 종합 결과 ────────────────────────────────────────────────────
        lines += [
            "",
            f"  {'━'*54}",
            f"  종합 결과:  {overall['passed_count']}/{overall['total_count']} 통과"
            f"  →  {overall['overall_percentage']}%  [Grade {overall['grade']}]  {overall['verdict']}",
            f"  {'━'*54}",
        ]
        for d in overall["detail"]:
            icon = "✅" if d["passed"] else "❌"
            lines.append(f"    {icon}  {d['metric']}")

    # ── 전체 요약 ────────────────────────────────────────────────────────────
    lines += [
        "",
        "=" * 80,
        "  전체 테스트 케이스 요약",
        "=" * 80,
        f"  {'번호':<4}  {'테스트 케이스':<28}  {'통과율':>8}  {'등급':>6}  {'평가':>6}",
        f"  {'─'*4}  {'─'*28}  {'─'*8}  {'─'*6}  {'─'*6}",
    ]
    for r in all_results:
        tc = r["test_case"]
        ov = r["overall"]
        lines.append(
            f"  TC{tc.id:<3}  {tc.name:<28}  {ov['overall_percentage']:>7.1f}%"
            f"  {ov['grade']:>6}  {ov['verdict']:>6}"
        )

    # 전체 평균
    avg_pct = sum(r["overall"]["overall_percentage"] for r in all_results) / len(all_results)
    lines += [
        f"  {'─'*4}  {'─'*28}  {'─'*8}  {'─'*6}  {'─'*6}",
        f"  {'평균':<32}  {avg_pct:>7.1f}%",
        "=" * 80,
    ]

    return "\n".join(lines)


def save_report(report_str: str) -> Path:
    """리포트를 evaluation/reports/ 폴더에 저장"""
    reports_dir = Path(__file__).parent / "reports"
    reports_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = reports_dir / f"eval_report_{timestamp}.txt"
    path.write_text(report_str, encoding="utf-8")
    print(f"\n  📄 리포트 저장됨: {path}")
    return path
