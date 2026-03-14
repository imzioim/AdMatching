"""Neo4j 데이터베이스 연결 관리자"""

from typing import Optional, List, Dict, Any
from contextlib import contextmanager
from neo4j import GraphDatabase, Driver


class Neo4jDatabase:
    """Neo4j 데이터베이스 연결 관리자"""

    # Neo4j 연결 정보를 받아서 초기화하는 생성자
    def __init__(
        self,
        uri: str,
        username: str,
        password: str,
        database: str = "neo4j"
    ):
        self.uri = uri
        self.database = database
        self._driver: Optional[Driver] = None
        self._username = username
        self._password = password

    # 드라이버가 없으면 새로 만들고, 있으면 기존 것을 반환 (Lazy initialization)
    @property
    def driver(self) -> Driver:
        if self._driver is None:
            self._driver = GraphDatabase.driver(
                self.uri,
                auth=(self._username, self._password)
            )
        return self._driver

    # Neo4j 서버에 정상 연결되는지 확인 (True/False 반환)
    def verify_connectivity(self) -> bool:
        try:
            self.driver.verify_connectivity()
            return True
        except Exception as e:
            print(f"Neo4j 연결 실패: {e}")
            return False

    # 세션을 열고, 작업 끝나면 자동으로 닫아주는 컨텍스트 매니저
    @contextmanager
    def get_session(self):
        session = self.driver.session(database=self.database)
        try:
            yield session
        finally:
            session.close()

    # 읽기 전용 Cypher 쿼리를 실행하고 결과를 딕셔너리 리스트로 반환
    def execute_query(self, query: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        with self.get_session() as session:
            result = session.run(query, parameters or {})
            return [record.data() for record in result]

    # DB 레벨 읽기 전용 트랜잭션으로 쿼리 실행 (쓰기 시도 시 DB가 직접 차단)
    def execute_read(self, query: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        with self.get_session() as session:
            result = session.execute_read(
                lambda tx: list(tx.run(query, parameters or {}))
            )
            return [record.data() for record in result]

    # 쓰기용 Cypher 쿼리를 트랜잭션으로 실행 (생성/수정/삭제)
    def execute_write(self, query: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        with self.get_session() as session:
            result = session.execute_write(
                lambda tx: list(tx.run(query, parameters or {}))
            )
            return [record.data() for record in result]

    # Neo4j 드라이버 연결을 종료하고 리소스 해제
    def close(self):
        if self._driver:
            self._driver.close()
            self._driver = None

    # with문 진입 시 자기 자신을 반환 (with Neo4jDatabase() as db 가능)
    def __enter__(self):
        return self

    # with문 종료 시 자동으로 close() 호출하여 연결 정리
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
