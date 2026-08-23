"""추천 파이프라인이 DB에서 읽어오는 인플루언서 레코드(read model).

도메인 엔티티(domain/entities/influencer.py)와 분리한 이유:
- 도메인 Influencer는 name/email/categories/platforms/base_price/engagement_rate 정도뿐이라
  추천에 필요한 광고 지표·평판 플래그·임베딩·협업 이력을 담지 못한다.
- 추천 sub-agent가 '읽기 전용'으로 필요한 모양만 별도로 정의한다.

필드 범위(점진 확장):
- 지금: 룰 기반 정량 평가에 필요한 핵심 지표
- 추후(데이터 보강): 광고 게시물 캡션/해시태그, 실시간 평판 등 필드 채움
- 임베딩/텍스트는 자리만 잡아두고(Optional) 유사도·톤 분석 단계에서 채운다.
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal, Optional, Sequence

ReputationFlag = Literal["clean", "caution", "danger", "unknown"]


@dataclass(frozen=True)
class InfluencerProfile:
    # --- 기본 정보 (필수) ---
    influencer_id: str
    screen_name: str  # 인스타그램 @계정명
    follower_count: int
    category: str  # 주요 콘텐츠 카테고리 (소문자: beauty/fashion/food/fitness/lifestyle/tech)

    profile_url: str = ""

    # --- 계정 활동 상태 (활동 점검) ---
    is_private: bool = False
    is_active: bool = True
    last_post_date: Optional[date] = None
    last_crawled_at: Optional[date] = None

    # --- 참여 지표 ---
    # ⚠️ 단위는 **퍼센트**다: 3.76 == 3.76%. 비율(소수) 0.0376을 그대로 넣으면 안 된다.
    #    수집 파이프라인(scripts/import_collected_ad_data.calc_engagement_rate)은 (좋아요+댓글)/팔로워
    #    **비율**을 만들고, Neo4j에도 그 형식으로 적재된다. 어댑터에서 이 프로필로 옮길 때는
    #    반드시 ratio_to_percent()로 변환할 것 — 안 그러면 절대 임계값 비교가 전부 뒤집힌다.
    engagement_rate: float = 0.0  # 참여율 (%) — 퍼센트 단위
    avg_engagement_count: float = 0.0  # 게시물당 평균 (좋아요+댓글)
    avg_comment_count: float = 0.0  # 게시물당 평균 댓글 수
    post_frequency: int = 0  # 최근 30일 게시물 수

    # --- 광고 게시물 지표 ---
    ad_post_ratio: float = 0.0  # 광고 게시물 비율 (%)
    ad_engagement_rate: float = 0.0  # 광고 게시물 참여율 (%) — engagement_rate와 같은 퍼센트 단위
    ad_post_count: int = 0  # 광고 게시물 수 (광고 피로도 신뢰도 판단)
    # 최근 30일 게시물별 (좋아요+댓글) 표본 — 성과 안정성/분산 계산용.
    # 비어 있으면 해당 지표 집계를 생략한다.
    recent_post_engagements: tuple[int, ...] = ()

    # --- 릴스 (추정 단가) ---
    reels_post_count_6m: int = 0
    reels_avg_views: Optional[int] = None
    reels_views_available: bool = False

    # --- 협업 이력 ---
    collaborated_brands: tuple[str, ...] = ()

    # --- 평판/콘텐츠 플래그 (점수·하드필터) ---
    reputation_flag: ReputationFlag = "unknown"
    content_flag: bool = False  # 선정적/자극적 콘텐츠 (기본 하드필터)
    cached_issue_score: Optional[float] = None  # 0~1, 1에 가까울수록 위험

    # --- 텍스트/임베딩 (유사도·톤 분석에서 사용) ---
    profile_bio: str = ""
    top_hashtags: tuple[str, ...] = ()
    content_embedding: Optional[tuple[float, ...]] = None
    tone_embedding: Optional[tuple[float, ...]] = None


# ============================================================
# 참여율 단위 경계 — 퍼센트(3.76) vs 비율(0.0376)
# ============================================================
# 두 형식이 코드베이스에 공존한다: 이 프로필과 mock은 퍼센트, 수집 파이프라인
# (import_collected_ad_data.calc_engagement_rate)과 Neo4j는 비율이다. 둘 다 그럴듯한 float라
# 잘못 넣어도 크래시가 없다. 순위 산출에는 min-max 정규화라 영향이 없지만, **절대 임계값 비교**
# (예: '참여율이 낮은 계정' 하드 제외)에서는 판정이 통째로 뒤집힌다. 그래서 경계에서 못 박는다.

# 배치 단위 점검에 필요한 최소 표본. 표본이 적으면 '전원 1% 미만'이 우연히 성립할 수 있다.
_UNIT_CHECK_MIN_SAMPLE = 5


def ratio_to_percent(ratio: float) -> float:
    """(좋아요+댓글)/팔로워 **비율**(0.0376) → 이 프로필의 **퍼센트**(3.76).

    Neo4j 등 비율로 저장하는 소스에서 InfluencerProfile을 만들 때 반드시 거칠 것.
    변환을 이름 있는 함수로 둬서 호출부에서 의도가 드러나게 한다.
    """
    return round(ratio * 100, 4)


def check_engagement_rate_unit(profiles: Sequence[InfluencerProfile]) -> Optional[str]:
    """참여율이 퍼센트 단위인지 배치로 점검 — 의심되면 설명 문자열, 아니면 None.

    검증이 아니라 **신고**다. 근거가 있을 때만 알리고, 근거가 부족하면 아무 말도 안 한다.
    상태는 셋(정상·의심·판정 불가)인데 반환값은 둘이라 **판정 불가를 None 쪽에 붙였다.**
    표본이 적을 때 경고하면 멀쩡한 데이터에 "어댑터를 고치라"는 지시가 나가는데, 이 문자열을
    읽는 게 LLM이라 그대로 믿는다. 대신 후보가 적은 실행에서는 진짜 오류를 놓친다.

    개별 값만으로는 0.0376(비율 오입력)과 0.0376%(정말 낮은 계정)를 구분할 수 없다.
    그래서 값 하나씩 추측하지 않고, **표본 전원이 1% 미만**일 때만 단위 오류로 본다.
    실제 인스타그램 데이터에서 5명 이상이 전부 1% 미만인 경우는 사실상 없다.
    """
    # 0.0(미수집)은 표본에서 뺀다 — 항상 1% 미만이라 두면 오경보 쪽으로 끌린다.
    rates = [p.engagement_rate for p in profiles if p.engagement_rate > 0]

    if len(rates) < _UNIT_CHECK_MIN_SAMPLE:
        # 판정 불가 — 표본이 적으면 정상 데이터도 우연히 '전원 1% 미만'이 된다.
        return None
    if max(rates) >= 1.0:
        # 정상 — 1% 이상인 계정이 있으니 '전원 1% 미만'이 성립하지 않는다.
        return None
    return (
        f"참여율 단위 오류로 보입니다: 후보 {len(rates)}명 전원의 engagement_rate가 1 미만입니다"
        f"(최대 {max(rates)}). InfluencerProfile.engagement_rate는 퍼센트 단위(3.76 == 3.76%)인데 "
        f"비율(0.0376) 형식이 그대로 들어온 것 같습니다. 리포지토리 어댑터에서 "
        f"influencer_profile.ratio_to_percent()로 변환해 주세요."
    )
