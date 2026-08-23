"""순수 점수 계산 함수.

설계 노트:
- 원설계의 임베딩 코사인 유사도는 현재 '카테고리/키워드 룰 매칭'으로 대체.
  (추후 bge-m3 임베딩으로 교체 예정)
- 모든 지표는 '후보 풀 전체' 기준 min-max 정규화 후 가중 합산.
- 분모 0(후보가 1명이거나 전부 동일값)이면 정규화값 0.5 고정.
- 가중치/임계값은 12주차 초기 가설값 그대로.
"""

import re
import statistics
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Optional

from adapters.outbound.agent.recommendation.logic.influencer_profile import (
    InfluencerProfile,
    ReputationFlag,
)
from adapters.outbound.agent.recommendation.logic.schema import (
    BudgetStatus,
    CampaignInput,
    ContentFormat,
    ScoreBreakdown,
    Candidate,
)

# ============================================================
# 예산 / 단가 상수 테이블
# ============================================================
# 예산 선택값 → budget_fit 팔로워 상한 (None = 상한 없음, 전체 budget_fit)
_BUDGET_FIT_UPPER: dict[str, Optional[int]] = {
    "10만원 미만": 10_000,
    "10만~50만원": 30_000,
    "50만~100만원": 100_000,
    "100만~300만원": 300_000,
    "300만~500만원": 500_000,
    "500만~1000만원": 1_000_000,
    "1000만원 이상": None,
    "아직 정해지지 않음": None,
}
# 예산 선택값 → 최대 예산 금액(원). 정밀 예산 컷에서 추정 단가와 비교 (None = 금액 컷 없음)
_BUDGET_MAX_WON: dict[str, Optional[int]] = {
    "10만원 미만": 100_000,
    "10만~50만원": 500_000,
    "50만~100만원": 1_000_000,
    "100만~300만원": 3_000_000,
    "300만~500만원": 5_000_000,
    "500만~1000만원": 10_000_000,
    "1000만원 이상": None,
    "아직 정해지지 않음": None,
}
# 콘텐츠 형식별 상한선 조정 계수 (단가 높을수록 섭외 가능 상한 낮아짐)
_FORMAT_UPPER_COEF: dict[str, float] = {"feed": 1.0, "reels": 0.5, "story": 1.45, "live": 1.0}
# 복수 콘텐츠 형식 선택 시 단가가 가장 높은 형식 기준 (값 작을수록 비쌈)
_FORMAT_COST_RANK: dict[str, int] = {"reels": 0, "live": 1, "feed": 2, "story": 3}
# 게시 유지 기간별 상한선 조정 계수
_DURATION_UPPER_COEF: dict[str, float] = {
    "1개월": 1.0, "3개월 (90일)": 0.9, "6개월 (180일)": 0.85, "1년 이상": 0.8,
}
# 게시 유지 기간별 추정 단가 가산 계수 (단가 계산용)
_DURATION_COST_COEF: dict[str, float] = {
    "1개월": 1.0, "3개월 (90일)": 1.1, "6개월 (180일)": 1.15, "1년 이상": 1.2,
}
NEAR_BOUNDARY_BUFFER = 1.5  # budget_fit 상한 × 1.5 = near_boundary 상한
NEGOTIABLE_RATIO = 1.2  # 최대 예산 × 1.2 까지는 협상 가능 후보로 유지
_FEED_RATE = 10_000  # 피드 단가: (팔로워 ÷ 1,000) × 1만원
_REELS_RATE = 20_000  # 릴스 단가: (조회수 ÷ 1,000) × 2만원
_STORY_COEF = 0.55  # 스토리 단가 = 피드 × 0.55 (가설값)


# 예산 선택값 → 최대 예산 금액(원) 조회. 미지정/무제한이면 None.
def budget_max_won(budget: str) -> Optional[int]:
    return _BUDGET_MAX_WON.get(budget)


# 라벨 표기 흔들림 흡수 — LLM이 예산 라벨을 만들어 넘기는 자리가 있어 물결 변형(전각·유니코드)·
# 하이픈·앞뒤 공백이 섞일 수 있다. 흔들린 라벨을 그대로 거부하면 예산이 '아직 정해지지 않음'
# (상한 없음)이 되어 **예산 조건이 통째로 사라진다** — 크래시가 없어 더 안 보인다.
# 라벨을 받는 쪽은 전부 이 함수를 거쳐야 한다. 한쪽만 관대하면 같은 입력을 한쪽은 살리고
# 한쪽은 버린다(실제로 그런 비대칭이 있었다).
_TILDE_LOOKALIKES = ("∼", "〜", "－", "-", "–", "—")


def normalize_budget_label(raw: Optional[str]) -> str:
    """예산 라벨의 표기 변형(전각 문자·물결 변형·공백)을 BudgetRange 표기로 정규화한다."""
    text = unicodedata.normalize("NFKC", str(raw or "")).strip()  # 전각 숫자·전각 물결(～) 흡수
    for char in _TILDE_LOOKALIKES:
        text = text.replace(char, "~")
    return re.sub(r"\s*~\s*", "~", text)  # '10만 ~ 50만원' → '10만~50만원'


# 복수 콘텐츠 형식 중 '가장 비싼' 형식 하나를 골라 단가 계산 기준으로 삼는다.
def highest_cost_format(formats: Optional[Sequence[str]]) -> ContentFormat:
    """복수 선택 시 단가가 가장 높은 형식을 반환. 미선택 시 'feed'."""
    if not formats:
        return "feed"  # 형식 미선택 → 기본 피드로 간주
    # _FORMAT_COST_RANK: 값이 작을수록 비싼 형식(reels=0…story=3) → min = 최고가 형식
    # get의 기본값 99: 딕셔너리에 없는(미지/오타) 형식은 최저가로 취급 → 알려진 형식이 항상 우선 선택
    return min(formats, key=lambda f: _FORMAT_COST_RANK.get(f, 99))  # type: ignore[return-value]


# 이 예산으로 감당 가능한 '팔로워 수 상한'을 계산 (budget_fit 판정 기준선).
def budget_follower_threshold(
    budget: str, content_format: Optional[Sequence[str]], post_duration: Optional[str]
) -> Optional[float]:
    """budget_fit 팔로워 상한 (콘텐츠 형식·게시 유지 기간 조정 반영). None = 무제한."""
    base = _BUDGET_FIT_UPPER.get(budget)  # 예산대별 기본 팔로워 상한
    if base is None:
        return None  # '1000만원 이상'·'미정' → 상한 없음(전원 budget_fit)
    # 비싼 형식일수록 같은 예산으로 섭외 가능한 팔로워 규모가 줄어든다 → 상한에 계수 곱
    coef = _FORMAT_UPPER_COEF[highest_cost_format(content_format)]
    if post_duration:
        # 게시 유지 기간이 길수록 단가 상승 → 상한을 추가로 축소 (기본 1.0)
        coef *= _DURATION_UPPER_COEF.get(post_duration, 1.0)
    return base * coef  # 조정된 팔로워 상한


# 후보 팔로워 수를 예산 상한과 비교해 fit / near_boundary / outlier 3단계로 분류.
def classify_budget_status(
    followers: int, budget: str, content_format: Optional[Sequence[str]], post_duration: Optional[str]
) -> BudgetStatus:
    upper = budget_follower_threshold(budget, content_format, post_duration)
    if upper is None:
        return "budget_fit"  # 예산 무제한 → 무조건 적합
    if followers <= upper:
        return "budget_fit"  # 상한 이내 → 적합
    if followers <= upper * NEAR_BOUNDARY_BUFFER:
        return "budget_near_boundary"  # 상한~상한×1.5 → 경계선(협상 여지)
    return "budget_outlier"  # 상한×1.5 초과 → 예산 초과 후보


# 리스트를 후보 풀 최소~최대 기준 0~1로 스케일링 (지표 단위가 달라도 가중합 가능하게).
def min_max_normalize(values: list[float]) -> list[float]:
    """후보 풀 전체 기준 0~1 정규화. 분모 0이면 전부 0.5."""
    if not values:
        return []
    lo, hi = min(values), max(values)  # 풀 내 최소·최대값
    if hi == lo:
        return [0.5] * len(values)  # 전부 같은 값(분모 0) → 중립 0.5
    return [(v - lo) / (hi - lo) for v in values]  # (값-최소)/(최대-최소)


# 추정 단가 계산 결과 묶음 (기본 단가 + 기간 반영 최종 단가 + 메타).
@dataclass(frozen=True)
class CostEstimate:
    selected_format: str        # 단가 기준이 된 형식
    is_default: bool            # 형식 미선택으로 기본(feed) 적용됐는지
    base_cost: int              # 게시 유지 기간 반영 전 기본 단가(원)
    reels_fallback: bool        # 릴스 조회수 없어 팔로워 기반으로 대체했는지
    duration_coefficient: float # 게시 유지 기간 가산 계수
    final_cost: int             # base_cost × duration_coefficient (최종 단가)


# 인플루언서의 형식별 추정 광고 단가를 계산 (태그바이 공식 근사).
def estimate_cost(
    profile: InfluencerProfile, content_format: Optional[Sequence[str]], post_duration: Optional[str]
) -> CostEstimate:
    """태그바이 공식 기준 추정 단가. 복수 형식은 최고가 형식 기준."""
    selected = highest_cost_format(content_format)  # 최고가 형식 기준으로 단가 산정
    is_default = not content_format                 # 형식 미선택 여부(기본 피드 적용)
    reels_fallback = False
    if selected == "reels":
        # 릴스 단가 = (평균 조회수 ÷ 1,000) × 2만원
        if profile.reels_views_available and profile.reels_avg_views:
            base = round(profile.reels_avg_views / 1000 * _REELS_RATE)
        else:  # 조회수 데이터 없음 → 팔로워 수를 조회수 대용으로 사용(신뢰도 낮음)
            base = round(profile.follower_count / 1000 * _REELS_RATE)
            reels_fallback = True
    elif selected == "story":
        # 스토리 단가 = 피드 단가 × 0.55 = (팔로워 ÷ 1,000) × 1만원 × 0.55
        base = round(profile.follower_count / 1000 * _FEED_RATE * _STORY_COEF)
    else:  # feed, live(단가 협의 대상 → 피드 공식으로 대체)
        # 피드 단가 = (팔로워 ÷ 1,000) × 1만원
        base = round(profile.follower_count / 1000 * _FEED_RATE)
    # 게시 유지 기간 가산 계수(1개월=1.0 … 1년 이상=1.2). 기간 미지정이면 1.0
    dcoef = _DURATION_COST_COEF.get(post_duration, 1.0) if post_duration else 1.0
    # 최종 단가 = 기본 단가 × 기간 계수
    return CostEstimate(selected, is_default, base, reels_fallback, dcoef, round(base * dcoef))


# ============================================================
# 카테고리/평판 룰 매칭 (임베딩 대체 — 추후 교체)
# ============================================================
_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "beauty": ("화장품", "스킨케어", "뷰티", "선크림", "메이크업", "코스메틱", "향수", "헤어", "비건"),
    "fashion": ("패션", "의류", "옷", "신발", "액세서리", "코디", "룩"),
    "food": ("음식", "식품", "음료", "맛집", "요리", "간식", "건강식품", "다이어트"),
    "fitness": ("운동", "헬스", "피트니스", "요가", "홈트", "단백질", "보충제"),
    "lifestyle": ("일상", "라이프", "여행", "인테리어", "생활"),
    "tech": ("테크", "전자", "가전", "앱", "it", "디지털", "스마트"),
}


# 제품·브랜드 텍스트에 카테고리 키워드가 몇 개 걸리는지 세어 타겟 카테고리를 추정.
def infer_target_category(product: str, brand: str) -> Optional[str]:
    """제품/브랜드 설명에서 키워드로 타겟 카테고리 추론. 실패 시 None."""
    text = f"{product} {brand}".lower()  # 제품+브랜드 합쳐 소문자화
    best, best_hits = None, 0
    for cat, kws in _CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in kws if kw.lower() in text)  # 이 카테고리 키워드 매칭 개수
        if hits > best_hits:
            best, best_hits = cat, hits  # 가장 많이 걸린 카테고리 채택
    return best  # 한 개도 안 걸리면 None


# 인플루언서 카테고리가 타겟과 얼마나 맞는지 0~1로 (임베딩 유사도의 룰 기반 대체).
def category_fit_score(profile: InfluencerProfile, target_category: Optional[str]) -> float:
    """카테고리 일치도 (0~1). 임베딩 유사도의 룰 기반 대체."""
    if target_category is None:
        return 0.5  # 타겟 카테고리 추론 실패 → 중립값
    if profile.category == target_category:
        return 1.0  # 주 카테고리 완전 일치
    kws = _CATEGORY_KEYWORDS.get(target_category, ())
    tags = " ".join(profile.top_hashtags).lower()  # 상위 해시태그를 한 문자열로
    if any(kw.lower() in tags for kw in kws):
        return 0.6  # 카테고리는 다르지만 해시태그로 부분 일치
    return 0.2  # 무관


# 평판 플래그를 점수(0~1)로 변환. unknown·미정의는 중립 0.5.
def reputation_score(flag: ReputationFlag) -> float:
    # clean=1.0(문제없음) / caution=0.3(주의) / unknown=0.5(정보없음) / danger=0.0(위험)
    return {"clean": 1.0, "caution": 0.3, "unknown": 0.5, "danger": 0.0}.get(flag, 0.5)


# 브랜드명 비교용 정규화 — 표기 흔들림(공백·대소문자·전각)을 흡수한다.
def _normalize_brand(name: str) -> str:
    return unicodedata.normalize("NFKC", str(name or "")).lower().replace(" ", "").strip()


# 부분 포함 매칭이라 1글자는 아무 브랜드에나 걸려 후보를 무차별 제거한다. 정규화(공백 제거)가
# 길이 판정보다 먼저라 "L G"는 "lg"(2글자)로 살아남고 "그 "는 "그"(1글자)로 버려진다.
_MIN_BRAND_NAME_LEN = 2


def usable_competitor_targets(competitor_brands: Sequence[str]) -> list[str]:
    """판정에 실제로 쓰이는 경쟁사 이름만 정규화해 돌려준다(너무 짧은 건 버림).

    detect_competitor가 내부에서 쓰지만 **밖으로도 공개한다** — 호출측이
    '입력은 있는데 쓸 수 있는 게 하나도 없다'를 구분해 안내할 수 있어야 하기 때문이다.
    이걸 감춰 두면 1글자만 입력했을 때 필터가 조용히 아무 일도 안 한다.
    """
    return [
        n for n in (_normalize_brand(b) for b in competitor_brands or ())
        if len(n) >= _MIN_BRAND_NAME_LEN
    ]


def detect_competitor(profile: InfluencerProfile, competitor_brands: Sequence[str]) -> bool:
    """협업 이력에 광고주가 지정한 경쟁사가 있으면 True.

    '경쟁사'를 카테고리로 추론하지 않는 이유: classify_brand_category는 브랜드명에 카테고리
    단어가 들어있는지만 보기 때문에 '내추럴뷰티'는 걸리고 '퓨어스킨'은 안 걸린다 — 판정이
    작명에 좌우된다. 또 같은 업종이어도 경쟁이 아닐 수 있고(스킨케어 vs 색조) 다른 업종이어도
    경쟁일 수 있어, 카테고리 일치는 경쟁 관계의 대리 지표로 부적절하다. 그래서 광고주가 직접
    지정한 목록과만 대조한다.

    매칭은 정규화(공백 제거·소문자) 후 부분 포함까지 인정한다 — '그린코스메틱'으로 지정해도
    협업 이력의 '그린코스메틱 코리아'가 걸리도록. 실제로 쓰이는 이름은
    usable_competitor_targets()가 정한다(1글자는 버려진다).
    """
    targets = usable_competitor_targets(competitor_brands)
    if not targets:
        return False
    for collab in profile.collaborated_brands:
        # 협업 이력도 정규화한다 — targets는 이미 정규화돼 있어 한쪽만 하면 같은 브랜드도
        # 안 걸린다('pureskin' vs 'Pure Skin').
        c = _normalize_brand(collab)
        # 빈 문자열은 **모든 문자열의 부분**이라('' in '아무거나' == True) 걸러내지 않으면
        # targets 전부와 매칭돼 무조건 True가 된다. 공백뿐인 이력이 여기로 온다.
        if not c:
            continue
        # t = 광고주가 지정한 경쟁사, c = 인플루언서가 협업한 브랜드 (둘 다 정규화됨).
        # 양방향으로 보는 이유: 어느 쪽이 더 긴 표기일지 모른다 — 지정 '그린코스메틱' ⊂ 이력
        # '그린코스메틱 코리아'(t in c)일 수도, 이력 '그린' ⊂ 지정 '그린코스메틱'(c in t)일 수도.
        # ⚠️ 길이 하한(_MIN_BRAND_NAME_LEN)은 targets에만 걸려 있고 c에는 없다. 이력에 1글자
        # 브랜드명이 있으면 c in t 방향으로 아무 경쟁사에나 걸려 무관한 후보가 제외된다.
        # 지금 막지 않는 건 출처가 달라서다 — targets는 광고주 자유 입력(오타·부분 입력이 흔함)
        # 이지만 c는 DB의 협업 이력이라 1글자가 드물다. Neo4j 실데이터 전환 시 재확인할 것.
        if any(t in c or c in t for t in targets):
            return True
    return False


# ============================================================
# 후보 선발 점수
# ============================================================
# 광고 목표(ad_goal)에 따라 지표별 가중치를 다르게 줘서 후보 i의 목표 적합 점수를 계산.
# 모든 입력은 후보 풀 전체 기준 min-max 정규화된 0~1 값(norm)이라 바로 가중합 가능.
def _ad_goal_score(goal: str, i: int, norm: dict[str, list[float]]) -> float:
    # f=팔로워, ae=평균 참여수, pf=게시 빈도
    f, ae, pf = norm["followers"][i], norm["avg_eng"][i], norm["post_freq"][i]
    # er=참여율, aer=광고 참여율, ac=평균 댓글수
    er, aer, ac = norm["eng_rate"][i], norm["ad_eng_rate"][i], norm["avg_comment"][i]
    if goal == "많은 사람에게 브랜드를 알리고 싶어요":
        return f * 0.6 + ae * 0.4  # 인지도 → 도달(팔로워)·노출량 중심
    if goal == "신제품/서비스 출시를 알리고 싶어요":
        return f * 0.5 + pf * 0.3 + er * 0.2  # 출시 → 도달 + 꾸준한 게시 + 반응
    if goal == "구매나 예약으로 이어지게 하고 싶어요":
        return er * 0.6 + aer * 0.3 + f * 0.1  # 전환 → 참여율·특히 광고 반응 중심
    if goal == "앱 다운로드/회원가입을 늘리고 싶어요":
        return er * 0.5 + pf * 0.3 + f * 0.2  # 액션 유도 → 참여율 + 노출 빈도
    if goal == "이벤트 참여를 늘리고 싶어요":
        return er * 0.5 + ac * 0.3 + pf * 0.2  # 이벤트 → 참여율 + 댓글(상호작용)
    if goal == "브랜드 SNS 팔로워를 늘리고 싶어요":
        return er * 0.5 + pf * 0.3 + f * 0.2  # 팔로워 유입 → 참여율 + 게시 빈도
    return (f + ae + pf + er + aer + ac) / 6  # "잘 모르겠어요" → 6개 지표 균등 평균


# 광고주가 고른 '우선 고려 요소'들만 뽑아 평균낸 점수. 각 요소는 0~1 지표로 매핑.
def _priority_factor_score(
    factors: Sequence[str], i: int, norm: dict[str, list[float]],
    profile: InfluencerProfile, target_cat: Optional[str],
) -> float:
    # 요소 라벨 → 후보 i의 해당 점수(0~1) 매핑 테이블
    subs = {
        # 팔로워 수: 규모(0.7) + 참여율(0.3) 혼합 — 단순 규모만 보지 않도록 보정
        "팔로워 수": norm["followers"][i] * 0.7 + norm["eng_rate"][i] * 0.3,
        "참여율 (Engagement Rate)": norm["eng_rate"][i],
        "광고 단가 (비용 효율)": norm["cost_eff"][i],          # 예산 대비 저렴할수록 높음
        "인플루언서 이미지/평판": reputation_score(profile.reputation_flag),
        "과거 광고 협업 이력": norm["collab"][i],              # 협업 브랜드 수 정규화
        "낮은 광고 게시물 비율": norm["low_ad"][i],            # 광고 비율 낮을수록 높음
        "높은 게시 빈도": norm["post_freq"][i],
        "광고 아이템과의 높은 적합도": category_fit_score(profile, target_cat),
    }
    # '균형 있게 추천받기' 선택 또는 미선택 → 8개 요소 전체 평균
    if not factors or "균형 있게 추천받기" in factors:
        return sum(subs.values()) / len(subs)
    # 선택한 요소들만 골라 평균 (알 수 없는 라벨은 무시)
    selected = [subs[f] for f in factors if f in subs]
    return sum(selected) / len(selected) if selected else sum(subs.values()) / len(subs)


# 후보 풀 전체를 정규화한 뒤, 제품적합·광고목표·우선요소 3축을 가중합해 선발 점수 산출.
def compute_base_scores(
    pool: list[tuple[InfluencerProfile, BudgetStatus]], campaign: CampaignInput
) -> list[Candidate]:
    """후보 풀(활동·예산 컷 통과)에 후보 선발 점수를 부여한다."""
    if not pool:
        return []
    profiles = [p for p, _ in pool]
    target_cat = infer_target_category(campaign["product"], campaign["brand"])  # 타겟 카테고리 1회 추론
    content_format = campaign.get("content_format")
    post_duration = campaign.get("post_duration")
    max_won = budget_max_won(campaign["budget"])  # 비용 효율 계산용 최대 예산(원)

    if max_won:
        # 비용 효율 = (최대예산 − 추정단가) / 최대예산 → 쌀수록 1에 가깝고, 초과 시 음수
        cost_eff_raw = [
            (max_won - estimate_cost(p, content_format, post_duration).final_cost) / max_won
            for p in profiles
        ]
    else:
        cost_eff_raw = [0.5] * len(profiles)  # 예산 미정 → 중립

    # 지표별로 후보 풀 전체를 0~1 정규화 (서로 다른 단위를 동일 스케일로 맞춤)
    norm = {
        "followers": min_max_normalize([float(p.follower_count) for p in profiles]),
        "avg_eng": min_max_normalize([p.avg_engagement_count for p in profiles]),
        "post_freq": min_max_normalize([float(p.post_frequency) for p in profiles]),
        "eng_rate": min_max_normalize([p.engagement_rate for p in profiles]),
        "ad_eng_rate": min_max_normalize([p.ad_engagement_rate for p in profiles]),
        "avg_comment": min_max_normalize([p.avg_comment_count for p in profiles]),
        "low_ad": min_max_normalize([1 - p.ad_post_ratio / 100 for p in profiles]),  # 광고 비율의 역수(낮을수록↑)
        "collab": min_max_normalize([float(len(p.collaborated_brands)) for p in profiles]),  # 협업 브랜드 수
        "cost_eff": min_max_normalize(cost_eff_raw) if max_won else cost_eff_raw,  # 예산 있을 때만 정규화
    }

    goal = campaign["ad_goal"]
    factors = campaign["priority_factors"]
    results: list[Candidate] = []
    for i, (profile, bs) in enumerate(pool):
        product_brand_fit = category_fit_score(profile, target_cat)          # 제품 적합도
        ad_goal_s = _ad_goal_score(goal, i, norm)                            # 광고 목표 적합도
        priority_s = _priority_factor_score(factors, i, norm, profile, target_cat)  # 우선 요소 적합도
        # 선발 점수 = 제품적합 40% + 광고목표 30% + 우선요소 30%
        base_score = product_brand_fit * 0.4 + ad_goal_s * 0.3 + priority_s * 0.3
        results.append(
            {
                "influencer_id": profile.influencer_id,
                "screen_name": profile.screen_name,
                "base_score": round(base_score, 4),
                "score_breakdown": {
                    "product_brand_fit_score": round(product_brand_fit, 4),
                    "ad_goal_score": round(ad_goal_s, 4),
                    "priority_factor_score": round(priority_s, 4),
                },
                "budget_status": bs,
            }
        )
    return results


# ============================================================
# 정량 평가
# ============================================================
# Warning 임계값 (12주차 초기 가설값)
_AD_RATIO_HIGH = 40.0
_AD_FATIGUE_HIGH = 0.5
_PERF_UNSTABLE = 0.5
_MIN_AD_POSTS = 3
_BY_CATEGORY_KEYS = ("beauty", "fashion", "food", "fitness", "lifestyle", "tech", "etc")


# 광고 게시물 비율이 '높음' 기준 이상인지. 경고(ad_ratio_high)와 하드 제외가 같은 임계값을 쓰도록
# 술어를 공개해 둔다 — 광고주가 '광고 비율이 높은 계정'을 제외 유형으로 고르면 이 기준으로 걸러진다.
def has_high_ad_ratio(profile: InfluencerProfile) -> bool:
    """광고 게시물 비율이 임계값(_AD_RATIO_HIGH) 이상이면 True."""
    return profile.ad_post_ratio >= _AD_RATIO_HIGH


def ad_ratio_high_threshold() -> float:
    """하드 제외 사유 문구에 쓰는 임계값(%) — 임계값을 한 곳(_AD_RATIO_HIGH)에서만 관리하기 위함."""
    return _AD_RATIO_HIGH


# ============================================================
# 참여율 '낮음' 하한 — 팔로워 구간별 (단위: 퍼센트. 3.76 == 3.76%)
# ============================================================
# 왜 구간별인가: ER은 팔로워 수와 역상관이라 단일 기준을 쓰면 큰 계정이 '반응이 나빠서'가 아니라
# '커서' 잘린다. 선택지 이름도 '팔로워 수 **대비**'다.
#
# 근거(2026-08 조사): HypeAuditor 인스타 7,600만 계정의 (좋아요+댓글)/팔로워 평균 —
#   나노 2.19%(2023)→1.73%(2024) / 1만~5만 0.99% / 5만~50만 0.86% / 50만~100만 0.87% / 100만+ 0.94%.
# 각 구간 평균의 **약 절반**을 하한으로 잡았다. 평균 자체를 컷으로 쓰면 정의상 후보 절반이
# 사라지고(ER 분포는 롱테일이라 실제론 더), '허수로 의심되는 수준만 제거'라는 목적과 어긋난다.
# ⚠️ 자료는 구간별 '평균'만 준다. 분포를 몰라 '절반'이 하위 몇 %인지는 알 수 없다 —
#    실제 후보풀의 ER 분포를 보고 재조정할 것.
#
# ⚠️ 이 값은 '품질 기준선'이 아니라 **허수 의심 하한선**이다. 통과 = 참여율이 좋다는 뜻이 아니며,
#    실제 변별은 랭킹(min-max 정규화된 eng_rate)이 한다.
# ⚠️ 기준연도 2023~2024. ER은 매년 14~24% 하락 중이라 방치하면 점점 공격적이 된다 — 최소 연 1회 재보정.
# ⚠️ 팔로워 분모 산식 전용 수치다. 도달/조회수 분모 벤치마크(3~10배 큼)를 여기 섞지 말 것.
_MIN_ER_PCT_NANO = 1.0  # ~1만
_MIN_ER_PCT_MICRO = 0.5  # 1만~10만
_MIN_ER_PCT_MACRO = 0.4  # 10만~100만
# 메가(100만+)는 평균이 되레 반등한다(10만~50만 0.86 / 50만~100만 0.87 / 100만+ 0.94).
# 절반 규칙대로면 0.47인데 0.45로 뒀다.
#
# 매크로(0.4)보다 높게 둔 **순서는 허수 분포와 맞다** — 허수는 매크로에서 정점을 찍고 메가에서
# 꺾인다(SociaVault Labs 2026-02, 인스타+틱톡 10만 계정·12지표: 나노 27.6 / 마이크로 34.9 /
# 미드 41.3 / 매크로(100K~500K) 48.3 / 메가(500K+) 43.7%). 10만이 단가가 뛰는 '사기 절벽'이고,
# 메가는 브랜드 검증이 강해 되레 낮아진다. https://sociavault.com/labs/reports/fake-follower-study-2026
# ⚠️ 단일 연구 + 구간 경계가 우리와 다름(연구 mega=500K+) + 틱톡이 절반 — 방향만 참고할 것.
#
# ⚠️ 반면 절반 규칙(0.47)에서 0.02%p 더 깎은 데는 근거가 없다. 종전 주석의 '대형은 잘못 자를 때
# 손실이 커서 매크로와 같은 폭만큼 낮췄다'는 — 무슨 손실인지 확인된 바 없고, '같은 폭'도 사실과
# 다르며(매크로는 절반 대비 0.03 낮춘 0.4, 메가는 0.02), 위 수치대로면 메가 허수율은 나노의
# 1.6배(43.7 vs 27.6)라 관대할 게 아니라 **오히려 엄격할 이유가 있는 구간**이다.
# 그래도 두는 건 영향이 없어서다 — 매크로와 0.05%p 차이인 데다 현재 후보 데이터에 메가가 한 명도
# 없어 이 분기는 아직 밟히지 않는다. 구간을 나눈 주 목적도 값이 아니라 UI(FOLLOWER_TIER_OPTIONS)와
# 용어를 맞춰 '메가'가 매크로에 조용히 섞이지 않게 하는 것이다.
# ⚠️ 실데이터의 티어별 ER 분포를 확인하기 전에는 이 값을 근거 삼아 더 낮추지 말 것.
_MIN_ER_PCT_MEGA = 0.45  # 100만~
# 구간 경계는 UI(app.py FOLLOWER_TIER_OPTIONS)의 나노/마이크로/매크로/메가와 맞춘다.
_TIER_NANO_MAX = 10_000
_TIER_MICRO_MAX = 100_000
_TIER_MACRO_MAX = 1_000_000


def min_engagement_rate_pct(follower_count: int) -> float:
    """팔로워 구간에 해당하는 참여율 하한(%)."""
    if follower_count <= _TIER_NANO_MAX:
        return _MIN_ER_PCT_NANO
    if follower_count <= _TIER_MICRO_MAX:
        return _MIN_ER_PCT_MICRO
    if follower_count <= _TIER_MACRO_MAX:
        return _MIN_ER_PCT_MACRO
    return _MIN_ER_PCT_MEGA


def has_low_engagement(profile: InfluencerProfile) -> bool:
    """팔로워 구간 기준 대비 참여율이 비정상적으로 낮으면 True.

    engagement_rate == 0은 '낮다'가 아니라 **'수집 안 됨'**이다(필드 기본값이 0.0).
    그대로 비교하면 참여율 데이터가 없는 프로필이 전원 하드 제외되므로 0 초과만 판정한다.
    """
    er = profile.engagement_rate
    return 0 < er < min_engagement_rate_pct(profile.follower_count)


# 프로필의 원천 지표로부터 광고 피로도·성과 안정성 등 파생 정량 지표를 계산.
def compute_quantitative_metrics(profile: InfluencerProfile) -> dict:
    """DB 저장 크롤링 데이터로 정량 지표 산출 (실시간 크롤링 없음).

    `ad_fatigue_index`는 **측정 불가면 None**이다. 피로도는 두 참여율의 비율
    (`1 − 광고 참여율 / 일반 참여율`)이라 한쪽이라도 없으면 정의되지 않는데, 관련 필드
    (`ad_post_count`·`ad_engagement_rate`·`engagement_rate`)가 전부 0을 기본값으로 갖는다.
    그대로 계산하면 **협찬 이력이 없는 프로필이 피로도 1.0(= 광고 반응 100% 하락)** 이 되어
    ad_fatigue_high 경고까지 붙는다 — 광고를 한 번도 안 한 계정에 대한 명백한 거짓이다.
    0.0으로 두는 것도 '피로도 없음(좋음)'이라는 반대 방향의 거짓이라 None으로 남긴다.
    (`has_low_engagement`가 `0 < er` 가드로 '미수집'을 구분하는 것과 같은 이유.)
    """
    eng = profile.engagement_rate       # 일반 게시물 참여율
    ad_eng = profile.ad_engagement_rate  # 광고 게시물 참여율
    # 광고 피로도 = 1 − (광고 참여율 / 일반 참여율). 광고 반응이 낮을수록 1에 근접, 음수는 0으로.
    # 세 값이 모두 '수집됨'일 때만 계산한다 — 0은 '반응이 없다'가 아니라 '데이터가 없다'다.
    fatigue: Optional[float] = None
    if profile.ad_post_count > 0 and ad_eng > 0 and eng > 0:
        fatigue = round(max(0.0, 1 - ad_eng / eng), 3)
    samples = list(profile.recent_post_engagements)  # 최근 게시물별 참여 수 표본
    if samples:
        mean = statistics.mean(samples)
        median = statistics.median(samples)
        # 성과 안정성 = 중앙값 / 평균. 소수 대박 게시물로 평균이 부풀면 1보다 작아짐(편차 큼)
        stability = median / mean if mean > 0 else 0.0
        variance = statistics.pvariance(samples) if len(samples) > 1 else 0.0  # 모분산(표본 1개면 0)
    else:
        stability, variance = 0.0, 0.0  # 표본 없음
    return {
        "engagement_rate": round(eng, 2),
        "avg_engagement_count": round(profile.avg_engagement_count, 1),
        "post_frequency": profile.post_frequency,
        "ad_post_ratio": round(profile.ad_post_ratio, 2),
        "ad_engagement_rate": round(ad_eng, 2),
        "ad_fatigue_index": fatigue,  # None = 측정 불가 (계산 시점에 이미 반올림)
        "performance_stability": round(stability, 3),
        "performance_variance": round(variance, 1),
    }


# 정량 지표를 임계값과 비교해 광고주에게 보여줄 주의(warning) 목록을 생성.
# 각 warning은 후보를 '제거'하지 않고 리스크만 표시 (final_score에서 소폭 감점만).
def detect_warnings(
    profile: InfluencerProfile, metrics: dict, content_format: Optional[Sequence[str]]
) -> list[dict]:
    """정량 지표 기반 Warning 탐지 (제거 사유 아님, 광고주 참고용)."""
    reels_selected = bool(content_format) and "reels" in content_format  # 릴스 선택 여부
    warnings: list[dict] = []
    if reels_selected and profile.reels_post_count_6m == 0:
        warnings.append({
            "flag": "reels_no_history",
            "message": "최근 6개월 릴스 업로드 이력이 없어요. 릴스 제작 가능 여부를 사전에 확인하세요.",
        })
    if profile.ad_post_ratio >= _AD_RATIO_HIGH:
        warnings.append({
            "flag": "ad_ratio_high",
            "message": f"최근 게시물 중 광고 비율이 {profile.ad_post_ratio:.0f}%예요. 팔로워의 광고 피로도가 높을 수 있어요.",
        })
    fatigue = metrics["ad_fatigue_index"]  # None = 측정 불가 → 반응이 낮다고 말하지 않는다
    if fatigue is not None and fatigue >= _AD_FATIGUE_HIGH:
        warnings.append({
            "flag": "ad_fatigue_high",
            "message": f"광고 게시물 반응이 일반 게시물 대비 {round(fatigue * 100)}% 낮아요. 광고 효과가 제한적일 수 있어요.",
        })
    if profile.recent_post_engagements and metrics["performance_stability"] < _PERF_UNSTABLE:
        warnings.append({
            "flag": "performance_unstable",
            "message": "게시물별 성과 편차가 커요. 특정 게시물에 의존하는 경향이 있을 수 있어요.",
        })
    if reels_selected and (profile.reels_post_count_6m == 0 or not profile.reels_views_available):
        warnings.append({
            "flag": "cost_estimate_low_confidence",
            "message": "릴스 조회수 데이터가 없어 피드 기준으로 단가를 추정했어요. 실제 단가와 차이가 있을 수 있어요.",
        })
    # 피로도 지수를 그대로 믿지 말라는 안내. '측정 불가'와 '표본 부족'은 서로 다른 이야기라
    # 문구를 나눈다 — 측정 불가인데 아무 말도 없으면 리포트가 metrics의 null만 보고 침묵한다.
    if fatigue is None:
        if profile.ad_post_count == 0:
            why = "광고 게시물이 없어"
        elif profile.ad_engagement_rate <= 0:
            why = "광고 게시물의 반응 데이터가 없어"
        else:
            why = "일반 게시물의 참여율 데이터가 없어"
        warnings.append({
            "flag": "ad_fatigue_low_confidence",
            "message": f"{why} 광고 피로도를 계산할 수 없어요. 광고 효과는 다른 지표로 판단하세요.",
        })
    elif profile.ad_post_count < _MIN_AD_POSTS:
        warnings.append({
            "flag": "ad_fatigue_low_confidence",
            "message": "광고 게시물 수가 적어 광고 피로도 지수의 신뢰도가 낮아요. 참고용으로만 활용하세요.",
        })
    return warnings


# 협업 브랜드명을 카테고리 키워드로 분류. 어디에도 안 걸리면 'etc'.
def classify_brand_category(brand_name: str) -> str:
    """협업 브랜드명 → 카테고리 (룰 키워드). 추후 LLM 분류로 교체 예정."""
    low = brand_name.lower()
    for cat, kws in _CATEGORY_KEYWORDS.items():
        if any(kw.lower() in low for kw in kws):
            return cat  # 첫 매칭 카테고리 반환
    return "etc"


# 인플루언서의 과거 협업 이력을 카테고리별로 집계하고 타겟과 동종 협업 유무를 표시.
def build_collaboration_history(profile: InfluencerProfile, target_category: Optional[str]) -> dict:
    by_category = {c: 0 for c in _BY_CATEGORY_KEYS}  # 카테고리별 협업 횟수 카운터
    for brand in profile.collaborated_brands:
        by_category[classify_brand_category(brand)] += 1  # 각 브랜드를 분류해 집계
    # 타겟 카테고리에서 협업 이력이 1건 이상 있으면 '동종 경험 있음'
    similar = target_category is not None and by_category.get(target_category, 0) > 0
    return {
        "by_category": by_category,
        "similar_category_exists": similar,
        # 이 함수는 경쟁사를 **확인하지 않는다** — competitor_brands를 인자로 받지 않아
        # detect_competitor(구현 완료)를 호출할 수 없다. 그래서 False('확인했고 없음')가 아니라
        # None('확인 안 함')이 지금 상태를 정확히 나타낸다. 실제 판정은 check_hard_exclusions가
        # 따로 하고, 걸린 후보는 리포트에 닿기 전에 빠진다.
        # ⚠️ 여기에 판정을 붙이려면 competitor_brands를 인자로 받아야 한다. 그전까지 이 값을
        # '경쟁사 없음'으로 읽지 말 것 — 광고주가 경쟁사 제외를 안 골랐으면(그때는 UI가 브랜드
        # 입력을 잠근다) 아무도 물어본 적이 없다.
        "competitor_info": {
            "competitor_detected": None, "competitor_brand": None,
            "confidence_score": None, "detection_basis": None,
        },
        # 월별 광고 빈도 추이는 크롤링 데이터 미수집 → 데이터 보강 시 채움
        "recent_ad_trend": {"three_months_ago": 0, "two_months_ago": 0, "one_month_ago": 0},
        "reference_links": [],
    }


# 최종 통과 후보의 추정 단가와 예산 대비 초과분(gap)을 리포트용 dict로 조립.
def build_estimated_cost(
    profile: InfluencerProfile, content_format: Optional[Sequence[str]], post_duration: Optional[str],
    budget_status: str, negotiation_flag: bool, max_won: Optional[int],
) -> dict:
    """전체 통과 후보 대상 추정 단가 (base + 게시 유지 기간 반영 final + 예산 적합도)."""
    est = estimate_cost(profile, content_format, post_duration)
    budget_gap = None        # 예산 초과 금액(원)
    budget_gap_ratio = None  # 예산 대비 초과 비율
    # 추정 단가가 최대 예산을 넘을 때만 초과분 계산
    if max_won is not None and est.final_cost > max_won:
        budget_gap = est.final_cost - max_won
        budget_gap_ratio = round(budget_gap / max_won, 2)  # 예: 0.2 = 20% 초과
    return {
        "base": {
            "selected_format": est.selected_format, "is_default": est.is_default,
            "base_cost": est.base_cost, "reels_fallback": est.reels_fallback,
        },
        "final": {"duration_coefficient": est.duration_coefficient, "final_cost": est.final_cost},
        "budget_fit": {
            "status": budget_status, "negotiation_flag": negotiation_flag,
            "max_budget": max_won or 0, "budget_gap": budget_gap, "budget_gap_ratio": budget_gap_ratio,
        },
    }


# ============================================================
# 종합 판단
# ============================================================
# 톤 분석 + 크리에이티브 분석을 합쳐 브랜드 핏 판정(적합/보통/부적합)을 내린다.
def aggregate_brand_fit(tone: dict, creative: dict) -> dict:
    """ToneAnalysis + CreativeAnalysis → BrandFit. 브랜드 핏 차원에서 후보 제거의 유일한 기준."""
    tms = tone["tone_match_score"]        # 톤 일치 점수(0~1)
    cfs = creative["creative_fit_score"]  # 광고 표현 적합 점수(0~1)
    score = round(tms * 0.5 + cfs * 0.5, 4)  # 두 점수 5:5 평균
    # 둘 중 하나라도 신뢰도 낮으면(LLM 실패 등) 종합도 low_confidence
    low_conf = bool(tone.get("low_confidence")) or bool(creative.get("low_confidence"))
    # 0.7↑ 적합(통과) / 0.4~0.7 보통(통과, 조율 안내) / 0.4↓ 부적합(제거)
    if score >= 0.7:
        judgment, passed, caution = "적합", True, None
    elif score >= 0.4:
        judgment, passed, caution = "보통", True, "톤·표현이 부분적으로 맞아 일부 조율이 필요해요."
    else:
        judgment, passed, caution = "부적합", False, None
    summary = {
        "적합": "콘텐츠 톤과 광고 표현 방식이 브랜드와 잘 어울려요.",
        "보통": "콘텐츠 톤과 광고 표현 방식이 브랜드와 부분적으로 맞아요.",
        "부적합": "콘텐츠 톤·광고 표현 방식이 브랜드와 맞지 않아요.",
    }[judgment]
    return {
        "tone_match_score": tms, "creative_fit_score": cfs, "score": score,
        "low_confidence": low_conf, "judgment": judgment, "passed": passed,
        "summary": summary, "caution": caution,
    }


# 평판 리스크 + 법규 리스크를 합쳐 브랜드 세이프티 판정(안전/주의/위험)을 내린다.
def aggregate_brand_safety(reputation_risk: dict, legal_risk: dict) -> dict:
    """ReputationRisk + LegalRisk → BrandSafety. 브랜드 세이프티 차원에서 후보 제거의 유일한 기준.

    점수와 무관하게 즉시 제거: critical 논란 / (민감 업종 + 과장 광고 이력).
    """
    rrs = reputation_risk["reputation_risk_score"]  # 평판 리스크(0~1, 높을수록 위험)
    lrs = legal_risk["legal_risk_score"]            # 법규 리스크(0~1, 높을수록 위험)
    score = round(rrs * 0.7 + lrs * 0.3, 4)  # 평판 7 : 법규 3 가중합
    # 점수와 무관하게 즉시 제거해야 하는 사유 판정
    immediate_reason = None
    if reputation_risk["issue_severity"] == "critical":
        immediate_reason = "심각한 논란(critical)"
    elif legal_risk["sensitive_category"] and legal_risk["exaggeration_history"]:
        immediate_reason = "민감 업종 + 과장 광고 이력"
    immediate = immediate_reason is not None

    # 즉시 제거 사유 있거나 0.6↑ 위험(제거) / 0.3~0.6 주의(통과) / 0.3↓ 안전(통과)
    if immediate or score >= 0.6:
        judgment, passed = "위험", False
    elif score >= 0.3:
        judgment, passed = "주의", True
    else:
        judgment, passed = "안전", True
    warning = "리스크 점수가 주의 수준이에요. 진행 시 모니터링을 권장해요." if judgment == "주의" else None
    operator_review = bool(reputation_risk.get("operator_review_required")) or immediate
    return {
        "reputation_risk_score": rrs, "legal_risk_score": lrs, "score": score,
        "judgment": judgment, "passed": passed,
        "immediate_removal": immediate, "immediate_removal_reason": immediate_reason,
        "warning": warning, "operator_review_required": operator_review,
        "summary": f"평판 리스크 {rrs}, 법규 리스크 {lrs} → 종합 {score} ({judgment}).",
    }


# ============================================================
# LLM 실패 시 중립 fallback
# 점수 0.5 → 브랜드 핏 '보통'/세이프티 '주의'로 통과 유지 + low_confidence 표시.
# 즉시 제거가 아니라 '검토 필요'로 남겨 일시적 실패에 좋은 후보를 잃지 않는다.
# ============================================================
# 톤 분석 LLM 실패 시 중립 결과(점수 0.5 + low_confidence)로 대체.
def neutral_tone_analysis() -> dict:
    return {
        "caption_style": "분석 실패(중립값)",
        "main_hashtag_categories": [],
        "content_distribution": {"daily_life": 0.0, "review": 0.0, "information": 0.0, "emotional": 0.0},
        "self_positioning": "분석 실패(중립값)",
        "tone_match_score": 0.5,
        "tone_match_reasoning": "LLM 분석 실패로 중립값 적용",
        "low_confidence": True,
    }


# 크리에이티브 분석 LLM 실패 시 중립 결과(점수 0.5 + low_confidence)로 대체.
def neutral_creative_analysis() -> dict:
    return {
        "ad_expression_style": "혼합형",
        "ad_caption_tone": "혼합형",
        "engagement_method": "혼합",
        "creative_fit_score": 0.5,
        "creative_fit_reasoning": "LLM 분석 실패로 중립값 적용",
        "data_insufficient": True,
        "low_confidence": True,
    }


# 평판 분석 LLM 실패 시 중립 결과(리스크 0.5)로 대체.
def neutral_reputation_raw() -> dict:
    """analyze_reputation 실패 시 fallback (노드가 search_conducted_at 등 보강)."""
    return {
        "new_issue_found": False,
        "issue_severity": None,
        "issue_summary": None,
        "reputation_risk_score": 0.5,
        "reasoning": "LLM 분석 실패로 중립값 적용",
    }


# 법규 리스크 분석 LLM 실패 시 중립 결과(리스크 0.5)로 대체.
def neutral_legal_risk() -> dict:
    return {
        "sensitive_category": False,
        "sensitive_category_reason": None,
        "ad_disclosure_compliant": True,
        "ad_disclosure_note": None,
        "exaggeration_history": False,
        "exaggeration_note": None,
        "legal_risk_score": 0.5,
        "reasoning": "LLM 분석 실패로 중립값 적용",
        "legal_note": None,
    }
