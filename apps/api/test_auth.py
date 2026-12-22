import sqlite3
import uuid
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from app.main import app
from app.routers import auth as auth_router


class FakeGoogleResponse:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class FakeGoogleClient:
    def __init__(self, tokens, user_info):
        self.tokens = tokens
        self.user_info = user_info

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, url, data=None):
        return FakeGoogleResponse(self.tokens)

    async def get(self, url, headers=None):
        return FakeGoogleResponse(self.user_info)


def _mock_google(monkeypatch, email):
    tokens = {"access_token": "google-access-token"}
    user_info = {"email": email, "name": "Google User"}
    monkeypatch.setattr(
        auth_router.httpx,
        "AsyncClient",
        lambda: FakeGoogleClient(tokens, user_info),
    )


def _oauth_callback(client, monkeypatch, email, google_code="google-auth-code-123"):
    _mock_google(monkeypatch, email)
    response = client.get(
        "/auth/google/callback",
        params={"code": google_code},
        follow_redirects=False,
    )
    assert response.status_code == 302
    location = response.headers["location"]
    parsed = urlparse(location)
    query = parse_qs(parsed.query)
    expected = urlparse(auth_router.FRONTEND_URL)
    assert parsed.scheme == expected.scheme
    assert parsed.netloc == expected.netloc
    assert parsed.path == expected.path
    assert "token" not in query
    assert "code" in query and len(query["code"]) == 1
    assert "." not in query["code"][0]
    assert "token=" not in location
    return query["code"][0]


def test_auth_flow():
    with TestClient(app) as client:
        # 1. Register User
        email = "test@example.com"
        password = "password123"
        payload = {
            "email": email,
            "password": password,
            "full_name": "Test User"
        }

        response = client.post("/users/", json=payload)

        # It's okay if the user already exists for this test flow
        assert response.status_code == 200 or (response.status_code == 400 and "Email already registered" in response.text)

        # 2. Login (Get Token)
        login_data = {
            "username": email,
            "password": password
        }
        response = client.post("/token", data=login_data)

        assert response.status_code == 200
        token = response.json().get("access_token")
        assert token is not None


def test_google_callback_redirects_with_one_time_code_not_jwt(monkeypatch):
    with TestClient(app) as client:
        email = f"oauth-{uuid.uuid4().hex}@example.com"
        code = _oauth_callback(client, monkeypatch, email)
        assert len(code) >= 32

        response = client.post("/auth/google/exchange", json={"code": code})
        assert response.status_code == 200
        body = response.json()
        assert body["token_type"] == "bearer"
        assert body["access_token"]

        # The same code cannot be exchanged twice.
        replay = client.post("/auth/google/exchange", json={"code": code})
        assert replay.status_code == 400


def test_google_exchange_rejects_expired_code(monkeypatch):
    with TestClient(app) as client:
        email = f"oauth-expired-{uuid.uuid4().hex}@example.com"
        monkeypatch.setattr(auth_router, "OAUTH_CODE_TTL_SECONDS", -1)
        code = _oauth_callback(
            client, monkeypatch, email, google_code="expired-google-code"
        )

        response = client.post("/auth/google/exchange", json={"code": code})
        assert response.status_code == 400


def test_google_exchange_rejects_unknown_code():
    with TestClient(app) as client:
        response = client.post(
            "/auth/google/exchange", json={"code": "definitely-not-issued"}
        )
        assert response.status_code == 400


def test_google_callback_does_not_create_dummy_password(monkeypatch):
    with TestClient(app) as client:
        email = f"oauth-nopass-{uuid.uuid4().hex}@example.com"
        google_code = "google-auth-code-123"
        _oauth_callback(client, monkeypatch, email, google_code=google_code)

        conn = sqlite3.connect("iwardrobe.db")
        try:
            row = conn.execute(
                "SELECT hashed_password FROM users WHERE email = ?", (email,)
            ).fetchone()
        finally:
            conn.close()

        assert row is not None
        assert row[0] is None

        # The old deterministic dummy password (and any other password) is unusable.
        old_dummy = "google_oauth_user_" + google_code[:10]
        for password in (old_dummy, "password123"):
            response = client.post(
                "/token", data={"username": email, "password": password}
            )
            assert response.status_code == 401
