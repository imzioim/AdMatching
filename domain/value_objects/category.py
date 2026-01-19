from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class Category:
    """카테고리 값 객체"""

    name: str

    def __post_init__(self):
        if not self.name or len(self.name.strip()) == 0:
            raise ValueError("Category name cannot be empty")
        # frozen=True이므로 object.__setattr__ 사용
        object.__setattr__(self, "name", self.name.strip())

    @classmethod
    def from_list(cls, names: List[str]) -> List["Category"]:
        """문자열 리스트에서 Category 리스트 생성"""
        return [cls(name=name.strip()) for name in names if name.strip()]

    def __str__(self) -> str:
        return self.name

    def __eq__(self, other) -> bool:
        if isinstance(other, Category):
            return self.name.lower() == other.name.lower()
        if isinstance(other, str):
            return self.name.lower() == other.lower()
        return False

    def __hash__(self) -> int:
        return hash(self.name.lower())
