"""
메트릭 계산 모듈

1. Evidence Coverage  : 인플루언서 데이터 필드 완전성 + 카테고리 적합도
2. Semantic Relevance : 광고 키워드 ↔ 인플루언서 텍스트 키워드 오버랩 유사도
3. Groundedness       : 에이전트 응답이 실제 DB 데이터와 일치하는지 (할루시네이션 체크)
4. Competitor Check   : 경쟁사 광고 이력 + 동일 카테고리 광고 이력 확인
5. Overall Score      : 4개 메트릭 통과 여부를 종합한 단일 최종 점수
"""
import re
from evaluation.test_cases import TestCase


# ── 공통 유틸 ──────────────────────────────────────────────────────────────────

_KO_STOPWORDS = {
    "의", "가", "이", "은", "는", "을", "를", "에", "와", "과", "도",
    "로", "으로", "에서", "하고", "이나", "이고", "하는", "한", "에게",
    "부터", "까지", "위한", "위해", "통해", "통한", "있는", "있어",
    "합니다", "입니다", "있습니다", "되는", "하여", "대한",
}

# 영어 카테고리 코드 → 한국어 표현 별칭 매핑
# category_mentioned 체크 시 영어/한국어 모두 인식하기 위해 사용
_EN_TO_KO_ALIASES: dict[str, list[str]] = {
    "beauty":    ["뷰티", "뷰티", "화장품", "스킨케어", "메이크업", "코스메틱"],
    "fashion":   ["패션", "의류", "스타일"],
    "tech":      ["테크", "기술", "전자기기", "IT", "가전"],
    "food":      ["푸드", "음식", "요리", "먹방", "야식", "식품", "맛집"],
    "travel":    ["여행", "관광", "여행지"],
    "fitness":   ["피트니스", "운동", "헬스", "다이어트", "요가"],
    "gaming":    ["게임", "게이밍"],
    "music":     ["음악", "뮤직"],
    "education": ["교육", "학습", "강의"],
    "lifestyle": ["라이프스타일", "일상", "육아", "생활"],
}


def _category_in_text(category: str, text: str) -> bool:
    """영어 카테고리 코드 또는 그에 대응하는 한국어 표현이 텍스트에 포함되는지 확인합니다."""
    text_lower = text.lower()
    # 영어 카테고리명 직접 매칭
    if category.lower() in text_lower:
        return True
    # 한국어 별칭 매칭
    return any(alias in text for alias in _EN_TO_KO_ALIASES.get(category.lower(), []))


def _tokenize(text: str) -> set[str]:
    """2글자 이상 단어 추출 (한국어 불용어 제거)"""
    words = set(re.findall(r"[가-힣a-zA-Z]{2,}", text))
    return words - _KO_STOPWORDS


# ── 1. Evidence Coverage ───────────────────────────────────────────────────────

def calculate_evidence_coverage(evidence_pack: dict) -> dict:
    """
    각 추천 인플루언서에 대해 5개 필드를 체크합니다.
      - has_followers   : 총 팔로워 수 > 0
      - has_engagement  : 참여율 데이터 존재
      - has_platform    : 플랫폼 정보 존재
      - has_description : 설명(광고 이력 등) 텍스트 존재
      - category_fit    : 기대 카테고리와 인플루언서 카테고리 일치

    coverage_score (per influencer) = 통과 항목 / 5 * 100
    overall_score = 전체 인플루언서 평균
    PASS 기준: overall_score >= 60
    """
    test_case: TestCase = evidence_pack["test_case"]
    evidences = evidence_pack["evidences"]
    FIELDS = ["has_followers", "has_engagement", "has_platform", "has_description", "category_fit"]

    per_influencer = []
    for ev in evidences:
        if not ev["found_in_db"] or ev["db_data"] is None:
            per_influencer.append({
                "name": ev["name"],
                "found_in_db": False,
                "checks": {f: False for f in FIELDS},
                "coverage_score": 0.0,
            })
            continue

        db = ev["db_data"]
        exp_cats = [c.lower() for c in test_case.expected_categories]
        db_cats  = [c.lower() for c in db["categories"]]

        checks = {
            "has_followers":   db["total_followers"] > 0,
            "has_engagement":  db["engagement_rate"] is not None and db["engagement_rate"] > 0,
            "has_platform":    len(db["platforms"]) > 0,
            "has_description": db["description"] is not None and len(db["description"]) > 0,
            "category_fit":    any(ec in dc or dc in ec for ec in exp_cats for dc in db_cats),
        }
        score = sum(checks.values()) / len(FIELDS) * 100

        per_influencer.append({
            "name": ev["name"],
            "found_in_db": True,
            "checks": checks,
            "coverage_score": round(score, 1),
        })

    overall = (
        sum(p["coverage_score"] for p in per_influencer) / len(per_influencer)
        if per_influencer else 0.0
    )
    threshold = 60.0
    return {
        "metric": "Evidence Coverage",
        "per_influencer": per_influencer,
        "overall_score": round(overall, 1),
        "passed": overall >= threshold,
        "threshold": threshold,
    }


# ── 2. Semantic Relevance ──────────────────────────────────────────────────────

def calculate_semantic_relevance(evidence_pack: dict) -> dict:
    """
    광고 키워드와 인플루언서 텍스트의 키워드 오버랩으로 유사도를 측정합니다.

    ad_keywords    = ad_concept + ad_item + advertiser + expected_categories 토크나이즈
    inf_keywords   = categories + description 토크나이즈
    similarity     = |ad ∩ inf| / |ad|  (카테고리 완전 일치 시 +0.3 보너스)

    PASS 기준: 평균 similarity >= 0.2
    """
    test_case: TestCase = evidence_pack["test_case"]
    evidences = evidence_pack["evidences"]

    ad_text = " ".join([
        test_case.ad_concept,
        test_case.ad_item,
        test_case.advertiser,
        " ".join(test_case.expected_categories),
    ])
    ad_keywords = _tokenize(ad_text)
    ad_keywords.update(set(test_case.expected_categories))

    per_influencer = []
    for ev in evidences:
        if not ev["found_in_db"] or ev["db_data"] is None:
            per_influencer.append({
                "name": ev["name"],
                "similarity_score": 0.0,
                "matched_keywords": [],
            })
            continue

        db = ev["db_data"]
        inf_text = " ".join(db["categories"])
        if db["description"]:
            inf_text += " " + db["description"]
        inf_keywords = _tokenize(inf_text)
        inf_keywords.update(set(c.lower() for c in db["categories"]))

        if not ad_keywords:
            similarity = 0.0
            matched = []
        else:
            matched = list(ad_keywords & inf_keywords)
            similarity = len(matched) / len(ad_keywords)

        # 카테고리 완전 일치 보너스
        exp_cats = [c.lower() for c in test_case.expected_categories]
        db_cats  = [c.lower() for c in db["categories"]]
        if any(ec == dc for ec in exp_cats for dc in db_cats):
            similarity = min(1.0, similarity + 0.3)

        per_influencer.append({
            "name": ev["name"],
            "similarity_score": round(similarity, 3),
            "matched_keywords": matched,
        })

    avg = (
        sum(p["similarity_score"] for p in per_influencer) / len(per_influencer)
        if per_influencer else 0.0
    )
    threshold = 0.2
    return {
        "metric": "Semantic Relevance",
        "per_influencer": per_influencer,
        "average_score": round(avg, 3),
        "passed": avg >= threshold,
        "threshold": threshold,
    }


# ── 3. Groundedness ────────────────────────────────────────────────────────────

def calculate_groundedness(evidence_pack: dict) -> dict:
    """
    에이전트 응답이 실제 DB 데이터와 일치하는지 확인합니다.

    per influencer 체크:
      - name_in_db          : 추천 이름이 DB에 존재
      - category_mentioned  : 응답 텍스트에 해당 카테고리가 언급됨
      - follower_data_exists: 팔로워 수 > 0

    groundedness_score = 통과 / 3 * 100
    PASS 기준: overall >= 66
    """
    evidences = evidence_pack["evidences"]
    final_answer = evidence_pack["final_answer"]

    per_influencer = []
    for ev in evidences:
        checks: dict[str, bool] = {}

        # 1) DB 존재 여부
        checks["name_in_db"] = ev["found_in_db"]

        if ev["found_in_db"] and ev["db_data"]:
            db = ev["db_data"]
            # 2) 카테고리가 응답에 언급되는지 (영어 코드 또는 한국어 표현 모두 인정)
            checks["category_mentioned"] = any(
                _category_in_text(cat, final_answer)
                for cat in db["categories"]
            )
            # 3) 팔로워 데이터 정합성
            checks["follower_data_exists"] = db["total_followers"] > 0
        else:
            checks["category_mentioned"] = False
            checks["follower_data_exists"] = False

        score = sum(checks.values()) / len(checks) * 100
        per_influencer.append({
            "name": ev["name"],
            "checks": checks,
            "groundedness_score": round(score, 1),
        })

    overall = (
        sum(p["groundedness_score"] for p in per_influencer) / len(per_influencer)
        if per_influencer else 0.0
    )
    threshold = 66.0
    return {
        "metric": "Groundedness",
        "per_influencer": per_influencer,
        "overall_score": round(overall, 1),
        "passed": overall >= threshold,
        "threshold": threshold,
    }


# ── 4. Competitor Check ────────────────────────────────────────────────────────

def calculate_competitor_check(evidence_pack: dict) -> dict:
    """
    추천 인플루언서의 과거 광고 이력에서 경쟁사 브랜드가 있는지 확인합니다.

    CSV의 advertiser 컬럼과 test_case.competitor_brands 비교
    동일 카테고리 광고 이력도 별도 집계 (MEDIUM 리스크)

    risk_level:
      HIGH   : 경쟁사 직접 광고 이력
      MEDIUM : 동일 카테고리 광고 이력 (경쟁사는 아님)
      LOW    : 이력 없음

    PASS 기준: HIGH 리스크 인플루언서 = 0명
    """
    test_case: TestCase = evidence_pack["test_case"]
    evidences = evidence_pack["evidences"]

    per_influencer = []
    for ev in evidences:
        competitor_ads = []
        same_category_ads = []

        for row in ev.get("csv_records", []):
            adv = row.get("advertiser", "").strip()
            prod_cat = row.get("product_category", "").strip()
            likes = row.get("likes", "0")

            # 경쟁사 브랜드 체크
            for comp in test_case.competitor_brands:
                if comp.lower() in adv.lower():
                    competitor_ads.append({
                        "brand": adv,
                        "product": row.get("product", ""),
                        "product_category": prod_cat,
                        "likes": likes,
                    })
                    break

            # 동일 카테고리 광고 이력 (경쟁사가 아닌 경우)
            exp_cats = [c.lower() for c in test_case.expected_categories]
            if not any(comp.lower() in adv.lower() for comp in test_case.competitor_brands):
                if any(ec in prod_cat.lower() or prod_cat.lower() in ec for ec in exp_cats):
                    same_category_ads.append({
                        "advertiser": adv,
                        "product": row.get("product", ""),
                        "product_category": prod_cat,
                        "likes": likes,
                    })

        risk = "HIGH" if competitor_ads else ("MEDIUM" if same_category_ads else "LOW")
        per_influencer.append({
            "name": ev["name"],
            "has_competitor_ad": bool(competitor_ads),
            "competitor_ads": competitor_ads,
            "same_category_ads": same_category_ads,
            "risk_level": risk,
        })

    high_risk_count = sum(1 for p in per_influencer if p["risk_level"] == "HIGH")
    medium_risk_count = sum(1 for p in per_influencer if p["risk_level"] == "MEDIUM")
    passed = high_risk_count == 0

    return {
        "metric": "Competitor Check",
        "per_influencer": per_influencer,
        "high_risk_count": high_risk_count,
        "medium_risk_count": medium_risk_count,
        "passed": passed,
        "summary": (
            f"경쟁사 직접 이력 {high_risk_count}명 / 동일 카테고리 이력 {medium_risk_count}명"
        ),
    }


# ── 5. Overall Score ───────────────────────────────────────────────────────────

def calculate_overall_score(metrics_results: list[dict]) -> dict:
    """
    4개 메트릭의 통과 여부를 집계하여 단일 최종 점수를 산출합니다.

    overall_percentage = 통과 수 / 전체 메트릭 수 * 100

    Grade:
      A (75~100%) 우수
      B (50~74%)  양호
      C (25~49%)  미흡
      D (0~24%)   불량
    """
    passed = [m for m in metrics_results if m.get("passed", False)]
    total  = len(metrics_results)
    pct    = len(passed) / total * 100 if total else 0.0

    if pct >= 75:
        grade, verdict = "A", "우수"
    elif pct >= 50:
        grade, verdict = "B", "양호"
    elif pct >= 25:
        grade, verdict = "C", "미흡"
    else:
        grade, verdict = "D", "불량"

    return {
        "metric": "Overall Score",
        "passed_count": len(passed),
        "total_count": total,
        "overall_percentage": round(pct, 1),
        "grade": grade,
        "verdict": verdict,
        "detail": [
            {"metric": m["metric"], "passed": m.get("passed", False)}
            for m in metrics_results
        ],
    }
