from enum import Enum


class PlatformType(Enum):
    """소셜 미디어 플랫폼 타입"""

    INSTAGRAM = "instagram"
    YOUTUBE = "youtube"
    TIKTOK = "tiktok"
    BLOG = "blog"
    TWITTER = "twitter"

    @classmethod
    def from_string(cls, value: str) -> "PlatformType":
        """문자열에서 PlatformType으로 변환"""
        value_lower = value.lower()
        for platform in cls:
            if platform.value == value_lower:
                return platform
        raise ValueError(f"Unknown platform: {value}")

    @classmethod
    def all_values(cls) -> list[str]:
        """모든 플랫폼 값 리스트 반환"""
        return [p.value for p in cls]
