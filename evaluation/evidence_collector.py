"""
Evidence Collector: 에이전트 추천 결과에서 실제 인플루언서 데이터를 수집합니다.

수집 항목:
- 에이전트가 추천한 인플루언서 이름 파싱
- DB에서 실제 인플루언서 데이터 조회
- CSV에서 광고 이력 데이터 조회 (경쟁사 체크, 참여율 등)
"""
import re
import csv
from pathlib import Path

from evaluation.test_cases import TestCase


# ── 1. 에이전트 응답 파싱 ──────────────────────────────────────────────────────

def parse_recommended_names(final_answer: str) -> list[str]:
    """에이전트 최종 응답에서 추천 인플루언서 이름 추출"""
    names = []

    # 다양한 출력 형식 지원
    patterns = [
        # "**이름**: 홍서연" 형식 (줄 시작에 - 또는 숫자가 있는 경우 포함)
        r'\*{1,2}이름\*{1,2}\s*:\s*\*{0,2}([^\n\*,]+?)\*{0,2}\s*(?:\n|$)',
        # "이름: 홍서연" 형식
        r'(?<!\w)이름\s*:\s*\*{0,2}([^\n\*,]+?)\*{0,2}\s*(?:\n|$)',
        # "- **이름**: 홍서연" 형식 (리스트 아이템)
        r'-\s*\*{1,2}이름\*{1,2}\s*:\s*([^\n\*,]+)',
        # "1. 홍서연" 또는 "**1위** 홍서연" 같은 순번 + 이름 패턴 (fallback)
        r'순위[^\n]*\n[^\n]*이름\s*[:\*]+\s*([^\n\*,]+)',
    ]
    for pattern in patterns:
        for m in re.findall(pattern, final_answer):
            name = m.strip().rstrip('*').strip()
            if name and name not in names and len(name) >= 2:
                names.append(name)

    # 중복 제거 및 최대 5개
    return names[:5]


# ── 2. CSV 데이터 로드 ──────────────────────────────────────────────────────────

def load_csv_data() -> list[dict]:
    """data/influencer_ads_collected_notion.csv 로드"""
    csv_path = Path(__file__).parent.parent / "data" / "influencer_ads_collected_notion.csv"
    data = []
    if csv_path.exists():
        with open(csv_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("instagram_handle", "").strip():
                    data.append(row)
    return data


def find_csv_records_for_influencer(influencer, csv_data: list[dict]) -> list[dict]:
    """DB 인플루언서의 instagram handle로 CSV 레코드 매칭"""
    if not influencer:
        return []
    # email → handle (e.g. "@byeonhannah@instagram.com" → "byeonhannah")
    handle = influencer.email.replace("@instagram.com", "").lstrip("@")
    records = []
    for row in csv_data:
        row_handle = row.get("instagram_handle", "").lstrip("@").strip()
        if row_handle and (row_handle == handle or handle in row_handle or row_handle in handle):
            records.append(row)
    return records


# ── 3. Evidence Pack 수집 ──────────────────────────────────────────────────────

def collect_evidence(run_result: dict, repo) -> dict:
    """
    run_result: runner.run_test_case() 반환값
    repo: InfluencerRepositoryPort 구현체

    반환 구조:
    {
      "test_case": TestCase,
      "recommended_names": [...],
      "final_answer": str,
      "evidences": [
        {
          "name": str,
          "found_in_db": bool,
          "db_data": { categories, total_followers, engagement_rate, platforms, description } | None,
          "csv_records": [ CSV 행(dict), ... ],
        }, ...
      ]
    }
    """
    test_case: TestCase = run_result["test_case"]
    agent_output = run_result["agent_output"]
    final_answer = agent_output.final_answer if agent_output.success else ""

    # 1. 추천 이름 파싱
    recommended_names = parse_recommended_names(final_answer)
    if not recommended_names:
        print(f"  ⚠️  추천 이름을 파싱하지 못했습니다. 응답 일부:\n{final_answer[:300]}")

    # 2. CSV 전체 로드
    csv_data = load_csv_data()

    # 3. 이름별 DB + CSV 데이터 수집
    all_influencers = repo.find_all()

    evidences = []
    for name in recommended_names:
        # DB에서 이름 매칭 (부분 일치 허용)
        influencer = None
        for inf in all_influencers:
            if inf.name == name or name in inf.name or inf.name in name:
                influencer = inf
                break

        # DB 데이터 정리
        db_data = None
        if influencer:
            db_data = {
                "categories": influencer.category_names,
                "total_followers": influencer.total_followers,
                "engagement_rate": influencer.engagement_rate,
                "platforms": {str(k): v for k, v in influencer.platform_dict.items()},
                "description": influencer.description,
            }

        # CSV 광고 이력
        csv_records = find_csv_records_for_influencer(influencer, csv_data)

        evidences.append({
            "name": name,
            "found_in_db": influencer is not None,
            "db_data": db_data,
            "csv_records": csv_records,
        })

    return {
        "test_case": test_case,
        "recommended_names": recommended_names,
        "final_answer": final_answer,
        "evidences": evidences,
    }
