"""AI 기반 Instagram 광고글 분류기

RawPost를 받아 광고 여부를 판단하고 AdPost로 변환한다.

사용법:
    classifier = AdClassifier.from_settings(settings)
    ad_posts = classifier.classify_bulk(raw_posts, influencer_id)
"""

import json
import logging
from typing import List, Optional
from uuid import UUID

from domain.entities.ad_post import AdPost
from domain.enums.platform_type import PlatformType
from adapters.inbound.instagram.scraper_bs4 import RawPost

logger = logging.getLogger(__name__)

# 명시적 광고 태그 - AI 호출 없이 즉시 광고로 판단
EXPLICIT_AD_TAGS = {"#광고", "#협찬", "#ad", "#sponsored", "#유료광고", "#협찬받음", "#제품협찬"}

# LLM에게 전달할 분류 프롬프트
_CLASSIFY_PROMPT = """다음 Instagram 게시글이 광고/협찬 콘텐츠인지 판단해주세요.

캡션:
{caption}

해시태그: {hashtags}

판단 기준:
- #광고 #협찬 #AD #sponsored #유료광고 등 명시적 표기
- 브랜드명 + 제품 설명 + 구매 유도 패턴
- "~제공받았습니다", "~와 협업", "~파트너십" 등 표현
- 할인코드, 구매링크 포함 여부

반드시 아래 JSON 형식으로만 답변하세요 (다른 텍스트 없이):
{{
  "is_ad": true,
  "confidence": 0.95,
  "brand": "브랜드명 또는 null",
  "ad_category": "뷰티/패션/식품/여행/피트니스/테크/라이프스타일 중 하나 또는 null",
  "reason": "판단 근거 한 문장"
}}"""


class AdClassifier:
    """LLM을 사용해 Instagram 게시글의 광고 여부를 분류하는 클래스"""

    def __init__(self, llm):
        """
        Args:
            llm: LangChain ChatModel 인스턴스
                 (ChatOllama / ChatOpenAI / ChatAnthropic 모두 가능)
        """
        self._llm = llm

    # ── 생성자 ────────────────────────────────────────────────────────────

    @classmethod
    def from_settings(cls, settings) -> "AdClassifier":
        """Settings 객체로부터 AdClassifier 생성 (agent_factory와 동일한 패턴)"""
        provider = settings.llm_provider

        if provider == "ollama":
            from langchain_ollama import ChatOllama
            llm = ChatOllama(
                model=settings.llm_model or "GPT-OSS-20B",
                base_url=settings.ollama_base_url,
                temperature=0,  # 분류는 일관성이 중요하므로 temperature=0
            )
        elif provider == "openai":
            from langchain_openai import ChatOpenAI
            llm = ChatOpenAI(
                api_key=settings.openai_api_key,
                model=settings.llm_model or "gpt-4o-mini",
                temperature=0,
            )
        elif provider == "anthropic":
            from langchain_anthropic import ChatAnthropic
            llm = ChatAnthropic(
                api_key=settings.anthropic_api_key,
                model=settings.llm_model or "claude-haiku-4-5-20251001",
                temperature=0,
            )
        else:
            raise ValueError(f"지원하지 않는 LLM 프로바이더: {provider}")

        return cls(llm)

    # ── 분류 메서드 ───────────────────────────────────────────────────────

    def classify(self, raw_post: RawPost, influencer_id: UUID) -> Optional[AdPost]:
        """게시글 한 개를 분류. 광고면 AdPost 반환, 아니면 None 반환.

        흐름:
          1. 명시적 광고 태그 확인 → 있으면 즉시 AdPost 생성 (LLM 호출 안 함)
          2. 없으면 LLM에게 분류 요청
          3. LLM이 광고라고 판단하면 AdPost 생성, 아니면 None
        """
        hashtags_lower = {tag.lower() for tag in raw_post.hashtags}

        # 1단계: 명시적 태그 확인 (빠른 경로 - API 비용 절감)
        if hashtags_lower & EXPLICIT_AD_TAGS:
            logger.debug(f"명시적 태그로 광고 판단: {raw_post.post_url}")
            return self._build_ad_post(
                raw_post=raw_post,
                influencer_id=influencer_id,
                brand=None,
                ad_category=None,
                confidence=1.0,
                ai_reason="명시적 광고 태그 포함",
            )

        # 캡션이 너무 짧으면 광고일 가능성 낮음 → LLM 호출 생략
        if len(raw_post.caption.strip()) < 20:
            return None

        # 2단계: LLM 분류
        result = self._call_llm(raw_post)
        if result is None or not result.get("is_ad", False):
            return None

        return self._build_ad_post(
            raw_post=raw_post,
            influencer_id=influencer_id,
            brand=result.get("brand"),
            ad_category=result.get("ad_category"),
            confidence=float(result.get("confidence", 0.8)),
            ai_reason=result.get("reason"),
        )

    def classify_bulk(
        self,
        raw_posts: List[RawPost],
        influencer_id: UUID,
        min_confidence: float = 0.7,
    ) -> List[AdPost]:
        """게시글 여러 개를 분류하여 광고글만 반환

        Args:
            raw_posts:       스크래핑한 게시글 리스트
            influencer_id:   해당 인플루언서의 UUID
            min_confidence:  이 값 이상인 것만 광고로 채택 (기본 0.7)

        Returns:
            광고로 판단된 AdPost 리스트
        """
        ad_posts = []
        total = len(raw_posts)

        for i, raw_post in enumerate(raw_posts):
            logger.info(f"분류 중 ({i+1}/{total}): {raw_post.post_url}")
            try:
                ad_post = self.classify(raw_post, influencer_id)
                if ad_post and ad_post.confidence >= min_confidence:
                    ad_posts.append(ad_post)
            except Exception as e:
                logger.warning(f"분류 실패 (건너뜀): {raw_post.post_url} - {e}")
                continue

        logger.info(f"분류 완료: 전체 {total}개 중 광고 {len(ad_posts)}개 발견")
        return ad_posts

    # ── 내부 헬퍼 ─────────────────────────────────────────────────────────

    def _call_llm(self, raw_post: RawPost) -> Optional[dict]:
        """LLM에 광고 여부 판단 요청. JSON 파싱 실패 시 None 반환."""
        from langchain_core.messages import HumanMessage

        prompt = _CLASSIFY_PROMPT.format(
            caption=raw_post.caption[:500],  # 너무 긴 캡션은 앞 500자만 전달
            hashtags=", ".join(raw_post.hashtags),
        )

        try:
            response = self._llm.invoke([HumanMessage(content=prompt)])
            raw_text = response.content.strip()

            # JSON 블록 안에 있을 경우 추출
            if "```" in raw_text:
                raw_text = raw_text.split("```")[1]
                if raw_text.startswith("json"):
                    raw_text = raw_text[4:]

            return json.loads(raw_text)
        except json.JSONDecodeError as e:
            logger.warning(f"LLM 응답 JSON 파싱 실패: {e}")
            return None
        except Exception as e:
            logger.warning(f"LLM 호출 실패: {e}")
            return None

    def _build_ad_post(
        self,
        raw_post: RawPost,
        influencer_id: UUID,
        brand: Optional[str],
        ad_category: Optional[str],
        confidence: float,
        ai_reason: Optional[str],
    ) -> AdPost:
        """RawPost + 분류 결과 → AdPost 엔티티 생성"""
        return AdPost.create(
            influencer_id=influencer_id,
            platform=PlatformType.INSTAGRAM,
            post_url=raw_post.post_url,
            caption=raw_post.caption,
            hashtags=raw_post.hashtags,
            posted_at=raw_post.posted_at,
            brand=brand,
            ad_category=ad_category,
            confidence=confidence,
            ai_reason=ai_reason,
        )
