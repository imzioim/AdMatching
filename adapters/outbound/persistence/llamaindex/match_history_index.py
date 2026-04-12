"""LlamaIndex 기반 과거 매칭 이력 벡터 인덱스 (RAG 매칭 분석)"""

import json
from typing import List, Optional

from llama_index.core import VectorStoreIndex, Document, StorageContext
from llama_index.vector_stores.neo4jvector import Neo4jVectorStore
from neo4j import GraphDatabase


class MatchHistoryIndex:
    """과거 광고 매칭 이력을 벡터 인덱스로 관리

    과거 인플루언서-광고 매칭 이력 + 성과 데이터를 임베딩하여 Neo4j Vector Index에 저장하고,
    새로운 캠페인에 대해 유사한 과거 성공 사례를 RAG 방식으로 검색합니다.
    """

    def __init__(
        self,
        neo4j_uri: str,
        neo4j_username: str,
        neo4j_password: str,
    ):
        self._neo4j_uri = neo4j_uri
        self._neo4j_username = neo4j_username
        self._neo4j_password = neo4j_password
        self._index: Optional[VectorStoreIndex] = None
        self._vector_store = Neo4jVectorStore(
            username=neo4j_username,
            password=neo4j_password,
            url=neo4j_uri,
            embedding_dimension=1024,
            index_name="match_record_vector_idx",
            node_label="MatchRecord",
        )

    def _load_match_documents(self) -> List[Document]:
        """Neo4j에서 과거 매칭/프로모션 이력을 불러와 Document로 변환

        두 가지 데이터 소스를 병합:
        - 쿼리 1: 과거 광고 데이터 (PROMOTED 관계 - 실제 광고 집행 실적, 좋아요/댓글/조회수)
        - 쿼리 2: 플랫폼 매칭 데이터 (MATCHED_WITH 관계 - 캠페인 계약 정보, 평점)
        """
        driver = GraphDatabase.driver(
            self._neo4j_uri,
            auth=(self._neo4j_username, self._neo4j_password),
        )

        documents = []

        with driver.session() as session:
            # [쿼리 1] 과거 광고 데이터 (CollectedAdHistory): 인플루언서가 실제로 진행한 광고와 성과
            results = session.run("""
                MATCH (i:Influencer)-[:PROMOTED]->(ad:Advertisement)
                MATCH (adv:Advertiser)-[:CREATED_AD]->(ad)
                OPTIONAL MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
                WITH i, adv, ad,
                     collect(DISTINCT c.name) as categories
                RETURN i.name as influencer_name,
                       i.instagram_handle as handle,
                       i.follower_count as follower_count,
                       i.engagement_rate as engagement_rate,
                       adv.name as advertiser_name,
                       adv.industry as industry,
                       ad.product as product,
                       ad.product_category as product_category,
                       ad.concept_keywords as concept_keywords,
                       ad.likes as likes,
                       ad.comments as comments,
                       ad.views as views,
                       categories
            """)
            for record in results:
                data = record.data()

                # 광고주 불명확하거나 제품명 없는 저품질 데이터 제외
                if not data.get("product") or "확실하지 않음" in str(data.get("advertiser_name", "")):
                    continue

                categories_text = ", ".join(data["categories"]) if data["categories"] else "미분류"

                doc = Document(
                    text=f"인플루언서 '{data['influencer_name']}'({data['handle']})이 "
                         f"광고주 '{data['advertiser_name']}'(업종: {data['industry']})의 "
                         f"'{data['product']}' 캠페인에 참여. "
                         f"카테고리: {categories_text}, "
                         f"컨셉: {data['concept_keywords']}. "
                         f"성과: 좋아요 {data.get('likes', 0)}, "
                         f"댓글 {data.get('comments', 0)}, "
                         f"조회수 {data.get('views', 0)}. "
                         f"팔로워: {data.get('follower_count', 0)}명, "
                         f"참여율: {data.get('engagement_rate', 0)}.",
                    metadata={
                        "source": "collected_ad_history",
                        "influencer_name": data["influencer_name"],
                        "advertiser_name": data["advertiser_name"],
                        "product_category": data.get("product_category", ""),
                        "categories": data["categories"],
                        "likes": data.get("likes", 0),
                        "comments": data.get("comments", 0),
                        "views": data.get("views", 0),
                    },
                )
                documents.append(doc)

            # [쿼리 2] 플랫폼 매칭 데이터 (PlatformAdMatch): 매칭 계약 및 평점 데이터
            results = session.run("""
                MATCH (i:Influencer)-[m:MATCHED_WITH]->(ad:Advertisement)
                MATCH (adv:Advertiser)-[:CREATED_AD]->(ad)
                OPTIONAL MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
                WITH i, adv, ad, m,
                     collect(DISTINCT c.name) as categories
                RETURN i.name as influencer_name,
                       adv.name as advertiser_name,
                       ad.title as ad_title,
                       ad.concept as concept,
                       ad.item as item,
                       ad.budget as budget,
                       m.status as status,
                       m.contract_amount as contract_amount,
                       m.rating as rating,
                       categories
            """)
            for record in results:
                data = record.data()
                categories_text = ", ".join(data["categories"]) if data["categories"] else "미분류"

                rating_text = ""
                if data.get("rating"):
                    rating_text = f" 평점: {data['rating']}/5.0."

                doc = Document(
                    text=f"인플루언서 '{data['influencer_name']}'이 "
                         f"광고주 '{data['advertiser_name']}'의 "
                         f"'{data['ad_title']}' 캠페인에 참여. "
                         f"컨셉: {data['concept']}, 아이템: {data['item']}. "
                         f"카테고리: {categories_text}. "
                         f"예산: {data['budget']}원, "
                         f"계약금: {data['contract_amount']}원. "
                         f"매칭 상태: {data['status']}.{rating_text}",
                    metadata={
                        "source": "platform_ad_match",
                        "influencer_name": data["influencer_name"],
                        "advertiser_name": data["advertiser_name"],
                        "rating": data.get("rating", 0),
                        "status": data.get("status", ""),
                        "categories": data["categories"],
                    },
                )
                documents.append(doc)

        driver.close()
        return documents

    def build_index(self) -> VectorStoreIndex:
        """과거 매칭 이력으로 벡터 인덱스 생성"""
        documents = self._load_match_documents()

        storage_context = StorageContext.from_defaults(
            vector_store=self._vector_store
        )
        self._index = VectorStoreIndex.from_documents(
            documents, storage_context=storage_context
        )
        print(f"매칭 이력 인덱스 생성 완료: {len(documents)}개 Document")
        return self._index

    def get_index(self) -> VectorStoreIndex:
        """기존 Neo4j Vector Index에서 인덱스 로드"""
        if self._index is None:
            storage_context = StorageContext.from_defaults(
                vector_store=self._vector_store
            )
            self._index = VectorStoreIndex.from_vector_store(
                vector_store=self._vector_store,
                storage_context=storage_context,
            )
        return self._index

    def query(self, query_text: str, top_k: int = 5) -> str:
        """새 캠페인 설명을 입력하면 유사한 과거 성공 사례를 자연어로 분석"""
        index = self.get_index()
        query_engine = index.as_query_engine(
            similarity_top_k=top_k,
            response_mode="tree_summarize",
        )
        response = query_engine.query(query_text)
        return str(response)

    def retrieve(self, query_text: str, top_k: int = 5) -> str:
        """새 캠페인 설명을 입력하면 유사한 과거 매칭 이력을 유사도 점수와 함께 반환"""
        index = self.get_index()
        retriever = index.as_retriever(similarity_top_k=top_k)
        nodes = retriever.retrieve(query_text)

        results = []
        for node in nodes:
            results.append({
                "text": node.get_text(),
                "score": round(node.get_score(), 4),
                "metadata": node.metadata,
            })

        return json.dumps(results, ensure_ascii=False, indent=2)

    def reset(self) -> None:
        """인덱스 초기화 (Neo4j에서 MatchRecord 노드 전체 삭제)"""
        driver = GraphDatabase.driver(
            self._neo4j_uri,
            auth=(self._neo4j_username, self._neo4j_password)
        )
        with driver.session() as session:
            session.run("MATCH (n:MatchRecord) DETACH DELETE n")
        driver.close()
        self._vector_store = Neo4jVectorStore(
            username=self._neo4j_username,
            password=self._neo4j_password,
            url=self._neo4j_uri,
            embedding_dimension=1024,
            index_name="match_record_vector_idx",
            node_label="MatchRecord",
        )
        self._index = None
