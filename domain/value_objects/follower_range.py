from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class FollowerRange:
    """팔로워 수 범위 값 객체"""

    min_followers: int
    max_followers: Optional[int] = None

    def __post_init__(self):
        if self.min_followers < 0:
            raise ValueError("Minimum followers cannot be negative")
        if self.max_followers is not None and self.max_followers < self.min_followers:
            raise ValueError("Maximum followers cannot be less than minimum")

    def contains(self, follower_count: int) -> bool:
        """주어진 팔로워 수가 범위 내인지 확인"""
        if self.max_followers is None:
            return follower_count >= self.min_followers
        return self.min_followers <= follower_count <= self.max_followers

    @classmethod
    def nano(cls) -> "FollowerRange":
        """나노 인플루언서: 1K-10K"""
        return cls(min_followers=1_000, max_followers=10_000)

    @classmethod
    def micro(cls) -> "FollowerRange":
        """마이크로 인플루언서: 10K-100K"""
        return cls(min_followers=10_000, max_followers=100_000)

    @classmethod
    def macro(cls) -> "FollowerRange":
        """매크로 인플루언서: 100K-1M"""
        return cls(min_followers=100_000, max_followers=1_000_000)

    @classmethod
    def mega(cls) -> "FollowerRange":
        """메가 인플루언서: 1M+"""
        return cls(min_followers=1_000_000, max_followers=None)

    @classmethod
    def custom(cls, min_followers: int, max_followers: Optional[int] = None) -> "FollowerRange":
        """커스텀 범위"""
        return cls(min_followers=min_followers, max_followers=max_followers)

    def format(self) -> str:
        """포맷된 범위 문자열 반환"""
        min_str = f"{self.min_followers:,}"
        if self.max_followers is None:
            return f"{min_str}명 이상"
        return f"{min_str}명 ~ {self.max_followers:,}명"

    def __str__(self) -> str:
        return self.format()
