from typing import List

from domain.entities.campaign import Campaign
from domain.entities.influencer import Influencer
from domain.entities.match_result import MatchScore


class MatchingPrompts:
    """매칭 관련 프롬프트 템플릿"""

    SYSTEM_PROMPT = """당신은 인플루언서 마케팅 전문가입니다.
광고주의 캠페인과 인플루언서의 프로필을 분석하여 최적의 매칭을 추천합니다.

분석 시 다음 요소를 고려합니다:
1. 카테고리/분야 적합성: 인플루언서의 콘텐츠 분야와 캠페인 타겟의 일치도
2. 규모 적합성: 팔로워 수와 캠페인 목표 규모의 매칭
3. 예산 적합성: 인플루언서 단가와 캠페인 예산의 적합성
4. 참여율: 팔로워 대비 실제 참여도
5. 플랫폼 적합성: 타겟 플랫폼과 인플루언서 주력 플랫폼의 일치

응답은 항상 다음 JSON 형식으로 제공합니다:
```json
{
    "recommendation": "2-3문장의 간결한 추천 이유",
    "analysis": "상세한 매칭 분석 (3-5문장)",
    "strengths": ["강점1", "강점2", "강점3"],
    "considerations": ["고려사항1", "고려사항2"]
}
```"""

    @staticmethod
    def create_analysis_prompt(
        campaign: Campaign,
        influencer: Influencer,
        score: MatchScore,
    ) -> str:
        """매칭 분석 프롬프트 생성"""
        platform_info = ", ".join(
            [f"{p.value}: {f:,}명" for p, f in influencer.platforms.items()]
        )

        engagement_display = (
            f"{influencer.engagement_rate * 100:.1f}%"
            if influencer.engagement_rate
            else "N/A"
        )
        min_engagement_display = (
            f"{campaign.min_engagement_rate * 100:.1f}%"
            if campaign.min_engagement_rate
            else "N/A"
        )
        max_followers_display = (
            f"{campaign.target_follower_range.max_followers:,}"
            if campaign.target_follower_range.max_followers
            else "무제한"
        )

        return f"""다음 캠페인과 인플루언서의 매칭을 분석해주세요.

## 캠페인 정보
- 이름: {campaign.name}
- 설명: {campaign.description}
- 타겟 카테고리: {', '.join(campaign.category_names)}
- 타겟 플랫폼: {', '.join(campaign.platform_names)}
- 인플루언서당 예산: {campaign.budget_per_influencer.format()}
- 목표 팔로워 범위: {campaign.target_follower_range.min_followers:,} ~ {max_followers_display}
- 최소 참여율: {min_engagement_display}

## 인플루언서 정보
- 이름: {influencer.name}
- 카테고리: {', '.join(influencer.category_names)}
- 플랫폼별 팔로워: {platform_info}
- 총 팔로워: {influencer.total_followers:,}명
- 기본 단가: {influencer.base_price.format()}
- 참여율: {engagement_display}
- 소개: {influencer.description or 'N/A'}

## 사전 계산된 점수 (100점 만점)
- 카테고리 적합성: {score.category_score:.1f}
- 예산 적합성: {score.budget_score:.1f}
- 팔로워 규모: {score.follower_score:.1f}
- 참여율: {score.engagement_score:.1f}
- 플랫폼 적합성: {score.platform_score:.1f}
- 종합 점수: {score.total_score:.1f}

위 정보를 바탕으로 이 매칭의 적합성을 분석하고, 추천 여부와 이유를 JSON 형식으로 제공해주세요."""

    @staticmethod
    def create_summary_prompt(
        campaign: Campaign,
        top_matches: List[tuple[Influencer, MatchScore]],
    ) -> str:
        """전체 추천 요약 프롬프트 생성"""
        matches_text = "\n".join(
            [
                f"{i + 1}. {inf.name} (점수: {score.total_score:.1f}, 팔로워: {inf.total_followers:,})"
                for i, (inf, score) in enumerate(top_matches)
            ]
        )

        return f"""다음 캠페인에 대한 전체 추천 요약을 작성해주세요.

## 캠페인
- 이름: {campaign.name}
- 설명: {campaign.description}

## 상위 추천 인플루언서
{matches_text}

위 매칭 결과를 바탕으로:
1. 전체적인 추천 요약 (2-3문장)
2. 추천 인플루언서들의 공통 강점
3. 캠페인 성공을 위한 제안사항

을 작성해주세요."""
