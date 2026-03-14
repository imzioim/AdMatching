from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional
from uuid import UUID, uuid4
from decimal import Decimal

from domain.value_objects.category import Category
from domain.value_objects.money import Money
from domain.enums.platform_type import PlatformType


# 인플루언서 한 명의 프로필, 플랫폼, 카테고리 정보를 담는 핵심 엔티티
@dataclass
class Influencer:
    """인플루언서 엔티티"""

    id: UUID                                                    # 인플루언서 고유 식별자
    name: str                                                   # 이름 (예: 김소영)
    email: str                                                  # 이메일
    categories: List[Category]                                  # 전문 카테고리 리스트 (예: [뷰티, 패션])
    platforms: Dict[PlatformType, int]                          # 플랫폼별 팔로워 수 (예: {INSTAGRAM: 15만})
    base_price: Money                                           # 광고 1건당 기본 단가
    description: Optional[str] = None                           # 자기소개 (없을 수 있음)
    engagement_rate: Optional[float] = None                     # 참여율 0.0~1.0 (없을 수 있음)
    created_at: datetime = field(default_factory=datetime.utcnow)  # 생성 일시
    updated_at: datetime = field(default_factory=datetime.utcnow)  # 수정 일시
    is_active: bool = True                                      # 활동 중 여부

    # 문자열/숫자를 커스텀 타입으로 변환하여 새 인플루언서 객체를 만드는 팩토리 메서드
    @classmethod
    def create(
        cls,
        name: str,
        email: str,
        categories: List[str],
        platforms: Dict[str, int],
        base_price: float,
        currency: str = "KRW",
        description: Optional[str] = None,
        engagement_rate: Optional[float] = None,
    ) -> "Influencer":
        """팩토리 메서드"""
        return cls(
            id=uuid4(),
            name=name,
            email=email,
            categories=Category.from_list(categories),
            platforms={PlatformType.from_string(k): v for k, v in platforms.items()},
            base_price=Money(amount=Decimal(str(base_price)), currency=currency),
            description=description,
            engagement_rate=engagement_rate,
        )

    # 모든 플랫폼의 팔로워 수를 합산하여 반환하는 프로퍼티
    @property
    def total_followers(self) -> int:
        """전체 플랫폼 팔로워 합계"""
        return sum(self.platforms.values())

    # 팔로워가 가장 많은 주력 플랫폼을 (플랫폼, 팔로워수) 튜플로 반환하는 프로퍼티
    @property
    def primary_platform(self) -> tuple[PlatformType, int]:
        """주력 플랫폼 (가장 팔로워가 많은)"""
        if not self.platforms:
            raise ValueError("No platforms registered")
        return max(self.platforms.items(), key=lambda x: x[1])

    # Category 객체 리스트에서 이름만 뽑아 문자열 리스트로 반환하는 프로퍼티
    @property
    def category_names(self) -> List[str]:
        """카테고리 이름 리스트"""
        return [c.name for c in self.categories]

    # PlatformType 키를 문자열로 변환한 딕셔너리를 반환하는 프로퍼티
    @property
    def platform_dict(self) -> Dict[str, int]:
        """플랫폼 딕셔너리 (문자열 키)"""
        return {p.value: f for p, f in self.platforms.items()}

    # 특정 Category 객체가 카테고리 리스트에 포함되어 있는지 확인
    def has_category(self, category: Category) -> bool:
        """특정 카테고리를 가지고 있는지 확인"""
        return category in self.categories

    # 카테고리 이름(문자열)으로 대소문자 무시하고 포함 여부를 확인
    def has_category_name(self, category_name: str) -> bool:
        """특정 카테고리 이름을 가지고 있는지 확인"""
        return any(c.name.lower() == category_name.lower() for c in self.categories)

    # 인플루언서의 단가가 주어진 예산 이내인지 확인
    def is_within_budget(self, budget: Money) -> bool:
        """예산 내인지 확인"""
        return self.base_price.is_within_budget(budget)

    # 특정 플랫폼을 보유하고 있는지 확인
    def has_platform(self, platform: PlatformType) -> bool:
        """특정 플랫폼을 가지고 있는지 확인"""
        return platform in self.platforms

    # 특정 플랫폼의 팔로워 수를 반환 (없으면 0)
    def get_followers_for_platform(self, platform: PlatformType) -> int:
        """특정 플랫폼의 팔로워 수 반환"""
        return self.platforms.get(platform, 0)

    # 원하는 속성만 골라서 업데이트하고 수정 시각을 자동 갱신 (id, created_at은 보호)
    def update(self, **kwargs) -> None:
        """엔티티 업데이트"""
        for key, value in kwargs.items():
            if hasattr(self, key) and key not in ("id", "created_at"):
                setattr(self, key, value)
        self.updated_at = datetime.utcnow()

    # 인플루언서를 비활성화 상태로 변경
    def deactivate(self) -> None:
        """비활성화"""
        self.is_active = False
        self.updated_at = datetime.utcnow()

    # 인플루언서를 활성화 상태로 변경
    def activate(self) -> None:
        """활성화"""
        self.is_active = True
        self.updated_at = datetime.utcnow()
