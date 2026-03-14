"""LlamaIndex 기반 Notion CSV 직접 인덱싱 파이프라인

Notion에서 수집한 인플루언서 광고 캠페인 CSV 데이터를
Neo4j Vector Index에 저장하고 시맨틱 검색에 활용합니다.
"""

import csv
import json
from typing import List, Optional

from llama_index.core import VectorStoreIndex, Document, StorageContext
from llama_index.vector_stores.neo4jvector import Neo4jVectorStore
from neo4j import GraphDatabase


def _parse_number(value: str) -> int:
    """숫자 문자열 파싱 ('확실하지 않음', 빈 값 → 0)"""
    if not value or value.strip() == "확실하지 않음":
        return 0
    try:
        return int(str(value).replace(",", "").strip())
    except ValueError:
        return 0


def _clean_value(value: str) -> str:
    """'확실하지 않음', '없음', 빈 값 정리"""
    if not value:
        return ""
    value = value.strip()
    if value in ("확실하지 않음", "없음"):
        return ""
    return value


class NotionCsvIndex:
    """Notion CSV 광고 캠페인 데이터를 벡터 인덱스로 관리

    CSV 파일에서 직접 데이터를 읽어 임베딩하여 Neo4j Vector Index에 저장하고,
    자연어 쿼리로 유사한 광고 캠페인/인플루언서를 검색합니다.
    Neo4j를 거치지 않는 직접 인덱싱 파이프라인입니다.
    """

    def __init__(
        self,
        neo4j_uri: str,
        neo4j_username: str,
        neo4j_password: str,
        csv_path: str = "./data/influencer_ads_collected_notion.csv",
    ):
        self._neo4j_uri = neo4j_uri
        self._neo4j_username = neo4j_username
        self._neo4j_password = neo4j_password
        self._csv_path = csv_path
        self._index: Optional[VectorStoreIndex] = None
        self._vector_store = Neo4jVectorStore(
            username=neo4j_username,
            password=neo4j_password,
            url=neo4j_uri,
            embedding_dimension=1024,
            index_name="notion_campaign_vector_idx",
            node_label="NotionCampaign",
        )

    def _load_csv_documents(self) -> List[Document]:
        """CSV 파일을 읽어 LlamaIndex Document로 변환"""
        documents = []

        with open(self._csv_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # instagram_handle이 없는 빈 행 스킵
                instagram_handle = row.get("instagram_handle", "").strip()
                if not instagram_handle:
                    continue

                # 필드 추출 및 정리
                influencer_name = _clean_value(row.get("influencer_name", ""))
                if not influencer_name:
                    influencer_name = instagram_handle.replace("@", "")

                category = _clean_value(row.get("category", ""))
                advertiser = _clean_value(row.get("advertiser", ""))
                industry = _clean_value(row.get("industry", ""))
                product = _clean_value(row.get("product", ""))
                product_category = _clean_value(row.get("product_category", ""))
                concept_keywords = _clean_value(row.get("concept_keywords", ""))
                content_style = _clean_value(row.get("content_style", ""))
                cta = _clean_value(row.get("cta", ""))
                offer = _clean_value(row.get("offer", ""))
                post_format = _clean_value(row.get("format", ""))
                notes = _clean_value(row.get("notes", ""))

                follower_count = _parse_number(row.get("follower_count", "0"))
                likes = _parse_number(row.get("likes", "0"))
                comments = _parse_number(row.get("comments", "0"))
                views = _parse_number(row.get("views", "0"))

                # Document 텍스트 구성
                text_parts = [
                    f"인플루언서 '{influencer_name}'({instagram_handle})",
                ]

                if advertiser:
                    industry_text = f"(업종: {industry})" if industry else ""
                    text_parts.append(
                        f"광고주 '{advertiser}'{industry_text}의 "
                        f"'{product}' 캠페인에 참여"
                    )

                if category:
                    text_parts.append(f"카테고리: {category}")

                if product_category:
                    text_parts.append(f"제품 카테고리: {product_category}")

                if concept_keywords:
                    text_parts.append(f"컨셉: {concept_keywords}")

                if post_format:
                    text_parts.append(f"콘텐츠 형식: {post_format}")

                if content_style:
                    text_parts.append(f"콘텐츠 스타일: {content_style}")

                if cta:
                    text_parts.append(f"CTA: {cta}")

                if offer:
                    text_parts.append(f"제공 혜택: {offer}")

                # 성과 데이터
                performance_parts = []
                if likes > 0:
                    performance_parts.append(f"좋아요 {likes}")
                if comments > 0:
                    performance_parts.append(f"댓글 {comments}")
                if views > 0:
                    performance_parts.append(f"조회수 {views}")
                if performance_parts:
                    text_parts.append(f"성과: {', '.join(performance_parts)}")

                if follower_count > 0:
                    text_parts.append(f"팔로워: {follower_count}명")

                if notes:
                    text_parts.append(f"비고: {notes}")

                text = ". ".join(text_parts) + "."

                doc = Document(
                    text=text,
                    metadata={
                        "influencer_name": influencer_name,
                        "instagram_handle": instagram_handle,
                        "category": category,
                        "advertiser": advertiser,
                        "product_category": product_category,
                        "likes": likes,
                        "comments": comments,
                        "views": views,
                        "follower_count": follower_count,
                    },
                )
                documents.append(doc)

        return documents

    def build_index(self) -> VectorStoreIndex:
        """CSV 데이터로 벡터 인덱스 생성"""
        documents = self._load_csv_documents()

        storage_context = StorageContext.from_defaults(
            vector_store=self._vector_store
        )
        self._index = VectorStoreIndex.from_documents(
            documents, storage_context=storage_context
        )
        print(f"Notion CSV 인덱스 생성 완료: {len(documents)}개 Document")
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
        """자연어로 Notion 광고 캠페인 데이터 질의 (자연어 요약 응답)"""
        index = self.get_index()
        query_engine = index.as_query_engine(
            similarity_top_k=top_k,
            response_mode="tree_summarize",
        )
        response = query_engine.query(query_text)
        return str(response)

    def retrieve(self, query_text: str, top_k: int = 5) -> str:
        """자연어로 유사한 광고 캠페인 검색 (유사도 점수와 함께 반환)"""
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
        """인덱스 초기화 (Neo4j에서 NotionCampaign 노드 전체 삭제)"""
        driver = GraphDatabase.driver(
            self._neo4j_uri,
            auth=(self._neo4j_username, self._neo4j_password)
        )
        with driver.session() as session:
            session.run("MATCH (n:NotionCampaign) DETACH DELETE n")
        driver.close()
        self._vector_store = Neo4jVectorStore(
            username=self._neo4j_username,
            password=self._neo4j_password,
            url=self._neo4j_uri,
            embedding_dimension=1024,
            index_name="notion_campaign_vector_idx",
            node_label="NotionCampaign",
        )
        self._index = None
