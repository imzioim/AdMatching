"""LlamaIndex 기반 인플루언서 벡터 인덱스 (Neo4j Vector Store)"""

import json
from typing import List, Optional

from llama_index.core import VectorStoreIndex, Document, StorageContext
from llama_index.vector_stores.neo4jvector import Neo4jVectorStore

from domain.entities.influencer import Influencer


class InfluencerVectorIndex:
    """인플루언서 프로필을 벡터 인덱스로 관리

    인플루언서 데이터를 임베딩하여 Neo4j Vector Index에 저장하고,
    자연어 쿼리로 의미적으로 유사한 인플루언서를 검색합니다.
    """

    def __init__(self, neo4j_uri: str, neo4j_username: str, neo4j_password: str):
        self._neo4j_uri = neo4j_uri
        self._neo4j_username = neo4j_username
        self._neo4j_password = neo4j_password
        self._index: Optional[VectorStoreIndex] = None
        self._vector_store = Neo4jVectorStore(
            username=neo4j_username,
            password=neo4j_password,
            url=neo4j_uri,
            embedding_dimension=1024,
            index_name="influencer_vector_idx",
            node_label="InfluencerEmbedding",
        )

    def build_index(self, influencers: List[Influencer]) -> VectorStoreIndex:
        """인플루언서 목록으로 벡터 인덱스 생성"""
        documents = []
        for influencer in influencers:
            # [방법 1] 전문분야를 앞에 명시해 카테고리 벡터 방향을 강화
            doc = Document(
                text=f"[전문분야: {', '.join(influencer.category_names)}] "
                     f"{influencer.name}: {influencer.description} "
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

    def query(self, query_text: str, top_k: int = 10) -> str:
        """자연어로 인플루언서 시맨틱 검색 (LLM 요약 응답)"""
        index = self.get_index()
        query_engine = index.as_query_engine(similarity_top_k=top_k)
        response = query_engine.query(query_text)
        return str(response)

    def retrieve(self, query_text: str, top_k: int = 10) -> str:
        """자연어로 인플루언서 검색 (직접 Cypher 벡터 검색 - 쿼리 임베딩 정확 적용)"""
        from llama_index.core import Settings as LlamaSettings
        from neo4j import GraphDatabase

        # 1. 쿼리 임베딩 생성 (Ollama)
        query_embedding = LlamaSettings.embed_model.get_query_embedding(query_text)

        # 2. Neo4j 직접 벡터 유사도 검색 (LlamaIndex 래퍼 우회)
        driver = GraphDatabase.driver(
            self._neo4j_uri,
            auth=(self._neo4j_username, self._neo4j_password)
        )
        results = []
        with driver.session() as session:
            records = session.run(
                "CALL db.index.vector.queryNodes($index_name, $top_k, $embedding) "
                "YIELD node, score "
                "RETURN node.text AS text, node.influencer_id AS influencer_id, score",
                index_name="influencer_vector_idx",
                top_k=top_k,
                embedding=query_embedding,
            )
            for record in records:
                results.append({
                    "text": record["text"],
                    "score": round(record["score"], 4),
                    "metadata": {"influencer_id": record["influencer_id"]},
                })
        driver.close()

        return json.dumps(results, ensure_ascii=False, indent=2)

    def retrieve_with_rerank(self, query_text: str, top_k: int = 3, candidate_k: int = 15) -> str:
        """시맨틱 + 하이브리드 + LLM 재순위 통합 검색 (가장 정확)

        방법 2 (하이브리드): 벡터 검색 후 Neo4j 그래프에서 카테고리 정보 조인
        방법 3 (LLM 재순위): candidate_k개 후보 중 LLM이 top_k명 최종 선택
        """
        from llama_index.core import Settings as LlamaSettings
        from neo4j import GraphDatabase

        # 1. 쿼리 임베딩
        query_embedding = LlamaSettings.embed_model.get_query_embedding(query_text)

        # 2. 하이브리드: 벡터 검색 + Neo4j 그래프 카테고리 조인
        driver = GraphDatabase.driver(
            self._neo4j_uri,
            auth=(self._neo4j_username, self._neo4j_password)
        )
        candidates = []
        with driver.session() as session:
            records = session.run(
                "CALL db.index.vector.queryNodes($index_name, $candidate_k, $embedding) "
                "YIELD node, score "
                "OPTIONAL MATCH (i:Influencer {id: node.influencer_id})-[:SPECIALIZES_IN]->(c:Category) "
                "WITH node, score, collect(DISTINCT c.name) AS categories "
                "RETURN node.text AS text, node.influencer_id AS influencer_id, score, categories",
                index_name="influencer_vector_idx",
                candidate_k=candidate_k,
                embedding=query_embedding,
            )
            for record in records:
                candidates.append({
                    "text": record["text"],
                    "score": round(record["score"], 4),
                    "influencer_id": record["influencer_id"],
                    "categories": list(record["categories"]),
                })
        driver.close()

        if not candidates:
            return json.dumps([], ensure_ascii=False)

        # 3. LLM 재순위: 후보 목록을 LLM에게 전달해 최적 top_k 선택
        # 프롬프트 길이 단축: "[전문분야:...] 이름: 설명" 부분만 추출
        def _short_text(full_text: str) -> str:
            text = full_text.split("] ", 1)[-1]       # "[전문분야: ...] " 접두어 제거
            return text.split(" 카테고리:")[0]         # "카테고리: ..." 이후 제거

        candidates_text = "\n".join([
            f"{i + 1}. [{', '.join(c['categories'])}] {_short_text(c['text'])} (유사도: {c['score']})"
            for i, c in enumerate(candidates)
        ])
        prompt = (
            f"다음 광고 캠페인에 가장 적합한 인플루언서 {top_k}명을 선택하세요.\n\n"
            f"캠페인 쿼리: {query_text}\n\n"
            f"선택 기준 (우선순위 순서):\n"
            f"1. [필수] 캠페인 도메인(뷰티, 테크, 피트니스 등)과 인플루언서의 전문분야가 반드시 일치해야 합니다.\n"
            f"2. 도메인이 일치하는 후보 중에서 쿼리의 세부 특성(친환경, MZ세대 등)에 가장 잘 맞는 인플루언서를 선택하세요.\n"
            f"3. 유사도 점수가 높을수록 쿼리와 의미적으로 관련성이 높습니다. 점수 차이가 클 경우 점수가 높은 후보를 우선하세요.\n\n"
            f"후보 인플루언서:\n{candidates_text}\n\n"
            f"가장 적합한 {top_k}명의 번호만 쉼표로 답하세요 (예: 2, 5, 8):"
        )
        response = str(LlamaSettings.llm.complete(prompt)).strip()

        # LLM 응답 파싱 (숫자만 추출)
        selected = []
        try:
            indices = [int(n.strip()) - 1 for n in response.split(",") if n.strip().isdigit()]
            selected = [candidates[i] for i in indices if 0 <= i < len(candidates)][:top_k]
        except Exception:
            pass
        if not selected:
            selected = candidates[:top_k]  # 파싱 실패 시 벡터 점수 순 fallback

        # 스코어 보정: LLM이 같은 도메인에서 고득점 후보를 건너뛴 경우 자동 교체
        # candidates는 Neo4j에서 score 내림차순으로 반환되므로 unselected도 score 내림차순 유지
        selected_ids = {c["influencer_id"] for c in selected}
        unselected = [c for c in candidates if c["influencer_id"] not in selected_ids]

        for i, sel in enumerate(selected):
            for j, unsel in enumerate(unselected):
                score_diff = unsel["score"] - sel["score"]
                domain_overlap = set(sel["categories"]) & set(unsel["categories"])
                # 조건 1: 같은 도메인에서 점수 차이 > 0.01 → 교체
                # 조건 2: 혼합 도메인 쿼리 대응 - 점수 차이가 매우 클 경우(> 0.04) 도메인 무관 교체
                if (score_diff > 0.01 and domain_overlap) or score_diff > 0.04:
                    selected[i], unselected[j] = unsel, sel
                    break

        results = [
            {
                "text": c["text"],
                "score": c["score"],
                "metadata": {
                    "influencer_id": c["influencer_id"],
                    "categories": c["categories"],
                },
            }
            for c in selected
        ]
        return json.dumps(results, ensure_ascii=False, indent=2)

    def reset(self) -> None:
        """인덱스 초기화 (Neo4j에서 InfluencerEmbedding 노드 및 벡터 인덱스 삭제)"""
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver(
            self._neo4j_uri,
            auth=(self._neo4j_username, self._neo4j_password)
        )
        with driver.session() as session:
            session.run("MATCH (n:InfluencerEmbedding) DETACH DELETE n")
            session.run("DROP INDEX influencer_vector_idx IF EXISTS")
        driver.close()
        self._vector_store = Neo4jVectorStore(
            username=self._neo4j_username,
            password=self._neo4j_password,
            url=self._neo4j_uri,
            embedding_dimension=1024,
            index_name="influencer_vector_idx",
            node_label="InfluencerEmbedding",
        )
        self._index = None
