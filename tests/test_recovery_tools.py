"""supervisor 복구 도구 `relax_budget` 테스트 — 예산 완화가 실제로 추천에 반영되는지.

배경: 추천은 예산을 **구간 라벨**로만 쓴다(`map_input._resolve_budget`이 라벨 우선).
그런데 relax_budget이 int `budget_max`만 2배로 늘려 반환하던 시절엔, 재호출 시 라벨이
그대로라 완화가 **조용히 무시**됐다(크래시 없음). 그래서 라벨 사다리를 한 칸 올리는
방식으로 바꿨고, 아래 마지막 테스트가 "완화가 추천까지 도달하는지"를 직접 고정한다.
"""

import json

import pytest

from adapters.outbound.agent.recommendation.adapters.input_adapter import map_input
from adapters.outbound.agent.recommendation.logic.scoring import budget_max_won
from adapters.outbound.agent.supervisor.recovery_tools import relax_budget


def _relax(label=None, **kw) -> dict:
    """tool 호출 결과(JSON 문자열)를 dict로."""
    return json.loads(relax_budget.invoke({"current_budget": label, **kw}))


class Test라벨_표기_흔들림:
    """LLM은 예산 라벨을 평문에서 재타이핑해 넘긴다 — 공백·물결 변형 하나로 완화가 막히면 안 된다.

    이 방어가 없으면 `relaxed:false`가 나오고, 프롬프트가 그걸 '완화 불가'로 읽어 재시도를
    금지하므로 **예산 복구 경로 전체가 조용히 봉인**된다(옛 no-op 버그와 증상이 같다).
    """

    @pytest.mark.parametrize(
        "typo",
        [
            "10만~50만원 ",      # 후행 공백
            " 10만~50만원",      # 선행 공백
            "10만∼50만원",       # U+223C 물결 연산자
            "10만～50만원",       # U+FF5E 전각 물결
            "10만-50만원",       # 하이픈
            "10만 ~ 50만원",     # 물결 주변 공백
            "１０만~50만원",      # 전각 숫자
        ],
    )
    def test_표기가_흔들려도_정상_완화된다(self, typo):
        out = _relax(typo)
        assert out["relaxed"] is True, f"{typo!r}가 완화되지 않았다"
        assert out["budget"] == "50만~100만원"


class Test사다리_불변식:
    """사다리는 BudgetRange 선언 순서에 의존한다 — 순서/금액표가 어긋나면 완화가 폭주한다."""

    def test_사다리와_금액표의_키가_일치하고_순증가한다(self):
        from adapters.outbound.agent.supervisor.recovery_tools import _BUDGET_LADDER

        caps = [budget_max_won(b) for b in _BUDGET_LADDER]
        assert caps[-1] is None, "최상위 구간은 상한이 없어야 한다"
        assert all(c is not None for c in caps[:-1]), "금액표에 없는 구간이 사다리에 있다"
        assert all(a < b for a, b in zip(caps[:-2], caps[1:-1])), "예산 오름차순이 아니다"


class Test완화가능:
    @pytest.mark.parametrize(
        "current, expected",
        [
            ("10만원 미만", "10만~50만원"),
            ("10만~50만원", "50만~100만원"),
            ("100만~300만원", "300만~500만원"),
            ("500만~1000만원", "1000만원 이상"),
        ],
    )
    def test_한_단계_위_구간으로_올린다(self, current, expected):
        out = _relax(current)
        assert out["relaxed"] is True
        assert out["budget"] == expected

    def test_반환된_budget_max는_새_라벨과_짝이_맞는다(self):
        """라벨과 int가 어긋나면 폴백 경로에서 엉뚱한 구간으로 복원된다."""
        out = _relax("100만~300만원")
        assert out["budget_max"] == budget_max_won(out["budget"]) == 5_000_000

    def test_최상위_직전에서_올리면_상한없음을_알린다(self):
        """'1000만원 이상'은 상한이 없다(None) — 예산 필터가 사실상 풀리므로 고지해야 한다."""
        out = _relax("500만~1000만원")
        assert out["budget"] == "1000만원 이상"
        assert out["budget_max"] is None
        assert out["unbounded"] is True

    def test_라벨이_없으면_budget_max로_현재_구간을_역추론한다(self):
        """라벨이 유실된 입력에서도 완화가 가능해야 한다(옛 int 구현이 유일하게 살리던 경로)."""
        out = _relax(None, current_budget_max=3_000_000)  # '100만~300만원' 상한
        assert out["relaxed"] is True
        assert out["previous_budget"] == "100만~300만원"
        assert out["budget"] == "300만~500만원"


class Test완화불가:
    """완화 불가는 budget을 주지 않고, **원인을 reason으로 구분**해 알린다.

    구분이 없으면 단순 표기 오류까지 '완화 불가'로 읽혀 재시도가 영구 금지된다.
    """

    @pytest.mark.parametrize(
        "current, reason",
        [
            ("1000만원 이상", "at_top"),  # 이미 최상단
            ("아직 정해지지 않음", "undecided"),  # 구간 자체가 없음
            ("예산 협의 후 결정", "invalid_label"),  # BudgetRange에 없는 값
            ("", "invalid_label"),
            (None, "invalid_label"),  # LLM이 인자를 빠뜨려도 크래시 대신 안내
        ],
    )
    def test_원인별_reason을_구분해_반환한다(self, current, reason):
        out = _relax(current)
        assert out["relaxed"] is False
        assert out["reason"] == reason
        assert "budget" not in out  # 교체할 값이 없음 → supervisor가 재호출하면 안 됨
        assert out["message"]

    def test_무효_라벨에는_고를_수_있는_값을_함께_준다(self):
        """LLM이 스스로 교정할 수 있게 정답 목록을 실어 보낸다."""
        out = _relax("예산 협의 후 결정")
        assert "1000만원 이상" in out["valid_budgets"]
        assert "아직 정해지지 않음" not in out["valid_budgets"]  # 구간이 아님


def test_mock과_실제_추천_tool의_시그니처가_일치한다():
    """mock에 budget 파라미터가 없으면 mock 모드에서 완화된 라벨이 무음 폐기된다."""
    from adapters.outbound.agent.supervisor.mock.recommendation_mock import (
        call_recommendation_agent as mock_tool,
    )
    from adapters.outbound.agent.supervisor.recommendation_tool import (
        create_call_recommendation_tool,
    )

    assert set(create_call_recommendation_tool(None).args) == set(mock_tool.args)


def test_완화_결과가_추천_입력까지_반영된다():
    """회귀 고정: relax_budget → call_recommendation_agent 재호출 흐름에서 완화가 실제로 먹히는지.

    이전 구현(budget_max만 2배)에서는 라벨이 그대로라 map_input이 옛 구간을 그대로 써서
    완화가 무시됐다. 이제 라벨을 함께 교체하므로 추천이 완화된 구간을 본다.
    """
    base = {
        "ad_concept": "가을 신상", "ad_item": "수분 크림", "advertiser": "그린코스메틱",
        "ad_goal": "많은 사람에게 브랜드를 알리고 싶어요", "priority_factors": ["팔로워 수"],
    }
    original = "100만~300만원"

    # 1차 호출 — 추천이 보는 예산
    before = map_input({**base, "budget": original, "budget_max": budget_max_won(original)})
    assert before["budget"] == original

    # supervisor: budget_cut 多 → relax_budget 호출 → 반환값으로 파라미터 교체 후 재호출
    relaxed = _relax(original)
    after = map_input({**base, "budget": relaxed["budget"], "budget_max": relaxed["budget_max"]})

    assert after["budget"] == "300만~500만원"
    assert after["budget"] != before["budget"], "완화가 추천 입력에 반영되지 않았다"
