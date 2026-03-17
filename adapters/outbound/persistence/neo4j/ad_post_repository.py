"""Neo4j 기반 광고 게시글 리포지토리"""

from typing import List, Optional
from uuid import UUID
from datetime import datetime

from domain.entities.ad_post import AdPost
from domain.enums.platform_type import PlatformType
from adapters.outbound.persistence.neo4j.database import Neo4jDatabase


class AdPostRepository:
    """AdPost를 Neo4j에 저장하고 조회하는 리포지토리"""

    def __init__(self, database: Neo4jDatabase):
        self.db = database

    # ── 저장 ──────────────────────────────────────────────────────────────

    def save(self, ad_post: AdPost) -> AdPost:
        """AdPost 저장 + Influencer와 관계 연결

        Neo4j 그래프 결과:
          (Influencer {id}) -[:POSTED_AD]-> (AdPost {id})
        """
        self.db.execute_write("""
            MERGE (a:AdPost {id: $id})
            SET a.influencer_id  = $influencer_id,
                a.platform       = $platform,
                a.post_url       = $post_url,
                a.caption        = $caption,
                a.hashtags       = $hashtags,
                a.posted_at      = datetime($posted_at),
                a.brand          = $brand,
                a.ad_category    = $ad_category,
                a.confidence     = $confidence,
                a.ai_reason      = $ai_reason,
                a.created_at     = datetime($created_at)
        """, self._to_params(ad_post))

        # Influencer 노드와 관계 연결
        self.db.execute_write("""
            MATCH (i:Influencer {id: $influencer_id})
            MATCH (a:AdPost     {id: $ad_post_id})
            MERGE (i)-[:POSTED_AD]->(a)
        """, {
            "influencer_id": str(ad_post.influencer_id),
            "ad_post_id":    str(ad_post.id),
        })

        return ad_post

    def save_bulk(self, ad_posts: List[AdPost]) -> List[AdPost]:
        """여러 AdPost를 한 번에 저장"""
        for ad_post in ad_posts:
            self.save(ad_post)
        return ad_posts

    # ── 조회 ──────────────────────────────────────────────────────────────

    def find_by_influencer(
        self,
        influencer_id: UUID,
        limit: int = 50,
    ) -> List[AdPost]:
        """특정 인플루언서의 광고 게시글 전체 조회 (최신순)"""
        records = self.db.execute_query("""
            MATCH (i:Influencer {id: $influencer_id})-[:POSTED_AD]->(a:AdPost)
            RETURN a
            ORDER BY a.posted_at DESC
            LIMIT $limit
        """, {"influencer_id": str(influencer_id), "limit": limit})

        return [self._to_entity(r["a"]) for r in records]

    def find_by_influencer_and_category(
        self,
        influencer_id: UUID,
        category: str,
    ) -> List[AdPost]:
        """특정 인플루언서의 특정 카테고리 광고 게시글 조회"""
        records = self.db.execute_query("""
            MATCH (i:Influencer {id: $influencer_id})-[:POSTED_AD]->(a:AdPost)
            WHERE toLower(a.ad_category) = toLower($category)
            RETURN a
            ORDER BY a.posted_at DESC
        """, {"influencer_id": str(influencer_id), "category": category})

        return [self._to_entity(r["a"]) for r in records]

    def find_by_brand(self, brand: str) -> List[AdPost]:
        """특정 브랜드 광고를 진행한 게시글 전체 조회"""
        records = self.db.execute_query("""
            MATCH (a:AdPost)
            WHERE toLower(a.brand) CONTAINS toLower($brand)
            RETURN a
            ORDER BY a.posted_at DESC
        """, {"brand": brand})

        return [self._to_entity(r["a"]) for r in records]

    def count_by_influencer(self, influencer_id: UUID) -> int:
        """특정 인플루언서의 광고 게시글 수"""
        results = self.db.execute_query("""
            MATCH (i:Influencer {id: $influencer_id})-[:POSTED_AD]->(a:AdPost)
            RETURN count(a) as cnt
        """, {"influencer_id": str(influencer_id)})

        return results[0]["cnt"] if results else 0

    def get_brand_summary(self, influencer_id: UUID) -> List[dict]:
        """인플루언서가 광고한 브랜드 목록과 게시글 수 요약

        반환 예시:
          [{"brand": "에스티로더", "count": 3}, {"brand": "나이키", "count": 1}]
        """
        return self.db.execute_query("""
            MATCH (i:Influencer {id: $influencer_id})-[:POSTED_AD]->(a:AdPost)
            WHERE a.brand IS NOT NULL
            RETURN a.brand as brand, count(a) as count
            ORDER BY count DESC
        """, {"influencer_id": str(influencer_id)})

    # ── 내부 변환 헬퍼 ────────────────────────────────────────────────────

    def _to_params(self, ad_post: AdPost) -> dict:
        """AdPost 엔티티 → Neo4j 쿼리 파라미터"""
        return {
            "id":            str(ad_post.id),
            "influencer_id": str(ad_post.influencer_id),
            "platform":      ad_post.platform.value,
            "post_url":      ad_post.post_url,
            "caption":       ad_post.caption,
            "hashtags":      ad_post.hashtags,
            "posted_at":     ad_post.posted_at.isoformat(),
            "brand":         ad_post.brand,
            "ad_category":   ad_post.ad_category,
            "confidence":    ad_post.confidence,
            "ai_reason":     ad_post.ai_reason,
            "created_at":    ad_post.created_at.isoformat(),
        }

    def _to_entity(self, node: dict) -> AdPost:
        """Neo4j 노드 데이터 → AdPost 엔티티"""
        posted_at = node.get("posted_at")
        created_at = node.get("created_at")

        # Neo4j datetime 객체를 Python datetime으로 변환
        if hasattr(posted_at, "to_native"):
            posted_at = posted_at.to_native()
        if hasattr(created_at, "to_native"):
            created_at = created_at.to_native()

        return AdPost(
            id=UUID(node["id"]),
            influencer_id=UUID(node["influencer_id"]),
            platform=PlatformType.from_string(node["platform"]),
            post_url=node["post_url"],
            caption=node.get("caption", ""),
            hashtags=list(node.get("hashtags", [])),
            posted_at=posted_at or datetime.utcnow(),
            brand=node.get("brand"),
            ad_category=node.get("ad_category"),
            confidence=float(node.get("confidence", 1.0)),
            ai_reason=node.get("ai_reason"),
            created_at=created_at or datetime.utcnow(),
        )
