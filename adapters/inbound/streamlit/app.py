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
            2. 광고 아이템 입력
            3. 광고주 입력
            4. 매칭 시작 클릭
            """
        )

    # --- 메인: 타이틀 ---
    st.title("🤖 AI 인플루언서 매칭 에이전트")
    st.markdown("광고 정보를 입력하면 AI 에이전트가 데이터베이스에서 최적의 인플루언서를 찾아 추천합니다.")
    st.markdown("---")

    # --- 입력 폼 ---
    st.subheader("📋 광고 정보 입력")

    col1, col2 = st.columns(2)
    with col1:
        ad_concept = st.text_area(
            "광고 컨셉",
            placeholder="예: MZ세대를 타겟으로 한 트렌디하고 감각적인 여름 캠페인",
            height=120,
            help="광고의 전체적인 방향과 분위기를 설명해주세요.",
        )
        advertiser = st.text_input(
            "광고주",
            placeholder="예: 패션하우스, 뷰티코스메틱",
            help="광고를 집행하는 브랜드/회사명을 입력해주세요.",
        )
    with col2:
        ad_item = st.text_area(
            "광고 아이템",
            placeholder="예: 여름 신상 원피스 컬렉션, 비치웨어 라인",
            height=120,
            help="광고할 구체적인 제품이나 서비스를 입력해주세요.",
        )

    st.markdown("")

    # --- 실행 버튼 ---
    if st.button("🚀 인플루언서 매칭 시작", type="primary", use_container_width=True):
        if not all([ad_concept.strip(), ad_item.strip(), advertiser.strip()]):
            st.error("모든 항목을 입력해주세요.")
            return

        agent_input = AgentInput(
            ad_concept=ad_concept.strip(),
            ad_item=ad_item.strip(),
            advertiser=advertiser.strip(),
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
