from typing import List, Optional
from uuid import UUID
from decimal import Decimal

from domain.entities.advertiser import Advertiser
from domain.value_objects.category import Category
from domain.value_objects.money import Money
from application.ports.outbound.advertiser_repository_port import AdvertiserRepositoryPort
from adapters.outbound.persistence.sqlite.database import Database
from adapters.outbound.persistence.sqlite.models import AdvertiserModel


class SQLiteAdvertiserRepository(AdvertiserRepositoryPort):
    """SQLite 광고주 리포지토리 구현"""

    def __init__(self, database: Database):
        self.database = database

    def _to_entity(self, model: AdvertiserModel) -> Advertiser:
        """모델을 엔티티로 변환"""
        return Advertiser(
            id=UUID(model.id),
            company_name=model.company_name,
            contact_name=model.contact_name,
            email=model.email,
            industry=Category(name=model.industry),
            total_budget=Money(
                amount=Decimal(str(model.total_budget_amount)),
                currency=model.total_budget_currency,
            ),
            description=model.description,
            website=model.website,
            is_active=model.is_active,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: Advertiser) -> AdvertiserModel:
        """엔티티를 모델로 변환"""
        return AdvertiserModel(
            id=str(entity.id),
            company_name=entity.company_name,
            contact_name=entity.contact_name,
            email=entity.email,
            industry=entity.industry_name,
            total_budget_amount=entity.total_budget.amount,
            total_budget_currency=entity.total_budget.currency,
            description=entity.description,
            website=entity.website,
            is_active=entity.is_active,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
        )

    def save(self, advertiser: Advertiser) -> Advertiser:
        """광고주 저장"""
        with self.database.get_session() as session:
            model = self._to_model(advertiser)
            session.add(model)
            session.flush()
            return self._to_entity(model)

    def find_by_id(self, advertiser_id: UUID) -> Optional[Advertiser]:
        """ID로 광고주 조회"""
        with self.database.get_session() as session:
            model = (
                session.query(AdvertiserModel)
                .filter(
                    AdvertiserModel.id == str(advertiser_id),
                    AdvertiserModel.is_active == True,
                )
                .first()
            )
            return self._to_entity(model) if model else None

    def find_all(self, skip: int = 0, limit: int = 100) -> List[Advertiser]:
        """모든 광고주 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(AdvertiserModel)
                .filter(AdvertiserModel.is_active == True)
                .offset(skip)
                .limit(limit)
                .all()
            )
            return [self._to_entity(m) for m in models]

    def find_by_industry(self, industry: str) -> List[Advertiser]:
        """산업군으로 광고주 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(AdvertiserModel)
                .filter(
                    AdvertiserModel.is_active == True,
                    AdvertiserModel.industry.ilike(f"%{industry}%"),
                )
                .all()
            )
            return [self._to_entity(m) for m in models]

    def find_by_email(self, email: str) -> Optional[Advertiser]:
        """이메일로 광고주 조회"""
        with self.database.get_session() as session:
            model = (
                session.query(AdvertiserModel)
                .filter(
                    AdvertiserModel.email == email,
                    AdvertiserModel.is_active == True,
                )
                .first()
            )
            return self._to_entity(model) if model else None

    def update(self, advertiser: Advertiser) -> Advertiser:
        """광고주 업데이트"""
        with self.database.get_session() as session:
            model = (
                session.query(AdvertiserModel)
                .filter(AdvertiserModel.id == str(advertiser.id))
                .first()
            )
            if model:
                model.company_name = advertiser.company_name
                model.contact_name = advertiser.contact_name
                model.email = advertiser.email
                model.industry = advertiser.industry_name
                model.total_budget_amount = advertiser.total_budget.amount
                model.total_budget_currency = advertiser.total_budget.currency
                model.description = advertiser.description
                model.website = advertiser.website
                model.is_active = advertiser.is_active
                model.updated_at = advertiser.updated_at
                session.flush()
                return self._to_entity(model)
            raise ValueError(f"Advertiser not found: {advertiser.id}")

    def delete(self, advertiser_id: UUID) -> bool:
        """광고주 삭제 (soft delete)"""
        with self.database.get_session() as session:
            model = (
                session.query(AdvertiserModel)
                .filter(AdvertiserModel.id == str(advertiser_id))
                .first()
            )
            if model:
                model.is_active = False
                return True
            return False

    def count(self) -> int:
        """광고주 수 조회"""
        with self.database.get_session() as session:
            return (
                session.query(AdvertiserModel)
                .filter(AdvertiserModel.is_active == True)
                .count()
            )
