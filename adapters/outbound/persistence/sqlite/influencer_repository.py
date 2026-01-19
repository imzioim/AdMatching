from typing import List, Optional
from uuid import UUID
from decimal import Decimal

from domain.entities.influencer import Influencer
from domain.value_objects.category import Category
from domain.value_objects.money import Money
from domain.enums.platform_type import PlatformType
from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort
from adapters.outbound.persistence.sqlite.database import Database
from adapters.outbound.persistence.sqlite.models import InfluencerModel


class SQLiteInfluencerRepository(InfluencerRepositoryPort):
    """SQLite 인플루언서 리포지토리 구현"""

    def __init__(self, database: Database):
        self.database = database

    def _to_entity(self, model: InfluencerModel) -> Influencer:
        """모델을 엔티티로 변환"""
        return Influencer(
            id=UUID(model.id),
            name=model.name,
            email=model.email,
            categories=Category.from_list(model.categories),
            platforms={
                PlatformType.from_string(k): v for k, v in model.platforms.items()
            },
            base_price=Money(
                amount=Decimal(str(model.base_price_amount)),
                currency=model.base_price_currency,
            ),
            description=model.description,
            engagement_rate=model.engagement_rate,
            is_active=model.is_active,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: Influencer) -> InfluencerModel:
        """엔티티를 모델로 변환"""
        return InfluencerModel(
            id=str(entity.id),
            name=entity.name,
            email=entity.email,
            categories=entity.category_names,
            platforms=entity.platform_dict,
            base_price_amount=entity.base_price.amount,
            base_price_currency=entity.base_price.currency,
            description=entity.description,
            engagement_rate=entity.engagement_rate,
            is_active=entity.is_active,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
        )

    def save(self, influencer: Influencer) -> Influencer:
        """인플루언서 저장"""
        with self.database.get_session() as session:
            model = self._to_model(influencer)
            session.add(model)
            session.flush()
            return self._to_entity(model)

    def find_by_id(self, influencer_id: UUID) -> Optional[Influencer]:
        """ID로 인플루언서 조회"""
        with self.database.get_session() as session:
            model = (
                session.query(InfluencerModel)
                .filter(
                    InfluencerModel.id == str(influencer_id),
                    InfluencerModel.is_active == True,
                )
                .first()
            )
            return self._to_entity(model) if model else None

    def find_all(
        self,
        skip: int = 0,
        limit: int = 100,
        filters: Optional[dict] = None,
    ) -> List[Influencer]:
        """모든 인플루언서 조회"""
        with self.database.get_session() as session:
            query = session.query(InfluencerModel).filter(
                InfluencerModel.is_active == True
            )

            models = query.offset(skip).limit(limit).all()
            influencers = [self._to_entity(m) for m in models]

            # 필터링 (post-processing)
            if filters:
                if "category" in filters and filters["category"]:
                    influencers = [
                        i
                        for i in influencers
                        if i.has_category_name(filters["category"])
                    ]
                if "platform" in filters and filters["platform"]:
                    platform = PlatformType.from_string(filters["platform"])
                    influencers = [i for i in influencers if i.has_platform(platform)]
                if "min_followers" in filters:
                    min_f = filters.get("min_followers", 0)
                    max_f = filters.get("max_followers")
                    influencers = [
                        i
                        for i in influencers
                        if i.total_followers >= min_f
                        and (max_f is None or i.total_followers <= max_f)
                    ]

            return influencers

    def find_by_categories(self, categories: List[str]) -> List[Influencer]:
        """카테고리로 인플루언서 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(InfluencerModel)
                .filter(InfluencerModel.is_active == True)
                .all()
            )
            categories_lower = [c.lower() for c in categories]
            return [
                self._to_entity(m)
                for m in models
                if any(cat.lower() in categories_lower for cat in m.categories)
            ]

    def find_by_platform(self, platform: str) -> List[Influencer]:
        """플랫폼으로 인플루언서 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(InfluencerModel)
                .filter(InfluencerModel.is_active == True)
                .all()
            )
            return [
                self._to_entity(m) for m in models if platform.lower() in m.platforms
            ]

    def find_by_follower_range(
        self, min_followers: int, max_followers: Optional[int]
    ) -> List[Influencer]:
        """팔로워 범위로 인플루언서 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(InfluencerModel)
                .filter(InfluencerModel.is_active == True)
                .all()
            )
            influencers = [self._to_entity(m) for m in models]
            return [
                i
                for i in influencers
                if i.total_followers >= min_followers
                and (max_followers is None or i.total_followers <= max_followers)
            ]

    def find_eligible_for_campaign(
        self,
        categories: List[str],
        platforms: List[str],
        min_followers: int,
        max_followers: Optional[int],
        max_price: float,
    ) -> List[Influencer]:
        """캠페인 조건에 맞는 인플루언서 조회"""
        with self.database.get_session() as session:
            models = (
                session.query(InfluencerModel)
                .filter(
                    InfluencerModel.is_active == True,
                    InfluencerModel.base_price_amount <= max_price,
                )
                .all()
            )

            categories_lower = [c.lower() for c in categories]
            platforms_lower = [p.lower() for p in platforms]

            result = []
            for m in models:
                entity = self._to_entity(m)

                # 카테고리 체크
                has_category = any(
                    cat.lower() in categories_lower for cat in m.categories
                )
                if not has_category:
                    continue

                # 플랫폼 체크
                has_platform = any(p.lower() in platforms_lower for p in m.platforms)
                if not has_platform:
                    continue

                # 팔로워 체크
                total = entity.total_followers
                if total < min_followers:
                    continue
                if max_followers and total > max_followers:
                    continue

                result.append(entity)

            return result

    def update(self, influencer: Influencer) -> Influencer:
        """인플루언서 업데이트"""
        with self.database.get_session() as session:
            model = (
                session.query(InfluencerModel)
                .filter(InfluencerModel.id == str(influencer.id))
                .first()
            )
            if model:
                model.name = influencer.name
                model.email = influencer.email
                model.categories = influencer.category_names
                model.platforms = influencer.platform_dict
                model.base_price_amount = influencer.base_price.amount
                model.base_price_currency = influencer.base_price.currency
                model.description = influencer.description
                model.engagement_rate = influencer.engagement_rate
                model.is_active = influencer.is_active
                model.updated_at = influencer.updated_at
                session.flush()
                return self._to_entity(model)
            raise ValueError(f"Influencer not found: {influencer.id}")

    def delete(self, influencer_id: UUID) -> bool:
        """인플루언서 삭제 (soft delete)"""
        with self.database.get_session() as session:
            model = (
                session.query(InfluencerModel)
                .filter(InfluencerModel.id == str(influencer_id))
                .first()
            )
            if model:
                model.is_active = False
                return True
            return False

    def search(self, query: str) -> List[Influencer]:
        """인플루언서 검색"""
        with self.database.get_session() as session:
            search_pattern = f"%{query}%"
            models = (
                session.query(InfluencerModel)
                .filter(
                    InfluencerModel.is_active == True,
                    (
                        InfluencerModel.name.ilike(search_pattern)
                        | InfluencerModel.description.ilike(search_pattern)
                    ),
                )
                .all()
            )
            return [self._to_entity(m) for m in models]

    def count(self, filters: Optional[dict] = None) -> int:
        """인플루언서 수 조회"""
        with self.database.get_session() as session:
            query = session.query(InfluencerModel).filter(
                InfluencerModel.is_active == True
            )
            return query.count()
