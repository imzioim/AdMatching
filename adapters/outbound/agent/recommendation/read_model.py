"""추천 파이프라인이 DB에서 읽어오는 인플루언서 레코드(read model).

도메인 엔티티(domain/entities/influencer.py)와 분리한 이유:
- 도메인 Influencer는 name/email/categories/platforms/base_price/engagement_rate 정도뿐이라
  Step 2~6가 필요한 광고 지표·평판 플래그·임베딩·협업 이력을 담지 못한다.
- 추천 sub-agent가 '읽기 전용'으로 필요한 모양만 별도로 정의한다.

필드 범위(Phase별 점진 확장):
- 지금: 룰 기반 Step 2~4에 필요한 핵심 지표
- Phase 4(LLM, Step 5·6): 광고 게시물 캡션/해시태그, 실시간 평판 등은 그때 추가
- 임베딩/텍스트는 자리만 잡아두고(Optional) Step 2 유사도·Step 5 톤 분석 단계에서 채운다.
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal, Optional

ReputationFlag = Literal["clean", "caution", "danger", "unknown"]


@dataclass(frozen=True)
class InfluencerProfile:
    # --- 기본 정보 (필수) ---
    influencer_id: str
    screen_name: str  # 인스타그램 @계정명
    follower_count: int
    category: str  # 주요 콘텐츠 카테고리 (소문자: beauty/fashion/food/fitness/lifestyle/tech)

    profile_url: str = ""

    # --- 계정 활동 상태 (Step 2 활동 점검) ---
    is_private: bool = False
    is_active: bool = True
    last_post_date: Optional[date] = None
    last_crawled_at: Optional[date] = None

    # --- 참여 지표 (Step 2, 4) ---
    engagement_rate: float = 0.0  # 참여율 (%)
    avg_engagement_count: float = 0.0  # 게시물당 평균 (좋아요+댓글)
    avg_comment_count: float = 0.0  # 게시물당 평균 댓글 수
    post_frequency: int = 0  # 최근 30일 게시물 수

    # --- 광고 게시물 지표 (Step 2, 4) ---
    ad_post_ratio: float = 0.0  # 광고 게시물 비율 (%)
    ad_engagement_rate: float = 0.0  # 광고 게시물 참여율 (%)
    ad_post_count: int = 0  # 광고 게시물 수 (Step 4 광고 피로도 신뢰도 판단)
    # 최근 30일 게시물별 (좋아요+댓글) 표본 — Step 4 성과 안정성/분산 계산용.
    # 비어 있으면 Step 4에서 해당 지표 집계를 생략한다.
    recent_post_engagements: tuple[int, ...] = ()

    # --- 릴스 (Step 3·4 추정 단가) ---
    reels_post_count_6m: int = 0
    reels_avg_views: Optional[int] = None
    reels_views_available: bool = False

    # --- 협업 이력 (Step 2·3·4) ---
    collaborated_brands: tuple[str, ...] = ()

    # --- 평판/콘텐츠 플래그 (Step 2 점수, Step 3 하드필터) ---
    reputation_flag: ReputationFlag = "unknown"
    content_flag: bool = False  # 선정적/자극적 콘텐츠 (Step 3 기본 하드필터)
    cached_issue_score: Optional[float] = None  # 0~1, 1에 가까울수록 위험

    # --- 텍스트/임베딩 (Step 2 유사도, Step 5 톤 분석) : Phase 2+에서 사용 ---
    profile_bio: str = ""
    top_hashtags: tuple[str, ...] = ()
    content_embedding: Optional[tuple[float, ...]] = None
    tone_embedding: Optional[tuple[float, ...]] = None
