import streamlit as st
from uuid import UUID
from infrastructure.container import Container
from adapters.inbound.streamlit.components.forms import advertiser_form
from application.dto.advertiser_dto import CreateAdvertiserDTO


def render_advertiser_page(container: Container) -> None:
    """광고주 관리 페이지 렌더링"""
    st.title("광고주 관리")

    advertiser_service = container.advertiser_service()

    # 탭 구성
    tab1, tab2 = st.tabs(["목록", "등록"])

    with tab1:
        render_advertiser_list(advertiser_service)

    with tab2:
        render_advertiser_create(advertiser_service)


def render_advertiser_list(service) -> None:
    """광고주 목록"""
    st.subheader("광고주 목록")

    advertisers = service.get_all_advertisers()

    if not advertisers:
        st.info("등록된 광고주가 없습니다.")
        return

    for adv in advertisers:
        with st.expander(f"{adv.company_name} | {adv.industry}"):
            col1, col2 = st.columns([3, 1])

            with col1:
                st.write(f"**담당자:** {adv.contact_name}")
                st.write(f"**이메일:** {adv.email}")
                st.write(f"**산업군:** {adv.industry}")
                st.write(f"**총 예산:** {adv.total_budget:,.0f}원")
                if adv.website:
                    st.write(f"**웹사이트:** {adv.website}")
                if adv.description:
                    st.write(f"**소개:** {adv.description}")

            with col2:
                if st.button("삭제", key=f"del_adv_{adv.id}"):
                    service.delete_advertiser(UUID(adv.id))
                    st.success(f"{adv.company_name} 삭제됨")
                    st.rerun()


def render_advertiser_create(service) -> None:
    """광고주 등록"""
    st.subheader("광고주 등록")

    result = advertiser_form(key_prefix="create")

    if result:
        try:
            dto = CreateAdvertiserDTO(
                company_name=result["company_name"],
                contact_name=result["contact_name"],
                email=result["email"],
                industry=result["industry"],
                total_budget=result["total_budget"],
                website=result["website"],
                description=result["description"],
            )
            created = service.create_advertiser(dto)
            st.success(f"광고주 '{created.company_name}'이(가) 등록되었습니다!")
        except Exception as e:
            st.error(f"등록 실패: {str(e)}")
