from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional
from uuid import UUID, uuid4

from domain.enums.platform_type import PlatformType


@dataclass
class AdPost:
    """인플루언서가 올린 광고 게시글 엔티티"""

    id: UUID                            # 게시글 고유 식별자
    influencer_id: UUID                 # 어느 인플루언서의 게시글인지
    platform: PlatformType              # 어떤 플랫폼의 게시글인지 (예: INSTAGRAM)
    post_url: str                       # 게시글 URL
    caption: str                        # 게시글 본문
    hashtags: List[str]                 # 해시태그 리스트 (예: ["#광고", "#뷰티"])
    posted_at: datetime                 # 게시글 작성 날짜
    brand: Optional[str] = None         # 광고한 브랜드명 (예: "에스티로더")
    ad_category: Optional[str] = None  # 광고 카테고리 (예: "뷰티", "패션")
    confidence: float = 1.0            # AI가 광고로 판단한 확신도 0.0~1.0
    ai_reason: Optional[str] = None    # AI가 광고로 판단한 근거
    created_at: datetime = field(default_factory=datetime.utcnow)  # DB 저장 시각

    @classmethod
    def create(
        cls,
        influencer_id: UUID,
        platform: PlatformType,
        post_url: str,
        caption: str,
        hashtags: List[str],
        posted_at: datetime,
        brand: Optional[str] = None,
        ad_category: Optional[str] = None,
        confidence: float = 1.0,
        ai_reason: Optional[str] = None,
    ) -> "AdPost":
        """팩토리 메서드 - UUID 자동 생성"""
        return cls(
            id=uuid4(),
            influencer_id=influencer_id,
            platform=platform,
            post_url=post_url,
            caption=caption,
            hashtags=hashtags,
            posted_at=posted_at,
            brand=brand,
            ad_category=ad_category,
            confidence=confidence,
            ai_reason=ai_reason,
        )

    @property
    def has_explicit_ad_tag(self) -> bool:
        """#광고, #협찬 등 명시적 광고 태그가 있는지 확인"""
        explicit_tags = {"#광고", "#협찬", "#ad", "#sponsored", "#유료광고", "#협찬받음"}
        return any(tag.lower() in explicit_tags for tag in self.hashtags)

    @property
    def caption_preview(self) -> str:
        """캡션 앞 100자만 반환 (UI 표시용)"""
        return self.caption[:100] + "..." if len(self.caption) > 100 else self.caption
