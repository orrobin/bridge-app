from app.core.config import Settings, validate_settings
from tests.conftest import unique_email

PASSWORD = "correct-horse-battery-staple"


def _login(api_client, email):
    api_client.post("/auth/signup", json={"email": email, "password": PASSWORD})
    token = api_client.post("/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {token.json()['access_token']}"}


def test_me_reports_consent_state(api_client):
    email = unique_email()
    headers = _login(api_client, email)

    me = api_client.get("/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == email
    assert me.json()["has_current_consent"] is False

    api_client.post(
        "/consent",
        json={"jurisdiction": "IL", "is_adult_confirmed": True, "other_party_notice_ack": True},
        headers=headers,
    )
    assert api_client.get("/auth/me", headers=headers).json()["has_current_consent"] is True


def test_login_is_case_insensitive(api_client):
    email = unique_email()
    api_client.post("/auth/signup", json={"email": email, "password": PASSWORD})
    response = api_client.post("/auth/login", json={"email": email.upper(), "password": PASSWORD})
    assert response.status_code == 200


def test_delete_account_removes_user(api_client):
    email = unique_email()
    headers = _login(api_client, email)
    api_client.post(
        "/consent",
        json={"jurisdiction": "IL", "is_adult_confirmed": True, "other_party_notice_ack": True},
        headers=headers,
    )
    api_client.post("/upload", json={"raw_text": "A: hi\nB: hello"}, headers=headers)

    assert api_client.delete("/auth/me", headers=headers).status_code == 204
    assert api_client.get("/auth/me", headers=headers).status_code == 401
    relogin = api_client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert relogin.status_code == 401


def test_consent_notice_in_hebrew(api_client):
    he = api_client.get("/consent/notice?lang=he").json()
    en = api_client.get("/consent/notice").json()
    assert he != en
    assert any("א" <= ch <= "ת" for ch in str(he))


def test_upload_rejects_oversized_chat(api_client):
    headers = _login(api_client, unique_email())
    api_client.post(
        "/consent",
        json={"jurisdiction": "IL", "is_adult_confirmed": True, "other_party_notice_ack": True},
        headers=headers,
    )
    big = "A: " + "x" * 100_001
    assert api_client.post("/upload", json={"raw_text": big}, headers=headers).status_code == 422


def test_production_replaces_weak_jwt_secret_with_random_one():
    weak = Settings(environment="production")
    validate_settings(weak)
    assert weak.jwt_secret != "dev-secret-change-me"
    assert len(weak.jwt_secret) >= 32

    strong = Settings(environment="production", jwt_secret="x" * 40)
    validate_settings(strong)
    assert strong.jwt_secret == "x" * 40

    dev = Settings(environment="development")
    validate_settings(dev)
    assert dev.jwt_secret == "dev-secret-change-me"


def test_database_url_uses_psycopg_driver():
    for url in ("postgres://u:p@h:5432/db", "postgresql://u:p@h:5432/db"):
        assert Settings(database_url=url).database_url == "postgresql+psycopg://u:p@h:5432/db"
    keep = "postgresql+psycopg://u:p@h/db"
    assert Settings(database_url=keep).database_url == keep


def test_rate_limiter_returns_429():
    from fastapi import Depends, FastAPI
    from fastapi.testclient import TestClient

    from app.core import rate_limit as rl
    from app.core.config import get_settings

    app = FastAPI()

    @app.get("/x", dependencies=[Depends(rl.rate_limit("t", limit=2, window_seconds=60))])
    def x():
        return {"ok": True}

    settings = get_settings()
    original = settings.rate_limit_enabled
    settings.rate_limit_enabled = True
    rl.reset_rate_limits()
    try:
        client = TestClient(app)
        assert client.get("/x").status_code == 200
        assert client.get("/x").status_code == 200
        blocked = client.get("/x")
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
    finally:
        settings.rate_limit_enabled = original
        rl.reset_rate_limits()
