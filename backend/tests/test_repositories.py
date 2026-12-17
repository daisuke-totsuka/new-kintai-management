import pytest

from repositories.attendance_repository import AttendanceRepository
from repositories.branch_repository import BranchRepository
from repositories.role_repository import RoleRepository


class RecordingDB:
    def __init__(self, find_all_rows=None, find_one_result=None, insert_result="echo"):
        self.find_all_rows = find_all_rows if find_all_rows is not None else []
        self.find_one_result = find_one_result
        self.insert_result = insert_result
        self.calls = []

    def find_all(self, table, filters=None):
        self.calls.append(("find_all", table, filters))
        return [dict(row) for row in self.find_all_rows]

    def find_one(self, table, filters=None):
        self.calls.append(("find_one", table, filters))
        return dict(self.find_one_result) if self.find_one_result else None

    def insert(self, table, data):
        self.calls.append(("insert", table, data))
        if self.insert_result == "echo":
            if isinstance(data, list):
                return [dict(row) for row in data]
            return dict(data)
        return self.insert_result

    def update(self, table, filters, data):
        self.calls.append(("update", table, filters, data))
        return dict(data)

    def delete(self, table, filters):
        self.calls.append(("delete", table, filters))
        return {"deleted": True}


def _repo(repository_class, db):
    repository = repository_class.__new__(repository_class)
    repository.db = db
    return repository


def test_branch_repository_next_code_ignores_invalid_codes_and_keeps_three_digits():
    db = RecordingDB(
        find_all_rows=[
            {"branch_code": "001"},
            {"branch_code": "B009"},
            {"branch_code": "b010"},
            {"branch_code": "XYZ"},
            {"branch_code": None},
        ]
    )
    repo = _repo(BranchRepository, db)

    assert repo.get_next_branch_code() == "011"
    assert db.calls == [("find_all", "branches", {})]


def test_branch_repository_next_code_rejects_exhausted_code_space():
    db = RecordingDB(find_all_rows=[{"branch_code": "999"}])
    repo = _repo(BranchRepository, db)

    with pytest.raises(ValueError, match="No branch code available"):
        repo.get_next_branch_code()


def test_role_repository_replace_menu_maps_deletes_old_maps_and_inserts_audit_rows():
    db = RecordingDB()
    repo = _repo(RoleRepository, db)
    now = "2026-09-17T00:00:00+00:00"

    created = repo.replace_menu_maps(
        role_id="ADMIN",
        menu_ids=["ATTENDANCE", "ROLE_MANAGEMENT"],
        operator_employee_id="EMP001",
        now=now,
    )

    assert db.calls[0] == ("delete", "role_menu_maps", {"role_id": "ADMIN"})
    insert_call = db.calls[1]
    assert insert_call[0:2] == ("insert", "role_menu_maps")
    assert insert_call[2] == [
        {
            "role_id": "ADMIN",
            "menu_id": "ATTENDANCE",
            "created_by": "EMP001",
            "created_at": now,
            "updated_by": "EMP001",
            "updated_at": now,
        },
        {
            "role_id": "ADMIN",
            "menu_id": "ROLE_MANAGEMENT",
            "created_by": "EMP001",
            "created_at": now,
            "updated_by": "EMP001",
            "updated_at": now,
        },
    ]
    assert created == insert_call[2]


def test_role_repository_replace_menu_maps_with_empty_menu_ids_only_deletes_old_maps():
    db = RecordingDB()
    repo = _repo(RoleRepository, db)

    created = repo.replace_menu_maps(
        role_id="USER",
        menu_ids=[],
        operator_employee_id="EMP001",
        now="2026-09-17T00:00:00+00:00",
    )

    assert created == []
    assert db.calls == [("delete", "role_menu_maps", {"role_id": "USER"})]


def test_attendance_repository_replace_summary_creates_or_updates_with_header_id():
    update_db = RecordingDB(find_one_result={"monthly_header_id": "HDR001"})
    update_repo = _repo(AttendanceRepository, update_db)

    update_repo.replace_summary("HDR001", {"work_minutes": 480})

    assert update_db.calls == [
        ("find_one", "attendance_summaries", {"monthly_header_id": "HDR001"}),
        (
            "update",
            "attendance_summaries",
            {"monthly_header_id": "HDR001"},
            {"work_minutes": 480, "monthly_header_id": "HDR001"},
        ),
    ]

    create_db = RecordingDB(find_one_result=None)
    create_repo = _repo(AttendanceRepository, create_db)

    create_repo.replace_summary("HDR002", {"work_minutes": 450})

    assert create_db.calls == [
        ("find_one", "attendance_summaries", {"monthly_header_id": "HDR002"}),
        (
            "insert",
            "attendance_summaries",
            {"work_minutes": 450, "monthly_header_id": "HDR002"},
        ),
    ]

