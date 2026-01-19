from typing import List, Optional
from uuid import UUID

from domain.entities.match_result import MatchResult, MatchScore
from domain.enums.match_status import MatchStatus
from application.ports.outbound.match_result_repository_port import (
    MatchResultRepositoryPort,
)
from adapters.outbound.persistence.sqlite.database import Database
from adapters.outbound.persistence.sqlite.models import MatchResultModel


class SQLiteMatchResultRepository(MatchResultRepositoryPort):
    """SQLite 매칭 결과 리포지토리 구현"""

    def __init__(self, database: Database):
        self.database = database

    def _to_entity(self, model: MatchResultModel) -> MatchResult:
        """모델을 엔티티로 변환"""
        return MatchResult(
            id=UUID(model.id),
            campaign_id=UUID(model.campaign_id),
            influencer_id=UUID(model.influencer_id),
            score=MatchScore(
                category_score=model.category_score,
                budget_score=model.budget_score,
                follower_score=model.follower_score,
                engagement_score=model.engagement_score,
                platform_score=model.platform_score,
            ),
            llm_recommendation=model.llm_recommendation,
            llm_analysis=model.llm_analysis,
            strengths=model.strengths,
            considerations=model.considerations,
            status=MatchStatus(model.status),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: MatchResult) -> MatchResultModel:
        """엔티티를 모델로 변환"""
        return MatchResultModel(
            id=str(entity.id),
            campaign_id=str(entity.campaign_id),
            influencer_id=str(entity.influencer_id),
            category_score=entity.score.category_score,
            budget_score=entity.score.budget_score,
            follower_score=entity.score.follower_score,
            engagement_score=entity.score.engagement_score,
            platform_score=entity.score.platform_score,
            total_score=entity.score.total_score,
            llm_recommendation=entity.llm_recommendation,
            llm_analysis=entity.llm_analysis,
            strengths=entity.strengths,
            considerations=entity.considerations,
            status=entity.status.value,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
        )

    def save(self, match_result: MatchResult) -> MatchResult:
        """매칭 결과 저장"""
        with self.database.get_session() as session:
            model = self._to_model(match_result)
            session.add(model)
            session.flush()
            return self._to_entity(model)

    def find_by_id(self, match_id: UUID) -> Optional[MatchResult]:
        """ID로 매칭 결과 조회"""
        with self.database.get_session() as session:
            model = (
                session.query(MatchResultModel)
                .filter(MatchResultModel.id == str(match_id))
                .first()
            )
            return self._to_entity(model) if model else None

    def find_by_campaign(self, campaign_id: UUID) -> List[MatchResult]:
        """캠페인 ID로 매칭 결과 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(MatchResultModel)
                .filter(MatchResultModel.campaign_id == str(campaign_id))
                .order_by(MatchResultModel.total_score.desc())
                .all()
            )
            return [self._to_entity(m) for m in models]

    def find_by_influencer(self, influencer_id: UUID) -> List[MatchResult]:
        """인플루언서 ID로 매칭 결과 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(MatchResultModel)
                .filter(MatchResultModel.influencer_id == str(influencer_id))
                .order_by(MatchResultModel.created_at.desc())
                .all()
            )
            return [self._to_entity(m) for m in models]

    def find_by_campaign_and_influencer(
        self, campaign_id: UUID, influencer_id: UUID
    ) -> Optional[MatchResult]:
        """캠페인 ID와 인플루언서 ID로 매칭 결과 조회"""
        with self.database.get_session() as session:
            model = (
                session.query(MatchResultModel)
                .filter(
                    MatchResultModel.campaign_id == str(campaign_id),
                    MatchResultModel.influencer_id == str(influencer_id),
                )
                .first()
            )
            return self._to_entity(model) if model else None

    def find_pending_by_campaign(self, campaign_id: UUID) -> List[MatchResult]:
        """캠페인의 대기 중인 매칭 결과 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(MatchResultModel)
                .filter(
                    MatchResultModel.campaign_id == str(campaign_id),
                    MatchResultModel.status == MatchStatus.PENDING.value,
                )
                .order_by(MatchResultModel.total_score.desc())
                .all()
            )
            return [self._to_entity(m) for m in models]

    def find_accepted_by_campaign(self, campaign_id: UUID) -> List[MatchResult]:
        """캠페인의 수락된 매칭 결과 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(MatchResultModel)
                .filter(
                    MatchResultModel.campaign_id == str(campaign_id),
                    MatchResultModel.status == MatchStatus.ACCEPTED.value,
                )
                .order_by(MatchResultModel.total_score.desc())
                .all()
            )
            return [self._to_entity(m) for m in models]

    def update(self, match_result: MatchResult) -> MatchResult:
        """매칭 결과 업데이트"""
        with self.database.get_session() as session:
            model = (
                session.query(MatchResultModel)
                .filter(MatchResultModel.id == str(match_result.id))
                .first()
            )
            if model:
                model.status = match_result.status.value
                model.updated_at = match_result.updated_at
                session.flush()
                return self._to_entity(model)
            raise ValueError(f"MatchResult not found: {match_result.id}")

    def delete_by_campaign(self, campaign_id: UUID) -> int:
        """캠페인의 모든 매칭 결과 삭제"""
        with self.database.get_session() as session:
            deleted = (
                session.query(MatchResultModel)
                .filter(MatchResultModel.campaign_id == str(campaign_id))
                .delete()
            )
            return deleted

    def count_by_campaign(self, campaign_id: UUID) -> int:
        """캠페인의 매칭 결과 수 조회"""
        with self.database.get_session() as session:
            return (
                session.query(MatchResultModel)
                .filter(MatchResultModel.campaign_id == str(campaign_id))
                .count()
            )

    def count_accepted_by_campaign(self, campaign_id: UUID) -> int:
        """캠페인의 수락된 매칭 결과 수 조회"""
        with self.database.get_session() as session:
            return (
                session.query(MatchResultModel)
                .filter(
                    MatchResultModel.campaign_id == str(campaign_id),
                    MatchResultModel.status == MatchStatus.ACCEPTED.value,
                )
                .count()
            )
