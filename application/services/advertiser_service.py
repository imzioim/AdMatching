from typing import List, Optional
from uuid import UUID
from decimal import Decimal

from domain.entities.advertiser import Advertiser
from domain.value_objects.category import Category
from domain.value_objects.money import Money
from application.ports.inbound.advertiser_use_cases import AdvertiserUseCases
from application.ports.outbound.advertiser_repository_port import AdvertiserRepositoryPort
from application.dto.advertiser_dto import (
    CreateAdvertiserDTO,
    UpdateAdvertiserDTO,
    AdvertiserResponseDTO,
)


class AdvertiserService(AdvertiserUseCases):
    """광고주 서비스 구현"""

    def __init__(self, advertiser_repo: AdvertiserRepositoryPort):
        self.advertiser_repo = advertiser_repo

    def create_advertiser(self, dto: CreateAdvertiserDTO) -> AdvertiserResponseDTO:
        """광고주 등록"""
        advertiser = Advertiser.create(
            company_name=dto.company_name,
            contact_name=dto.contact_name,
            email=dto.email,
            industry=dto.industry,
            total_budget=dto.total_budget,
            currency=dto.currency,
            description=dto.description,
            website=dto.website,
        )
        saved = self.advertiser_repo.save(advertiser)
        return AdvertiserResponseDTO.from_entity(saved)

    def get_advertiser(self, advertiser_id: UUID) -> Optional[AdvertiserResponseDTO]:
        """광고주 조회"""
        advertiser = self.advertiser_repo.find_by_id(advertiser_id)
        if advertiser:
            return AdvertiserResponseDTO.from_entity(advertiser)
        return None

    def get_all_advertisers(
        self, skip: int = 0, limit: int = 100
    ) -> List[AdvertiserResponseDTO]:
        """광고주 목록 조회"""
        advertisers = self.advertiser_repo.find_all(skip=skip, limit=limit)
        return [AdvertiserResponseDTO.from_entity(a) for a in advertisers]

    def update_advertiser(
        self, advertiser_id: UUID, dto: UpdateAdvertiserDTO
    ) -> AdvertiserResponseDTO:
        """광고주 정보 수정"""
        advertiser = self.advertiser_repo.find_by_id(advertiser_id)
        if not advertiser:
            raise ValueError(f"Advertiser not found: {advertiser_id}")

        # 업데이트할 필드만 적용
        if dto.company_name is not None:
            advertiser.company_name = dto.company_name
        if dto.contact_name is not None:
            advertiser.contact_name = dto.contact_name
        if dto.email is not None:
            advertiser.email = dto.email
        if dto.industry is not None:
            advertiser.industry = Category(name=dto.industry)
        if dto.total_budget is not None:
            currency = dto.currency if dto.currency else advertiser.total_budget.currency
            advertiser.total_budget = Money(
                amount=Decimal(str(dto.total_budget)), currency=currency
            )
        if dto.description is not None:
            advertiser.description = dto.description
        if dto.website is not None:
            advertiser.website = dto.website

        advertiser.update()  # updated_at 갱신
        updated = self.advertiser_repo.update(advertiser)
        return AdvertiserResponseDTO.from_entity(updated)

    def delete_advertiser(self, advertiser_id: UUID) -> bool:
        """광고주 삭제 (soft delete)"""
        return self.advertiser_repo.delete(advertiser_id)

    def get_advertiser_count(self) -> int:
        """광고주 수 조회"""
        return self.advertiser_repo.count()
