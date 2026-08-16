"""map_input(supervisor RecommendationRequest → CampaignInput) 경계 변환 테스트.

이 모듈은 supervisor와의 유일한 접점(anti-corruption layer)이라, 여기서 값이 조용히
뭉개지면 크래시 없이 잘못된 점수·필터로 흘러간다. LLM·DB·네트워크가 필요 없는 순수
변환이므로 회귀 테스트로 고정해 둔다.
"""

import pytest

from adapters.outbound.agent.recommendation.adapters.input_adapter import map_input


def _req(**overrides) -> dict:
    """필수 5개만 채운 최소 요청. 각 테스트는 관심 있는 필드만 덮어쓴다."""
    return {
        "ad_concept": "제로웨이스트",
        "ad_item": "텀블러",
        "advertiser": "그린보틀",
        "ad_goal": "많은 사람에게 브랜드를 알리고 싶어요",
        "priority_factors": ["팔로워 수"],
        **overrides,
    }


class TestBudget:
    """예산 구간 결정 — 라벨(무손실) 우선, 없으면 budget_max(원) 폴백."""

    # (라벨, 원) 두 입력을 일부러 충돌시켜 라벨이 이기는지 검증 — 둘 다 _req()에 넣는 입력값
    @pytest.mark.parametrize(
        "label, budget_max",
        [
            # int 폴백이었다면 "10만~50만원"으로 한 칸 밀렸을 값 (UI가 이 라벨을 100_000으로 보낸다)
            ("10만원 미만", 100_000),
            # budget_max가 None이라 int 경로로는 "아직 정해지지 않음"과 구분되지 않는 값
            ("1000만원 이상", None),
        ],
    )
    def test_라벨은_budget_max보다_우선한다(self, label, budget_max):
        """라벨→int→구간 재변환에서 생기던 라운드트립 손실을 막는 경로."""
        assert map_input(_req(budget=label, budget_max=budget_max))["budget"] == label

    def test_라벨이_없으면_budget_max로_폴백한다(self):
        assert map_input(_req(budget_max=300_000))["budget"] == "10만~50만원"

    def test_유효하지_않은_라벨은_budget_max로_폴백한다(self):
        req = _req(budget="예산 협의 후 결정", budget_max=300_000)
        assert map_input(req)["budget"] == "10만~50만원"

    def test_라벨도_budget_max도_없으면_미정이다(self):
        assert map_input(_req())["budget"] == "아직 정해지지 않음"

    # supervisor LLM은 예산 라벨을 구조화 필드가 아니라 평문에서 **재타이핑**해 넘긴다.
    # budget_max를 None으로 둬 int 폴백을 막고, 라벨만으로 살아나는지 본다.
    @pytest.mark.parametrize(
        "typed",
        [
            "10만∼50만원",    # 유니코드 물결
            "10만～50만원",    # 전각 물결
            "10만-50만원",    # 하이픈
            "10만~50만원 ",   # 뒤 공백
            " 10만~50만원",   # 앞 공백
            "10만 ~ 50만원",  # 물결 주변 공백
            "１０만~50만원",   # 전각 숫자
        ],
    )
    def test_표기가_흔들려도_라벨로_복원된다(self, typed):
        """정규화가 없으면 '아직 정해지지 않음'(상한 없음)으로 떨어져 예산 조건이 통째로 사라진다.

        크래시가 없어 더 안 보이는 종류다. `relax_budget`은 이미 같은 정규화를 쓰고 있었는데
        여기만 엄격해서, 같은 입력을 한쪽은 살리고 한쪽은 버리는 비대칭이 있었다.
        """
        assert map_input(_req(budget=typed, budget_max=None))["budget"] == "10만~50만원"

    @pytest.mark.parametrize("garbage", ["알아서 해주세요", "50만원쯤", ""])
    def test_정규화로도_못_살리는_값은_폴백으로_넘긴다(self, garbage):
        """관대해진 만큼 '무효를 유효로 오인'하지 않는지도 함께 고정한다."""
        assert map_input(_req(budget=garbage, budget_max=None))["budget"] == "아직 정해지지 않음"
        assert map_input(_req(budget=garbage, budget_max=300_000))["budget"] == "10만~50만원"

    def test_알_수_없는_제외_유형은_갈라내고_버린_목록을_남긴다(self):
        """`in exclude` 멤버십에서 조용히 안 걸리는 값을 경계에서 먼저 가려낸다.

        조용히 버리기만 하면 그것대로 안 보이므로, 버린 목록도 함께 내보내
        하드필터 단계가 *"알 수 없는 제외 유형 N개는 적용하지 못했습니다"* 를 남긴다.
        """
        out = map_input(_req(exclude_types=["광고 게시물 비율이 높은 계정", "논란 있는 계정"]))
        assert out["exclude_types"] == ["광고 게시물 비율이 높은 계정"]
        assert out["unrecognized_exclude_types"] == ["논란 있는 계정"]

    def test_전부_유효하면_버린_목록은_비어_있다(self):
        """정상 경로(UI 선택값이 context로 그대로 옴)에선 항상 이 상태여야 한다."""
        out = map_input(_req(exclude_types=["팔로워 수 대비 참여율이 낮은 계정"]))
        assert out["unrecognized_exclude_types"] is None

    def test_map_input과_relax_budget이_같은_정규화를_쓴다(self):
        """서로 다른 기준을 쓰면 완화는 되는데 적용은 안 되는(또는 그 반대) 상태가 된다."""
        from adapters.outbound.agent.recommendation.logic import scoring
        from adapters.outbound.agent.supervisor import recovery_tools

        assert recovery_tools._normalize_budget_label is scoring.normalize_budget_label

    # won(입력, 원) → expected(정답, 구간 라벨) 변환 매핑 검증 — expected는 비교 대상일 뿐 _req()에 안 넣음
    @pytest.mark.parametrize(
        "won, expected",
        [
            (99_999, "10만원 미만"),
            (100_000, "10만~50만원"),
            (500_000, "10만~50만원"),
            (500_001, "50만~100만원"),
            (1_000_000, "50만~100만원"),
            (3_000_000, "100만~300만원"),
            (5_000_000, "300만~500만원"),
            (10_000_000, "500만~1000만원"),
            (10_000_001, "1000만원 이상"),
        ],
    )
    def test_budget_max_구간_경계(self, won, expected):
        assert map_input(_req(budget_max=won))["budget"] == expected


class TestAdGoal:
    """광고 목표 — scoring이 목표별 점수공식을 스위치하므로 항상 유효한 AdGoal이어야 한다."""

    def test_유효한_목표는_그대로_전달된다(self):
        goal = "구매나 예약으로 이어지게 하고 싶어요"
        assert map_input(_req(ad_goal=goal))["ad_goal"] == goal

    @pytest.mark.parametrize("goal", ["기타: 우리만의 목표", "", "brand awareness"])
    def test_미매칭_목표는_균형값으로_방어된다(self, goal):
        assert map_input(_req(ad_goal=goal))["ad_goal"] == "잘 모르겠어요"


class TestContentFormat:
    """콘텐츠 형식 — supervisor UI 한글 표시 라벨을 내부 코드로 정규화."""

    @pytest.mark.parametrize(
        "labels, expected",
        [
            (["피드 포스트+사진"], ["feed"]),
            (["릴스 (짧은 영상)"], ["reels"]),
            (["스토리"], ["story"]),
            (["라이브 방송"], ["live"]),
            (["Feed"], ["feed"]),  # 영문 라벨도 흡수
            (["피드", "피드 포스트+사진"], ["feed"]),  # 같은 코드로 접히면 중복 제거
            (["릴스", "피드"], ["reels", "feed"]),  # 입력 순서 보존
            (["피드", "카루셀"], ["feed"]),  # 미매칭 라벨만 버리고 나머지는 살린다
        ],
    )
    def test_한글_UI라벨이_내부_코드로_정규화된다(self, labels, expected):
        assert map_input(_req(content_format=labels))["content_format"] == expected

    @pytest.mark.parametrize("labels", [None, [], ["카루셀"]])
    def test_비었거나_전부_미매칭이면_None(self, labels):
        assert map_input(_req(content_format=labels))["content_format"] is None


class TestPostDuration:
    def test_유효한_기간은_그대로_전달된다(self):
        assert map_input(_req(post_duration="3개월 (90일)"))["post_duration"] == "3개월 (90일)"

    @pytest.mark.parametrize("value", ["", None])
    def test_빈값은_None으로_흡수된다(self, value):
        """스토리 전용 UI가 기간을 ""로 보내는 경우."""
        assert map_input(_req(post_duration=value))["post_duration"] is None

    def test_키가_없으면_None(self):
        assert map_input(_req())["post_duration"] is None


class TestBrandTone:
    def test_content_tone은_brand_tone으로_매핑된다(self):
        out = map_input(_req(content_tone="진솔하고 따뜻한 감성"))
        assert out["brand_tone"] == "진솔하고 따뜻한 감성"
        assert "content_tone" not in out

    def test_없으면_None(self):
        assert map_input(_req())["brand_tone"] is None


class TestProductText:
    """product — 카테고리 추론용 합성 텍스트(컨셉 + 아이템 + 카테고리 한글 힌트)."""

    def test_컨셉과_아이템을_합친다(self):
        assert map_input(_req())["product"] == "제로웨이스트 텀블러"

    def test_카테고리_힌트를_한글로_덧붙인다(self):
        assert map_input(_req(target_categories=["Beauty", "Food"]))["product"] == "제로웨이스트 텀블러 뷰티 식품"

    def test_카테고리_대소문자를_가리지_않는다(self):
        assert map_input(_req(target_categories=["BEAUTY"]))["product"] == "제로웨이스트 텀블러 뷰티"

    def test_매핑없는_카테고리는_무시된다(self):
        assert map_input(_req(target_categories=["Unknown"]))["product"] == "제로웨이스트 텀블러"

    def test_빈_아이템은_공백을_남기지_않는다(self):
        assert map_input(_req(ad_item=""))["product"] == "제로웨이스트"

    def test_ad_concept_원문은_따로_보존된다(self):
        """product는 힌트가 섞인 합성 텍스트라, 원문은 ad_concept에 그대로 남아야 한다."""
        assert map_input(_req(target_categories=["Food"]))["ad_concept"] == "제로웨이스트"


class TestExcludeTypes:
    def test_그대로_전달된다(self):
        types = ["광고 게시물 비율이 높은 계정"]
        assert map_input(_req(exclude_types=types))["exclude_types"] == types

    def test_없으면_None(self):
        assert map_input(_req())["exclude_types"] is None


class TestCompetitorBrands:
    """경쟁사 브랜드명 — 광고주가 직접 지정한 값이라 추론하지 않고 그대로 전달한다."""

    def test_그대로_전달된다(self):
        brands = ["내추럴뷰티", "뷰티컴퍼니"]
        assert map_input(_req(competitor_brands=brands))["competitor_brands"] == brands

    def test_없으면_None(self):
        assert map_input(_req())["competitor_brands"] is None


def test_advertiser는_brand로_매핑된다():
    assert map_input(_req(advertiser="그린보틀"))["brand"] == "그린보틀"


def test_priority_factors는_복사되어_원본과_분리된다():
    """map_input은 priority_factors를 list(...)로 복사해 호출측 원본 리스트와 분리한다.

    복사하지 않고 req의 리스트를 그대로 넘기면 입력·출력이 '동일한 리스트 객체'가 된다.
    그러면 이후 파이프라인이 캠페인 쪽 priority_factors를 변형할 때 supervisor가 넘긴
    원본 요청 객체까지 조용히 오염되고(역방향도 성립), 크래시가 없어 추적이 매우 어렵다.
    그래서 map_input이 방어적 복사로 둘을 끊어 둔다. 아래는 결과 리스트에 값을 추가해도
    원본(factors)이 그대로인지로 그 분리를 고정한다.
    """
    factors = ["팔로워 수"]
    out = map_input(_req(priority_factors=factors))
    out["priority_factors"].append("참여율 (Engagement Rate)")
    assert factors == ["팔로워 수"]


def test_추천_미사용_필드는_결과로_새지_않는다():
    """supervisor는 계약 유지를 위해 미사용 필드도 함께 보낸다(run_recommendation 경유).
    map_input이 이를 흘려보내면 CampaignInput 계약이 조용히 넓어진다.
    """
    out = map_input(
        _req(
            target_audience="20~30대 여성",
            ad_themes=["친환경"],
            preferred_platforms=["instagram"],
            min_followers=10_000,
            max_followers=100_000,
        )
    )
    assert set(out) == {
        "ad_concept",
        "product",
        "brand",
        "budget",
        "ad_goal",
        "priority_factors",
        "content_format",
        "post_duration",
        "brand_tone",
        "exclude_types",
        "competitor_brands",
        # supervisor 입력을 흘려보낸 게 아니라 **경계가 만들어낸** 값이다 —
        # map_input이 알아듣지 못해 버린 제외 유형. 조용히 버리면 광고주는 제외했다고
        # 믿는데 필터가 안 걸리므로, 하드필터 단계가 요약에 남길 수 있게 함께 내보낸다.
        "unrecognized_exclude_types",
    }
