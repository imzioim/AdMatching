"""UI 입력이 supervisor LLM을 거치지 않고 tool에 도달하는지.

왜 이 테스트가 있나
-------------------
종전에는 폼 선택값(예산 구간·제외 유형 등)을 사용자 메시지 평문에 적어 보냈고, supervisor
LLM이 그걸 읽어 tool 인자로 **다시 타이핑**했다. LLM을 지난 값은 복사가 아니라 **재생성**
이라, 예산 라벨의 물결 한 글자(`~`→`∼`)만 달라져도 라벨이 무효가 되고 '아직 정해지지 않음'
(상한 없음)으로 떨어져 **예산 조건이 통째로 사라진다**. 크래시가 없어 더 안 보인다.

이제 요청별 context로 tool에 직접 넣는다. 여기서 고정하는 건 두 가지다:
  1. context 값이 추천까지 그대로 도달한다
  2. 복구 도구가 바꾼 값만 인자로 덮어쓴다(그 외에는 광고주 선택이 유지된다)

그리고 되돌아가지 않도록, 사용자 메시지에 폼 선택값이 다시 실리지 않는지도 함께 본다.
"""

import pytest
from langchain.tools import ToolRuntime

from adapters.outbound.agent.supervisor import recommendation_tool as RT
from adapters.outbound.agent.supervisor.campaign_context import CampaignContext
from adapters.outbound.agent.supervisor.recommendation_tool import (
    create_call_recommendation_tool,
)

_CONTEXT = CampaignContext(
    ad_concept="가을 신상 스킨케어 런칭",
    ad_item="수분 크림",
    advertiser="그린코스메틱",
    ad_goal="많은 사람에게 브랜드를 알리고 싶어요",
    priority_factors=("참여율 (Engagement Rate)",),
    budget="100만~300만원",
    budget_max=3_000_000,
    content_format=("피드",),
    post_duration="1개월",
    exclude_types=("광고 게시물 비율이 높은 계정", "팔로워 수 대비 참여율이 낮은 계정"),
    competitor_brands=("내추럴뷰티",),
)


def _runtime(context) -> ToolRuntime:
    """graph 밖에서 tool을 단독 호출할 때 쓰는 최소 runtime."""
    return ToolRuntime(
        state={}, context=context, config={}, stream_writer=None, tool_call_id=None, store=None
    )


@pytest.fixture
def captured(monkeypatch) -> dict:
    """run_recommendation을 가로채 추천이 실제로 받은 입력을 잡아둔다.

    실제 파이프라인은 LLM(Ollama)을 타므로 여기선 경계까지만 본다 — 확인하려는 건
    '값이 제대로 전달되는가'이지 추천 품질이 아니다.
    """
    seen: dict = {}

    def fake_run(repo, **kwargs):
        seen.update(kwargs)
        return {"recommendations": [], "waitlist": {"tier1": [], "tier2": []}, "meta": {}}

    monkeypatch.setattr(RT, "run_recommendation", fake_run)
    return seen


def _call(captured, context=_CONTEXT, **overrides) -> dict:
    tool = create_call_recommendation_tool(repo=None)
    tool.invoke({
        "target_categories": ["Beauty"],
        "preferred_platforms": ["instagram"],
        "runtime": _runtime(context),
        **overrides,
    })
    return captured


class Test광고주_입력이_LLM을_거치지_않고_도달한다:
    @pytest.mark.parametrize(
        "key, expected",
        [
            ("budget", "100만~300만원"),
            ("budget_max", 3_000_000),
            ("ad_goal", "많은 사람에게 브랜드를 알리고 싶어요"),
            ("priority_factors", ["참여율 (Engagement Rate)"]),
            ("content_format", ["피드"]),
            ("post_duration", "1개월"),
            ("competitor_brands", ["내추럴뷰티"]),
            ("ad_concept", "가을 신상 스킨케어 런칭"),
            ("advertiser", "그린코스메틱"),
        ],
    )
    def test_인자로_넘기지_않아도_전달된다(self, captured, key, expected):
        """LLM은 이 값들을 인자로 받지 않는다 — 넘길 방법이 없는데도 도달해야 한다."""
        assert _call(captured)[key] == expected

    def test_LLM이_넘기는_건_추출값뿐이다(self):
        """tool 시그니처에 폼 선택값이 남아 있으면 LLM이 또 타이핑하게 된다."""
        args = set(create_call_recommendation_tool(repo=None).args)
        assert args == {
            "target_categories", "preferred_platforms",   # parse가 추출
            "target_audience", "ad_themes", "content_tone",  # parse가 추출
            "budget", "exclude_types",                    # 재시도 전용 override
        }


class Test복구_도구가_바꾼_값만_덮어쓴다:
    def test_예산_완화_라벨이_광고주_선택을_이긴다(self, captured):
        seen = _call(captured, budget="300만~500만원")
        assert seen["budget"] == "300만~500만원"

    def test_완화된_라벨에서_상한_금액을_다시_구한다(self, captured):
        """LLM이 라벨과 금액을 따로 넘기면 둘이 어긋날 수 있다 — 금액은 라벨에서 파생시킨다."""
        seen = _call(captured, budget="300만~500만원")
        assert seen["budget_max"] == 5_000_000  # context의 3,000,000이 아니다

    def test_표기가_흔들린_완화_라벨도_받아준다(self, captured):
        """supervisor가 라벨을 재타이핑하는 유일하게 남은 경로다 — 여기선 흔들릴 수 있다."""
        seen = _call(captured, budget="300만∼500만원")  # 유니코드 물결
        assert seen["budget"] == "300만~500만원"
        assert seen["budget_max"] == 5_000_000

    def test_알아볼_수_없는_완화는_무시하고_광고주_예산을_지킨다(self, captured):
        """가장 관대한 쪽으로 떨어지면 안 된다.

        그대로 흘려보내면 상한이 None이 되는데 그건 '무제한'이라, 완화하려다
        **예산 필터를 통째로 푸는** 셈이 된다. 완화 요청을 무시하는 편이 낫다.
        """
        seen = _call(captured, budget="적당히 올려줘")
        assert seen["budget"] == "100만~300만원"      # 광고주 선택 유지
        assert seen["budget_max"] == 3_000_000        # None(무제한)이 아니다

    def test_최상위_구간_완화는_상한_없음이_정상이다(self, captured):
        """'1000만원 이상'의 상한 None은 유효한 값이다 — 위 무효 케이스와 구분한다."""
        seen = _call(captured, budget="1000만원 이상")
        assert seen["budget"] == "1000만원 이상"
        assert seen["budget_max"] is None

    def test_제외_유형_완화가_반영된다(self, captured):
        seen = _call(captured, exclude_types=["광고 게시물 비율이 높은 계정"])
        assert seen["exclude_types"] == ["광고 게시물 비율이 높은 계정"]

    def test_빈_목록도_완화로_인정한다(self, captured):
        """전부 덜어내는 것도 유효한 복구다 — None(미지정)과 구분해야 한다."""
        assert _call(captured, exclude_types=[])["exclude_types"] == []

    def test_넘기지_않으면_광고주_선택이_유지된다(self, captured):
        seen = _call(captured)
        assert seen["budget"] == "100만~300만원"
        assert seen["exclude_types"] == list(_CONTEXT.exclude_types)


class Test없어도_죽지_않는다:
    def test_context가_없으면_빈_값으로_떨어진다(self, captured):
        """이 통로는 UI 경로의 최적화이지 필수 계약이 아니다 — 빠지면 값이 비어야지 죽으면 안 된다."""
        seen = _call(captured, context=None)
        assert seen["budget"] is None
        assert seen["exclude_types"] == []
        assert seen["ad_concept"] == ""


class Test사용자_메시지에_폼_선택값을_다시_싣지_않는다:
    """되돌아가는 걸 막는 회귀 방어 — 평문에 적히면 LLM이 다시 타이핑하게 된다."""

    def test_구조화_입력_블록이_없다(self):
        from application.services.agent_service import AgentInput, AgentService

        service = object.__new__(AgentService)
        service.use_supervisor = True
        text = AgentService._format_input(service, AgentInput(
            ad_concept="가을 런칭", ad_item="수분크림", advertiser="그린코스메틱",
            ad_goal="많은 사람에게 브랜드를 알리고 싶어요",
            priority_factors=["참여율 (Engagement Rate)"],
            budget_max=500_000, budget="10만~50만원",
            min_followers=10_000, max_followers=100_000,
            content_format=["피드"], post_duration="1개월",
            exclude_types=["광고 게시물 비율이 높은 계정"], competitor_brands=["내추럴뷰티"],
        ))

        # LLM이 옮겨 적을 수 있는 형태(키: 값)로 남아 있으면 안 된다
        for key in ("budget_max:", "priority_factors:", "content_format:", "post_duration:",
                    "exclude_types:", "competitor_brands:", "구조화 입력"):
            assert key not in text, f"{key!r}가 아직 평문에 있다 — LLM이 재타이핑하게 된다"

    def test_판단에_필요한_자유_텍스트는_남는다(self):
        """1단계 입력 분류(공격/범위 외)를 하려면 사람이 쓴 내용은 읽어야 한다."""
        from application.services.agent_service import AgentInput, AgentService

        service = object.__new__(AgentService)
        service.use_supervisor = True
        text = AgentService._format_input(service, AgentInput(
            ad_concept="가을 런칭", ad_item="수분크림", advertiser="그린코스메틱",
            ad_goal="많은 사람에게 브랜드를 알리고 싶어요", priority_factors=["팔로워 수"],
            budget_max=None, budget=None, min_followers=None, max_followers=None,
            content_format=None, post_duration=None, exclude_types=None, competitor_brands=None,
        ))
        assert "가을 런칭" in text and "수분크림" in text and "그린코스메틱" in text
