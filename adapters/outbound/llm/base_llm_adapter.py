from abc import ABC, abstractmethod
from typing import List
import json
import re

from application.ports.outbound.llm_service_port import (
    LLMServicePort,
    LLMMatchingRequest,
    LLMMatchingResponse,
)
from domain.entities.campaign import Campaign
from domain.entities.influencer import Influencer
from domain.entities.match_result import MatchScore


class BaseLLMAdapter(LLMServicePort, ABC):
    """LLM 어댑터 추상 기본 클래스"""

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    @abstractmethod
    def _call_api(self, messages: List[dict], temperature: float = 0.7) -> str:
        """실제 API 호출 (하위 클래스에서 구현)"""
        pass

    def analyze_match(self, request: LLMMatchingRequest) -> LLMMatchingResponse:
        """단일 매칭 분석"""
        from adapters.outbound.llm.prompts.matching_prompts import MatchingPrompts

        prompt = MatchingPrompts.create_analysis_prompt(
            campaign=request.campaign,
            influencer=request.influencer,
            score=request.pre_calculated_score,
        )

        messages = [
            {"role": "system", "content": MatchingPrompts.SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]

        response = self._call_api(messages)
        return self._parse_analysis_response(response)

    def batch_analyze_matches(
        self, requests: List[LLMMatchingRequest]
    ) -> List[LLMMatchingResponse]:
        """배치 매칭 분석"""
        # 순차 처리 (필요 시 병렬 처리로 최적화 가능)
        return [self.analyze_match(req) for req in requests]

    def generate_recommendation_summary(
        self,
        campaign: Campaign,
        top_matches: List[tuple[Influencer, MatchScore]],
    ) -> str:
        """전체 추천 요약 생성"""
        from adapters.outbound.llm.prompts.matching_prompts import MatchingPrompts

        prompt = MatchingPrompts.create_summary_prompt(campaign, top_matches)

        messages = [
            {"role": "system", "content": MatchingPrompts.SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]

        return self._call_api(messages)

    def _parse_analysis_response(self, response: str) -> LLMMatchingResponse:
        """LLM 응답 파싱"""
        # JSON 블록 추출 시도
        json_match = re.search(r"```json\s*(.*?)\s*```", response, re.DOTALL)
        if json_match:
            try:
                data = json.loads(json_match.group(1))
                return LLMMatchingResponse(
                    recommendation=data.get("recommendation", ""),
                    analysis=data.get("analysis", ""),
                    strengths=data.get("strengths", []),
                    considerations=data.get("considerations", []),
                )
            except json.JSONDecodeError:
                pass

        # JSON 직접 파싱 시도
        try:
            data = json.loads(response)
            return LLMMatchingResponse(
                recommendation=data.get("recommendation", ""),
                analysis=data.get("analysis", ""),
                strengths=data.get("strengths", []),
                considerations=data.get("considerations", []),
            )
        except json.JSONDecodeError:
            pass

        # 구조화되지 않은 응답 처리
        return LLMMatchingResponse(
            recommendation=response[:500] if len(response) > 500 else response,
            analysis=response,
            strengths=["분석 결과를 확인해주세요"],
            considerations=["상세 내용은 분석 결과를 참조해주세요"],
        )
