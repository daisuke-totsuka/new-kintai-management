import os
from pathlib import Path
from uuid import uuid4

import bcrypt
import pytest
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from live_db_fixture import insert_test_branch, live_admin, live_branch
from repositories.user_repository import UserRepository


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_BACKEND_INTEGRATION_TESTS") != "1",
        reason="RUN_BACKEND_INTEGRATION_TESTS=1 と専用Supabaseの明示指定が必要です。",
    ),
]


def test_create_new_user_integration_success(json_metadata, live_branch):
    branch_repo, client, operator_employee_id, branch_code, prefix = live_branch
    insert_test_branch(branch_repo, branch_code, f"{prefix}_Users", operator_employee_id)
    repo = UserRepository()
    test_run = uuid4()
    employee_id = str(9_000_000_000 + test_run.int % 1_000_000_000)
    email = f"integration_test_{test_run.hex}@example.com"
    password = uuid4().hex + "A!5"
    assert repo.find_by_employee_id(employee_id) is None, "試験用社員番号が既に使用されています。"
    assert repo.find_by_email(email) is None, "試験用メールが既に使用されています。"
    filters = {"employee_id": employee_id, "email": email}

    json_metadata["input_employee_id"] = employee_id
    json_metadata["input_email"] = email
    json_metadata["created_by"] = operator_employee_id
    json_metadata["updated_by"] = operator_employee_id

    try:
        response = client.post(
            "/new_users",
            json={
                "name": f"{prefix}_User",
                "email": email,
                "password": password,
                "employee_id": employee_id,
                "role_id": "USER",
                "is_active": True,
                "branch_code": branch_code,
            },
        )

        assert response.status_code == 201, response.get_data(as_text=True)
        body = response.get_json()
        assert body["success"] is True
        assert body["user"]["employee_id"] == employee_id
        assert body["user"]["email"] == email
        assert "password_hash" not in body["user"]

        created_user = repo.find_by_employee_id(employee_id)
        assert created_user is not None
        assert created_user["employee_id"] == employee_id
        assert created_user["email"] == email
        assert created_user["password_hash"]
        assert created_user["password_hash"] != password
        assert bcrypt.checkpw(
            password.encode("utf-8"),
            created_user["password_hash"].encode("utf-8"),
        )
        assert created_user["created_by"] == operator_employee_id
        assert created_user["updated_by"] == operator_employee_id

        created_user_by_email = repo.find_by_email(email)
        assert created_user_by_email is not None
        assert created_user_by_email["employee_id"] == employee_id
    finally:
        if repo.db.find_one("users", filters):
            repo.db.delete("users", filters)
            assert not repo.db.find_one("users", filters), "作成したテストユーザーがDBに残りました。"
