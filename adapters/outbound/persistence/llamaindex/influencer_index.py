"""LlamaIndex 기반 인플루언서 벡터 인덱스"""

import json
from typing import List, Optional

from llama_index.core import VectorStoreIndex, Document, StorageContext
from llama_index.vector_stores.chroma import ChromaVectorStore
import chromadb

from domain.entities.influencer import Influencer


class InfluencerVectorIndex:
    """인플루언서 프로필을 벡터 인덱스로 관리

    인플루언서 데이터를 임베딩하여 ChromaDB에 영구 저장하고,
    자연어 쿼리로 의미적으로 유사한 인플루언서를 검색합니다.
    """

    def __init__(self, persist_path: str = "./chroma_db"):
        self._persist_path = persist_path
        self._index: Optional[VectorStoreIndex] = None
        self._chroma_client = chromadb.PersistentClient(path=persist_path)
        self._collection = self._chroma_client.get_or_create_collection(
            "influencer_profiles"
        )
        self._vector_store = ChromaVectorStore(
            chroma_collection=self._collection
        )

    def build_index(self, influencers: List[Influencer]) -> VectorStoreIndex:
        """인플루언서 목록으로 벡터 인덱스 생성"""
        documents = []
        for influencer in influencers:
            doc = Document(
                text=f"{influencer.name}: {influencer.description}. "
                     f"카테고리: {', '.join(influencer.category_names)}. "
                     f"플랫폼: {', '.join(influencer.platform_dict.keys())}. "
                     f"팔로워: {influencer.total_followers}명. "
                     f"참여율: {influencer.engagement_rate}",
                metadata={
                    "influencer_id": str(influencer.id),
                    "base_price": float(influencer.base_price.amount),
                    "total_followers": influencer.total_followers,
                    "platforms": list(influencer.platform_dict.keys()),
                    "categories": influencer.category_names,
                },
            )
            documents.append(doc)

        storage_context = StorageContext.from_defaults(
            vector_store=self._vector_store
        )
        self._index = VectorStoreIndex.from_documents(
            documents, storage_context=storage_context
        )
        return self._index

    def get_index(self) -> VectorStoreIndex:
        """기존 ChromaDB에서 인덱스 로드 (이미 빌드된 경우)"""
        if self._index is None:
            storage_context = StorageContext.from_defaults(
                vector_store=self._vector_store
            )
            self._index = VectorStoreIndex.from_vector_store(
                vector_store=self._vector_store,
                storage_context=storage_context,
            )
        return self._index

    def query(self, query_text: str, top_k: int = 10) -> str:
        """자연어로 인플루언서 시맨틱 검색"""
        index = self.get_index()
        query_engine = index.as_query_engine(similarity_top_k=top_k)
        response = query_engine.query(query_text)
        return str(response)

    def retrieve(self, query_text: str, top_k: int = 10) -> str:
        """자연어로 인플루언서 검색 (원시 노드 결과를 JSON으로 반환)"""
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
        """인덱스 초기화 (ChromaDB 컬렉션 삭제 후 재생성)"""
        self._chroma_client.delete_collection("influencer_profiles")
        self._collection = self._chroma_client.get_or_create_collection(
            "influencer_profiles"
        )
        self._vector_store = ChromaVectorStore(
            chroma_collection=self._collection
        )
        self._index = None
