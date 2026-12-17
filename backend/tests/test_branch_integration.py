import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from live_db_fixture import insert_test_branch, live_admin, live_branch


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_BACKEND_INTEGRATION_TESTS") != "1",
        reason="RUN_BACKEND_INTEGRATION_TESTS=1 と専用Supabaseの明示指定が必要です。",
    ),
]


def test_branch_search_integration(json_metadata, live_branch):
    repo, client, operator_employee_id, branch_code, prefix = live_branch
    branch_name = f"{prefix}_Search"

    insert_test_branch(repo, branch_code, branch_name, operator_employee_id)
    json_metadata["input_employee_id"] = branch_code
    json_metadata["input_email"] = branch_name

    response = client.get(f"/branches/{branch_code}")

    assert response.status_code == 200, response.get_data(as_text=True)
    body = response.get_json()
    assert body["success"] is True
    assert body["branch"]["branch_code"] == branch_code
    assert body["branch"]["branch_name"] == branch_name


def test_branch_create_integration(json_metadata, live_branch):
    repo, client, operator_employee_id, branch_code, prefix = live_branch
    branch_name = f"{prefix}_Create"

    json_metadata["input_employee_id"] = branch_code
    json_metadata["input_email"] = branch_name

    response = client.post(
        "/branches",
        json={
            "branch_code": branch_code,
            "branch_name": branch_name,
            "is_active": True,
        },
    )

    assert response.status_code == 201, response.get_data(as_text=True)
    body = response.get_json()
    assert body["success"] is True
    assert body["branch"]["branch_code"] == branch_code
    assert body["branch"]["branch_name"] == branch_name
    assert body["branch"]["created_by"] == operator_employee_id

    created = repo.find_by_branch_code(branch_code)
    assert created is not None
    assert created["branch_name"] == branch_name
    assert created["is_active"] is True
    assert created["created_by"] == operator_employee_id
    assert created["updated_by"] == operator_employee_id


def test_branch_manager_create_integration(json_metadata, live_branch):
    repo, client, operator_employee_id, branch_code, prefix = live_branch
    manager_employee_id = operator_employee_id
    branch_name = f"{prefix}_Manager"

    json_metadata["input_employee_id"] = manager_employee_id
    json_metadata["input_email"] = branch_name

    response = client.post(
        "/branches",
        json={
            "branch_code": branch_code,
            "branch_name": branch_name,
            "manager_employee_id": manager_employee_id,
            "is_active": True,
        },
    )

    assert response.status_code == 201, response.get_data(as_text=True)
    body = response.get_json()
    assert body["success"] is True
    assert body["branch"]["branch_code"] == branch_code
    assert body["branch"]["manager_employee_id"] == manager_employee_id
    assert body["branch"]["created_by"] == operator_employee_id

    created = repo.find_by_branch_code(branch_code)
    assert created is not None
    assert created["manager_employee_id"] == manager_employee_id


def test_branch_update_integration(json_metadata, live_branch):
    repo, client, operator_employee_id, branch_code, prefix = live_branch
    before_name = f"{prefix}_UpdateBefore"
    after_name = f"{prefix}_UpdateAfter"

    insert_test_branch(repo, branch_code, before_name, operator_employee_id)
    json_metadata["input_employee_id"] = branch_code
    json_metadata["input_email"] = after_name

    response = client.put(
        f"/branches/{branch_code}",
        json={
            "branch_code": branch_code,
            "branch_name": after_name,
            "is_active": True,
        },
    )

    assert response.status_code == 200, response.get_data(as_text=True)
    body = response.get_json()
    assert body["success"] is True
    assert body["branch"]["branch_name"] == after_name
    assert body["branch"]["updated_by"] == operator_employee_id

    updated = repo.find_by_branch_code(branch_code)
    assert updated["branch_name"] == after_name
    assert updated["updated_by"] == operator_employee_id


def test_branch_delete_integration(json_metadata, live_branch):
    repo, client, operator_employee_id, branch_code, prefix = live_branch
    branch_name = f"{prefix}_Delete"

    insert_test_branch(repo, branch_code, branch_name, operator_employee_id)
    json_metadata["input_employee_id"] = branch_code
    json_metadata["input_email"] = branch_name

    response = client.delete(f"/branches/{branch_code}")

    assert response.status_code == 200, response.get_data(as_text=True)
    body = response.get_json()
    assert body["success"] is True
    assert body["branch"]["is_active"] is False
    assert body["branch"]["updated_by"] == operator_employee_id

    deleted = repo.find_by_branch_code(branch_code)
    assert deleted["is_active"] is False
    assert deleted["updated_by"] == operator_employee_id
