"""Promptfoo Python script provider.

각 테스트 케이스마다 promptfoo가 호출하는 entrypoint. ``call_api(prompt, options, context)`` 시그니처는
promptfoo Python provider 규약을 따른다.

벡터/그래프 인덱스를 매번 새로 만들지 않도록 :class:`infrastructure.container.Container`의 싱글턴
인스턴스를 재사용한다. 응답에는 최종 답변과 함께 LangGraph intermediate_steps를 metadata로 실어
``promptfoo view``에서 LLM 호출 trace를 확인할 수 있도록 한다.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

# promptfoo가 직접 python 인터프리터를 호출하므로 프로젝트 루트를 sys.path에 주입한다.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from application.services.agent_service import AgentInput  # noqa: E402
from config.settings import Settings  # noqa: E402
from infrastructure.container import Container  # noqa: E402

# 로그는 stderr로 — promptfoo는 stdout JSON을 파싱한다.
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="[agent_provider] %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)


def _get_agent_service():
    """Container 싱글턴을 통해 AgentService 1개를 재사용한다.

    promptfoo는 cwd를 ``promptfoo/``로 잡고 python worker를 spawn하므로 pydantic-settings의
    기본 ``.env`` 탐색이 실패한다. 따라서 PROJECT_ROOT 기준 ``.env``를 명시적으로 주입한다.
    """
    settings = Settings(_env_file=PROJECT_ROOT / ".env")
    container = Container.get_instance(settings)
    return container.agent_service()


def _flush_langfuse() -> None:
    """OTel BatchSpanProcessor가 보관 중인 미전송 span을 모두 langfuse로 보낸다."""
    try:
        from langfuse import get_client  # 지연 임포트
    except ImportError:
        return
    try:
        get_client().flush()
    except Exception:  # noqa: BLE001 — flush 실패는 trace 손실일 뿐 eval 결과를 막지 않는다
        logger.exception("langfuse flush 실패")


def call_api(prompt: str, options: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """promptfoo Python provider entrypoint.

    Args:
        prompt: 렌더링된 prompt 문자열. 본 provider는 vars로 직접 입력을 구성하므로 미사용.
        options: provider 설정(``options.config``). 현재 미사용.
        context: ``{"vars": {"ad_concept": ..., "ad_item": ..., "advertiser": ...}}`` 형식.

    Returns:
        promptfoo가 기대하는 응답 dict. ``output``은 evaluator/judge가 평가할 텍스트이며,
        ``metadata``에는 trace 확인용 intermediate_steps를 포함한다.
    """
    vars_dict = (context or {}).get("vars") or {}
    ad_concept = vars_dict.get("ad_concept", "").strip()
    ad_item = vars_dict.get("ad_item", "").strip()
    advertiser = vars_dict.get("advertiser", "").strip()

    if not (ad_concept and ad_item and advertiser):
        return {
            "error": (
                "ad_concept/ad_item/advertiser 중 비어있는 필드가 있습니다. "
                f"받은 vars: {vars_dict!r}"
            ),
        }

    try:
        agent_service = _get_agent_service()
    except Exception as exc:  # noqa: BLE001 — provider 초기화 실패는 모두 에러로 보고
        logger.exception("AgentService 초기화 실패")
        return {"error": f"AgentService 초기화 실패: {exc}"}

    agent_input = AgentInput(
        ad_concept=ad_concept,
        ad_item=ad_item,
        advertiser=advertiser,
    )

    logger.info("eval 시작 — advertiser=%s, item=%s", advertiser, ad_item)
    result = agent_service.run_matching(agent_input)
    logger.info("eval 종료 — success=%s, steps=%d", result.success, len(result.intermediate_steps))

    # promptfoo는 worker pool을 빨리 종료시키므로 명시적 flush 없이 trace가 유실될 수 있다.
    _flush_langfuse()

    if not result.success:
        return {
            "error": result.error or "agent 실행 실패",
            "metadata": {"intermediate_steps": result.intermediate_steps},
        }

    return {
        "output": result.final_answer,
        "metadata": {
            "intermediate_steps": result.intermediate_steps,
            "step_count": len(result.intermediate_steps),
            "tools_used": sorted({step["tool"] for step in result.intermediate_steps}),
        },
    }
