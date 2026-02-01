"""Neo4j 데이터베이스 연결 관리자"""

from typing import Optional, List, Dict, Any
from contextlib import contextmanager
from neo4j import GraphDatabase, Driver


class Neo4jDatabase:
    """Neo4j 데이터베이스 연결 관리자"""

    def __init__(
        self,
        uri: str,
        username: str,
        password: str,
        database: str = "neo4j"
    ):
        """
        Neo4j 연결 초기화

        Args:
            uri: Neo4j 연결 URI (예: bolt://localhost:7687)
            username: 사용자명
            password: 비밀번호
            database: 데이터베이스 이름 (기본: neo4j)
        """
        self.uri = uri
        self.database = database
        self._driver: Optional[Driver] = None
        self._username = username
        self._password = password

    @property
    def driver(self) -> Driver:
        """드라이버 인스턴스 (Lazy initialization)"""
        if self._driver is None:
            self._driver = GraphDatabase.driver(
                self.uri,
                auth=(self._username, self._password)
            )
        return self._driver

    def verify_connectivity(self) -> bool:
        """연결 확인"""
        try:
            self.driver.verify_connectivity()
            return True
        except Exception as e:
            print(f"Neo4j 연결 실패: {e}")
            return False

    @contextmanager
    def get_session(self):
        """세션 컨텍스트 매니저"""
        session = self.driver.session(database=self.database)
        try:
            yield session
        finally:
            session.close()

    def execute_query(self, query: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """
        읽기 쿼리 실행

        Args:
            query: Cypher 쿼리
            parameters: 쿼리 파라미터

        Returns:
            쿼리 결과 리스트
        """
        with self.get_session() as session:
            result = session.run(query, parameters or {})
            return [record.data() for record in result]

    def execute_write(self, query: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """
        쓰기 쿼리 실행 (트랜잭션)

        Args:
            query: Cypher 쿼리
            parameters: 쿼리 파라미터

        Returns:
            쿼리 결과 리스트
        """
        with self.get_session() as session:
            result = session.execute_write(
                lambda tx: list(tx.run(query, parameters or {}))
            )
            return [record.data() for record in result]

    def close(self):
        """드라이버 종료"""
        if self._driver:
            self._driver.close()
            self._driver = None

    def __enter__(self):
        """Context manager 진입"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager 종료"""
        self.close()
