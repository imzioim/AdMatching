from dataclasses import dataclass
from decimal import Decimal
from typing import Union


@dataclass(frozen=True)
class Money:
    """금액 값 객체"""

    amount: Decimal
    currency: str = "KRW"

    def __post_init__(self):
        # Decimal로 변환
        if not isinstance(self.amount, Decimal):
            object.__setattr__(self, "amount", Decimal(str(self.amount)))
        if self.amount < 0:
            raise ValueError("Amount cannot be negative")

    @classmethod
    def of(cls, amount: Union[int, float, Decimal, str], currency: str = "KRW") -> "Money":
        """팩토리 메서드"""
        return cls(amount=Decimal(str(amount)), currency=currency)

    def __add__(self, other: "Money") -> "Money":
        if self.currency != other.currency:
            raise ValueError("Cannot add different currencies")
        return Money(amount=self.amount + other.amount, currency=self.currency)

    def __sub__(self, other: "Money") -> "Money":
        if self.currency != other.currency:
            raise ValueError("Cannot subtract different currencies")
        return Money(amount=self.amount - other.amount, currency=self.currency)

    def __mul__(self, factor: Union[int, float, Decimal]) -> "Money":
        return Money(amount=self.amount * Decimal(str(factor)), currency=self.currency)

    def __lt__(self, other: "Money") -> bool:
        if self.currency != other.currency:
            raise ValueError("Cannot compare different currencies")
        return self.amount < other.amount

    def __le__(self, other: "Money") -> bool:
        if self.currency != other.currency:
            raise ValueError("Cannot compare different currencies")
        return self.amount <= other.amount

    def __gt__(self, other: "Money") -> bool:
        if self.currency != other.currency:
            raise ValueError("Cannot compare different currencies")
        return self.amount > other.amount

    def __ge__(self, other: "Money") -> bool:
        if self.currency != other.currency:
            raise ValueError("Cannot compare different currencies")
        return self.amount >= other.amount

    def is_within_budget(self, budget: "Money") -> bool:
        """예산 내인지 확인"""
        return self <= budget

    def format(self) -> str:
        """포맷된 금액 문자열 반환"""
        if self.currency == "KRW":
            return f"{int(self.amount):,}원"
        return f"{self.amount:,.2f} {self.currency}"

    def __str__(self) -> str:
        return self.format()
