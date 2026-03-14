"""Neo4j 기반 인플루언서 리포지토리 (InfluencerRepositoryPort 구현)"""

from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID
from datetime import datetime

from domain.entities.influencer import Influencer
from domain.value_objects.category import Category
from domain.value_objects.money import Money
from domain.enums.platform_type import PlatformType
from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort
from adapters.outbound.persistence.neo4j.database import Neo4jDatabase


class Neo4jInfluencerRepository(InfluencerRepositoryPort):
    """Neo4j 인플루언서 리포지토리 구현"""

    def __init__(self, database: Neo4jDatabase):
        self.db = database

    def _to_entity(self, node_data: dict, categories: List[str], platforms: List[dict]) -> Influencer:
        """Neo4j 노드 데이터를 Influencer 엔티티로 변환

        - 플랫폼 타입 문자열을 PlatformType Enum으로 변환 (변환 실패 시 해당 플랫폼 스킵)
        - Neo4j DateTime 객체를 Python datetime으로 변환 (to_native() 호출)
        """
        platform_dict = {}
        for p in platforms:
            if p.get("platform") and p.get("followers") is not None:
                try:
                    platform_type = PlatformType.from_string(p["platform"])
                    platform_dict[platform_type] = int(p["followers"])
                except Exception:
                    pass

        created_at = node_data.get("created_at")
        updated_at = node_data.get("updated_at")
        if hasattr(created_at, "to_native"):
            created_at = created_at.to_native()
        if hasattr(updated_at, "to_native"):
            updated_at = updated_at.to_native()

        return Influencer(
            id=UUID(node_data["id"]),
            name=node_data["name"],
            email=node_data.get("email", ""),
            categories=Category.from_list([c for c in categories if c]),
            platforms=platform_dict,
            base_price=Money(
                amount=Decimal(str(node_data.get("base_price_amount", 0))),
                currency=node_data.get("base_price_currency", "KRW"),
            ),
            description=node_data.get("description"),
            engagement_rate=node_data.get("engagement_rate"),
            is_active=node_data.get("is_active", True),
            created_at=created_at or datetime.utcnow(),
            updated_at=updated_at or datetime.utcnow(),
        )

    def _records_to_entities(self, records: List[dict]) -> List[Influencer]:
        """쿼리 결과 레코드 리스트를 Influencer 엔티티 리스트로 변환"""
        entities = []
        seen_ids = set()
        for record in records:
            node = dict(record["i"])
            influencer_id = node.get("id")
            if influencer_id in seen_ids:
                continue
            seen_ids.add(influencer_id)
            categories = record.get("categories", [])
            platforms = record.get("platforms", [])
            try:
                entities.append(self._to_entity(node, categories, platforms))
            except Exception:
                pass
        return entities

    def save(self, influencer: Influencer) -> Influencer:
        """인플루언서 저장"""
        now = datetime.utcnow().isoformat()
        self.db.execute_write("""
            MERGE (i:Influencer {id: $id})
            SET i.name = $name,
                i.email = $email,
                i.description = $description,
                i.engagement_rate = $engagement_rate,
                i.base_price_amount = $base_price_amount,
                i.base_price_currency = $base_price_currency,
                i.is_active = $is_active,
                i.created_at = datetime($created_at),
                i.updated_at = datetime($updated_at)
        """, {
            "id": str(influencer.id),
            "name": influencer.name,
            "email": influencer.email,
            "description": influencer.description,
            "engagement_rate": influencer.engagement_rate,
            "base_price_amount": float(influencer.base_price.amount),
            "base_price_currency": influencer.base_price.currency,
            "is_active": influencer.is_active,
            "created_at": now,
            "updated_at": now,
        })

        for category_name in influencer.category_names:
            self.db.execute_write("""
                MATCH (i:Influencer {id: $id})
                MERGE (c:Category {name: $category_name})
                MERGE (i)-[:SPECIALIZES_IN]->(c)
            """, {"id": str(influencer.id), "category_name": category_name})

        for platform_type, follower_count in influencer.platforms.items():
            self.db.execute_write("""
                MATCH (i:Influencer {id: $id})
                MERGE (p:Platform {name: $platform_name})
                MERGE (i)-[r:ACTIVE_ON]->(p)
                SET r.follower_count = $follower_count
            """, {
                "id": str(influencer.id),
                "platform_name": platform_type.value,
                "follower_count": follower_count,
            })

        return influencer

    def find_by_id(self, influencer_id: UUID) -> Optional[Influencer]:
        """ID로 인플루언서 조회"""
        records = self.db.execute_query("""
            MATCH (i:Influencer {id: $id, is_active: true})
            OPTIONAL MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
            OPTIONAL MATCH (i)-[r:ACTIVE_ON]->(p:Platform)
            RETURN i,
                   collect(DISTINCT c.name) as categories,
                   collect(DISTINCT {platform: p.name, followers: r.follower_count}) as platforms
        """, {"id": str(influencer_id)})

        entities = self._records_to_entities(records)
        return entities[0] if entities else None

    def find_all(self, skip: int = 0, limit: int = 100, filters: Optional[dict] = None) -> List[Influencer]:
        """활성 인플루언서 조회 (is_active=true인 것만, 페이지네이션 지원)

        filters 옵션 (DB 조회 후 메모리에서 적용):
          - category: 카테고리명 포함 여부
          - platform: 플랫폼 일치 여부
          - min_followers / max_followers: 전체 팔로워 합계 범위
        """
        records = self.db.execute_query("""
            MATCH (i:Influencer {is_active: true})
            OPTIONAL MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
            OPTIONAL MATCH (i)-[r:ACTIVE_ON]->(p:Platform)
            RETURN i,
                   collect(DISTINCT c.name) as categories,
                   collect(DISTINCT {platform: p.name, followers: r.follower_count}) as platforms
            SKIP $skip LIMIT $limit
        """, {"skip": skip, "limit": limit})

        influencers = self._records_to_entities(records)

        if filters:
            if filters.get("category"):
                influencers = [i for i in influencers if i.has_category_name(filters["category"])]
            if filters.get("platform"):
                platform = PlatformType.from_string(filters["platform"])
                influencers = [i for i in influencers if i.has_platform(platform)]
            if "min_followers" in filters:
                min_f = filters.get("min_followers", 0)
                max_f = filters.get("max_followers")
                influencers = [
                    i for i in influencers
                    if i.total_followers >= min_f and (max_f is None or i.total_followers <= max_f)
                ]

        return influencers

    def find_by_categories(self, categories: List[str]) -> List[Influencer]:
        """카테고리로 인플루언서 조회"""
        categories_lower = [c.lower() for c in categories]
        records = self.db.execute_query("""
            MATCH (i:Influencer {is_active: true})-[:SPECIALIZES_IN]->(c:Category)
            WHERE toLower(c.name) IN $categories
            OPTIONAL MATCH (i)-[:SPECIALIZES_IN]->(allC:Category)
            OPTIONAL MATCH (i)-[r:ACTIVE_ON]->(p:Platform)
            RETURN DISTINCT i,
                   collect(DISTINCT allC.name) as categories,
                   collect(DISTINCT {platform: p.name, followers: r.follower_count}) as platforms
        """, {"categories": categories_lower})

        return self._records_to_entities(records)

    def find_by_platform(self, platform: str) -> List[Influencer]:
        """플랫폼으로 인플루언서 조회"""
        records = self.db.execute_query("""
            MATCH (i:Influencer {is_active: true})-[:ACTIVE_ON]->(p:Platform)
            WHERE toLower(p.name) = toLower($platform)
            OPTIONAL MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
            OPTIONAL MATCH (i)-[rAll:ACTIVE_ON]->(allP:Platform)
            RETURN DISTINCT i,
                   collect(DISTINCT c.name) as categories,
                   collect(DISTINCT {platform: allP.name, followers: rAll.follower_count}) as platforms
        """, {"platform": platform})

        return self._records_to_entities(records)

    def find_by_follower_range(self, min_followers: int, max_followers: Optional[int]) -> List[Influencer]:
        """팔로워 범위로 인플루언서 조회 (전체 팔로워 합계 기준)"""
        records = self.db.execute_query("""
            MATCH (i:Influencer {is_active: true})
            OPTIONAL MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
            OPTIONAL MATCH (i)-[r:ACTIVE_ON]->(p:Platform)
            WITH i, collect(DISTINCT c.name) as categories,
                 collect(DISTINCT {platform: p.name, followers: r.follower_count}) as platforms,
                 sum(r.follower_count) as total_followers
            WHERE total_followers >= $min_followers
              AND ($max_followers IS NULL OR total_followers <= $max_followers)
            RETURN i, categories, platforms
        """, {"min_followers": min_followers, "max_followers": max_followers})

        return self._records_to_entities(records)

    def find_eligible_for_campaign(
        self,
        categories: List[str],
        platforms: List[str],
        min_followers: int,
        max_followers: Optional[int],
        max_price: float,
    ) -> List[Influencer]:
        """캠페인 조건에 맞는 인플루언서 조회"""
        categories_lower = [c.lower() for c in categories]
        platforms_lower = [p.lower() for p in platforms]

        records = self.db.execute_query("""
            MATCH (i:Influencer {is_active: true})
            WHERE i.base_price_amount <= $max_price
            MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
            WHERE toLower(c.name) IN $categories
            MATCH (i)-[r:ACTIVE_ON]->(p:Platform)
            WHERE toLower(p.name) IN $platforms
            OPTIONAL MATCH (i)-[:SPECIALIZES_IN]->(allC:Category)
            OPTIONAL MATCH (i)-[rAll:ACTIVE_ON]->(allP:Platform)
            WITH i,
                 collect(DISTINCT allC.name) as categories,
                 collect(DISTINCT {platform: allP.name, followers: rAll.follower_count}) as platforms,
                 sum(r.follower_count) as total_followers
            WHERE total_followers >= $min_followers
              AND ($max_followers IS NULL OR total_followers <= $max_followers)
            RETURN DISTINCT i, categories, platforms
        """, {
            "categories": categories_lower,
            "platforms": platforms_lower,
            "min_followers": min_followers,
            "max_followers": max_followers,
            "max_price": max_price,
        })

        return self._records_to_entities(records)

    def update(self, influencer: Influencer) -> Influencer:
        """인플루언서 업데이트"""
        now = datetime.utcnow().isoformat()
        self.db.execute_write("""
            MATCH (i:Influencer {id: $id})
            SET i.name = $name,
                i.email = $email,
                i.description = $description,
                i.engagement_rate = $engagement_rate,
                i.base_price_amount = $base_price_amount,
                i.base_price_currency = $base_price_currency,
                i.is_active = $is_active,
                i.updated_at = datetime($updated_at)
        """, {
            "id": str(influencer.id),
            "name": influencer.name,
            "email": influencer.email,
            "description": influencer.description,
            "engagement_rate": influencer.engagement_rate,
            "base_price_amount": float(influencer.base_price.amount),
            "base_price_currency": influencer.base_price.currency,
            "is_active": influencer.is_active,
            "updated_at": now,
        })
        return influencer

    def delete(self, influencer_id: UUID) -> bool:
        """인플루언서 삭제 (soft delete)"""
        results = self.db.execute_write("""
            MATCH (i:Influencer {id: $id})
            SET i.is_active = false
            RETURN i
        """, {"id": str(influencer_id)})
        return len(results) > 0

    def search(self, query: str) -> List[Influencer]:
        """이름 또는 설명으로 인플루언서 검색"""
        pattern = f"(?i).*{query}.*"
        records = self.db.execute_query("""
            MATCH (i:Influencer {is_active: true})
            WHERE i.name =~ $pattern OR i.description =~ $pattern
            OPTIONAL MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
            OPTIONAL MATCH (i)-[r:ACTIVE_ON]->(p:Platform)
            RETURN i,
                   collect(DISTINCT c.name) as categories,
                   collect(DISTINCT {platform: p.name, followers: r.follower_count}) as platforms
        """, {"pattern": pattern})

        return self._records_to_entities(records)

    def count(self, filters: Optional[dict] = None) -> int:
        """인플루언서 수 조회"""
        results = self.db.execute_query("""
            MATCH (i:Influencer {is_active: true})
            RETURN count(i) as cnt
        """, {})
        return results[0]["cnt"] if results else 0
