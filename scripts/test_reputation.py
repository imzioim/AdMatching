"""인플루언서 뉴스/화제성 검색 테스트

사용법:
    uv run python scripts/test_reputation.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.container import Container


def main():
    Container.get_instance()  # LlamaSettings (LLM) 초기화

    from adapters.outbound.agent.tools.reputation_tools import search_influencer_reputation

    test_names = [
        "아이유",
        "김채원",
        "이세돌",
    ]

    for name in test_names:
        print(f"\n{'=' * 50}")
        print(f"[화제성 검색] {name}")
        print("=" * 50)
        result = search_influencer_reputation.invoke({"influencer_name": name})
        print(result)


if __name__ == "__main__":
    main()
