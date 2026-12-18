# AutoClip MCPB

Smithery 로컬 stdio용 얇은 MCP Bundle입니다. 패키지 안에 AutoClip 백엔드 소스는 없습니다. `pyproject.toml`은 배포된 PyPI 패키지 `autoclip-mcp`에 의존하고, `src/server.py`는 `backend.mcp_server:main`을 그대로 호출만 합니다.

호스트 실행 명령은 `uv run --directory <이 폴더> src/server.py`입니다. PATH에 `uv`, `ffmpeg`, `ffprobe`가 있어야 합니다. Python 3.10+는 UV가 설치합니다.

`AUTOCLIP_API_KEY`는 선택입니다. 데스크톱 앱에 모델 키가 이미 저장돼 있으면 비워 둡니다. 비어 있거나 치환되지 않은 `${user_config...}`는 환경 변수에 쓰지 않으므로 데스크톱 설정을 덮어쓰지 않습니다.

`manifest.json`의 `server.type`은 `python`입니다. 현재 Smithery CLI가 MCPB의 `uv` 타입을 인식하지 못하기 때문입니다. 실행 명령은 여전히 `uv`입니다. 매니페스트에 `tools`를 쓰지 않습니다. `inputSchema`가 없다는 이유로 Smithery가 게시를 거부하는 것을 막기 위해서입니다.

아이콘은 데스크톱용 512×512 `src-tauri/icons/icon.png`입니다.

패키징과 게시 절차는 `docs/CLI_AND_MCP.md`를 봅니다. 저장소 루트에서 `python scripts/pack_mcpb.py`를 실행합니다. Smithery API key를 저장소에 쓰지 말고, 여기서 `smithery mcp publish`를 실행하지도 않습니다.
