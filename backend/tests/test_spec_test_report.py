import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / "scripts" / "generate-spec-test-report.py"


def load_spec_report_module():
    spec = importlib.util.spec_from_file_location("spec_test_report", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def make_spec(spec_id, required_tests, **overrides):
    return {
        "spec_id": spec_id,
        "spec_name": f"{spec_id} 仕様",
        "category": "テスト",
        "required_tests": required_tests,
        **overrides,
    }


def make_test(
    module,
    spec_ids,
    test_kinds,
    status="PASS",
    test_id="T001",
    target="Backend",
    file="backend/tests/test_sample.py",
    **overrides,
):
    return module.TestCase(
        target=target,
        test_id=test_id,
        test_name=f"{test_id} テスト",
        status=status,
        file=file,
        spec_ids=spec_ids,
        test_kinds=test_kinds,
        **overrides,
    )


def coverage_row(report, spec_id):
    return next(row for row in report["coverage_rows"] if row[0] == spec_id)


def test_spec_report_marks_complete_when_required_tests_pass():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [make_spec("ATT-001", ["normal", "abnormal"])],
        [
            make_test(module, ["ATT-001"], ["normal"], test_id="T001"),
            make_test(module, ["ATT-001"], ["abnormal"], test_id="T002"),
        ],
    )

    row = coverage_row(report, "ATT-001")
    assert row[12] == "完了"
    assert report["summary"]["complete"] == 1


def test_spec_report_marks_partial_when_required_kind_is_missing():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [make_spec("ATT-002", ["normal", "abnormal"])],
        [make_test(module, ["ATT-002"], ["normal"])],
    )

    row = coverage_row(report, "ATT-002")
    assert row[12] == "一部不足"
    assert ["ATT-002", "ATT-002 仕様", "異常系テストなし", "異常系テスト追加"] in report["gap_rows"]


def test_spec_report_marks_untested_when_no_test_exists():
    module = load_spec_report_module()
    report = module.build_spec_report([make_spec("ATT-003", ["normal"])], [])

    row = coverage_row(report, "ATT-003")
    assert row[12] == "未テスト"
    assert report["summary"]["untested"] == 1


def test_spec_report_marks_partial_when_fail_exists():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [make_spec("ATT-004", ["normal"])],
        [make_test(module, ["ATT-004"], ["normal"], status="FAIL")],
    )

    row = coverage_row(report, "ATT-004")
    assert row[10] == 1
    assert row[12] == "一部不足"


def test_spec_report_marks_partial_when_skip_exists():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [make_spec("ATT-005", ["normal"])],
        [make_test(module, ["ATT-005"], ["normal"], status="SKIP")],
    )

    row = coverage_row(report, "ATT-005")
    assert row[11] == 1
    assert row[12] == "一部不足"


def test_spec_report_reports_unregistered_spec_test():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [make_spec("ATT-006", ["normal"])],
        [make_test(module, ["ATT-099"], ["normal"])],
    )

    assert report["summary"]["unregistered_test_count"] == 1
    assert report["unregistered_rows"][0][0] == "ATT-099"


def test_spec_report_excludes_deprecated_spec_from_active_verdict_counts():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [make_spec("E012", [], status="deprecated", test_required=False)],
        [],
    )

    row = coverage_row(report, "E012")
    assert row[12] == "廃止"
    assert report["summary"]["spec_total"] == 1
    assert report["summary"]["active_spec_count"] == 0
    assert report["summary"]["deprecated_spec_count"] == 1
    assert report["summary"]["complete"] == 0
    assert report["summary"]["partial"] == 0
    assert report["summary"]["untested"] == 0
    assert report["gap_rows"] == []


def test_spec_report_classifies_out_of_scope_test_without_spec_id():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [make_spec("E001", ["abnormal"])],
        [
            make_test(
                module,
                [],
                ["normal"],
                test_id="REPORT_SPEC999",
                spec_scope="out_of_scope",
                feature="仕様レポート生成",
            )
        ],
    )

    assert report["summary"]["out_of_scope_test_count"] == 1
    assert report["summary"]["unassigned_test_count"] == 0
    assert report["out_of_scope_rows"][0][4] == "仕様レポート生成"
    assert report["out_of_scope_rows"][0][-1] == "仕様管理対象外"


def test_spec_report_does_not_extract_spec_id_from_out_of_scope_metadata_text():
    module = load_spec_report_module()
    test_case = module.build_test_case(
        target="Backend",
        status="PASS",
        file="backend/tests/test_spec_test_report.py",
        result_name="REPORT_SPEC999 E001 self test",
        runtime_id="backend/tests/test_spec_test_report.py::test_self_report_e001_text",
        metadata={
            "testId": "REPORT_SPEC999",
            "testName": "E001を含む自己テスト",
            "specScope": "out_of_scope",
            "outOfScopeReason": "仕様レポート生成ロジックの自己テスト",
            "input": "E001",
        },
    )
    report = module.build_spec_report([make_spec("E001", ["abnormal"])], [test_case])

    assert test_case.spec_ids == []
    assert report["summary"]["out_of_scope_test_count"] == 1
    assert report["summary"]["assigned_test_count"] == 0
    assert report["summary"]["untested"] == 1


def test_spec_report_counts_remaining_attendance_gap_tests():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [
            make_spec("E003", ["abnormal", "boundary"]),
            make_spec("E013", ["normal", "abnormal", "boundary"]),
            make_spec("E014", ["normal", "abnormal", "boundary"]),
            make_spec("E019", ["abnormal", "boundary"]),
        ],
        [
            make_test(
                module,
                ["E003", "E013", "E014", "E019"],
                ["abnormal"],
                test_id="ATT_SVC007",
                target="Backend",
                file="backend/tests/test_attendance.py",
            ),
            make_test(
                module,
                ["E003"],
                ["boundary"],
                test_id="ATT_SVC023",
                target="Backend",
                file="backend/tests/test_attendance.py",
            ),
            make_test(
                module,
                ["E013"],
                ["normal", "boundary"],
                test_id="ATT_SVC024",
                target="Backend",
                file="backend/tests/test_attendance.py",
            ),
            make_test(
                module,
                ["E014"],
                ["normal", "boundary"],
                test_id="ATT_SVC025",
                target="Backend",
                file="backend/tests/test_attendance.py",
            ),
            make_test(
                module,
                ["E019"],
                ["boundary"],
                test_id="ATT_SVC026",
                target="Backend",
                file="backend/tests/test_attendance.py",
            ),
        ],
    )

    detail_test_ids_by_spec = {}
    for row in report["detail_rows"]:
        detail_test_ids_by_spec.setdefault(row[0], set()).add(row[1])

    assert detail_test_ids_by_spec["E003"] == {"ATT_SVC007", "ATT_SVC023"}
    assert detail_test_ids_by_spec["E013"] == {"ATT_SVC007", "ATT_SVC024"}
    assert detail_test_ids_by_spec["E014"] == {"ATT_SVC007", "ATT_SVC025"}
    assert detail_test_ids_by_spec["E019"] == {"ATT_SVC007", "ATT_SVC026"}
    assert report["summary"]["assigned_test_count"] == 5
    assert report["summary"]["complete"] == 4
    assert report["summary"]["partial"] == 0
    assert report["summary"]["untested"] == 0
    assert all(count == 0 for count in report["summary"]["missing_by_kind"].values())
    assert report["gap_rows"] == []


def test_spec_report_keeps_candidate_spec_test_unassigned_until_formally_linked():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [
            make_spec("E004", ["abnormal"]),
            make_spec("E005", ["abnormal"]),
        ],
        [
            make_test(
                module,
                [],
                ["abnormal"],
                test_id="ATT_UI018",
                target="Frontend",
                file="frontend/tests/components/attendance/AttendancePage.test.tsx",
                metadata_file="AttendancePage.metadata.json",
                feature="勤怠画面UI",
            )
        ],
    )

    assert report["summary"]["unassigned_test_count"] == 1
    assert report["summary"]["out_of_scope_test_count"] == 0
    assert report["unassigned_rows"][0][2] == "ATT_UI018"
    assert report["unassigned_rows"][0][6] == ["E004", "E005"]
    assert report["unassigned_rows"][0][-1] == "仕様ID未割当"


def test_spec_report_counts_formally_assigned_spec_test():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [make_spec("E003", ["abnormal"])],
        [make_test(module, ["E003"], ["abnormal"], test_id="ATT_SVC999")],
    )

    row = coverage_row(report, "E003")
    assert row[12] == "完了"
    assert report["summary"]["assigned_test_count"] == 1
    assert report["summary"]["complete"] == 1


def test_spec_report_counts_new_formal_attendance_spec_assignments():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [
            make_spec("E001", ["abnormal"]),
            make_spec("E017", ["normal", "abnormal", "boundary"]),
            make_spec("E018", ["normal", "abnormal"]),
        ],
        [
            make_test(module, ["E018"], ["normal"], test_id="ATT_UI027", target="Frontend"),
            make_test(module, ["E017"], ["abnormal", "boundary"], test_id="ATT_UI017", target="Frontend"),
            make_test(module, ["E001"], ["abnormal"], test_id="NWT_SVC002", target="Backend"),
            make_test(module, ["E017"], ["abnormal", "boundary"], test_id="ATT_SVC004", target="Backend"),
        ],
    )

    detail_by_test_id = {row[1]: row for row in report["detail_rows"]}

    assert detail_by_test_id["ATT_UI027"][:5] == ["E018", "ATT_UI027", "ATT_UI027 テスト", "正常系", "Frontend"]
    assert detail_by_test_id["ATT_UI017"][:5] == ["E017", "ATT_UI017", "ATT_UI017 テスト", "異常系, 境界値", "Frontend"]
    assert detail_by_test_id["NWT_SVC002"][:5] == ["E001", "NWT_SVC002", "NWT_SVC002 テスト", "異常系", "Backend"]
    assert detail_by_test_id["ATT_SVC004"][:5] == ["E017", "ATT_SVC004", "ATT_SVC004 テスト", "異常系, 境界値", "Backend"]
    assert coverage_row(report, "E018")[4] == "○"
    assert report["summary"]["assigned_test_count"] == 4
    assert report["summary"]["unassigned_test_count"] == 0


def test_spec_report_outputs_vba_traceability_by_frontend_backend_target():
    module = load_spec_report_module()
    report = module.build_spec_report(
        [
            make_spec(
                "E021",
                ["normal"],
                spec_name="勤務時間の集計結果を表示する",
                vba_process="reference/マクロソースコード.txt:1499-1504",
                frontend_required=True,
                backend_required=False,
            )
        ],
        [
            make_test(
                module,
                ["E021"],
                ["normal"],
                test_id="ATT_UI043",
                target="Frontend",
                file="frontend/tests/components/attendance/AttendancePage.test.tsx",
            )
        ],
    )

    assert report["trace_rows"] == [
        [
            "E021",
            "勤務時間の集計結果を表示する",
            "reference/マクロソースコード.txt:1499-1504",
            "対象",
            "ATT_UI043",
            "ATT_UI043:PASS",
            "対象外",
            "",
            "対象外",
            "完了",
        ]
    ]
