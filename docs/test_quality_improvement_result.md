# テスト品質改善結果

作成日: 2026-09-17

## 1. Frontend Survived分析

Frontend Mutationは全体再実行済み。結果は前回と同じく Total 286 / Killed 265 / Survived 21 / Mutation Score 92.66%。

| No | ファイル | 行 | Mutation内容 | Survived理由 | 優先度 | テスト追加必要 |
|---:|---|---:|---|---|---|---|
| 1 | `app/api/login/route.ts` | 22 | `access_token` 正規表現の `+` 削除 | `match` の結果が後続処理で使われていない | Equivalent | 不要 |
| 2 | `app/api/login/route.ts` | 22 | `access_token` 正規表現の文字クラス変更 | `match` の結果が後続処理で使われていない | Equivalent | 不要 |
| 3 | `app/api/login/route.ts` | 24 | `if (setCookie)` を常にtrue化 | 外側の `if (setCookie)` 内にある重複条件で動作差がない | Equivalent | 不要 |
| 4 | `lib/attendanceValidation.ts` | 33 | `Number.isNaN(hour/minute)` 判定を無効化 | 直前の正規表現で数値以外は除外済み | Equivalent | 不要 |
| 5 | `lib/attendanceValidation.ts` | 33 | `||` を `&&` に変更 | 直前の正規表現で片方だけNaNになる入力に到達しない | Equivalent | 不要 |
| 6 | `lib/attendanceValidation.ts` | 34 | `hour < 0` 判定を無効化 | 正規表現が負数を受け付けない | Equivalent | 不要 |
| 7 | `lib/attendanceValidation.ts` | 34 | `minute < 0` 判定を無効化 | 正規表現が負数を受け付けない | Equivalent | 不要 |
| 8 | `lib/attendanceValidation.ts` | 45 | `typeof value !== "number"` 判定を無効化 | `Number.isInteger` が非numberもfalseにする | Equivalent | 不要 |
| 9 | `lib/attendanceValidation.ts` | 75 | 日付整数判定をtrue化 | 有効な業務入力では後続選択結果が変わらない | Equivalent | 不要 |
| 10 | `lib/attendanceValidation.ts` | 75 | 日付範囲の論理演算を弱化 | 有効な業務入力では後続選択結果が変わらない | Equivalent | 不要 |
| 11 | `lib/attendanceValidation.ts` | 75 | `day >= 1` 判定をtrue化 | 有効な業務入力では後続選択結果が変わらない | Equivalent | 不要 |
| 12 | `lib/attendanceValidation.ts` | 75 | `day >= 1` を `day > 1` に変更 | 現行仕様範囲では差異が表面化しない | Equivalent | 不要 |
| 13 | `lib/attendanceValidation.ts` | 100 | `day === null` 判定を無効化 | `null` 比較時も変更前設定へ流れ、結果が同じ | Equivalent | 不要 |
| 14 | `lib/attendanceValidation.ts` | 133 | 空欄判定の一部を無効化 | 後続の時刻parse/数値計算で同じ除外結果になる | Equivalent | 不要 |
| 15 | `lib/attendanceValidation.ts` | 133 | 空欄判定の `||` を一部 `&&` に変更 | 後続の時刻parseで同じ除外結果になる | Equivalent | 不要 |
| 16 | `lib/attendanceValidation.ts` | 133 | 開始時刻空欄文字列を変更 | 後続の時刻parseで同じ除外結果になる | Equivalent | 不要 |
| 17 | `lib/attendanceValidation.ts` | 133 | 終了時刻空欄文字列を変更 | 後続の時刻parseで同じ除外結果になる | Equivalent | 不要 |
| 18 | `lib/attendanceValidation.ts` | 133 | 空欄判定の一部を無効化 | 後続の時刻parse/数値計算で同じ除外結果になる | Equivalent | 不要 |
| 19 | `lib/attendanceValidation.ts` | 133 | 空欄判定の一部を無効化 | 後続の時刻parse/数値計算で同じ除外結果になる | Equivalent | 不要 |
| 20 | `lib/attendanceValidation.ts` | 140 | `actualEnd === null` 判定を無効化 | 後続比較で同じ除外結果になる | Equivalent | 不要 |
| 21 | `lib/attendanceValidation.ts` | 141 | `actualEnd < actualStart` 判定を無効化 | 後続の勤務時間計算で同じ除外結果になる | Equivalent | 不要 |

高優先度Survivedは0件。Frontendテストは今回追加していない。

## 2. Backend Survived分析

Backend Mutationは既存cosmic-ray集約結果を確認した。既存対象は `auth_service.py` と `work_time_calculation_service.py`。最終Survived 6件はいずれも `parse_time` のEquivalent Mutation。

| No | ファイル | 行 | Mutation内容 | Survived理由 | 優先度 | テスト追加必要 |
|---:|---|---:|---|---|---|---|
| 1 | `backend/services/work_time_calculation_service.py` | 6 | 空文字比較 `== ""` を `< ""` に変更 | 空文字は後続の正規表現でも不一致になり `None` を返す | Equivalent | 不要 |
| 2 | `backend/services/work_time_calculation_service.py` | 6 | 空文字比較 `== ""` を `<= ""` に変更 | 空文字は後続の正規表現でも不一致になり `None` を返す | Equivalent | 不要 |
| 3 | `backend/services/work_time_calculation_service.py` | 6 | 空文字比較 `== ""` を `is ""` に変更 | 空文字は後続の正規表現でも不一致になり `None` を返す | Equivalent | 不要 |
| 4 | `backend/services/work_time_calculation_service.py` | 6 | `or` を `and` に変更 | 空文字は後続の正規表現でも不一致になり `None` を返す | Equivalent | 不要 |
| 5 | `backend/services/work_time_calculation_service.py` | 16 | `hour < 0` を `hour < -1` に変更 | 時刻正規表現が負数を受け付けないため到達不能 | Equivalent | 不要 |
| 6 | `backend/services/work_time_calculation_service.py` | 16 | `minute < 0` を `minute < -1` に変更 | 時刻正規表現が負数を受け付けないため到達不能 | Equivalent | 不要 |

高優先度Survivedは0件。今回追加したRepositoryテストは既存cosmic-ray対象外のため、Repository向けMutationは未導入として残した。

## 3. Coverage不足分析

Branch Coverageを重視して、業務影響が大きいファイルを抽出した。

| 対象 | ファイル | Statements | Branches | Functions | Lines | 重要度 | テスト追加必要 |
|---|---|---:|---:|---:|---:|---|---|
| Frontend | `app/UserManagement/ClientPage.tsx` | 0.00 | 0.00 | 0.00 | 0.00 | 高 | 今回は未追加。画面仕様確認後にUIテストが必要 |
| Frontend | `app/admin/users/ClientPage.tsx` | 70.00 | 51.16 | 71.42 | 71.85 | 高 | 今回は未追加。ユーザ登録/編集E2E候補 |
| Frontend | `components/admin/UserForm.tsx` | 57.83 | 65.33 | 32.50 | 60.93 | 高 | 今回は未追加。入力バリデーション追加候補 |
| Backend | `backend/repositories/branch_repository.py` | 38.46 -> 80.77 | 0.00 -> 100.00 | N/A | 31.25 -> 84.38 | 高 | 追加済み |
| Backend | `backend/repositories/role_repository.py` | 37.50 -> 66.67 | 0.00 -> 75.00 | N/A | 32.14 -> 67.86 | 高 | 追加済み |
| Backend | `backend/repositories/attendance_repository.py` | 41.79 -> 65.67 | 0.00 -> 66.67 | N/A | 38.36 -> 65.75 | 高 | 追加済み |
| Backend | `backend/api/users/new_user.py` | 50.75 | 32.00 | N/A | 45.65 | 高 | 今回は未追加。API異常系追加候補 |
| Backend | `backend/db/drivers/supabase_driver.py` | 30.00 | 0.00 | N/A | 22.22 | 中 | 外部DB接続境界のため別枠推奨 |

## 4. 不足テスト決定

| 優先度 | Frontend/Backend | 対象 | 不足テスト内容 | Coverage根拠 | Mutation根拠 |
|---|---|---|---|---|---|
| 高 | Backend | `BranchRepository` | 支店コード採番の不正形式除外、上限到達拒否 | Branch Coverage 0.00% | Survivedなし。Coverage不足のみ |
| 高 | Backend | `RoleRepository` | 権限メニュー置換時の旧割当削除、監査列保存、空メニュー時のinsert抑止 | Branch Coverage 0.00% | Survivedなし。Coverage不足のみ |
| 高 | Backend | `AttendanceRepository` | サマリー作成/更新、検証結果の削除後再保存 | Branch Coverage 0.00% | Survivedなし。Coverage不足のみ |

MutationとCoverageの両方に該当する高優先度不足はなかった。今回はCoverage不足のみの中から、DB保存契約と権限/勤怠に直結するBackend Repositoryを対象にした。

## 5. 追加したテスト

Frontend追加テスト: 0件。

Backend追加テスト: 6件。

| No | ファイル | テスト名 | 目的 |
|---:|---|---|---|
| 1 | `backend/tests/test_repositories.py` | `test_branch_repository_next_code_ignores_invalid_codes_and_keeps_three_digits` | 支店コード採番が有効コードだけを使い3桁連番を返すこと |
| 2 | `backend/tests/test_repositories.py` | `test_branch_repository_next_code_rejects_exhausted_code_space` | 支店コード上限到達時に重複コードを生成しないこと |
| 3 | `backend/tests/test_repositories.py` | `test_role_repository_replace_menu_maps_deletes_old_maps_and_inserts_audit_rows` | 権限メニュー割当が旧割当削除後に監査列付きで保存されること |
| 4 | `backend/tests/test_repositories.py` | `test_role_repository_replace_menu_maps_with_empty_menu_ids_only_deletes_old_maps` | 空メニュー時に旧割当削除のみ行い不要なinsertをしないこと |
| 5 | `backend/tests/test_repositories.py` | `test_attendance_repository_replace_summary_creates_or_updates_with_header_id` | 勤怠サマリーを月次ヘッダID付きで作成/更新すること |
| 6 | `backend/tests/test_repositories.py` | `test_attendance_repository_replace_validation_results_resets_and_stores_header_id` | 勤怠検証結果を削除後、月次ヘッダID付きで保存すること |

metadata追加:

- `backend/tests/metadata/repositories.metadata.json`

アプリケーションコードは変更していない。

## 6. 通常テスト結果

| 対象 | Total | PASS | FAIL | SKIP |
|---|---:|---:|---:|---:|
| Frontend | 100 | 100 | 0 | 0 |
| Backend | 136 | 130 | 0 | 6 |

追加分のみの確認:

```powershell
python -m pytest backend/tests/test_repositories.py -q
```

結果: 6 passed。

## 7. Coverage改善前後

| 対象 | Statements Before | Statements After | Branches Before | Branches After | Functions Before | Functions After | Lines Before | Lines After |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Frontend | 74.44 | 74.44 | 60.29 | 60.29 | 71.78 | 71.78 | 77.30 | 77.30 |
| Backend | 77.58 | 79.17 | 63.31 | 64.93 | N/A | N/A | 73.67 | 75.27 |

Backend Repositoryの改善:

| ファイル | Statements Before | Statements After | Branches Before | Branches After | Lines Before | Lines After |
|---|---:|---:|---:|---:|---:|---:|
| `branch_repository.py` | 38.46 | 80.77 | 0.00 | 100.00 | 31.25 | 84.38 |
| `role_repository.py` | 37.50 | 66.67 | 0.00 | 75.00 | 32.14 | 67.86 |
| `attendance_repository.py` | 41.79 | 65.67 | 0.00 | 66.67 | 38.36 | 65.75 |

## 8. Mutation改善前後

| 対象 | Total Before | Total After | Killed Before | Killed After | Survived Before | Survived After | Timeout | No Coverage | Ignored | Score Before | Score After |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Frontend | 286 | 286 | 265 | 265 | 21 | 21 | 0 | 0 | 0 | 92.66 | 92.66 |
| Backend | 340 | 340 | 330 | 330 | 6 | 6 | 0 | 0 | 4 | 98.21 | 98.21 |

Frontend full Mutationは再実行済み。Backend Mutationは既存集約結果を利用した。今回追加したRepositoryテストは既存Backend Mutation対象外のため、Repository Mutationは次工程に回す。

高優先度Survived残件数:

| 対象 | 高優先度Survived |
|---|---:|
| Frontend | 0 |
| Backend | 0 |

## 9. Integration SKIP分析

Backend Integration Test 6件は、いずれも次のskip条件で通常実行から除外されている。

```text
RUN_BACKEND_INTEGRATION_TESTS=1 and a live Supabase test DB
```

| テスト名 | 原因 | 外部環境依存 | ローカル実行条件 | CI実行条件 | 推奨運用 |
|---|---|---|---|---|---|
| `test_branch_search_integration` | 環境変数未設定、live Supabase test DB必須 | あり | `.env`、Supabase test DB、JWT SECRET、既存usersデータ | secrets付きの別job | Integrationとして別実行 |
| `test_branch_create_integration` | 同上 | あり | 未使用branch_code 900-999が必要 | DB cleanup込みの別job | Integrationとして別実行 |
| `test_branch_manager_create_integration` | 同上 | あり | users.employee_idが必要 | seed data必須 | Integrationとして別実行 |
| `test_branch_update_integration` | 同上 | あり | test branch作成/更新可能なDB | DB cleanup込みの別job | Integrationとして別実行 |
| `test_branch_delete_integration` | 同上 | あり | test branch作成/論理削除可能なDB | DB cleanup込みの別job | Integrationとして別実行 |
| `test_create_new_user_integration_success` | 同上 | あり | employee_id採番、bcrypt、Supabase users書込権限 | isolated test DB必須 | Integrationとして別実行 |

今回は無理にPASSさせていない。単体テストではFake Repositoryで業務分岐を確認し、Integrationは外部DBつきの別コマンド/別CI jobで運用するのが妥当。

## 10. 残課題

- Frontendのユーザ管理系画面に0%または低Coverageが残る。
- Backend `new_user.py`、`attendance_validation_service.py`、`attendance_monthly_service.py` は業務重要度が高く、まだ未確認分岐が多い。
- Backend Repository向けMutation設定は未導入。
- Backend Integration 6件はlive Supabase test DBがない通常環境ではSKIP。
- E2E TestingとVisual Regression Testingは未導入。

## 11. 次の推奨作業

優先順位:

1. C. Coverage / Mutationの追加改善を継続
2. A. E2E Testing導入
3. B. Visual Regression Testing導入

理由:

- まだBackend API/Service/RepositoryとFrontendユーザ管理に高重要Coverage不足がある。
- Repository向けMutationを追加すると、今回追加したDB保存契約テストの強さを検証できる。
- E2Eはログイン、ユーザ管理、勤怠保存、権限メニューの主要導線確認に有効。
- Visual Regressionは画面崩れ検知に有効だが、業務ロジック品質改善より後でよい。

## 12. 最終成果物確認

最終実行:

```powershell
npm run test:report:all
```

結果: PASS。

更新確認:

- `frontend/test-results/unit/`
- `backend/test-results/unit/`
- `frontend/test-results/coverage/`
- `backend/test-results/coverage/`
- `frontend/test-results/mutation/latest/`
- `backend/test-results/mutation/latest/`
- `test-results/summary/test_summary.xlsx`
- `test-results/summary/test_artifacts.json`

JSON / Excel一致:

| 対象 | 結果 |
|---|---|
| 通常テスト件数 | 一致 |
| Coverage値 | 一致 |
| Mutation値 | 一致 |

`test_summary.xlsx` は8シート構成で更新済み。
