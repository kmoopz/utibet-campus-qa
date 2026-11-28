from __future__ import annotations

import os
import tempfile
import uuid
from dataclasses import replace
from pathlib import Path

# Configure before importing the application module: create_app() runs at
# import time for uvicorn, and tests must never touch the developer database or
# the real LLM endpoint.
_TMP = tempfile.mkdtemp(prefix="smartqa-tests-")
_TEST_DB_DIR = Path(__file__).resolve().parents[2] / "data" / "pytest"
_TEST_DB_DIR.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_DB_DIR / 'bootstrap.db').as_posix()}"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["SEED_ON_START"] = "true"
os.environ["FRONTEND_DIST"] = f"{_TMP}/no-frontend"
os.environ["ADMIN_TOKEN"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture()
def client():
    settings = Settings.load()
    database_path = _TEST_DB_DIR / f"test-{uuid.uuid4().hex[:12]}.db"
    settings = replace(
        settings,
        database_url=f"sqlite:///{database_path.as_posix()}",
        llm_provider="mock",
        seed_on_start=True,
        frontend_dist=str(_TEST_DB_DIR / "no-frontend"),
        admin_token="",
        mock_stream_delay_ms=0,
    )
    application = create_app(settings)
    with TestClient(application) as test_client:
        yield test_client
    try:
        database_path.unlink(missing_ok=True)
    except OSError:
        pass
