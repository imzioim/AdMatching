#!/usr/bin/env python3
"""
인플루언서-광고주 매칭 LLM 에이전트 애플리케이션

실행 방법:
    streamlit run main.py

또는:
    python main.py
"""
import sys
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))


def main():
    """메인 함수"""
    import subprocess

    # Streamlit 앱 실행
    app_path = project_root / "adapters" / "inbound" / "streamlit" / "app.py"
    subprocess.run(["streamlit", "run", str(app_path)])


if __name__ == "__main__":
    main()
