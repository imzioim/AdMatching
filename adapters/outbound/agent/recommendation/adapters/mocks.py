"""테스트/개발용 in-memory mock repository와 더미 인플루언서 데이터.

실제 Neo4j 어댑터가 준비되기 전까지 추천 파이프라인을 독립적으로 돌리기 위한 것.
더미 데이터는 룰 기반 로직의 분기를 모두 밟아볼 수 있도록 엣지케이스를 포함한다.
(비공개 / 장기 비활동 / danger 평판 / 선정적 콘텐츠 / 예산 경계 / 릴스 없음 /
 광고 과다 / 광고 피로도 / 성과 불안정 / 적은 광고 수 / 저참여율 / 참여율 미수집 /
 나노~매크로 다양한 규모)

기준일: 2026-06-13 (활동 점검의 '최근 90일' = 2026-03-15 이후).

참여율 값의 규칙
----------------
`engagement_rate`(%)는 **따로 정하는 값이 아니다.** 수집 파이프라인의 정의가
(좋아요+댓글)/팔로워이므로, `avg_engagement_count`와 `follower_count`를 적는 순간
자동으로 결정된다. 반드시 이렇게 일치시킬 것:

    engagement_rate == avg_engagement_count / follower_count * 100

**예전에 이게 깨져 있었다.** 세 값이 각각 손으로 적혀 서로 어긋나 있었다:

    inf_004: 팔로워 120,000 / 참여수 2,200 / 적힌 ER 4.50%
             → 실제로 계산하면 2200/120000*100 = 1.83%  (2.45배 차이)

`4.50`도 `1.83`도 그럴듯한 float이라 크래시가 없었고, 코드가 두 필드를 서로 다른
곳에서 쓰기 때문에(하드 제외는 engagement_rate, 랭킹 정규화는 avg_engagement_count도)
같은 후보가 어느 필드를 보느냐에 따라 다르게 보였다.

그 결과 mock ER이 2.1~6.8%로 부풀어 **참여율 하드 제외가 13명 중 0명을 걸렀다** —
필터를 켜도 후보가 하나도 안 빠져서, 이 기능이 동작하는지 mock으로 확인할 수 없었다.
당시 가장 낮은 후보조차 자기 구간 하한(0.4~1.0%)의 5배였다. 한동안 임계값을
의심했지만 원인은 임계값이 아니라 여기였다.

값을 고칠 때 함께 맞춰야 하는 것:
- `avg_engagement_count` == `recent_post_engagements`의 평균 (둘 다 있으면)
- `ad_engagement_rate`는 `engagement_rate`와 **같은 배율**로 조정할 것.
  광고 피로도가 `1 - ad_engagement_rate / engagement_rate`라 한쪽만 바꾸면
  ad_fatigue_high 엣지케이스가 조용히 사라진다.
- `avg_comment_count`도 같은 배율로. (참여수 대비 비중 자체가 실제보다 3~5배 높다는
  지적이 있으나 별도 과제로 둔다 — 지금은 비중을 악화시키지만 않으면 된다.)

기준으로 삼는 벤치마크
----------------------
**분모가 팔로워인 자료만** 쓴다. 웹에 흔한 "나노 4~8%"류는 분모가 리치(reach)다 —
Later가 자기 표에 `(좋아요+댓글+저장+공유)/리치`라고 명시해 두었고, 산식을 안 밝힌
표들도 100만+ 구간이 반등하는 비단조 형태면 리치 계열로 본다.
팔로워 분모 자료: Socialinsider 플랫폼 평균 0.48%(35M 게시물, 산식 명시),
HypeAuditor 나노 1.78~2.19%. 그래서 나노 더미(inf_009)는 3.33%로 둔다 —
벤치마크 상위 꼬리('예외적으로 좋은 나노')에 해당하는 값이다.
※ HypeAuditor는 주 분모를 조회수로 바꿨다. 인용 전에 산식을 확인할 것.
"""

from datetime import date

from adapters.outbound.agent.recommendation.logic.influencer_profile import InfluencerProfile
from adapters.outbound.agent.recommendation.ports.repository_port import RecommendationRepositoryPort

_RECENT = date(2026, 6, 1)  # 최근 크롤링/게시 기준


def make_mock_influencers() -> list[InfluencerProfile]:
    """엣지케이스를 포함한 더미 인플루언서 13명."""
    return [
        # 1. 정상 강후보 (뷰티, 마이크로, clean) — 50만~100만 tier budget_fit
        InfluencerProfile(
            influencer_id="inf_001",
            screen_name="@beauty_jiyeon",
            follower_count=82_000,
            category="beauty",
            profile_url="https://instagram.com/beauty_jiyeon",
            last_post_date=date(2026, 6, 5),
            last_crawled_at=_RECENT,
            engagement_rate=1.42,
            avg_engagement_count=1166,
            avg_comment_count=120,
            post_frequency=14,
            ad_post_ratio=18.75,
            ad_engagement_rate=1.21,
            ad_post_count=6,
            recent_post_engagements=(1050, 980, 1200, 1500, 1100),
            reels_post_count_6m=8,
            reels_avg_views=45_000,
            reels_views_available=True,
            collaborated_brands=("그린코스메틱", "퓨어스킨"),
            reputation_flag="clean",
            profile_bio="데일리 스킨케어 루틴 공유 | 협찬 문의 DM",
            top_hashtags=("스킨케어", "데일리메이크업", "뷰티"),
        ),
        # 2. 정상 후보, 예산 경계 근처 (뷰티/라이프, ~95k)
        InfluencerProfile(
            influencer_id="inf_002",
            screen_name="@daily_minji",
            follower_count=95_000,
            category="beauty",
            last_post_date=date(2026, 6, 8),
            last_crawled_at=_RECENT,
            engagement_rate=1.63,
            avg_engagement_count=1550,
            avg_comment_count=140,
            post_frequency=12,
            ad_post_ratio=22.0,
            ad_engagement_rate=1.35,
            ad_post_count=5,
            recent_post_engagements=(1500, 1600, 1400, 1700, 1550),
            reels_post_count_6m=5,
            reels_avg_views=52_000,
            reels_views_available=True,
            collaborated_brands=("내추럴뷰티",),
            reputation_flag="clean",
        ),
        # 3. 정상 후보 (패션, ~60k)
        InfluencerProfile(
            influencer_id="inf_003",
            screen_name="@style_eunji",
            follower_count=60_000,
            category="fashion",
            last_post_date=date(2026, 6, 2),
            last_crawled_at=_RECENT,
            engagement_rate=1.50,
            avg_engagement_count=900,
            avg_comment_count=70,
            post_frequency=10,
            ad_post_ratio=25.0,
            ad_engagement_rate=1.24,
            ad_post_count=4,
            recent_post_engagements=(800, 950, 900, 1000, 850),
            reels_post_count_6m=6,
            reels_avg_views=30_000,
            reels_views_available=True,
            collaborated_brands=("데일리룩",),
            reputation_flag="clean",
        ),
        # 4. 평판 danger (피트니스) → 하드 제외로 즉시 제거
        InfluencerProfile(
            influencer_id="inf_004",
            screen_name="@fit_jimin",
            follower_count=120_000,
            category="fitness",
            last_post_date=date(2026, 6, 4),
            last_crawled_at=_RECENT,
            engagement_rate=1.83,
            avg_engagement_count=2200,
            avg_comment_count=180,
            post_frequency=15,
            ad_post_ratio=30.0,
            ad_engagement_rate=1.26,
            ad_post_count=7,
            recent_post_engagements=(2000, 2200, 2400, 2100, 2300),
            reputation_flag="danger",
            cached_issue_score=0.85,
        ),
        # 5. 선정적 콘텐츠 content_flag (밈/유머) → 하드 제외로 즉시 제거
        InfluencerProfile(
            influencer_id="inf_005",
            screen_name="@meme_hoony",
            follower_count=140_000,
            category="lifestyle",
            last_post_date=date(2026, 6, 6),
            last_crawled_at=_RECENT,
            engagement_rate=2.14,
            avg_engagement_count=3000,
            avg_comment_count=400,
            post_frequency=20,
            ad_post_ratio=35.0,
            ad_engagement_rate=1.03,
            ad_post_count=8,
            content_flag=True,
            reputation_flag="caution",
            cached_issue_score=0.45,
        ),
        # 6. 비공개 계정 → 활동 점검에서 제거
        InfluencerProfile(
            influencer_id="inf_006",
            screen_name="@food_suji",
            follower_count=70_000,
            category="food",
            is_private=True,
            last_post_date=date(2026, 6, 1),
            last_crawled_at=_RECENT,
            # 비공개 계정이라 참여 지표를 수집할 수 없다 → 0.0은 '낮음'이 아니라 '미수집'.
            # has_low_engagement의 `0 < er` 가드를 밟는 유일한 케이스다.
            engagement_rate=0.0,
            post_frequency=11,
        ),
        # 7. 장기 비활동(최근 90일 내 게시물 없음) → 활동 점검에서 제거
        InfluencerProfile(
            influencer_id="inf_007",
            screen_name="@travel_dormant",
            follower_count=88_000,
            category="lifestyle",
            last_post_date=date(2025, 12, 1),
            last_crawled_at=date(2026, 1, 5),
            # 과거 지표는 남아 있으나 최근 30일 게시물이 없다(recent_post_engagements 비어 있음).
            # 광고 이력도 없다(ad_post_count=0) → 광고 피로도 '측정 불가' 분기를 밟는 더미.
            engagement_rate=1.36,
            avg_engagement_count=1200,
            post_frequency=0,
        ),
        # 8. 미드급 (테크, ~150k)
        InfluencerProfile(
            influencer_id="inf_008",
            screen_name="@tech_review_kim",
            follower_count=150_000,
            category="tech",
            last_post_date=date(2026, 6, 7),
            last_crawled_at=_RECENT,
            engagement_rate=1.40,
            avg_engagement_count=2100,
            avg_comment_count=300,
            post_frequency=8,
            ad_post_ratio=28.0,
            ad_engagement_rate=1.18,
            ad_post_count=5,
            recent_post_engagements=(2000, 2100, 1900, 2300, 2200),
            reels_post_count_6m=10,
            reels_avg_views=80_000,
            reels_views_available=True,
            collaborated_brands=("갤럭시기어", "테크라인"),
            reputation_flag="clean",
        ),
        # 9. 나노 (뷰티, ~9k), 광고 게시물 적음 → ad_fatigue_low_confidence
        InfluencerProfile(
            influencer_id="inf_009",
            screen_name="@nano_seoyeon",
            follower_count=9_000,
            category="beauty",
            last_post_date=date(2026, 6, 3),
            last_crawled_at=_RECENT,
            engagement_rate=3.33,
            avg_engagement_count=300,
            avg_comment_count=45,
            post_frequency=18,
            ad_post_ratio=10.0,
            ad_engagement_rate=2.99,
            ad_post_count=2,  # < 3 → 신뢰도 낮음 warning
            # 나노는 절대 참여수가 작아 게시물 간 변동이 가장 큰 티어다(알고리즘 노출 편차).
            # 평균 300·중앙값 300은 유지하되 폭을 넓혔다 — 성과 안정성 1.0은 그대로.
            recent_post_engagements=(180, 250, 300, 340, 430),
            reputation_flag="clean",
        ),
        # 10. 매크로 (라이프, ~600k) — 소액 예산엔 budget_outlier
        #     + 저참여율: 매크로 하한(0.40%)의 3/4 수준인 0.30%. 팔로워는 많은데 반응이
        #     그에 못 미치는 계정으로, '팔로워 수 대비 참여율이 낮은 계정' 하드 제외를
        #     밟는 유일한 더미다. 두 역할은 겹치지 않는다 — budget_outlier는 예산 단계에서,
        #     저참여율은 광고주가 그 유형을 **골랐을 때만** 하드필터 단계에서 걸린다.
        InfluencerProfile(
            influencer_id="inf_010",
            screen_name="@macro_hyun",
            follower_count=600_000,
            category="lifestyle",
            last_post_date=date(2026, 6, 9),
            last_crawled_at=_RECENT,
            engagement_rate=0.30,
            avg_engagement_count=1800,
            avg_comment_count=115,
            post_frequency=9,
            ad_post_ratio=32.0,
            ad_engagement_rate=0.23,
            ad_post_count=6,
            recent_post_engagements=(1500, 1700, 2300, 1650, 1850),
            reputation_flag="clean",
        ),
        # 11. 광고 과다 (뷰티, 45%) → ad_ratio_high + ad_fatigue_high warning
        InfluencerProfile(
            influencer_id="inf_011",
            screen_name="@ad_heavy_park",
            follower_count=75_000,
            category="beauty",
            last_post_date=date(2026, 6, 5),
            last_crawled_at=_RECENT,
            engagement_rate=1.20,
            avg_engagement_count=900,
            avg_comment_count=60,
            post_frequency=16,
            ad_post_ratio=45.0,
            ad_engagement_rate=0.50,  # 일반 대비 크게 낮음 → 광고 피로도 높음
            ad_post_count=9,
            recent_post_engagements=(900, 850, 950, 880, 920),
            reputation_flag="clean",
        ),
        # 12. 릴스 이력 없음 (패션) → 릴스 선택 시 reels_no_history / cost_estimate_low_confidence
        InfluencerProfile(
            influencer_id="inf_012",
            screen_name="@no_reels_yuna",
            follower_count=68_000,
            category="fashion",
            last_post_date=date(2026, 6, 6),
            last_crawled_at=_RECENT,
            engagement_rate=1.47,
            avg_engagement_count=1000,
            avg_comment_count=80,
            post_frequency=12,
            ad_post_ratio=20.0,
            ad_engagement_rate=1.25,
            ad_post_count=4,
            recent_post_engagements=(1000, 1100, 950, 1050, 900),
            reels_post_count_6m=0,
            reels_views_available=False,
            reputation_flag="clean",
        ),
        # 13. 성과 불안정 (뷰티, 게시물 하나가 평균 왜곡) → performance_unstable
        InfluencerProfile(
            influencer_id="inf_013",
            screen_name="@spiky_dahye",
            follower_count=90_000,
            category="beauty",
            last_post_date=date(2026, 6, 7),
            last_crawled_at=_RECENT,
            engagement_rate=2.74,
            avg_engagement_count=2466,
            avg_comment_count=110,
            post_frequency=13,
            ad_post_ratio=24.0,
            ad_engagement_rate=2.39,
            ad_post_count=5,
            recent_post_engagements=(1050, 980, 1200, 8000, 1100),  # 8000 하나가 평균 왜곡 (안정성<0.5)
            reels_post_count_6m=4,
            reels_avg_views=40_000,
            reels_views_available=True,
            collaborated_brands=("뷰티컴퍼니",),
            reputation_flag="clean",
        ),
    ]


class InMemoryRecommendationRepository(RecommendationRepositoryPort):
    """더미 데이터를 메모리에 들고 있는 mock 구현체."""

    def __init__(self, influencers: list[InfluencerProfile] | None = None):
        self._influencers = influencers if influencers is not None else make_mock_influencers()
        self._by_id = {inf.influencer_id: inf for inf in self._influencers}

    def get_all_influencers(self) -> list[InfluencerProfile]:
        return list(self._influencers)

    def get_by_ids(self, influencer_ids: list[str]) -> list[InfluencerProfile]:
        return [self._by_id[i] for i in influencer_ids if i in self._by_id]

    def count_all(self) -> int:
        return len(self._influencers)


# ============================================================
# LLM 분석 Fake (결정론적 — 실제 LLM/웹검색 없이 그럴듯한 분석값 생성)
# ============================================================
from adapters.outbound.agent.recommendation.ports.analysis_port import LLMAnalysisClient, WebSearchClient
from adapters.outbound.agent.recommendation.logic import scoring

_SENSITIVE_KEYWORDS = (
    "다이어트", "건강기능식품", "체중감량", "의료", "병원", "시술", "금융", "투자", "주류", "의약",
)


def _is_sensitive_product(product: str) -> bool:
    low = product.lower()
    return any(kw.lower() in low for kw in _SENSITIVE_KEYWORDS)


class FakeLLMAnalysisClient(LLMAnalysisClient):
    """카테고리 적합도/키워드로 결정론적 분석값을 만드는 Fake.

    scoring 함수를 빌려 쓰는 이유
    -----------------------------
    실제 어댑터(`analysis_adapter.OllamaAnalysisClient`)는 톤·크리에이티브를 **LLM에
    물어봅니다.** Fake는 LLM이 없으니 `scoring.infer_target_category` ·
    `scoring.category_fit_score`로 그 판단을 흉내 냅니다.

    상수를 뱉지 않는 게 중요합니다. 모든 후보가 같은 톤 점수를 받으면 뷰티 캠페인에서
    테크 인플루언서가 뷰티 인플루언서와 동점이 되어 **순위 검증이 통째로 무의미해집니다.**
    그래서 카테고리 적합도에 연동해 "그럴듯한 순서"가 나오게 합니다.

    ⚠️ 이 두 함수 자체는 Fake 전용이 아닙니다 — `compute_base_scores`가 선발 점수의
    `product_brand_fit_score`를 만들 때 쓰는 **프로덕션 로직**이고, LLM 없이 항상 돕니다.
    여기서는 그걸 **재사용**할 뿐입니다(의존 방향은 mocks → scoring 한쪽).
    """

    def analyze_tone(self, profile, campaign) -> dict:
        target = scoring.infer_target_category(campaign["product"], campaign["brand"])
        cat_fit = scoring.category_fit_score(profile, target)
        has_tone = bool(campaign.get("brand_tone"))
        tms = round(min(1.0, 0.5 + 0.4 * cat_fit + (0.05 if has_tone else 0.0)), 3)
        return {
            "caption_style": "친근한 구어체",
            "main_hashtag_categories": list(profile.top_hashtags[:2]) or [target or "general"],
            "content_distribution": {"daily_life": 0.4, "review": 0.3, "information": 0.2, "emotional": 0.1},
            "self_positioning": profile.profile_bio or f"{profile.category} 콘텐츠 크리에이터",
            "tone_match_score": tms,
            "tone_match_reasoning": "카테고리·해시태그 기반 추정(Fake)",
            "low_confidence": not has_tone,
        }

    def analyze_creative(self, profile, campaign) -> dict:
        target = scoring.infer_target_category(campaign["product"], campaign["brand"])
        cat_fit = scoring.category_fit_score(profile, target)
        return {
            "ad_expression_style": "혼합형",
            "ad_caption_tone": "진정성 후기형",
            "engagement_method": "혼합",
            "creative_fit_score": round(0.5 + 0.35 * cat_fit, 3),
            "creative_fit_reasoning": "광고 게시물 카테고리 적합도 기반 추정(Fake)",
            "data_insufficient": profile.ad_post_count == 0,
            "low_confidence": profile.ad_post_count < 3,
        }

    def analyze_reputation(self, screen_name, search_results) -> dict:
        return {
            "new_issue_found": False,
            "issue_severity": None,
            "issue_summary": None,
            "reputation_risk_score": 0.05,
            "reasoning": "검색 결과에서 신규 논란 이슈 발견되지 않음(Fake)",
        }

    def analyze_legal(self, profile, campaign, search_results) -> dict:
        sensitive = _is_sensitive_product(campaign["product"])
        return {
            "sensitive_category": sensitive,
            "sensitive_category_reason": "규제 대상 업종 키워드 감지" if sensitive else None,
            "ad_disclosure_compliant": True,
            "ad_disclosure_note": None,
            "exaggeration_history": False,
            "exaggeration_note": None,
            "legal_risk_score": 0.3 if sensitive else 0.05,
            "reasoning": "민감 업종 해당, 표현 주의 필요(Fake)" if sensitive else "광고 표기 양호·과장 광고 이력 없음(Fake)",
            "legal_note": "민감 업종이라 광고 표현에 주의가 필요해요." if sensitive else None,
        }


class FakeWebSearchClient(WebSearchClient):
    """항상 빈 결과(=이슈 없음)를 반환하는 Fake."""

    def reputation_search(self, screen_name) -> list[str]:
        return []

    def legal_search(self, screen_name, product) -> list[str]:
        return []
