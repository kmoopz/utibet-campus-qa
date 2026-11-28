"""PyCharm-friendly local server entry point.

Run this file (not `uvicorn` from the terminal) from PyCharm:
    Working directory: <project>/backend
    Script:            <project>/backend/run.py
    Interpreter:       <project>/.venv/Scripts/python.exe

The default port is 8001 because the Docker Compose deployment already uses
8000 and 8080 on this machine.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

import uvicorn  # noqa: E402


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


if __name__ == "__main__":
    host = os.getenv("UVICORN_HOST", "127.0.0.1")
    port = int(os.getenv("UVICORN_PORT", "8001"))
    reload = env_bool("UVICORN_RELOAD", False)
    print(f"Campus QA backend: http://{host}:{port}")
    print(f"API docs:         http://{host}:{port}/docs")
    print(f"Project root:     {PROJECT_DIR}")
    print(f"Database:         {os.getenv('DATABASE_URL', 'sqlite:///./data/smart_qa.db')}")
    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=reload,
        log_level=os.getenv("UVICORN_LOG_LEVEL", "info"),
    )
