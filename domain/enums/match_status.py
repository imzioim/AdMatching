from enum import Enum


class MatchStatus(Enum):
    """매칭 상태"""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
