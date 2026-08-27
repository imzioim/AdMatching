"""supervisor의 관측성(langfuse) config가 추천 파이프라인까지 내려가는지 — trace 단절 방지.

배경
----
`AgentService._build_invoke_config()`가 `callbacks=[langfuse_handler]`를 넣어 supervisor를
실행하는데, `recommend()`가 안쪽 그래프를 부를 때 config를 **새로 만들면** 그 callbacks가
끊긴다. 그러면 추천 구간이 trace에서 통째로 사라진다 — 정작 가장 오래 걸리는 구간이다.

PR #13 체크리스트의 '⚪ langfuse trace 단절'이 이것이고, #14가 supervisor→추천을 실배선하며
실제 결함이 됐다(그전엔 mock이라 중첩 그래프를 아예 안 불렀다).

LLM은 부르지 않는다 — 확인하려는 건 config가 어디까지 흐르는가이지 추천 품질이 아니다.
"""

import pytest
from langchain.tools import ToolRuntime

from adapters.outbound.agent.recommendation import recommendation_agent_factory as RAF
from adapters.outbound.agent.recommendation.recommendation_agent_factory import _child_config
from adapters.outbound.agent.supervisor.campaign_context import CampaignContext
from adapters.outbound.agent.supervisor.recommendation_tool import (
    create_call_recommendation_tool,
)

_HANDLER = object()  # langfuse handler 자리에 놓는 표식 — 동일성만 본다


class Test_child_config:
    """무엇을 물려받고 무엇을 버리는지 — 통째로 물려받으면 체크포인트가 엉킨다."""

    def test_부모의_callbacks를_물려받는다(self):
        config = _child_config(100, {"callbacks": [_HANDLER]})
        assert config["callbacks"] == [_HANDLER]

    def test_recursion_limit은_추천_자신의_값을_쓴다(self):
        """추천 파이프라인이 supervisor보다 스텝이 많다 — 부모 값을 물려받으면 안 된다."""
        config = _child_config(100, {"callbacks": [_HANDLER], "recursion_limit": 25})
        assert config["recursion_limit"] == 100

    @pytest.mark.parametrize("key", ["configurable", "run_id", "tags", "metadata"])
    def test_부모의_런타임_내부_키는_물려받지_않는다(self, key):
        """thread_id·checkpoint_ns가 담긴 configurable을 넘기면 중첩 그래프가 부모의
        체크포인트 자리를 덮어쓸 수 있다. 관측성에 필요한 건 callbacks뿐이다."""
        config = _child_config(100, {"callbacks": [_HANDLER], key: "부모것"})
        assert key not in config

    @pytest.mark.parametrize("parent", [None, {}, {"callbacks": None}, {"callbacks": []}])
    def test_물려받을_게_없으면_callbacks_키_자체가_없다(self, parent):
        """빈 리스트를 넣으면 langchain이 '콜백 없음'을 명시한 것으로 볼 수 있어, 아예 뺀다."""
        assert "callbacks" not in _child_config(100, parent)


@pytest.fixture
def invoked(monkeypatch) -> dict:
    """create_recommendation_agent를 가로채 안쪽 invoke가 받은 config를 잡아둔다."""
    seen: dict = {}

    class _FakeAgent:
        def invoke(self, payload, config=None):
            seen["config"] = config
            return {"files": {}}  # /recommendation.json 없음 → _empty_result

    monkeypatch.setattr(RAF, "create_recommendation_agent", lambda **kwargs: _FakeAgent())
    return seen


_BRIEF = {
    "ad_concept": "친환경 스킨케어 런칭",
    "ad_item": "비건 수분크림",
    "advertiser": "그린뷰티",
    "ad_goal": "많은 사람에게 브랜드를 알리고 싶어요",
    "priority_factors": ["참여율 (Engagement Rate)"],
    "budget": "100만~300만원",
}


class Test추천_실행까지_내려간다:
    def test_parent_config의_callbacks가_안쪽_invoke에_실린다(self, invoked):
        RAF.run_recommendation(None, parent_config={"callbacks": [_HANDLER]}, **_BRIEF)
        assert invoked["config"]["callbacks"] == [_HANDLER]

    def test_안_넘기면_종전대로_recursion_limit만_간다(self, invoked):
        """기존 호출부(테스트·직접 호출)가 깨지지 않아야 한다."""
        RAF.run_recommendation(None, **_BRIEF)
        assert invoked["config"] == {"recursion_limit": 100}


class Testsupervisor_tool이_config를_넘긴다:
    """이 배선이 빠지면 위 기능이 있어도 실제 경로에서는 trace가 끊긴다."""

    def test_runtime의_config를_parent_config로_넘긴다(self, monkeypatch):
        seen: dict = {}

        def fake_run(repo, *, parent_config=None, **request):
            seen["parent_config"] = parent_config
            return {"recommendations": [], "waitlist": {"tier1": [], "tier2": []}, "meta": {}}

        import adapters.outbound.agent.supervisor.recommendation_tool as RT

        monkeypatch.setattr(RT, "run_recommendation", fake_run)
        tool = create_call_recommendation_tool(repo=None)
        tool.invoke(
            {
                "target_categories": ["Beauty"],
                "preferred_platforms": ["instagram"],
                "runtime": ToolRuntime(
                    state={},
                    context=CampaignContext(ad_concept="c", ad_item="i", advertiser="a"),
                    config={"callbacks": [_HANDLER], "configurable": {"thread_id": "t"}},
                    stream_writer=None,
                    tool_call_id=None,
                    store=None,
                ),
            }
        )
        assert seen["parent_config"] is not None, "tool이 runtime.config를 안 넘겼다"
        assert seen["parent_config"]["callbacks"] == [_HANDLER]
