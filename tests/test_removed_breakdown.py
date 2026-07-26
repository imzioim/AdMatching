"""rank_and_shortlist의 meta.removed_breakdown 집계 테스트.

supervisor의 복구 전략(expand_categories / relax_budget / exclude_types 완화)이 전부
이 4개 수치로 분기한다(supervisor_prompts.py 3단계). 수치가 틀리면 크래시 없이 엉뚱한
복구를 하거나 아무 복구도 못 하므로 통합의 급소다.

rank_and_shortlist는 VFS(StateBackend)로 데이터를 주고받는데 StateBackend는 LangGraph
실행 컨텍스트 밖에서 RuntimeError를 낸다. 그래서 모듈의 _read_json/_write_json을
in-memory dict로 갈아끼워 tool을 단독 호출한다(에이전트·LLM 없이 집계만 검증).

커버 범위: 집계 공식(4버킷)은 모드 무관이라 단일 모드(소액 예산=상위 3명)로 검증한다.
그룹 모드 선발(예산 300만↑ → 그룹별 3명·팔로워 3분위·백필로 9명)은 total_recommended·
final_unselected를 좌우하는 별도 경로라 여기서 다루지 않는다(미커버 — 필요 시 별도 테스트).
"""

from typing import Any, Optional

import pytest

from adapters.outbound.agent.recommendation.agent import dimension_tools
from adapters.outbound.agent.recommendation.agent.dimension_tools import (
    build_recommendation_tools,
)
from adapters.outbound.agent.recommendation.logic.influencer_profile import InfluencerProfile
from adapters.outbound.agent.recommendation.ports.repository_port import (
    RecommendationRepositoryPort,
)

# 예산 300만 미만 = 단일 추천(top 3) 모드. 집계는 그룹 모드와 무관하므로 단순한 쪽을 쓴다.
_SMALL_BUDGET = "100만~300만원"


class _FakeRepo(RecommendationRepositoryPort):
    """rank_and_shortlist가 쓰는 조회는 get_by_ids(프로필) 뿐이다.

    나머지 둘(get_all_influencers·count_all)은 이 테스트에서 호출되지 않지만,
    RecommendationRepositoryPort가 ABC라 세 추상 메서드를 전부 구현해야
    인스턴스를 만들 수 있어 함께 둔다.
    """

    def __init__(self, profiles: list[InfluencerProfile]) -> None:
        self._by_id = {p.influencer_id: p for p in profiles}

    def get_all_influencers(self) -> list[InfluencerProfile]:
        return list(self._by_id.values())

    def get_by_ids(self, influencer_ids: list[str]) -> list[InfluencerProfile]:
        return [self._by_id[i] for i in influencer_ids if i in self._by_id]

    def count_all(self) -> int:
        return len(self._by_id)


@pytest.fixture
def vfs(monkeypatch) -> dict[str, Any]:
    """dimension_tools의 VFS 입출력을 in-memory dict로 대체한다.

    실제 _read_json/_write_json은 JSON 직렬화를 거치지만, 여기 오가는 값은 전부
    JSON 왕복이 무손실인 구조라 파이썬 객체를 그대로 주고받아도 동치다.
    """
    # 가짜 VFS의 실체 — 경로(예: "/candidates.json") → 파일 내용. 파일 창고 역할을 통째로 대신한다.
    files: dict[str, Any] = {}
    # _read_json 교체: dict에서 꺼내되 없으면 default 반환(진짜 _read_json 계약과 동일).
    monkeypatch.setattr(dimension_tools, "_read_json", lambda p, default=None: files.get(p, default))
    # _write_json 교체: files[p] = data 와 같은 일.
    monkeypatch.setattr(dimension_tools, "_write_json", lambda p, data: files.__setitem__(p, data))
    return files


# 기본값 없는 필수 4개 필드만 채운다 — 나머지는 이 테스트와 무관해 기본값에 맡긴다.
def _profile(i: int) -> InfluencerProfile:
    return InfluencerProfile(
        influencer_id=f"inf{i}",
        screen_name=f"@user{i}",
        follower_count=50_000 + i,  # 단일 모드라 미사용 — +i는 프로필마다 값만 유일하게 (그룹 모드였다면 팔로워로 3분위)
        category="beauty",
    )


def _candidate(i: int) -> dict:
    """rank가 후보에서 읽는 키만 채운 최소 후보 (base_score는 i가 클수록 낮게 → 순위 결정론적)."""
    return {
        "influencer_id": f"inf{i}",
        "screen_name": f"@user{i}",
        "base_score": round(1.0 - i * 0.05, 4),
        "budget_status": "budget_fit",
    }


def _excluded(i: int) -> dict:
    return {
        "influencer_id": f"inf{i}",
        "screen_name": f"@user{i}",
        "reason": "content_flag",
        "detail": "자극적 콘텐츠",
    }


def _run_rank(
    vfs: dict[str, Any],
    *,
    n_candidates: int,
    filter_counts: Optional[dict] = None,
    excluded_idx: tuple[int, ...] = (),
    safety: Optional[dict] = None,
    budget: str = _SMALL_BUDGET,
) -> str:
    """VFS를 채우고 rank_and_shortlist를 단독 호출한다. 반환은 tool의 요약 문자열."""
    # ① VFS 채우기 — rank가 읽을 입력 파일들을 미리 심는다(원래 build_candidate_pool 등이 만들 것).
    vfs["/candidates.json"] = [_candidate(i) for i in range(n_candidates)]
    if filter_counts is not None:  # 안 주면 파일 없음 → 활동/예산 제거수 0 폴백 경로
        vfs["/filter_counts.json"] = filter_counts
    if excluded_idx:  # 비면 파일 없음 → 하드제외 없음
        vfs["/excluded.json"] = [_excluded(i) for i in excluded_idx]
    if safety is not None:  # {influencer_id: {immediate_removal, ...}} — brand-safety 서브에이전트 산출물
        vfs["/scores_safety.json"] = safety

    # ② tool 조립 — repo·brief를 클로저로 묶어 차원 tool 6개를 만든다(rank는 LLM 미사용 → None).
    repo = _FakeRepo([_profile(i) for i in range(n_candidates)])
    brief = {"budget": budget}
    tools = build_recommendation_tools(repo, brief, llm_client=None)  # type: ignore[arg-type]

    # ③ 실행 — rank_and_shortlist 하나만 골라 호출. 결과는 vfs["/recommendation.json"]에 쌓인다.
    rank = next(t for t in tools if t.name == "rank_and_shortlist")
    return rank.invoke({})


class TestBreakdown집계:
    """활동/예산 제거 수는 /filter_counts.json에서 산술로, 하드제외·순위밖은 실제 목록 길이로."""

    def test_각_단계_제거수가_정확히_집계된다(self, vfs):
        # 전체 50 → 활동통과 40 → 예산통과 30 → 후보 10명 중 2명 하드제외
        # 2명인 이유: 0이면 hard_excluded 버킷을 검증 못 하고, 너무 많으면 추천 정원(3)을 못 채운다 →
        #             8명 남겨 top3 뽑고 순위밖=(10-2)-3=5로 깔끔(제외가 랭킹서 빠지는지도 함께 확인).
        _run_rank(
            vfs,
            n_candidates=10,
            filter_counts={"total_db": 50, "passed_activity": 40, "passed_budget": 30},
            excluded_idx=(0, 1),  # 0번·1번 후보(inf0·inf1)를 하드제외해라
        )
        meta = vfs["/recommendation.json"]["meta"]
        assert meta["removed_breakdown"] == {
            "activity_filtered": 10,  # 50 - 40
            "budget_cut": 10,  # 40 - 30
            "hard_excluded": 2,  # /excluded.json 길이
            "safety_removed": 0,  # /scores_safety.json 없음 → 즉시제거 0
            "final_unselected": 5,  # 남은 8명 - 추천 3명
        }
        assert meta["total_candidates"] == 50
        assert meta["total_recommended"] == 3

    def test_total_removed는_제거_버킷들의_합이다(self, vfs):
        _run_rank(
            vfs,
            n_candidates=10,
            filter_counts={"total_db": 50, "passed_activity": 40, "passed_budget": 30},
            excluded_idx=(0, 1),
        )
        meta = vfs["/recommendation.json"]["meta"]
        # 활동10+예산10+하드2+세이프티0+순위밖5 = 27
        assert meta["total_removed"] == sum(meta["removed_breakdown"].values()) == 27

    def test_수치가_역전돼도_음수로_새지_않는다(self, vfs):
        """filter_counts가 깨져도(통과>전체) 음수 제거수가 supervisor에 흘러가면 안 된다."""
        _run_rank(
            vfs,
            n_candidates=5,
            filter_counts={"total_db": 3, "passed_activity": 10, "passed_budget": 20},
        )
        breakdown = vfs["/recommendation.json"]["meta"]["removed_breakdown"]
        assert breakdown["activity_filtered"] == 0
        assert breakdown["budget_cut"] == 0

    def test_filter_counts가_없으면_활동_예산_제거수가_0으로_보고된다(self, vfs):
        """build_candidate_pool이 /filter_counts.json을 안 남기면 두 수치가 조용히 0이 된다.

        크래시가 없어 알아채기 어렵다. supervisor 입장에선 '아무도 안 걸러졌다'로 읽혀
        expand_categories·relax_budget 복구가 발동하지 않는다.
        """
        _run_rank(vfs, n_candidates=5)  # filter_counts 없음
        meta = vfs["/recommendation.json"]["meta"]
        assert meta["removed_breakdown"]["activity_filtered"] == 0
        assert meta["removed_breakdown"]["budget_cut"] == 0
        assert meta["total_candidates"] == 5  # total_db 폴백 = 후보 수


class Test하드제외:
    """하드제외 후보는 tier2로(순위밖 아님), 후보가 정원보다 적으면 순위밖은 0 — 두 버킷이 안 섞이는지 검증."""

    def test_전원_하드제외면_추천이_비고_tier2로_넘어간다(self, vfs):
        _run_rank(vfs, n_candidates=3, excluded_idx=(0, 1, 2))
        result = vfs["/recommendation.json"]
        assert result["recommendations"] == []
        assert result["meta"]["removed_breakdown"]["hard_excluded"] == 3
        assert result["meta"]["removed_breakdown"]["final_unselected"] == 0
        assert [w["influencer_id"] for w in result["waitlist"]["tier2"]] == ["inf0", "inf1", "inf2"]

    def test_추천_정원보다_후보가_적으면_순위밖은_0이다(self, vfs):
        _run_rank(vfs, n_candidates=2)
        meta = vfs["/recommendation.json"]["meta"]
        assert meta["total_recommended"] == 2
        assert meta["removed_breakdown"]["final_unselected"] == 0


class Test브랜드세이프티_즉시제거:
    """brand-safety 서브에이전트가 immediate_removal=True로 판정한 후보는 랭킹서 빠지고
    tier2(운영자 검토)로 가며 safety_removed 버킷에 잡힌다. score만 낮으면(즉시제거 아님)
    제거하지 않는다(감점만)."""

    def test_즉시제거_후보는_추천서_빠지고_tier2_safety_removed로_간다(self, vfs):
        # inf2를 critical 논란으로 즉시제거 지정 (score는 일부러 낮게 둬도 제거돼야 함)
        _run_rank(
            vfs,
            n_candidates=5,
            filter_counts={"total_db": 5, "passed_activity": 5, "passed_budget": 5},
            safety={"inf2": {"score": 0.1, "immediate_removal": True,
                             "immediate_removal_reason": "심각한 논란(critical)"}},
        )
        result = vfs["/recommendation.json"]
        rec_ids = {r["influencer_id"] for r in result["recommendations"]}
        assert "inf2" not in rec_ids  # 점수가 낮아도(0.1) 즉시제거면 랭킹서 빠진다

        breakdown = result["meta"]["removed_breakdown"]
        assert breakdown["safety_removed"] == 1
        assert breakdown["hard_excluded"] == 0  # 하드필터와 별개 버킷

        tier2 = {w["influencer_id"]: w for w in result["waitlist"]["tier2"]}
        assert "inf2" in tier2
        assert tier2["inf2"]["removal_reason"] == "brand_safety"
        assert tier2["inf2"]["removal_detail"] == "심각한 논란(critical)"
        assert tier2["inf2"]["operator_review_required"] is True

    def test_즉시제거_아닌_후보는_제거되지_않는다(self, vfs):
        """passed=False라도 immediate_removal=False면(score≥0.6 위험) 제거 아닌 감점 대상 — 랭킹에 남는다."""
        _run_rank(
            vfs,
            n_candidates=3,
            safety={"inf0": {"score": 0.9, "immediate_removal": False}},  # 고위험이지만 즉시제거 아님
        )
        result = vfs["/recommendation.json"]
        assert "inf0" in {r["influencer_id"] for r in result["recommendations"]}
        assert result["meta"]["removed_breakdown"]["safety_removed"] == 0

    def test_하드제외와_즉시제거가_겹치면_하드제외로만_집계된다(self, vfs):
        """같은 후보가 하드필터·즉시제거 둘 다 걸려도 중복 집계·중복 tier2 등재는 없다."""
        _run_rank(
            vfs,
            n_candidates=4,
            excluded_idx=(0,),  # inf0 하드제외
            safety={"inf0": {"score": 0.1, "immediate_removal": True,
                             "immediate_removal_reason": "심각한 논란(critical)"}},
        )
        breakdown = vfs["/recommendation.json"]["meta"]["removed_breakdown"]
        assert breakdown["hard_excluded"] == 1
        assert breakdown["safety_removed"] == 0  # 하드제외로만 집계(중복 제외)
        tier2_ids = [w["influencer_id"] for w in vfs["/recommendation.json"]["waitlist"]["tier2"]]
        assert tier2_ids.count("inf0") == 1  # tier2에 한 번만


class Test후보풀이_빈_경우:
    """전원 필터된 상황 — supervisor가 복구 원인을 판단해야 하는 바로 그 케이스.

    rank는 pool이 비어도 filter_counts가 있으면(=build_candidate_pool은 실행됨) 조기
    반환하지 않고 removed_breakdown을 채운 결과를 쓴다. filter_counts조차 없을 때만
    '순서 오류'로 보고 조기 반환한다. 아래 두 테스트가 그 두 분기를 각각 고정한다.
    """

    def test_build_candidate_pool_미실행이면_조기반환한다(self, vfs):
        """filter_counts가 없으면(=build_candidate_pool 미실행, 순서 오류) 조기 반환한다.

        이때는 탈락 통계 자체가 없어 breakdown을 만들 수 없으므로, /recommendation.json을
        쓰지 않고 LLM이 순서를 바로잡도록 안내 메시지를 반환한다.
        """
        summary = _run_rank(vfs, n_candidates=0)  # filter_counts 없음
        assert "/recommendation.json" not in vfs
        assert "후보풀이 비어 있습니다" in summary

    def test_전원_활동필터_시_원인이_breakdown에_드러난다(self, vfs):
        """후보 0명이어도 '왜 0명인지'가 supervisor에 전달돼야 한다.

        build_candidate_pool은 실행됐고(=filter_counts 존재) 전원 활동 필터 탈락한 상황.
        rank가 조기 반환하지 않고 activity_filtered=50을 채운 빈 결과를 써야, supervisor가
        expand_categories 복구를 고를 수 있다.
        """
        _run_rank(
            vfs,
            n_candidates=0,
            filter_counts={"total_db": 50, "passed_activity": 0, "passed_budget": 0},
        )
        result = vfs["/recommendation.json"]
        assert result["recommendations"] == []
        assert result["meta"]["total_candidates"] == 50
        breakdown = result["meta"]["removed_breakdown"]
        assert breakdown["activity_filtered"] == 50
        assert breakdown["budget_cut"] == 0

    def test_전원_예산컷_시_원인이_budget_cut에_드러난다(self, vfs):
        """탈락 원인이 예산이면 budget_cut에 잡혀야 한다 — supervisor가 relax_budget을 고르는 근거.

        activity_filtered(→expand_categories)와 다른 버킷에 정확히 들어가는지 확인해,
        supervisor가 원인별로 다른 복구를 고를 수 있음을 보장한다.
        """
        _run_rank(
            vfs,
            n_candidates=0,
            filter_counts={"total_db": 50, "passed_activity": 50, "passed_budget": 0},
        )
        breakdown = vfs["/recommendation.json"]["meta"]["removed_breakdown"]
        assert breakdown["budget_cut"] == 50
        assert breakdown["activity_filtered"] == 0
