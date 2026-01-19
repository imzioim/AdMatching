from typing import List, Optional
from uuid import UUID
from decimal import Decimal

from domain.entities.influencer import Influencer
from domain.value_objects.category import Category
from domain.value_objects.money import Money
from domain.enums.platform_type import PlatformType
from application.ports.inbound.influencer_use_cases import InfluencerUseCases
from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort
from application.dto.influencer_dto import (
    CreateInfluencerDTO,
    UpdateInfluencerDTO,
    InfluencerResponseDTO,
)


class InfluencerService(InfluencerUseCases):
    """인플루언서 서비스 구현"""

    def __init__(self, influencer_repo: InfluencerRepositoryPort):
        self.influencer_repo = influencer_repo

    def create_influencer(self, dto: CreateInfluencerDTO) -> InfluencerResponseDTO:
        """인플루언서 등록"""
        influencer = Influencer.create(
            name=dto.name,
            email=dto.email,
            categories=dto.categories,
            platforms=dto.platforms,
            base_price=dto.base_price,
            currency=dto.currency,
            description=dto.description,
            engagement_rate=dto.engagement_rate,
        )
        saved = self.influencer_repo.save(influencer)
        return InfluencerResponseDTO.from_entity(saved)

    def get_influencer(self, influencer_id: UUID) -> Optional[InfluencerResponseDTO]:
        """인플루언서 조회"""
        influencer = self.influencer_repo.find_by_id(influencer_id)
        if influencer:
            return InfluencerResponseDTO.from_entity(influencer)
        return None

    def get_all_influencers(
        self,
        skip: int = 0,
        limit: int = 100,
        category: Optional[str] = None,
        platform: Optional[str] = None,
        min_followers: Optional[int] = None,
        max_followers: Optional[int] = None,
    ) -> List[InfluencerResponseDTO]:
        """인플루언서 목록 조회 (필터링)"""
        filters = {}
        if category:
            filters["category"] = category
        if platform:
            filters["platform"] = platform
        if min_followers is not None:
            filters["min_followers"] = min_followers
        if max_followers is not None:
            filters["max_followers"] = max_followers

        influencers = self.influencer_repo.find_all(
            skip=skip,
            limit=limit,
            filters=filters if filters else None,
        )
        return [InfluencerResponseDTO.from_entity(i) for i in influencers]

    def update_influencer(
        self, influencer_id: UUID, dto: UpdateInfluencerDTO
    ) -> InfluencerResponseDTO:
        """인플루언서 정보 수정"""
        influencer = self.influencer_repo.find_by_id(influencer_id)
        if not influencer:
            raise ValueError(f"Influencer not found: {influencer_id}")

        # 업데이트할 필드만 적용
        if dto.name is not None:
            influencer.name = dto.name
        if dto.email is not None:
            influencer.email = dto.email
        if dto.categories is not None:
            influencer.categories = Category.from_list(dto.categories)
        if dto.platforms is not None:
            influencer.platforms = {
                PlatformType.from_string(k): v for k, v in dto.platforms.items()
            }
        if dto.base_price is not None:
            currency = dto.currency if dto.currency else influencer.base_price.currency
            influencer.base_price = Money(
                amount=Decimal(str(dto.base_price)), currency=currency
            )
        if dto.description is not None:
            influencer.description = dto.description
        if dto.engagement_rate is not None:
            influencer.engagement_rate = dto.engagement_rate

        influencer.update()  # updated_at 갱신
        updated = self.influencer_repo.update(influencer)
        return InfluencerResponseDTO.from_entity(updated)

    def delete_influencer(self, influencer_id: UUID) -> bool:
        """인플루언서 삭제 (soft delete)"""
        return self.influencer_repo.delete(influencer_id)

    def search_influencers(self, query: str) -> List[InfluencerResponseDTO]:
        """인플루언서 검색"""
        influencers = self.influencer_repo.search(query)
        return [InfluencerResponseDTO.from_entity(i) for i in influencers]

    def get_influencer_count(self) -> int:
        """인플루언서 수 조회"""
        return self.influencer_repo.count()
