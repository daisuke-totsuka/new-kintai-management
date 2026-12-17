import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "docs" / "test_specifications.json"
OUTPUT_DIR = ROOT / "test-results" / "summary"
FRONTEND_RESULT_PATH = ROOT / "test-results" / "frontend" / "unit" / "result.json"
BACKEND_RESULT_PATH = ROOT / "test-results" / "backend" / "unit" / "result.json"
FRONTEND_METADATA_DIR = ROOT / "frontend" / "tests" / "metadata"
BACKEND_METADATA_DIR = ROOT / "backend" / "tests" / "metadata"

SPEC_ID_PATTERN = re.compile(r"\b(?:E\d{3}|[A-Z]{2,}-\d{3})\b")
SPEC_STATUS_DEPRECATED = "deprecated"
VERDICT_COMPLETE = "完了"
VERDICT_PARTIAL = "一部不足"
VERDICT_UNTESTED = "未テスト"
VERDICT_DEPRECATED = "廃止"
VERDICT_UNREGISTERED = "仕様未登録テスト"
VERDICT_UNASSIGNED = "仕様ID未割当"
VERDICT_OUT_OF_SCOPE = "仕様管理対象外"
CELL_OK = "○"
CELL_NG = "×"
CELL_NOT_APPLICABLE = "対象外"

TEST_KIND_ORDER = ["normal", "abnormal", "boundary", "permission", "state_transition"]
TEST_KIND_LABELS = {
    "normal": "正常系",
    "abnormal": "異常系",
    "boundary": "境界値",
    "permission": "権限",
    "state_transition": "状態遷移",
    "unknown": "未分類",
}
TEST_KIND_ALIASES = {
    "正常": "normal",
    "正常系": "normal",
    "normal": "normal",
    "異常": "abnormal",
    "異常系": "abnormal",
    "abnormal": "abnormal",
    "境界": "boundary",
    "境界値": "boundary",
    "boundary": "boundary",
    "権限": "permission",
    "権限制御": "permission",
    "permission": "permission",
    "状態遷移": "state_transition",
    "state": "state_transition",
    "state_transition": "state_transition",
}
KIND_KEYWORDS = {
    "boundary": [
        "境界",
        "最大",
        "最小",
        "上限",
        "下限",
        "範囲外",
        "直前",
        "直後",
        "30分単位",
        "0分",
        "31日",
        "32",
    ],
    "permission": ["権限", "認証", "未認証", "401", "403", "ロール"],
    "state_transition": ["状態", "遷移", "下書き", "提出", "validated", "submitted", "draft"],
    "abnormal": [
        "異常",
        "拒否",
        "エラー",
        "不正",
        "未入力",
        "失敗",
        "なし",
        "未指定",
        "例外",
        "返却する",
    ],
    "normal": ["正常", "成功", "受理", "できる", "返さない", "一致する"],
}

STATUS_LABELS = {
    "passed": "PASS",
    "failed": "FAIL",
    "error": "FAIL",
    "skipped": "SKIP",
    "pending": "SKIP",
    "todo": "SKIP",
    "PASS": "PASS",
    "FAIL": "FAIL",
    "SKIP": "SKIP",
    "not_run": "NOT_RUN",
    "NOT_RUN": "NOT_RUN",
}

STATUS_FILL_COLORS = {
    "PASS": "D9EAD3",
    "OK": "D9EAD3",
    VERDICT_COMPLETE: "D9EAD3",
    "FAIL": "F4CCCC",
    "NG": "F4CCCC",
    VERDICT_PARTIAL: "F4CCCC",
    VERDICT_UNTESTED: "FFF2CC",
    "SKIP": "FFF2CC",
    "NOT_RUN": "FCE5CD",
    VERDICT_DEPRECATED: "D9D2E9",
    VERDICT_UNREGISTERED: "FCE5CD",
    VERDICT_UNASSIGNED: "FCE5CD",
    VERDICT_OUT_OF_SCOPE: "D9EAF7",
}

OUT_OF_SCOPE_METADATA_CATEGORIES = {
    "auth.metadata.json": "認証",
    "auth_service.metadata.json": "認証",
    "branch.metadata.json": "支店管理",
    "branch_integration.metadata.json": "支店管理",
    "export_test_result.metadata.json": "テスト結果出力",
    "new_user.metadata.json": "ユーザー登録",
    "new_user_integration.metadata.json": "ユーザー登録",
    "normal_work_time_settings.metadata.json": "通常勤務時間設定",
    "repositories.metadata.json": "Repository/DB基盤",
    "roles.metadata.json": "ロール管理",
    "spec_test_report.metadata.json": "仕様レポート生成",
    "user_repository.metadata.json": "ユーザーRepository",
    "BranchManagement.metadata.json": "支店管理",
    "ExportTestResult.metadata.json": "テスト結果出力",
    "LibUtilities.metadata.json": "Frontend共通ユーティリティ",
    "NextApiRoutes.metadata.json": "Next.js API Route",
    "NormalWorkTimeSettings.metadata.json": "通常勤務時間設定",
    "RoleManagement.metadata.json": "ロール管理",
    "SideNav.metadata.json": "ナビゲーション",
    "StaticPagesSmoke.metadata.json": "静的ページSmoke",
    "UserForm.metadata.json": "ユーザー管理",
    "UserManagement.metadata.json": "ユーザー管理",
    "AttendancePage.metadata.json": "勤怠画面UI",
    "work_time_calculation.metadata.json": "勤務時間計算ユーティリティ",
}

OUT_OF_SCOPE_TEST_ID_CATEGORIES = {
    "ATT_API001": "月次勤怠API",
    "ATT_API002": "勤務区分マスタ取得",
    "ATT_API003": "認証/権限制御",
    "ATT_API004": "認証/権限制御",
    "ATT_API005": "月次勤怠CRUD",
    "ATT_API010": "排他制御",
    "ATT_API012": "APIレスポンス整形",
    "ATT_API013": "検証APIレスポンス",
    "ATT_API016": "休日マスタ取得",
    "ATT_API018": "通常勤務時間設定",
    "ATT_API019": "通常勤務時間設定",
    "ATT_API020": "監査列/DB保存",
    "ATT_API021": "監査列/DB保存",
    "ATT_API022": "監査列/DB保存",
    "ATT_API023": "例外ハンドリング",
    "ATT_API024": "休日設定API",
    "ATT_SVC001": "休日カレンダー生成",
    "ATT_SVC005": "検証結果集約",
    "ATT_SVC008": "DBスキーマ整合性",
    "ATT_SVC009": "DBスキーマ整合性",
    "ATT_SVC014": "DBスキーマ整合性",
    "ATT_SVC018": "祝日初期登録",
    "ATT_SVC019": "祝日初期登録",
    "ATT_SVC020": "祝日初期登録",
    "ATT_SVC021": "祝日初期登録",
    "ATT_SVC022": "祝日マスタDB定義",
}

CANDIDATE_SPEC_IDS_BY_TEST_ID = {
    "ATT_SVC002": (["E001", "E006", "E007", "E008", "E016"], "必須入力エラーの項目別返却は勤怠入力チェック仕様に関連する可能性が高い"),
    "ATT_SVC003": (["E004", "E005"], "出退勤時刻の前後関係を検証している"),
    "ATT_SVC004": (["E017"], "遅刻早退時間の範囲外を検証している"),
    "ATT_SVC006": (["E004", "E005", "E011", "E013", "E014", "E015", "E017"], "正常入力時の検証結果なしを確認している"),
    "ATT_SVC012": (["E015"], "休憩時間の境界値を検証している"),
    "ATT_UI017": (["E017"], "遅刻早退時間の範囲外を画面側で検証している"),
    "ATT_UI018": (["E004", "E005"], "出退勤時刻の前後関係エラーを画面表示している"),
    "ATT_UI027": (["E018"], "勤務区分プルダウンの表示を確認している"),
    "NWT_SVC002": (["E001"], "提出時に通常勤務時間設定なしをエラーとして扱っている"),
}


@dataclass
class TestCase:
    target: str
    test_id: str
    test_name: str
    status: str
    file: str
    spec_ids: list[str] = field(default_factory=list)
    test_kinds: list[str] = field(default_factory=list)
    nodeid: str = ""
    metadata_file: str = ""
    screen_name: str = ""
    feature: str = ""
    spec_scope: str = ""
    candidate_spec_ids: list[str] = field(default_factory=list)
    out_of_scope_reason: str = ""
    unassigned_reason: str = ""


def main():
    specs = load_specs(SPEC_PATH)
    tests = load_all_test_cases()
    report = build_spec_report(specs, tests)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    excel_path = OUTPUT_DIR / "spec_test_coverage.xlsx"
    history_path = OUTPUT_DIR / f"spec_test_coverage_{timestamp}.xlsx"
    json_path = OUTPUT_DIR / "spec_test_coverage.json"

    write_spec_report_excel(excel_path, report)
    write_spec_report_excel(history_path, report)
    write_json(json_path, report_for_json(report, excel_path, history_path))

    summary = report["summary"]
    print(f"仕様カバレッジExcel出力完了: {excel_path}")
    print(
        "仕様テスト状況: "
        f"仕様総数={summary['spec_total']} "
        f"有効仕様={summary['active_spec_count']} "
        f"廃止仕様={summary['deprecated_spec_count']} "
        f"完了={summary['complete']} "
        f"一部不足={summary['partial']} "
        f"未テスト={summary['untested']} "
        f"仕様ID割当済みテスト={summary['assigned_test_count']} "
        f"仕様未登録テスト={summary['unregistered_test_count']} "
        f"仕様ID未割当={summary['unassigned_test_count']} "
        f"仕様管理対象外={summary['out_of_scope_test_count']}"
    )


def load_specs(path):
    if not path.exists():
        raise FileNotFoundError(f"仕様マスタが見つかりません: {path}")
    specs = read_json(path)
    if not isinstance(specs, list):
        raise ValueError("仕様マスタは配列で定義してください")

    seen = set()
    normalized = []
    for item in specs:
        spec_id = str(item.get("spec_id", "")).strip()
        if not spec_id:
            raise ValueError("仕様マスタにspec_idがありません")
        if spec_id in seen:
            raise ValueError(f"仕様マスタのspec_idが重複しています: {spec_id}")
        seen.add(spec_id)
        status = str(item.get("status") or "active").strip().lower()
        test_required = bool(item.get("test_required", status != SPEC_STATUS_DEPRECATED))
        if status == SPEC_STATUS_DEPRECATED:
            test_required = False
        normalized.append(
            {
                **item,
                "spec_id": spec_id,
                "spec_name": str(item.get("spec_name", "")).strip() or "不明",
                "category": str(item.get("category", "")).strip() or "不明",
                "required_tests": normalize_test_kinds(item.get("required_tests", [])),
                "status": status,
                "test_required": test_required,
            }
        )
    return normalized


def load_all_test_cases():
    frontend_metadata = load_metadata(FRONTEND_METADATA_DIR)
    backend_metadata = load_metadata(BACKEND_METADATA_DIR)
    return [
        *load_frontend_test_cases(FRONTEND_RESULT_PATH, frontend_metadata),
        *load_backend_test_cases(BACKEND_RESULT_PATH, backend_metadata),
    ]


def load_metadata(metadata_dir):
    metadata = []
    if not metadata_dir.exists():
        return metadata

    for path in sorted(metadata_dir.glob("*.metadata.json")):
        loaded = read_json(path)
        items = loaded if isinstance(loaded, list) else [loaded]
        for item in items:
            metadata.append({**item, "metadataFile": path.name})
    return metadata


def load_frontend_test_cases(result_path, metadata):
    if not result_path.exists():
        return []

    data = read_json(result_path)
    by_test_name = {item.get("testName"): item for item in metadata if item.get("testName")}
    rows = []

    for file_result in data.get("testResults", []):
        file_name = relative_path(file_result.get("name", ""))
        for test in file_result.get("assertionResults", []):
            meta = by_test_name.get(test.get("title"))
            full_name = test.get("fullName") or test.get("title") or ""
            rows.append(
                build_test_case(
                    target="Frontend",
                    status=normalize_status(test.get("status")),
                    file=file_name,
                    result_name=full_name,
                    runtime_id="",
                    metadata=meta,
                )
            )
    return rows


def load_backend_test_cases(result_path, metadata):
    if not result_path.exists():
        return []

    data = read_json(result_path)
    by_nodeid, by_test_name = index_backend_metadata(metadata)
    rows = []

    for test in data.get("tests", []):
        nodeid = normalize_nodeid(test.get("nodeid", ""))
        meta = find_backend_metadata(nodeid, by_nodeid, by_test_name)
        rows.append(
            build_test_case(
                target="Backend",
                status=normalize_status(test.get("outcome")),
                file=relative_path(nodeid.split("::", 1)[0]),
                result_name=nodeid,
                runtime_id=nodeid,
                metadata=meta,
            )
        )
    return rows


def index_backend_metadata(metadata):
    by_nodeid = {}
    by_test_name = {}
    for item in metadata:
        nodeid = normalize_nodeid(item.get("nodeid", ""))
        if nodeid:
            by_nodeid[nodeid] = item
        if item.get("testName"):
            by_test_name[item["testName"]] = item
    return by_nodeid, by_test_name


def find_backend_metadata(nodeid, by_nodeid, by_test_name):
    if nodeid in by_nodeid:
        return by_nodeid[nodeid]

    for metadata_nodeid, item in by_nodeid.items():
        if nodeid.endswith(metadata_nodeid) or metadata_nodeid.endswith(nodeid):
            return item

    return by_test_name.get(base_test_name(nodeid))


def build_test_case(target, status, file, result_name, runtime_id, metadata):
    metadata = metadata or {}
    display_name = metadata.get("testName") or base_test_name(result_name) or result_name
    test_id = metadata.get("testId", "")
    metadata_file = str(metadata.get("metadataFile", ""))
    screen_name = str(metadata.get("screenName", "") or "")
    feature = str(metadata.get("feature", "") or metadata.get("featureCategory", "") or screen_name or "")
    spec_scope = str(metadata.get("specScope", "") or metadata.get("spec_scope", "") or "")
    normalized_scope = normalize_scope(spec_scope)
    spec_ids = [] if normalized_scope == "out_of_scope" else explicit_spec_ids(metadata)
    if not spec_ids and normalized_scope != "out_of_scope":
        spec_ids = extract_spec_ids(
            [
                display_name,
                result_name,
                metadata.get("input", ""),
                metadata.get("expected", ""),
                metadata.get("actual", ""),
            ]
        )

    test_kinds = explicit_test_kinds(metadata)
    if not test_kinds:
        test_kinds = infer_test_kinds(
            " ".join(
                str(value or "")
                for value in [
                    display_name,
                    metadata.get("input", ""),
                    metadata.get("expected", ""),
                    runtime_id,
                ]
            )
        )

    return TestCase(
        target=target,
        test_id=str(test_id or ""),
        test_name=str(display_name or ""),
        status=status,
        file=file,
        spec_ids=spec_ids,
        test_kinds=test_kinds,
        nodeid=runtime_id,
        metadata_file=metadata_file,
        screen_name=screen_name,
        feature=feature,
        spec_scope=spec_scope,
        candidate_spec_ids=[] if normalized_scope == "out_of_scope" else explicit_candidate_spec_ids(metadata),
        out_of_scope_reason=str(metadata.get("outOfScopeReason", "") or metadata.get("out_of_scope_reason", "") or ""),
        unassigned_reason=str(metadata.get("unassignedReason", "") or metadata.get("unassigned_reason", "") or ""),
    )


def build_spec_report(specs, tests):
    spec_index = {spec["spec_id"]: spec for spec in specs}
    tests_by_spec = {spec_id: [] for spec_id in spec_index}
    unregistered = []
    unassigned = []
    out_of_scope = []
    assigned_test_count = 0

    for test in tests:
        if not test.spec_ids:
            classification = classify_unassigned_test(test)
            if classification["scope"] == "out_of_scope":
                out_of_scope.append(out_of_scope_row(test, classification))
            else:
                unassigned.append(unassigned_row(test, classification))
            continue

        has_registered_spec = False
        for spec_id in test.spec_ids:
            if spec_id in spec_index:
                tests_by_spec[spec_id].append(test)
                has_registered_spec = True
            else:
                unregistered.append(unregistered_row(spec_id, test))
        if has_registered_spec:
            assigned_test_count += 1

    coverage_rows = []
    trace_rows = []
    detail_rows = []
    gap_rows = []
    missing_by_kind = {kind: 0 for kind in TEST_KIND_ORDER}
    counts = {VERDICT_COMPLETE: 0, VERDICT_PARTIAL: 0, VERDICT_UNTESTED: 0}
    deprecated_spec_count = 0

    for spec in specs:
        spec_id = spec["spec_id"]
        spec_tests = tests_by_spec[spec_id]
        required_tests = spec["required_tests"]
        available_kinds = available_test_kinds(spec_tests)
        pass_count = sum(1 for test in spec_tests if test.status == "PASS")
        fail_count = sum(1 for test in spec_tests if test.status == "FAIL")
        skip_count = sum(1 for test in spec_tests if test.status == "SKIP")

        if is_deprecated_spec(spec):
            deprecated_spec_count += 1
            coverage_rows.append(
                [
                    spec_id,
                    spec["spec_name"],
                    CELL_NOT_APPLICABLE,
                    CELL_NOT_APPLICABLE,
                    CELL_NOT_APPLICABLE,
                    CELL_NOT_APPLICABLE,
                    CELL_NOT_APPLICABLE,
                    CELL_NOT_APPLICABLE,
                    CELL_NOT_APPLICABLE,
                    pass_count,
                    fail_count,
                    skip_count,
                    VERDICT_DEPRECATED,
                ]
            )
            for test in spec_tests:
                detail_rows.append(
                    [
                        spec_id,
                        test.test_id,
                        test.test_name,
                        kind_labels(test.test_kinds),
                        test.target,
                        test.status,
                        test.file,
                    ]
                )
            trace_rows.append(build_trace_row(spec, spec_tests, VERDICT_DEPRECATED))
            continue

        missing_kinds = [kind for kind in required_tests if kind not in available_kinds]
        not_run_count = sum(1 for test in spec_tests if test.status == "NOT_RUN")
        verdict = judge_spec(
            spec_tests,
            required_tests,
            missing_kinds,
            fail_count,
            skip_count,
            not_run_count,
        )
        counts[verdict] += 1

        for kind in missing_kinds:
            missing_by_kind[kind] += 1

        coverage_rows.append(
                [
                    spec_id,
                    spec["spec_name"],
                    CELL_OK if any(test.target == "Frontend" for test in spec_tests) else CELL_NG,
                    CELL_OK if any(test.target == "Backend" for test in spec_tests) else CELL_NG,
                    kind_cell("normal", required_tests, available_kinds),
                    kind_cell("abnormal", required_tests, available_kinds),
                    kind_cell("boundary", required_tests, available_kinds),
                    kind_cell("permission", required_tests, available_kinds),
                    kind_cell("state_transition", required_tests, available_kinds),
                pass_count,
                fail_count,
                skip_count,
                verdict,
            ]
        )

        for test in spec_tests:
            detail_rows.append(
                [
                    spec_id,
                    test.test_id,
                    test.test_name,
                    kind_labels(test.test_kinds),
                    test.target,
                    test.status,
                    test.file,
                ]
            )

        gap_rows.extend(
            build_gap_rows(spec, spec_tests, missing_kinds, fail_count, skip_count, not_run_count)
        )
        trace_rows.append(build_trace_row(spec, spec_tests, verdict))

    active_spec_count = len(specs) - deprecated_spec_count
    summary = {
        "spec_total": len(specs),
        "active_spec_count": active_spec_count,
        "deprecated_spec_count": deprecated_spec_count,
        "complete": counts[VERDICT_COMPLETE],
        "partial": counts[VERDICT_PARTIAL],
        "untested": counts[VERDICT_UNTESTED],
        "assigned_test_count": assigned_test_count,
        "unregistered_test_count": len(unregistered),
        "unassigned_test_count": len(unassigned),
        "out_of_scope_test_count": len(out_of_scope),
        "missing_by_kind": {
            TEST_KIND_LABELS[kind]: count for kind, count in missing_by_kind.items()
        },
    }

    return {
        "summary": summary,
        "coverage_rows": coverage_rows,
        "trace_rows": trace_rows,
        "detail_rows": sorted(detail_rows, key=lambda row: (row[0], row[4], row[1], row[2])),
        "gap_rows": gap_rows,
        "unregistered_rows": unregistered,
        "unassigned_rows": unassigned,
        "out_of_scope_rows": out_of_scope,
    }


def build_gap_rows(spec, spec_tests, missing_kinds, fail_count, skip_count, not_run_count=0):
    if not spec_tests:
        recommendation = (
            "仕様確定後にテスト要否を判断"
            if not spec.get("required_tests") and spec.get("note")
            else "Frontend / Backendテスト作成"
        )
        return [[spec["spec_id"], spec["spec_name"], "テストなし", recommendation]]

    rows = []
    for kind in missing_kinds:
        label = TEST_KIND_LABELS[kind]
        rows.append([spec["spec_id"], spec["spec_name"], f"{label}テストなし", f"{label}テスト追加"])

    if fail_count:
        rows.append([spec["spec_id"], spec["spec_name"], "FAILテストあり", "失敗原因を確認して修正"])

    if skip_count:
        rows.append([spec["spec_id"], spec["spec_name"], "SKIPテストあり", "SKIP理由と実行条件を確認"])

    if not_run_count:
        rows.append([spec["spec_id"], spec["spec_name"], "未実行テストあり", "テスト結果JSONの生成状況を確認"])

    return rows


def judge_spec(spec_tests, required_tests, missing_kinds, fail_count, skip_count, not_run_count=0):
    if not spec_tests:
        return VERDICT_UNTESTED
    if missing_kinds or fail_count or skip_count or not_run_count:
        return VERDICT_PARTIAL
    if all(kind in available_test_kinds(spec_tests) for kind in required_tests):
        return VERDICT_COMPLETE
    return VERDICT_PARTIAL


def is_deprecated_spec(spec):
    return str(spec.get("status", "")).lower() == SPEC_STATUS_DEPRECATED


def available_test_kinds(spec_tests):
    kinds = set()
    for test in spec_tests:
        kinds.update(kind for kind in test.test_kinds if kind in TEST_KIND_ORDER)
    return kinds


def kind_cell(kind, required_tests, available_kinds):
    if kind not in required_tests:
        return "-"
    return CELL_OK if kind in available_kinds else CELL_NG


def build_trace_row(spec, spec_tests, verdict):
    frontend_tests = [test for test in spec_tests if test.target == "Frontend"]
    backend_tests = [test for test in spec_tests if test.target == "Backend"]
    return [
        spec["spec_id"],
        spec["spec_name"],
        spec.get("vba_process", ""),
        responsibility_label(spec, "frontend", frontend_tests),
        joined_test_ids(frontend_tests),
        target_result_label(spec, "frontend", frontend_tests),
        responsibility_label(spec, "backend", backend_tests),
        joined_test_ids(backend_tests),
        target_result_label(spec, "backend", backend_tests),
        verdict,
    ]


def responsibility_label(spec, target, tests=None):
    key = f"{target}_required"
    if key not in spec:
        if tests:
            return "対象"
        return "未指定"
    return "対象" if spec.get(key) else "対象外"


def joined_test_ids(tests):
    if not tests:
        return ""
    return ", ".join(test.test_id or test.test_name for test in tests)


def target_result_label(spec, target, tests):
    if not tests:
        if spec.get(f"{target}_required") is False:
            return "対象外"
        if f"{target}_required" not in spec:
            return "担当未指定"
        return "テスト未実装"
    if all(test.status == "NOT_RUN" for test in tests):
        return "テスト未実行"
    return ", ".join(
        f"{test.test_id or test.test_name}:{test.status}" for test in tests
    )


def unregistered_row(spec_id, test):
    return [
        spec_id,
        test.test_id,
        test.test_name,
        kind_labels(test.test_kinds),
        test.target,
        test.status,
        test.file,
        VERDICT_UNREGISTERED,
    ]


def classify_unassigned_test(test):
    scope = normalize_scope(test.spec_scope)
    if scope == "out_of_scope":
        return {
            "scope": "out_of_scope",
            "feature": feature_name(test),
            "reason": test.out_of_scope_reason or "メタデータで仕様管理対象外と定義されている",
            "candidate_spec_ids": [],
        }

    candidate_spec_ids = normalized_spec_id_list(test.candidate_spec_ids)
    if candidate_spec_ids:
        return {
            "scope": "unassigned",
            "feature": feature_name(test),
            "reason": test.unassigned_reason or "メタデータに候補仕様IDがあるが、正式な仕様ID割当は未実施",
            "candidate_spec_ids": candidate_spec_ids,
        }

    if test.test_id in CANDIDATE_SPEC_IDS_BY_TEST_ID:
        candidate_spec_ids, reason = CANDIDATE_SPEC_IDS_BY_TEST_ID[test.test_id]
        return {
            "scope": "unassigned",
            "feature": feature_name(test),
            "reason": reason,
            "candidate_spec_ids": candidate_spec_ids,
        }

    if test.test_id in OUT_OF_SCOPE_TEST_ID_CATEGORIES:
        category = OUT_OF_SCOPE_TEST_ID_CATEGORIES[test.test_id]
        return {
            "scope": "out_of_scope",
            "feature": category,
            "reason": f"{category}の検証であり、E001-E024の勤怠仕様ではない",
            "candidate_spec_ids": [],
        }

    if test.metadata_file in OUT_OF_SCOPE_METADATA_CATEGORIES:
        category = OUT_OF_SCOPE_METADATA_CATEGORIES[test.metadata_file]
        return {
            "scope": "out_of_scope",
            "feature": category,
            "reason": f"{category}の検証であり、E001-E024の勤怠仕様ではない",
            "candidate_spec_ids": [],
        }

    return {
        "scope": "unassigned",
        "feature": feature_name(test),
        "reason": test.unassigned_reason or "E001-E024のどの仕様へ紐付くか判断不能",
        "candidate_spec_ids": [],
    }


def unassigned_row(test, classification):
    return [
        test.target,
        test.file,
        test.test_id,
        test.test_name,
        classification["feature"],
        classification["reason"],
        classification["candidate_spec_ids"],
        kind_labels(test.test_kinds),
        test.status,
        test.metadata_file,
        VERDICT_UNASSIGNED,
    ]


def out_of_scope_row(test, classification):
    return [
        test.target,
        test.file,
        test.test_id,
        test.test_name,
        classification["feature"],
        classification["reason"],
        kind_labels(test.test_kinds),
        test.status,
        test.metadata_file,
        VERDICT_OUT_OF_SCOPE,
    ]


def write_spec_report_excel(path, report):
    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "仕様サマリー"
    summary = report["summary"]
    append_rows(
        summary_sheet,
        [
            ["項目", "値"],
            ["仕様総数", summary["spec_total"]],
            ["有効仕様", summary["active_spec_count"]],
            ["廃止仕様", summary["deprecated_spec_count"]],
            ["完了", summary["complete"]],
            ["一部不足", summary["partial"]],
            ["未テスト", summary["untested"]],
            ["仕様ID割当済みテスト", summary["assigned_test_count"]],
            ["仕様未登録テスト", summary["unregistered_test_count"]],
            ["仕様ID未割当", summary["unassigned_test_count"]],
            ["仕様管理対象外", summary["out_of_scope_test_count"]],
            ["正常系不足", summary["missing_by_kind"]["正常系"]],
            ["異常系不足", summary["missing_by_kind"]["異常系"]],
            ["境界値不足", summary["missing_by_kind"]["境界値"]],
            ["権限制御不足", summary["missing_by_kind"]["権限"]],
            ["状態遷移不足", summary["missing_by_kind"]["状態遷移"]],
        ],
    )

    coverage_sheet = workbook.create_sheet("仕様カバレッジ")
    append_rows(
        coverage_sheet,
        [
            [
                "仕様ID",
                "仕様内容",
                "Frontend",
                "Backend",
                "正常系",
                "異常系",
                "境界値",
                "権限",
                "状態遷移",
                "PASS",
                "FAIL",
                "SKIP",
                "総合判定",
            ],
            *report["coverage_rows"],
        ],
    )

    trace_sheet = workbook.create_sheet("仕様別対応表")
    append_rows(
        trace_sheet,
        [
            [
                "仕様ID",
                "仕様内容",
                "VBA対応処理",
                "Frontend担当",
                "FrontendテストID",
                "Frontend結果",
                "Backend担当",
                "BackendテストID",
                "Backend結果",
                "状態",
            ],
            *report["trace_rows"],
        ],
    )

    detail_sheet = workbook.create_sheet("仕様別テスト詳細")
    append_rows(
        detail_sheet,
        [
            ["仕様ID", "テストID", "テスト内容", "種別", "対象", "結果", "テストファイル"],
            *report["detail_rows"],
        ],
    )

    gap_sheet = workbook.create_sheet("不足テスト一覧")
    append_rows(
        gap_sheet,
        [["仕様ID", "仕様内容", "不足内容", "推奨対応"], *report["gap_rows"]],
    )

    unregistered_sheet = workbook.create_sheet("仕様未登録テスト")
    append_rows(
        unregistered_sheet,
        [
            ["仕様ID", "テストID", "テスト内容", "種別", "対象", "結果", "テストファイル", "判定"],
            *report["unregistered_rows"],
        ],
    )

    unassigned_sheet = workbook.create_sheet("仕様ID未割当")
    append_rows(
        unassigned_sheet,
        [
            ["対象", "テストファイル", "テストID", "テスト内容", "feature", "理由", "候補仕様ID", "種別", "結果", "metadata", "判定"],
            *report["unassigned_rows"],
        ],
    )

    out_of_scope_sheet = workbook.create_sheet("仕様管理対象外")
    append_rows(
        out_of_scope_sheet,
        [
            ["対象", "テストファイル", "テストID", "テスト内容", "feature category", "理由", "種別", "結果", "metadata", "判定"],
            *report["out_of_scope_rows"],
        ],
    )

    finish_workbook(workbook)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)


def finish_workbook(workbook):
    header_fill = PatternFill("solid", fgColor="E5E7EB")
    header_font = Font(bold=True)

    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        if sheet.max_row >= 1 and sheet.max_column >= 1:
            sheet.auto_filter.ref = sheet.dimensions

        for row in sheet.iter_rows():
            if row[0].row == 1:
                for cell in row:
                    cell.font = header_font
                    cell.fill = header_fill

            fill = status_fill(row)
            for cell in row:
                if fill is not None and row[0].row != 1:
                    cell.fill = fill
                cell.alignment = Alignment(vertical="top", wrap_text=True)

        for column_cells in sheet.columns:
            column_letter = get_column_letter(column_cells[0].column)
            width = max(len(str(cell.value or "")) for cell in column_cells[:100])
            sheet.column_dimensions[column_letter].width = min(max(width + 2, 12), 60)


def status_fill(row):
    for cell in row:
        value = str(cell.value or "").strip()
        if value in STATUS_FILL_COLORS:
            return PatternFill("solid", fgColor=STATUS_FILL_COLORS[value])
    return None


def append_rows(sheet, rows):
    for row in rows:
        sheet.append([stringify(value) for value in row])


def report_for_json(report, excel_path, history_path):
    coverage = rows_to_dicts(
        [
            "spec_id",
            "spec_name",
            "frontend",
            "backend",
            "normal",
            "abnormal",
            "boundary",
            "permission",
            "state_transition",
            "pass",
            "fail",
            "skip",
            "verdict",
        ],
        report["coverage_rows"],
    )
    test_mapping = rows_to_dicts(
        ["spec_id", "test_id", "test_name", "test_kind", "target", "result", "file"],
        report["detail_rows"],
    )

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "excel": relative_path(excel_path),
        "history_excel": relative_path(history_path),
        "summary": report["summary"],
        "coverage": coverage,
        "spec_traceability": rows_to_dicts(
            [
                "spec_id",
                "spec_name",
                "vba_process",
                "frontend_required",
                "frontend_test_ids",
                "frontend_result",
                "backend_required",
                "backend_test_ids",
                "backend_result",
                "status",
            ],
            report["trace_rows"],
        ),
        "test_mapping": test_mapping,
        "untested_specs": [row for row in coverage if row.get("verdict") == VERDICT_UNTESTED],
        "partial_specs": [row for row in coverage if row.get("verdict") == VERDICT_PARTIAL],
        "gaps": rows_to_dicts(
            ["spec_id", "spec_name", "gap", "recommendation"],
            report["gap_rows"],
        ),
        "unregistered_tests": rows_to_dicts(
            ["spec_id", "test_id", "test_name", "test_kind", "target", "result", "file", "verdict"],
            report["unregistered_rows"],
        ),
        "unassigned_tests": rows_to_dicts(
            ["target", "file", "test_id", "test_name", "feature", "reason", "candidate_spec_ids", "test_kind", "result", "metadata", "verdict"],
            report["unassigned_rows"],
        ),
        "out_of_scope_tests": rows_to_dicts(
            ["target", "file", "test_id", "test_name", "feature_category", "reason", "test_kind", "result", "metadata", "verdict"],
            report["out_of_scope_rows"],
        ),
    }


def rows_to_dicts(headers, rows):
    return [dict(zip(headers, row)) for row in rows]


def explicit_spec_ids(metadata):
    values = []
    for key in ("specId", "specIds", "spec_id", "spec_ids"):
        if key in metadata:
            values.extend(as_list(metadata.get(key)))
    return sorted(set(str(value).strip() for value in values if str(value).strip()))


def explicit_candidate_spec_ids(metadata):
    values = []
    for key in ("candidateSpecId", "candidateSpecIds", "candidate_spec_id", "candidate_spec_ids"):
        if key in metadata:
            values.extend(as_list(metadata.get(key)))
    return normalized_spec_id_list(values)


def explicit_test_kinds(metadata):
    values = []
    for key in ("testKind", "testKinds", "test_kind", "test_kinds"):
        if key in metadata:
            values.extend(as_list(metadata.get(key)))
    return normalize_test_kinds(values)


def normalize_test_kinds(values):
    kinds = []
    for value in as_list(values):
        normalized = TEST_KIND_ALIASES.get(str(value).strip(), "")
        if normalized and normalized not in kinds:
            kinds.append(normalized)
    return kinds


def infer_test_kinds(text):
    matched = []
    for kind in TEST_KIND_ORDER:
        if any(keyword in text for keyword in KIND_KEYWORDS[kind]):
            matched.append(kind)
    return matched or ["unknown"]


def extract_spec_ids(values):
    found = []
    for value in values:
        found.extend(SPEC_ID_PATTERN.findall(str(value or "")))
    return sorted(set(found))


def normalized_spec_id_list(values):
    return sorted(set(str(value).strip() for value in as_list(values) if str(value).strip()))


def normalize_scope(value):
    scope = str(value or "").strip().lower()
    if scope in {"out_of_scope", "outside", "outside_scope", "excluded", "仕様管理対象外"}:
        return "out_of_scope"
    return scope


def feature_name(test):
    return test.feature or test.screen_name or test.metadata_file or "未分類"


def kind_labels(kinds):
    labels = [TEST_KIND_LABELS.get(kind, kind) for kind in kinds]
    return ", ".join(labels)


def normalize_status(status):
    return STATUS_LABELS.get(str(status or "").lower(), STATUS_LABELS.get(str(status or ""), "FAIL"))


def normalize_nodeid(value):
    return str(value or "").replace("\\", "/")


def base_test_name(value):
    name = normalize_nodeid(value).rsplit("::", 1)[-1]
    return name.split("[", 1)[0]


def relative_path(value):
    if not value:
        return ""
    path = Path(str(value))
    try:
        return str(path.resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except Exception:
        return str(value).replace("\\", "/")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def stringify(value):
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return value


if __name__ == "__main__":
    main()
