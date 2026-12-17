import bcrypt

from services import auth_service
from services.auth_service import AuthService


class FakeUser:
    def __init__(self, password):
        self.password = password


class FakeUserRepository:
    def __init__(self, user=None):
        self.user = user
        self.requested_emails = []

    def find_by_username(self, email):
        self.requested_emails.append(email)
        return self.user


def test_login_rejects_missing_email_or_password_without_repository_lookup(monkeypatch):
    repo = FakeUserRepository()
    service = service_with_repo(monkeypatch, repo)

    assert service.login("", "password") is None
    assert service.login("user@example.com", "") is None
    assert repo.requested_emails == []


def test_login_rejects_unknown_user(monkeypatch):
    repo = FakeUserRepository()
    service = service_with_repo(monkeypatch, repo)

    assert service.login("missing@example.com", "password") is None
    assert repo.requested_emails == ["missing@example.com"]


def test_login_rejects_user_without_password_hash(monkeypatch):
    repo = FakeUserRepository(FakeUser(password=""))
    service = service_with_repo(monkeypatch, repo)

    assert service.login("user@example.com", "password") is None


def test_login_rejects_invalid_password(monkeypatch):
    repo = FakeUserRepository(FakeUser(password=password_hash("correct-password")))
    service = service_with_repo(monkeypatch, repo)

    assert service.login("user@example.com", "wrong-password") is None


def test_login_returns_user_when_password_matches(monkeypatch):
    user = FakeUser(password=password_hash("correct-password"))
    repo = FakeUserRepository(user)
    service = service_with_repo(monkeypatch, repo)

    assert service.login("user@example.com", "correct-password") is user


def service_with_repo(monkeypatch, repo):
    monkeypatch.setattr(auth_service, "UserRepository", lambda: repo)
    return AuthService()


def password_hash(password):
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
