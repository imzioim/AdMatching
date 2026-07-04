"""추천 sub-agent가 DB에 요구하는 인터페이스(narrow port).

기존 application/ports/outbound/InfluencerRepositoryPort 와 분리한 이유:
- 그 포트는 도메인 Influencer 엔티티를 반환하는데, 추천 파이프라인은
  훨씬 풍부한 InfluencerProfile(read model)이 필요하다.
- 파이프라인이 실제로 쓰는 최소한의 조회만 노출한다.

실제 DB(Neo4j 등)는 나중에 이 포트의 구현체(어댑터) 하나만 추가하면 된다.
지금은 mocks.InMemoryRecommendationRepository 로 전부 돌릴 수 있다.
"""

from abc import ABC, abstractmethod

from adapters.outbound.agent.recommendation.logic.influencer_profile import InfluencerProfile


class RecommendationRepositoryPort(ABC):
    """추천 파이프라인용 인플루언서 조회 포트."""

    @abstractmethod
    def get_all_influencers(self) -> list[InfluencerProfile]:
        """후보 풀 전체(활동/비활동 무관)를 반환.

        build_candidate_pool이 이 전체 집합에서 '계정 활동 상태 점검'으로
        비공개/삭제/장기 비활동 계정을 걸러낸다.
        """
        raise NotImplementedError

    @abstractmethod
    def get_by_ids(self, influencer_ids: list[str]) -> list[InfluencerProfile]:
        """ID 목록으로 프로필을 조회.

        각 평가 도구가 후보의 상세 지표를 읽어올 때 사용.
        존재하지 않는 ID는 결과에서 빠진다.
        """
        raise NotImplementedError

    @abstractmethod
    def count_all(self) -> int:
        """DB 전체 인플루언서 수 (meta 통계·removed_breakdown 집계에 사용)."""
        raise NotImplementedError
