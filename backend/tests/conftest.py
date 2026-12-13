import os
import uuid

# Tests hammer login/signup far faster than any real client.
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

import pytest  # noqa: E402
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.fixture
def api_client() -> TestClient:
    return client


def unique_email() -> str:
    return f"test-{uuid.uuid4().hex}@example.com"
