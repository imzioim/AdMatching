from typing import List, Optional
from uuid import UUID

from domain.entities.influencer import Influencer
from domain.entities.campaign import Campaign
from domain.entities.match_result import MatchResult, MatchScore
from application.ports.inbound.matching_use_cases import MatchingUseCases
from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort
from application.ports.outbound.campaign_repository_port import CampaignRepositoryPort
from application.ports.outbound.match_result_repository_port import (
    MatchResultRepositoryPort,
)
from application.ports.outbound.llm_service_port import LLMServicePort, LLMMatchingRequest
from application.dto.match_dto import MatchResultResponseDTO


class MatchingService(MatchingUseCases):
    """매칭 서비스 구현"""

    def __init__(
        self,
        influencer_repo: InfluencerRepositoryPort,
        campaign_repo: CampaignRepositoryPort,
        match_result_repo: MatchResultRepositoryPort,
        llm_service: LLMServicePort,
    ):
        self.influencer_repo = influencer_repo
        self.campaign_repo = campaign_repo
        self.match_result_repo = match_result_repo
        self.llm_service = llm_service

    def find_matches_for_campaign(
        self,
        campaign_id: UUID,
        max_results: int = 10,
    ) -> List[MatchResultResponseDTO]:
        """캠페인에 적합한 인플루언서 매칭"""
        # 1. 캠페인 조회
        campaign = self.campaign_repo.find_by_id(campaign_id)
        if not campaign:
            raise ValueError(f"Campaign not found: {campaign_id}")

        # 2. 기본 조건에 맞는 인플루언서 필터링
        candidates = self._filter_eligible_influencers(campaign)

        if not candidates:
            return []

        # 3. 각 후보자에 대해 점수 계산
        scored_candidates = [
            (inf, self._calculate_score(campaign, inf)) for inf in candidates
        ]

        # 4. 점수순 정렬 및 상위 N개 선택
        scored_candidates.sort(key=lambda x: x[1].total_score, reverse=True)
        top_candidates = scored_candidates[:max_results]

        # 5. LLM 분석 요청
        llm_requests = [
            LLMMatchingRequest(
                campaign=campaign,
                influencer=inf,
                pre_calculated_score=score,
            )
            for inf, score in top_candidates
        ]

        llm_responses = self.llm_service.batch_analyze_matches(llm_requests)

        # 6. 매칭 결과 생성 및 저장
        results = []
        for (inf, score), llm_response in zip(top_candidates, llm_responses):
            # 기존 매칭 결과가 있는지 확인
            existing = self.match_result_repo.find_by_campaign_and_influencer(
                campaign_id, inf.id
            )
            if existing:
                # 기존 결과가 있으면 건너뛰기 또는 업데이트
                results.append(
                    MatchResultResponseDTO.from_entity(existing, inf, campaign)
                )
                continue

            match_result = MatchResult.create(
                campaign_id=campaign_id,
                influencer_id=inf.id,
                score=score,
                llm_recommendation=llm_response.recommendation,
                llm_analysis=llm_response.analysis,
                strengths=llm_response.strengths,
                considerations=llm_response.considerations,
            )
            saved_result = self.match_result_repo.save(match_result)
            results.append(
                MatchResultResponseDTO.from_entity(saved_result, inf, campaign)
            )

        return results

    def find_campaigns_for_influencer(
        self,
        influencer_id: UUID,
        max_results: int = 10,
    ) -> List[MatchResultResponseDTO]:
        """인플루언서에게 적합한 캠페인 매칭"""
        # 1. 인플루언서 조회
        influencer = self.influencer_repo.find_by_id(influencer_id)
        if not influencer:
            raise ValueError(f"Influencer not found: {influencer_id}")

        # 2. 활성 캠페인 조회
        campaigns = self.campaign_repo.find_active()

        # 3. 적합한 캠페인 필터링 및 점수 계산
        eligible_campaigns = []
        for campaign in campaigns:
            if campaign.is_influencer_eligible(influencer):
                score = self._calculate_score(campaign, influencer)
                eligible_campaigns.append((campaign, score))

        if not eligible_campaigns:
            return []

        # 4. 점수순 정렬 및 상위 N개 선택
        eligible_campaigns.sort(key=lambda x: x[1].total_score, reverse=True)
        top_campaigns = eligible_campaigns[:max_results]

        # 5. LLM 분석 요청
        llm_requests = [
            LLMMatchingRequest(
                campaign=campaign,
                influencer=influencer,
                pre_calculated_score=score,
            )
            for campaign, score in top_campaigns
        ]

        llm_responses = self.llm_service.batch_analyze_matches(llm_requests)

        # 6. 매칭 결과 생성 및 저장
        results = []
        for (campaign, score), llm_response in zip(top_campaigns, llm_responses):
            # 기존 매칭 결과가 있는지 확인
            existing = self.match_result_repo.find_by_campaign_and_influencer(
                campaign.id, influencer_id
            )
            if existing:
                results.append(
                    MatchResultResponseDTO.from_entity(existing, influencer, campaign)
                )
                continue

            match_result = MatchResult.create(
                campaign_id=campaign.id,
                influencer_id=influencer_id,
                score=score,
                llm_recommendation=llm_response.recommendation,
                llm_analysis=llm_response.analysis,
                strengths=llm_response.strengths,
                considerations=llm_response.considerations,
            )
            saved_result = self.match_result_repo.save(match_result)
            results.append(
                MatchResultResponseDTO.from_entity(saved_result, influencer, campaign)
            )

        return results

    def get_match_result(self, match_id: UUID) -> Optional[MatchResultResponseDTO]:
        """매칭 결과 조회"""
        match_result = self.match_result_repo.find_by_id(match_id)
        if not match_result:
            return None

        influencer = self.influencer_repo.find_by_id(match_result.influencer_id)
        campaign = self.campaign_repo.find_by_id(match_result.campaign_id)

        if influencer and campaign:
            return MatchResultResponseDTO.from_entity(match_result, influencer, campaign)
        return None

    def get_match_history(
        self,
        campaign_id: Optional[UUID] = None,
        influencer_id: Optional[UUID] = None,
    ) -> List[MatchResultResponseDTO]:
        """매칭 히스토리 조회"""
        if campaign_id:
            match_results = self.match_result_repo.find_by_campaign(campaign_id)
            campaign = self.campaign_repo.find_by_id(campaign_id)
        elif influencer_id:
            match_results = self.match_result_repo.find_by_influencer(influencer_id)
            campaign = None
        else:
            return []

        results = []
        for match_result in match_results:
            influencer = self.influencer_repo.find_by_id(match_result.influencer_id)
            if campaign_id:
                c = campaign
            else:
                c = self.campaign_repo.find_by_id(match_result.campaign_id)

            if influencer and c:
                results.append(
                    MatchResultResponseDTO.from_entity(match_result, influencer, c)
                )

        return results

    def accept_match(self, match_id: UUID) -> MatchResultResponseDTO:
        """매칭 수락"""
        match_result = self.match_result_repo.find_by_id(match_id)
        if not match_result:
            raise ValueError(f"Match result not found: {match_id}")

        match_result.accept()
        updated = self.match_result_repo.update(match_result)

        influencer = self.influencer_repo.find_by_id(updated.influencer_id)
        campaign = self.campaign_repo.find_by_id(updated.campaign_id)

        return MatchResultResponseDTO.from_entity(updated, influencer, campaign)

    def reject_match(self, match_id: UUID) -> MatchResultResponseDTO:
        """매칭 거절"""
        match_result = self.match_result_repo.find_by_id(match_id)
        if not match_result:
            raise ValueError(f"Match result not found: {match_id}")

        match_result.reject()
        updated = self.match_result_repo.update(match_result)

        influencer = self.influencer_repo.find_by_id(updated.influencer_id)
        campaign = self.campaign_repo.find_by_id(updated.campaign_id)

        return MatchResultResponseDTO.from_entity(updated, influencer, campaign)

    def get_match_count_by_campaign(self, campaign_id: UUID) -> int:
        """캠페인별 매칭 수 조회"""
        return self.match_result_repo.count_by_campaign(campaign_id)

    def get_accepted_count_by_campaign(self, campaign_id: UUID) -> int:
        """캠페인별 수락된 매칭 수 조회"""
        return self.match_result_repo.count_accepted_by_campaign(campaign_id)

    def _filter_eligible_influencers(self, campaign: Campaign) -> List[Influencer]:
        """캠페인 기본 조건에 맞는 인플루언서 필터링"""
        # 카테고리로 1차 필터링
        category_names = campaign.category_names
        candidates = self.influencer_repo.find_by_categories(category_names)

        # 캠페인 조건으로 2차 필터링
        eligible = [inf for inf in candidates if campaign.is_influencer_eligible(inf)]

        return eligible

    def _calculate_score(self, campaign: Campaign, influencer: Influencer) -> MatchScore:
        """매칭 점수 계산"""
        # 1. 카테고리 점수 (0-100)
        campaign_categories = set(c.name.lower() for c in campaign.target_categories)
        influencer_categories = set(c.name.lower() for c in influencer.categories)
        overlap = campaign_categories.intersection(influencer_categories)
        category_score = (
            (len(overlap) / len(campaign_categories)) * 100
            if campaign_categories
            else 0
        )

        # 2. 예산 점수 (0-100)
        budget = float(campaign.budget_per_influencer.amount)
        price = float(influencer.base_price.amount)
        if price <= budget:
            # 예산 내: 예산의 70-100% 사용하면 최적
            usage_ratio = price / budget
            if usage_ratio >= 0.7:
                budget_score = 100
            else:
                budget_score = 70 + (usage_ratio / 0.7) * 30
        else:
            # 예산 초과: 초과 비율에 따라 감점
            over_ratio = (price - budget) / budget
            budget_score = max(0, 100 - over_ratio * 100)
        budget_score = max(0, min(100, budget_score))

        # 3. 팔로워 점수 (0-100)
        followers = influencer.total_followers
        min_f = campaign.target_follower_range.min_followers
        max_f = campaign.target_follower_range.max_followers or min_f * 10

        if min_f <= followers <= max_f:
            # 범위 내: 중간값에 가까울수록 높은 점수
            mid = (min_f + max_f) / 2
            distance_ratio = abs(followers - mid) / mid
            follower_score = 100 - (distance_ratio * 20)  # 최대 20점 감점
        elif followers < min_f:
            # 범위 미만
            follower_score = (followers / min_f) * 70
        else:
            # 범위 초과
            follower_score = max(60, 100 - ((followers - max_f) / max_f * 40))
        follower_score = max(0, min(100, follower_score))

        # 4. 참여율 점수 (0-100)
        if influencer.engagement_rate and campaign.min_engagement_rate:
            if influencer.engagement_rate >= campaign.min_engagement_rate:
                # 기준 충족: 기준의 몇 배인지에 따라 점수
                ratio = influencer.engagement_rate / campaign.min_engagement_rate
                engagement_score = min(100, 70 + ratio * 15)
            else:
                # 기준 미달
                engagement_score = (
                    influencer.engagement_rate / campaign.min_engagement_rate
                ) * 70
        elif influencer.engagement_rate:
            # 캠페인에 기준이 없는 경우
            engagement_score = min(100, influencer.engagement_rate * 1000)  # 0.1 = 100점
        else:
            # 데이터 없으면 중립
            engagement_score = 50
        engagement_score = max(0, min(100, engagement_score))

        # 5. 플랫폼 점수 (0-100)
        target_platforms = set(campaign.target_platforms)
        influencer_platforms = set(influencer.platforms.keys())
        platform_overlap = target_platforms.intersection(influencer_platforms)
        platform_score = (
            (len(platform_overlap) / len(target_platforms)) * 100
            if target_platforms
            else 0
        )

        return MatchScore(
            category_score=category_score,
            budget_score=budget_score,
            follower_score=follower_score,
            engagement_score=engagement_score,
            platform_score=platform_score,
        )
