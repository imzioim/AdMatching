"""Neo4j 저장소 구현체"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime

from adapters.outbound.persistence.neo4j.database import Neo4jDatabase
from domain.entities.influencer import Influencer
from domain.entities.advertiser import Advertiser
from domain.entities.advertisement import Advertisement, AdStatus
from domain.entities.matching import Matching, MatchingStatus


class Neo4jRepository:
    """Neo4j 저장소 구현체"""

    # Neo4jDatabase 객체를 받아서 저장하는 생성자
    def __init__(self, database: Neo4jDatabase):
        self.db = database

    # ===== 노드 생성 =====

    # 인플루언서 객체를 받아 Neo4j에 Influencer 노드를 생성 (중복이면 업데이트)
    def create_influencer_node(self, influencer: Influencer) -> bool:
        query = """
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
        RETURN i
        """
        params = {
            "id": str(influencer.id),
            "name": influencer.name,
            "email": influencer.email,
            "description": influencer.description,
            "engagement_rate": influencer.engagement_rate,
            "base_price_amount": float(influencer.base_price.amount),
            "base_price_currency": influencer.base_price.currency,
            "is_active": influencer.is_active,
            "created_at": influencer.created_at.isoformat(),
            "updated_at": influencer.updated_at.isoformat(),
        }
        result = self.db.execute_write(query, params)
        return len(result) > 0

    # 광고주 객체를 받아 Neo4j에 Advertiser 노드를 생성 (중복이면 업데이트)
    def create_advertiser_node(self, advertiser: Advertiser) -> bool:
        query = """
        MERGE (a:Advertiser {id: $id})
        SET a.name = $name,
            a.industry = $industry,
            a.company_size = $company_size,
            a.contact_email = $contact_email,
            a.total_budget = $total_budget,
            a.description = $description,
            a.is_active = $is_active,
            a.created_at = datetime($created_at)
        RETURN a
        """
        params = {
            "id": str(advertiser.id),
            "name": advertiser.name,
            "industry": advertiser.industry,
            "company_size": advertiser.company_size,
            "contact_email": advertiser.contact_email,
            "total_budget": advertiser.total_budget,
            "description": advertiser.description,
            "is_active": advertiser.is_active,
            "created_at": advertiser.created_at.isoformat(),
        }
        result = self.db.execute_write(query, params)
        return len(result) > 0

    # 광고 노드를 생성하고, 해당 광고주와 CREATED_AD 관계까지 연결
    def create_advertisement_node(self, ad: Advertisement) -> bool:
        query = """
        MATCH (adv:Advertiser {id: $advertiser_id})
        MERGE (ad:Advertisement {id: $id})
        SET ad.title = $title,
            ad.concept = $concept,
            ad.item = $item,
            ad.description = $description,
            ad.budget = $budget,
            ad.start_date = date($start_date),
            ad.end_date = date($end_date),
            ad.target_follower_min = $target_follower_min,
            ad.target_follower_max = $target_follower_max,
            ad.status = $status,
            ad.created_at = datetime($created_at)
        MERGE (adv)-[:CREATED_AD]->(ad)
        RETURN ad
        """
        params = {
            "id": str(ad.id),
            "advertiser_id": str(ad.advertiser_id),
            "title": ad.title,
            "concept": ad.concept,
            "item": ad.item,
            "description": ad.description,
            "budget": ad.budget,
            "start_date": ad.start_date.isoformat(),
            "end_date": ad.end_date.isoformat(),
            "target_follower_min": ad.target_follower_min,
            "target_follower_max": ad.target_follower_max,
            "status": ad.status.value,
            "created_at": ad.created_at.isoformat(),
        }
        result = self.db.execute_write(query, params)
        return len(result) > 0

    # ===== 관계 생성 =====

    # 인플루언서와 광고 사이에 MATCHED_WITH 매칭 관계를 생성 (계약금, 상태 포함)
    def create_matching_relationship(self, matching: Matching) -> bool:
        query = """
        MATCH (i:Influencer {id: $influencer_id})
        MATCH (ad:Advertisement {id: $advertisement_id})
        MERGE (i)-[m:MATCHED_WITH {id: $id}]->(ad)
        SET m.contract_amount = $contract_amount,
            m.status = $status,
            m.matched_at = datetime($matched_at),
            m.notes = $notes
        RETURN m
        """
        params = {
            "id": str(matching.id),
            "influencer_id": str(matching.influencer_id),
            "advertisement_id": str(matching.advertisement_id),
            "contract_amount": matching.contract_amount,
            "status": matching.status.value,
            "matched_at": matching.matched_at.isoformat(),
            "notes": matching.notes,
        }
        result = self.db.execute_write(query, params)
        return len(result) > 0

    # 인플루언서를 여러 카테고리에 SPECIALIZES_IN 관계로 연결
    def connect_influencer_to_categories(
        self, influencer_id: UUID, categories: List[str]
    ) -> bool:
        query = """
        MATCH (i:Influencer {id: $influencer_id})
        UNWIND $categories AS category_name
        MERGE (c:Category {name: category_name})
        MERGE (i)-[:SPECIALIZES_IN]->(c)
        RETURN count(*) as count
        """
        result = self.db.execute_write(query, {
            "influencer_id": str(influencer_id),
            "categories": categories
        })
        return len(result) > 0

    # 인플루언서를 여러 플랫폼에 ACTIVE_ON 관계로 연결 (팔로워 수 포함)
    def connect_influencer_to_platforms(
        self, influencer_id: UUID, platforms: Dict[str, int]
    ) -> bool:
        query = """
        MATCH (i:Influencer {id: $influencer_id})
        UNWIND $platforms AS platform_data
        MERGE (p:Platform {name: platform_data.name})
        MERGE (i)-[r:ACTIVE_ON]->(p)
        SET r.follower_count = platform_data.followers
        RETURN count(*) as count
        """
        platform_list = [
            {"name": name, "followers": followers}
            for name, followers in platforms.items()
        ]
        result = self.db.execute_write(query, {
            "influencer_id": str(influencer_id),
            "platforms": platform_list
        })
        return len(result) > 0

    # 광고를 여러 카테고리에 BELONGS_TO 관계로 연결
    def connect_ad_to_categories(
        self, advertisement_id: UUID, categories: List[str]
    ) -> bool:
        query = """
        MATCH (ad:Advertisement {id: $ad_id})
        UNWIND $categories AS category_name
        MERGE (c:Category {name: category_name})
        MERGE (ad)-[:BELONGS_TO]->(c)
        RETURN count(*) as count
        """
        result = self.db.execute_write(query, {
            "ad_id": str(advertisement_id),
            "categories": categories
        })
        return len(result) > 0

    # 광고를 여러 플랫폼에 TARGETS_PLATFORM 관계로 연결
    def connect_ad_to_platforms(
        self, advertisement_id: UUID, platforms: List[str]
    ) -> bool:
        query = """
        MATCH (ad:Advertisement {id: $ad_id})
        UNWIND $platforms AS platform_name
        MERGE (p:Platform {name: platform_name})
        MERGE (ad)-[:TARGETS_PLATFORM]->(p)
        RETURN count(*) as count
        """
        result = self.db.execute_write(query, {
            "ad_id": str(advertisement_id),
            "platforms": platforms
        })
        return len(result) > 0

    # ===== Graph 쿼리 =====

    # 같은 카테고리/플랫폼을 공유하는 유사 인플루언서를 찾아서 추천
    def find_similar_influencers(
        self, influencer_id: UUID, limit: int = 5
    ) -> List[Dict[str, Any]]:
        query = """
        MATCH (target:Influencer {id: $influencer_id})-[:SPECIALIZES_IN]->(c:Category)
        MATCH (target)-[ta:ACTIVE_ON]->(p:Platform)
        MATCH (similar:Influencer)-[:SPECIALIZES_IN]->(c)
        MATCH (similar)-[sa:ACTIVE_ON]->(p)
        WHERE similar.id <> $influencer_id
          AND similar.is_active = true
        WITH similar,
             count(DISTINCT c) as shared_categories,
             count(DISTINCT p) as shared_platforms,
             avg(sa.follower_count) as avg_followers
        RETURN similar.id as id,
               similar.name as name,
               similar.engagement_rate as engagement_rate,
               shared_categories,
               shared_platforms,
               avg_followers
        ORDER BY shared_categories DESC, shared_platforms DESC
        LIMIT $limit
        """
        return self.db.execute_query(query, {
            "influencer_id": str(influencer_id),
            "limit": limit
        })

    # 광고의 카테고리/플랫폼/예산 조건에 맞는 인플루언서를 자동 추천
    def find_matching_influencers_for_ad(
        self, advertisement_id: UUID, limit: int = 10
    ) -> List[Dict[str, Any]]:
        query = """
        MATCH (ad:Advertisement {id: $advertisement_id})-[:BELONGS_TO]->(c:Category)
        MATCH (ad)-[:TARGETS_PLATFORM]->(p:Platform)
        MATCH (i:Influencer)-[:SPECIALIZES_IN]->(c)
        MATCH (i)-[a:ACTIVE_ON]->(p)
        WHERE i.is_active = true
          AND a.follower_count >= ad.target_follower_min
          AND (ad.target_follower_max IS NULL OR a.follower_count <= ad.target_follower_max)
          AND i.base_price_amount <= ad.budget
        WITH i, ad,
             count(DISTINCT c) as category_matches,
             sum(a.follower_count) as total_followers
        RETURN i.id as id,
               i.name as name,
               i.engagement_rate as engagement_rate,
               i.base_price_amount as price,
               category_matches,
               total_followers
        ORDER BY category_matches DESC, i.engagement_rate DESC
        LIMIT $limit
        """
        return self.db.execute_query(query, {
            "advertisement_id": str(advertisement_id),
            "limit": limit
        })

    # 특정 인플루언서의 과거 광고 매칭 이력을 최신순으로 조회
    def get_influencer_ad_history(
        self, influencer_id: UUID
    ) -> List[Dict[str, Any]]:
        query = """
        MATCH (i:Influencer {id: $influencer_id})-[m:MATCHED_WITH]->(ad:Advertisement)
        MATCH (ad)<-[:CREATED_AD]-(adv:Advertiser)
        RETURN adv.name as advertiser_name,
               ad.title as ad_title,
               ad.item as ad_item,
               m.contract_amount as contract_amount,
               m.status as status,
               m.matched_at as matched_at,
               m.rating as rating
        ORDER BY m.matched_at DESC
        """
        return self.db.execute_query(query, {
            "influencer_id": str(influencer_id)
        })

    # 광고주가 높은 평점을 준 인플루언서들의 공통 패턴(카테고리, 플랫폼 등)을 분석
    def get_advertiser_preference_pattern(
        self, advertiser_id: UUID
    ) -> Dict[str, Any]:
        query = """
        MATCH (adv:Advertiser {id: $advertiser_id})-[:CREATED_AD]->(ad:Advertisement)
        MATCH (i:Influencer)-[m:MATCHED_WITH]->(ad)
        WHERE m.status = '완료' AND m.rating >= 4.0
        MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
        MATCH (i)-[a:ACTIVE_ON]->(p:Platform)
        WITH adv,
             collect(DISTINCT c.name) as preferred_categories,
             collect(DISTINCT p.name) as preferred_platforms,
             avg(a.follower_count) as avg_followers,
             avg(i.engagement_rate) as avg_engagement,
             avg(m.contract_amount) as avg_contract
        RETURN preferred_categories,
               preferred_platforms,
               avg_followers,
               avg_engagement,
               avg_contract
        """
        results = self.db.execute_query(query, {
            "advertiser_id": str(advertiser_id)
        })
        return results[0] if results else {}

    # ===== 유틸리티 =====

    # 어떤 Cypher 쿼리든 직접 실행할 수 있는 범용 함수 (AI Agent가 자유 쿼리할 때 사용)
    def execute_cypher_query(
        self, query: str, parameters: Dict[str, Any] = None
    ) -> List[Dict[str, Any]]:
        return self.db.execute_query(query, parameters or {})

    # Neo4j에 저장된 모든 카테고리 이름을 리스트로 반환
    def get_all_categories(self) -> List[str]:
        query = "MATCH (c:Category) RETURN c.name as name ORDER BY c.name"
        results = self.db.execute_query(query)
        return [r["name"] for r in results]

    # Neo4j에 저장된 모든 플랫폼 이름을 리스트로 반환
    def get_all_platforms(self) -> List[str]:
        query = "MATCH (p:Platform) RETURN p.name as name ORDER BY p.name"
        results = self.db.execute_query(query)
        return [r["name"] for r in results]
