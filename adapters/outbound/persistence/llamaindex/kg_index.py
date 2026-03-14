"""LlamaIndex 기반 Neo4j Knowledge Graph 인덱스"""

from typing import Optional, List

from llama_index.core import KnowledgeGraphIndex, StorageContext, Document
from llama_index.graph_stores.neo4j import Neo4jGraphStore
from neo4j import GraphDatabase  # _load_graph_documents에서 사용


class KnowledgeGraphQueryIndex:
    """Neo4j Knowledge Graph를 LlamaIndex로 래핑하여 자연어 질의를 지원

    기존 Neo4j에 저장된 그래프 데이터를 Document로 변환하여 인덱싱하고,
    Cypher 쿼리를 직접 작성하지 않고 자연어로 그래프를 탐색합니다.
    """

    def __init__(self, neo4j_uri: str, neo4j_username: str, neo4j_password: str):
        self._neo4j_uri = neo4j_uri
        self._neo4j_username = neo4j_username
        self._neo4j_password = neo4j_password
        self._graph_store = Neo4jGraphStore(
            username=neo4j_username,
            password=neo4j_password,
            url=neo4j_uri,
        )
        self._index: Optional[KnowledgeGraphIndex] = None

    def _load_graph_documents(self) -> List[Document]:
        """Neo4j에서 기존 관계 데이터를 불러와 Document로 변환

        세 가지 데이터를 순서대로 로드:
        1) 인플루언서 프로필: 이름, 핸들, 전문 카테고리, 활동 플랫폼, 팔로워 수, 참여율
        2) Notion 임포트 스키마 (과거 광고 실적): PROMOTED 관계, 좋아요/댓글/조회수
        3) Repository 스키마 (캠페인 매칭): MATCHED_WITH 관계, 계약금/평점/상태
        """
        driver = GraphDatabase.driver(
            self._neo4j_uri,
            auth=(self._neo4j_username, self._neo4j_password),
        )

        documents = []

        with driver.session() as session:
            # [쿼리 1] 인플루언서 프로필: 이름, 핸들, 전문 카테고리, 활동 플랫폼, 팔로워 수, 참여율
            results = session.run("""
                MATCH (i:Influencer)-[:SPECIALIZES_IN]->(c:Category)
                OPTIONAL MATCH (i)-[:ACTIVE_ON]->(p:Platform)
                WITH i, collect(DISTINCT c.name) as categories,
                     collect(DISTINCT p.name) as platforms
                RETURN i.name as name, i.id as id,
                       i.instagram_handle as handle,
                       i.engagement_rate as engagement_rate,
                       i.follower_count as follower_count,
                       categories, platforms
            """)
            for record in results:
                data = record.data()
                platforms_text = ", ".join(
                    p for p in data["platforms"] if p
                )
                doc = Document(
                    text=f"인플루언서 '{data['name']}'({data['handle']})은(는) "
                         f"{', '.join(data['categories'])} 카테고리 전문이며, "
                         f"{platforms_text}에서 활동합니다. "
                         f"팔로워: {data['follower_count']}명, "
                         f"참여율: {data['engagement_rate']}.",
                    metadata={"node_type": "influencer", "influencer_id": data["id"]},
                )
                documents.append(doc)

            # [쿼리 2] 과거 광고 실적(Notion): 광고주/제품/컨셉, 성과(좋아요/댓글/조회수), 참여 인플루언서
            results = session.run("""
                MATCH (adv:Advertiser)-[:CREATED_AD]->(ad:Advertisement)
                OPTIONAL MATCH (i:Influencer)-[:PROMOTED]->(ad)
                WITH adv, ad, collect(DISTINCT i.name) as promoters
                RETURN adv.name as advertiser, adv.industry as industry,
                       ad.product as product,
                       ad.product_category as product_category,
                       ad.concept_keywords as concept_keywords,
                       ad.likes as likes, ad.comments as comments,
                       ad.views as views,
                       promoters
            """)
            for record in results:
                data = record.data()
                promoters_text = ""
                promoter_names = [n for n in data["promoters"] if n]
                if promoter_names:
                    promoters_text = (
                        f" 프로모션 참여 인플루언서: "
                        f"{', '.join(promoter_names)}."
                    )

                engagement_text = ""
                if data.get("likes") or data.get("comments") or data.get("views"):
                    engagement_text = (
                        f" 성과: 좋아요 {data.get('likes', 0)}, "
                        f"댓글 {data.get('comments', 0)}, "
                        f"조회수 {data.get('views', 0)}."
                    )

                doc = Document(
                    text=f"광고주 '{data['advertiser']}'(업종: {data['industry']})이 "
                         f"'{data['product']}' 제품 광고를 생성함. "
                         f"카테고리: {data['product_category']}, "
                         f"컨셉: {data['concept_keywords']}."
                         f"{engagement_text}{promoters_text}",
                    metadata={
                        "node_type": "advertisement",
                        "advertiser": data["advertiser"],
                    },
                )
                documents.append(doc)

            # [쿼리 3] 캠페인 매칭(Repository): 광고주 캠페인 정보, 매칭된 인플루언서, 계약 상태/금액/평점
            results = session.run("""
                MATCH (i:Influencer)-[m:MATCHED_WITH]->(ad:Advertisement)
                MATCH (adv:Advertiser)-[:CREATED_AD]->(ad)
                OPTIONAL MATCH (ad)-[:BELONGS_TO]->(c:Category)
                OPTIONAL MATCH (ad)-[:TARGETS_PLATFORM]->(p:Platform)
                WITH i, adv, ad, m,
                     collect(DISTINCT c.name) as categories,
                     collect(DISTINCT p.name) as platforms
                RETURN i.name as influencer, adv.name as advertiser,
                       ad.title as title, ad.concept as concept,
                       ad.item as item, ad.budget as budget,
                       m.status as status,
                       m.contract_amount as contract_amount,
                       m.rating as rating,
                       categories, platforms
            """)
            for record in results:
                data = record.data()
                categories_text = ", ".join(data["categories"]) if data["categories"] else "미지정"
                platforms_text = ", ".join(data["platforms"]) if data["platforms"] else "미지정"

                rating_text = ""
                if data.get("rating"):
                    rating_text = f" 평점: {data['rating']}점."

                doc = Document(
                    text=f"광고주 '{data['advertiser']}'이 '{data['title']}' 캠페인을 등록함. "
                         f"컨셉: {data['concept']}, 아이템: {data['item']}, "
                         f"예산: {data['budget']}원. "
                         f"타겟 카테고리: {categories_text}, 타겟 플랫폼: {platforms_text}. "
                         f"인플루언서 '{data['influencer']}'과 매칭됨 "
                         f"(상태: {data['status']}, 계약금: {data['contract_amount']}원).{rating_text}",
                    metadata={
                        "node_type": "matching",
                        "advertiser": data["advertiser"],
                        "influencer": data["influencer"],
                    },
                )
                documents.append(doc)

        driver.close()
        return documents

    def build_index(self) -> KnowledgeGraphIndex:
        """Neo4j 기존 데이터를 Document로 변환하여 KG 인덱스 생성"""
        documents = self._load_graph_documents()

        storage_context = StorageContext.from_defaults(
            graph_store=self._graph_store
        )
        self._index = KnowledgeGraphIndex.from_documents(
            documents,
            storage_context=storage_context,
            include_embeddings=True,
            max_triplets_per_chunk=10,
        )
        return self._index

    def load_existing(self) -> KnowledgeGraphIndex:
        """기존 Neo4j 트리플에서 인덱스 로드 (LLM 재추출 없음)"""
        storage_context = StorageContext.from_defaults(
            graph_store=self._graph_store
        )
        self._index = KnowledgeGraphIndex(
            nodes=[],
            storage_context=storage_context,
            include_embeddings=True,
        )
        return self._index

    def get_index(self) -> KnowledgeGraphIndex:
        """인덱스 반환 (없으면 빌드)"""
        if self._index is None:
            self.build_index()
        return self._index

    def query(self, query_text: str) -> str:
        """자연어로 Knowledge Graph 질의"""
        index = self.get_index()

        query_engine = index.as_query_engine(
            include_text=True,
            response_mode="tree_summarize",
        )
        response = query_engine.query(query_text)
        return str(response)
