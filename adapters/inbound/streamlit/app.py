import streamlit as st
import sys
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from infrastructure.container import Container
from application.services.agent_service import AgentInput


def main():
    """AI 인플루언서 매칭 에이전트 - 메인 앱"""
    st.set_page_config(
        page_title="AI 인플루언서 매칭 에이전트",
        page_icon="🤖",
        layout="wide",
    )

    # 의존성 주입 컨테이너 초기화
    container = Container.get_instance()

    # --- 사이드바: 설정 ---
    with st.sidebar:
        st.title("🤖 AI 매칭 에이전트")
        st.markdown("---")

        st.markdown("### ⚙️ LLM 설정")
        providers = ["ollama", "openai", "anthropic"]
        default_index = providers.index(container.settings.llm_provider) if container.settings.llm_provider in providers else 0
        provider = st.selectbox(
            "LLM Provider",
            providers,
            index=default_index,
        )

        settings = container.settings
        if provider == "ollama":
            st.success(f"Ollama ({settings.ollama_base_url})")
        elif provider == "openai":
            if settings.openai_api_key:
                st.success("OpenAI API 연결됨")
            else:
                st.error("OpenAI API key 미설정")
        else:
            if settings.anthropic_api_key:
                st.success("Anthropic API 연결됨")
            else:
                st.error("Anthropic API key 미설정")

        st.markdown("---")
        # DB 상태 표시
        try:
            repo = container.influencer_repository()
            count = repo.count()
            st.info(f"등록된 인플루언서: {count}명")
        except Exception:
            st.warning("DB 연결 확인 필요")

        st.markdown("---")
        st.markdown(
            """
            ### 📖 사용법
            1. 광고 컨셉 입력
            2. 광고 제품/서비스명 입력
            3. 광고주 입력
            4. 예산 범위 선택
            5. 광고 목표 선택
            6. 우선 고려 요소 선택 (최대 3개)
            7. 매칭 시작 클릭
            """
        )

    # --- 메인: 타이틀 ---
    st.title("🤖 AI 인플루언서 매칭 에이전트")
    st.markdown("광고 정보를 입력하면 AI 에이전트가 데이터베이스에서 최적의 인플루언서를 찾아 추천합니다.")
    st.markdown("---")

    # --- 입력 폼 ---
    st.subheader("📋 광고 정보 입력")

    AD_GOAL_OPTIONS = [
        "많은 사람에게 브랜드를 알리고 싶어요",
        "신제품/서비스 출시를 알리고 싶어요",
        "구매나 예약으로 이어지게 하고 싶어요",
        "앱 다운로드/회원가입을 늘리고 싶어요",
        "이벤트 참여를 늘리고 싶어요",
        "브랜드 SNS 팔로워를 늘리고 싶어요",
        "잘 모르겠어요",
    ]

    PRIORITY_FACTOR_OPTIONS = [
        "팔로워 수",
        "참여율 (Engagement Rate)",
        "광고 단가 (비용 효율)",
        "인플루언서 이미지/평판",
        "과거 광고 협업 이력",
        "낮은 광고 게시물 비율",
        "높은 게시 빈도",
        "광고 아이템과의 높은 적합도",
        "균형 있게 추천받기",
    ]

    BUDGET_OPTIONS = {
        "10만원 미만": 100_000,
        "10만~50만원": 500_000,
        "50만~100만원": 1_000_000,
        "100만~300만원": 3_000_000,
        "300만~500만원": 5_000_000,
        "500만~1000만원": 10_000_000,
        "1000만원 이상": None,
        "아직 정해지지 않음": None,
    }

    FOLLOWER_TIER_OPTIONS = {
        "나노 (1만 이하)": (0, 10_000),
        "마이크로 (10만 이하)": (10_000, 100_000),
        "매크로 (100만 이하)": (100_000, 1_000_000),
        "메가 (100만+)": (1_000_000, None),
        "상관없음": (None, None),
    }

    CONTENT_FORMAT_OPTIONS = ["피드 포스트+사진", "릴스 (Reels)", "스토리", "라이브 방송"]

    POST_DURATION_OPTIONS = ["1개월", "3개월 (90일)", "6개월 (180일)", "1년 이상"]

    EXCLUDE_TYPE_OPTIONS = [
        "광고 게시물 비율이 높은 계정",
        "팔로워 수 대비 참여율이 낮은 계정",
        "최근 경쟁사 광고 이력이 있는 계정",
        # ── 아래는 선택지에서 뺐다. 되살릴 땐 schema.ExcludeType의 같은 항목도 함께 풀 것 ──
        # [A] 광고주 선택과 무관하게 '항상' 적용되는 안전·품질 기본값.
        #     기능은 그대로 동작한다. 고를 수 있게 두면 "골라야만 적용되나?" 하는 오해를 부르고,
        #     안 고른 광고주는 안 걸러진다고 착각하게 된다. 그래서 선택지에서 빼고 아래 help로 안내한다.
        # "자극적이거나 선정적인 콘텐츠가 많은 계정",      # content_flag → 항상 제외
        # "최근 논란 또는 부정 이슈가 확인된 계정",        # reputation_flag == "danger" → 항상 제외
        # "최근 게시 활동이 적은 계정",                    # passes_activity(90일) → 항상 제외
        # [B] 판정에 필요한 데이터(콘텐츠 분석·댓글 감성 분석)가 없어 현재로선 구현 불가.
        #     남겨두면 광고주가 골라도 아무 일이 일어나지 않아 조용히 무시된다. 데이터가 생기면 되살릴 것.
        # "브랜드와 무관한 논쟁성 콘텐츠 비중이 높은 계정",
        # "브랜드 톤과 맞지 않는 유머/밈 중심 계정",
        # "댓글 반응이 부정적인 계정",
    ]

    # ── 필수 항목 ──────────────────────────────────────────────────
    ad_concept = st.text_area(
        "광고 컨셉 *",
        placeholder="예: MZ세대를 타겟으로 한 트렌디하고 감각적인 여름 캠페인",
        height=120,
        help="광고의 전체적인 방향과 분위기를 설명해주세요.",
    )
    ad_item = st.text_area(
        "광고 제품/서비스명 *",
        placeholder="예: 여름 신상 텀블러",
        height=80,
        help="광고할 구체적인 제품이나 서비스를 입력해주세요.",
    )
    advertiser = st.text_input(
        "광고주 (브랜드/회사명) *",
        placeholder="예: 스타벅스코리아",
        help="광고를 집행하는 브랜드/회사명을 입력해주세요.",
    )

    budget_label = st.selectbox(
        "예산 범위 (인플루언서 1인당) *",
        list(BUDGET_OPTIONS.keys()),
        index=None,
        placeholder="예산 범위를 선택해주세요",
        help="예산 기준으로 적정 팔로워 규모와 후보 풀이 결정됩니다.",
    )

    ad_goal_select = st.selectbox(
        "광고 목표 (KPI) *",
        AD_GOAL_OPTIONS,
        index=None,
        placeholder="광고 목표를 선택해주세요",
        help="이번 광고 캠페인을 통해 달성하려는 목표를 선택해주세요.",
    )
    priority_factors = st.multiselect(
        "우선 고려 요소 * (최대 3개)",
        PRIORITY_FACTOR_OPTIONS,
        max_selections=3,
        help="인플루언서 선정 시 가장 중요하게 볼 요소를 최대 3개 선택해주세요.",
    )

    st.markdown("")

    # ── 선택 항목 ──────────────────────────────────────────────────
    with st.expander("⚙️ 상세 옵션 (선택)"):
        col1, col2 = st.columns(2)
        with col1:
            content_format = st.multiselect(
                "희망 콘텐츠 형식",
                CONTENT_FORMAT_OPTIONS,
                help="광고를 게시할 콘텐츠 형식을 선택해주세요. (복수 선택 가능)",
            )
        with col2:
            follower_label = st.selectbox(
                "선호 팔로워 규모",
                list(FOLLOWER_TIER_OPTIONS.keys()),
                index=len(FOLLOWER_TIER_OPTIONS) - 1,
                help="참고용입니다. 실제 추천은 예산과 연동됩니다.",
            )
            only_story = content_format == ["스토리"]
            post_duration = st.selectbox(
                "희망 게시 유지 기간",
                POST_DURATION_OPTIONS,
                index=0,
                disabled=only_story,
                help="스토리만 선택 시 비활성화됩니다. (스토리는 24시간 후 자동 삭제)" if only_story else "게시물을 얼마나 오래 유지하길 원하시나요?",
            )
        exclude_types = st.multiselect(
            "피하고 싶은 인플루언서 유형",
            EXCLUDE_TYPE_OPTIONS,
            max_selections=3,
            help=(
                "피하고 싶은 인플루언서 유형이 있다면 선택해주세요. (최대 3개)\n\n"
                "아래 유형은 선택과 무관하게 **항상 제외**됩니다 — "
                "자극적·선정적 콘텐츠 / 최근 논란·부정 이슈 / 최근 90일간 게시 없음"
            ),
        )
        # '경쟁사 광고 이력' 제외는 경쟁사가 누구인지 알아야 판정할 수 있다. 같은 업종이라고
        # 경쟁사인 것도 아니라(스킨케어 vs 색조) 추론하지 않고 광고주에게 직접 받는다.
        competitor_input = st.text_input(
            "경쟁사 브랜드명",
            placeholder="예: 내추럴뷰티, 뷰티컴퍼니",
            help="쉼표로 구분해 입력해주세요. '최근 경쟁사 광고 이력이 있는 계정'을 "
                 "제외 유형으로 고른 경우, 여기 적은 브랜드와 협업한 이력이 있는 인플루언서를 제외합니다.",
            disabled="최근 경쟁사 광고 이력이 있는 계정" not in exclude_types,
        )
        competitor_brands = [b.strip() for b in competitor_input.split(",") if b.strip()]

    st.markdown("")

    # --- 실행 버튼 ---
    if st.button("🚀 인플루언서 매칭 시작", type="primary", use_container_width=True):
        if not all([ad_concept.strip(), ad_item.strip(), advertiser.strip()]):
            st.error("광고 컨셉, 광고 제품/서비스명, 광고주를 모두 입력해주세요.")
            return
        if not budget_label:
            st.error("예산 범위를 선택해주세요.")
            return
        if not ad_goal_select:
            st.error("광고 목표를 선택해주세요.")
            return
        if not priority_factors:
            st.error("우선 고려 요소를 1개 이상 선택해주세요.")
            return

        ad_goal = ad_goal_select
        # 예산은 라벨(budget)이 정본이다 — 추천이 라벨만 쓰고, int 라운드트립엔 손실이 있다
        # ('10만원 미만'의 상한 100,000이 되돌릴 때 한 칸 밀리고, '1000만원 이상'과 '미정'은
        # 둘 다 None이라 구분이 안 된다). budget_max는 라벨이 유실됐을 때만 쓰는 폴백이다.
        budget_max = BUDGET_OPTIONS[budget_label]
        min_followers, max_followers = FOLLOWER_TIER_OPTIONS[follower_label]
        post_duration_val = "" if only_story else post_duration

        agent_input = AgentInput(
            ad_concept=ad_concept.strip(),
            ad_item=ad_item.strip(),
            advertiser=advertiser.strip(),
            ad_goal=ad_goal,
            priority_factors=priority_factors,
            budget_max=budget_max,
            budget=budget_label,
            min_followers=min_followers,
            max_followers=max_followers,
            content_format=content_format,
            post_duration=post_duration_val,
            exclude_types=exclude_types,
            competitor_brands=competitor_brands,
        )

        # 도구명 → 사람이 읽기 쉬운 라벨
        tool_labels = {
            "search_influencers_by_category": "📂 카테고리 검색",
            "search_influencers_by_platform": "📱 플랫폼 검색",
            "search_influencers_by_followers": "👥 팔로워 범위 검색",
            "get_influencer_details": "🔍 상세 조회",
            "calculate_match_score": "📊 매칭 점수 계산",
            "write_todos": "📋 작업 계획 수립",
            "task": "🤝 Sub-agent 위임",
            "write_file": "📝 산출물 저장",
            "read_file": "📖 산출물 조회",
            "edit_file": "✏️ 산출물 수정",
            "ls": "📁 VFS 목록",
        }
        status_icon = {"completed": "✅", "in_progress": "🔄", "pending": "⏳"}

        def render_todos(todo_box, todos):
            """todo 목록을 placeholder에 in-place로 다시 그린다."""
            with todo_box.container():
                st.markdown("**📋 작업 계획 (Planning)**")
                for i, todo in enumerate(todos, 1):
                    icon = status_icon.get(todo.get("status", ""), "•")
                    st.write(f"{icon} **{i}.** {todo.get('content', '')}")

        result = None

        # Agent 실행 (실시간 스트리밍)
        with st.status("🤔 AI 에이전트가 분석 중...", expanded=True) as status:
            try:
                agent_service = container.agent_service(provider=provider)
            except ValueError as e:
                status.update(label="❌ 설정 오류", state="error")
                st.error(str(e))
                return

            todo_box = st.empty()  # todo 패널: 이벤트마다 갱신
            step_no = 0

            try:
                for event in agent_service.run_matching_stream(agent_input):
                    etype = event.get("type")

                    if etype == "tool_call":
                        step_no += 1
                        tool_name = event.get("tool", "")
                        tool_input = event.get("args", {})
                        label = tool_labels.get(tool_name, f"🔧 {tool_name}")
                        # task 도구는 위임 대상 sub-agent를 함께 표시
                        if tool_name == "task" and isinstance(tool_input, dict):
                            subagent = (
                                tool_input.get("subagent_type")
                                or tool_input.get("agent_name")
                                or ""
                            )
                            if subagent:
                                label = f"{label} → {subagent}"
                        # sub-agent가 호출한 도구는 들여쓰기로 구분
                        agent_name = event.get("agent", "main")
                        prefix = f"↳ `{agent_name}` " if agent_name != "main" else ""
                        st.write(f"{prefix}**Step {step_no}**: {label}")
                        with st.expander("입력 파라미터 보기", expanded=False):
                            st.json(tool_input)

                    elif etype == "todos":
                        render_todos(todo_box, event.get("todos", []))

                    elif etype == "final":
                        result = event["output"]
                        status.update(label="✅ 분석 완료!", state="complete")

                    elif etype == "error":
                        status.update(label="❌ 분석 실패", state="error")
                        st.error(f"에이전트 실행 중 오류가 발생했습니다: {event.get('error')}")
                        return
            except Exception as e:  # noqa: BLE001 - UI 레벨 방어
                status.update(label="❌ 분석 실패", state="error")
                st.error(f"에이전트 실행 중 오류가 발생했습니다: {e}")
                return

        if result is None or not result.success:
            st.error("에이전트가 결과를 반환하지 못했습니다.")
            return

        # --- VFS 산출물 ---
        if result.files:
            st.markdown("---")
            st.subheader("📁 산출물 (Virtual File System)")
            file_paths = sorted(result.files.keys())
            selected = st.selectbox(
                "조회할 파일 선택",
                file_paths,
                index=file_paths.index("/recommendation.md") if "/recommendation.md" in file_paths else 0,
            )
            content = result.files.get(selected, "")
            language = "markdown" if selected.endswith(".md") else (
                "json" if selected.endswith(".json") else "text"
            )
            st.code(content, language=language)

        # --- 결과 표시 ---
        st.markdown("---")
        st.subheader("🏆 추천 결과")
        st.markdown(result.final_answer)


if __name__ == "__main__":
    main()
