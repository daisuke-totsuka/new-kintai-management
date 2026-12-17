"""Use an explicitly designated Supabase test project and a dedicated login."""
import os
from datetime import datetime, timezone
from urllib.parse import urlsplit
from uuid import uuid4

import pytest


def _url(value):
    try:
        parts = urlsplit(value)
        if not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            return None
        if parts.scheme != "https" and not (
            parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1", "::1"}
        ):
            return None
        return value.rstrip("/")
    except ValueError:
        return None


def insert_test_branch(repo, branch_code, name, operator_employee_id):
    now = datetime.now(timezone.utc).isoformat()
    return repo.create({
        "branch_code": branch_code,
        "branch_name": name,
        "is_active": True,
        "created_by": operator_employee_id,
        "created_at": now,
        "updated_by": operator_employee_id,
        "updated_at": now,
    })


@pytest.fixture
def live_admin():
    from config.config import DB_TYPE, SUPABASE_URL

    expected = _url(os.getenv("KINTAI_TEST_SUPABASE_URL", ""))
    if expected is None or expected != _url(SUPABASE_URL or "") or DB_TYPE != "supabase":
        pytest.skip("接続先は指定された専用Supabaseと一致する必要があります。")
    if os.getenv("IS_PROD", "false").lower() != "false":
        pytest.skip("開発用の認証設定が必要です。")
    email = os.getenv("KINTAI_TEST_ADMIN_EMAIL")
    password = os.getenv("KINTAI_TEST_ADMIN_PASSWORD")
    if not email or not password:
        pytest.skip("専用管理者のログイン設定が必要です。")

    from app import app

    client = app.test_client()
    login = client.post("/login", json={"email": email, "password": password})
    if login.status_code == 401:
        pytest.skip("専用管理者でログインできません。")
    assert login.status_code == 200, "専用管理者ログインAPIで障害が発生しました。"
    me = client.get("/auth/me")
    assert me.status_code == 200, "ログイン後に認証Cookieを使用できません。"
    user = me.get_json()["user"]
    if user.get("role_id") != "ADMIN" or not user.get("employee_id"):
        pytest.skip("専用の管理者ロールと社員番号が必要です。")
    return client, str(user["employee_id"])


@pytest.fixture
def live_branch(live_admin):
    from repositories.branch_repository import BranchRepository

    repo = BranchRepository()
    prefix = "TEST_IT_" + uuid4().hex[:12]
    for number in range(900, 1000):
        code = str(number)
        if not repo.find_by_branch_code(code) and not repo.find_by_branch_code("B" + code):
            break
    else:
        pytest.skip("専用の支店コード900～999に空きがありません。")

    client, employee_id = live_admin
    try:
        yield repo, client, employee_id, code, prefix
    finally:
        row = repo.find_by_branch_code(code)
        if row and str(row.get("branch_name", "")).startswith(prefix + "_"):
            filters = {"branch_code": code, "branch_name": row["branch_name"]}
            repo.db.delete("branches", filters)
            assert not repo.db.find_one("branches", filters), "作成したテスト支店がDBに残りました。"
