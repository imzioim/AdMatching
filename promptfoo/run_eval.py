"""promptfoo eval 실행 헬퍼.

`.env`의 ``LLM_PROVIDER``/``LLM_MODEL``을 읽어 promptfoo judge provider id를 결정한 뒤
``npx promptfoo eval``을 호출한다. 추가 인자는 그대로 promptfoo로 전달된다.

사용법:
    uv run python promptfoo/run_eval.py
    uv run python promptfoo/run_eval.py --filter-pattern "이니스프리"
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROMPTFOO_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import Settings  # noqa: E402

# .env의 LLM_PROVIDER 값과 promptfoo provider id 접두사 매핑
_PROVIDER_ID_PREFIX = {
    "ollama": "ollama:chat:",
    "openai": "openai:chat:",
    "anthropic": "anthropic:messages:",
}


def resolve_judge_provider_id(settings: Settings) -> str:
    """.env LLM_PROVIDER/LLM_MODEL → promptfoo provider id 문자열."""
    prefix = _PROVIDER_ID_PREFIX.get(settings.llm_provider)
    if prefix is None:
        raise ValueError(
            f"지원하지 않는 LLM_PROVIDER: {settings.llm_provider!r}. "
            f"ollama/openai/anthropic 중 하나여야 합니다."
        )
    if not settings.llm_model:
        raise ValueError("LLM_MODEL이 비어 있습니다. .env를 확인해주세요.")
    return f"{prefix}{settings.llm_model}"


def main() -> int:
    settings = Settings(_env_file=PROJECT_ROOT / ".env")
    judge_id = resolve_judge_provider_id(settings)

    env = os.environ.copy()
    env["JUDGE_PROVIDER_ID"] = judge_id
    # promptfoo가 별도 python을 띄울 때 uv 가상환경의 인터프리터를 사용하도록 강제
    env["PROMPTFOO_PYTHON"] = sys.executable
    # provider별 환경변수 — 이미 .env에 있어도 명시적으로 다시 주입(안전장치)
    if settings.ollama_base_url:
        env.setdefault("OLLAMA_BASE_URL", settings.ollama_base_url)
    if settings.openai_api_key:
        env.setdefault("OPENAI_API_KEY", settings.openai_api_key)
    if settings.anthropic_api_key:
        env.setdefault("ANTHROPIC_API_KEY", settings.anthropic_api_key)

    # Langfuse env: 자식 npx 프로세스에서 spawn하는 python provider도 상속하도록 명시 주입.
    # v4 CallbackHandler는 LANGFUSE_PUBLIC_KEY/SECRET_KEY/HOST를 os.environ에서만 읽는다.
    if settings.langfuse_enabled:
        env.setdefault("LANGFUSE_ENABLED", "true")
        env.setdefault("LANGFUSE_HOST", settings.langfuse_host)
        if settings.langfuse_public_key:
            env.setdefault("LANGFUSE_PUBLIC_KEY", settings.langfuse_public_key)
        if settings.langfuse_secret_key:
            env.setdefault("LANGFUSE_SECRET_KEY", settings.langfuse_secret_key)

    print(f"[run_eval] judge provider     : {judge_id}", file=sys.stderr)
    print(f"[run_eval] python interpreter : {sys.executable}", file=sys.stderr)
    print(f"[run_eval] cwd                : {PROMPTFOO_DIR}", file=sys.stderr)

    npx = shutil.which("npx")
    if not npx:
        print(
            "npx를 찾을 수 없습니다. Node.js 18+ 설치 후 다시 시도해주세요.",
            file=sys.stderr,
        )
        return 127

    cmd = [
        npx,
        "-y",
        "promptfoo@latest",
        "eval",
        "-c",
        "promptfooconfig.yaml",
        *sys.argv[1:],
    ]
    return subprocess.call(cmd, cwd=str(PROMPTFOO_DIR), env=env)


if __name__ == "__main__":
    raise SystemExit(main())
