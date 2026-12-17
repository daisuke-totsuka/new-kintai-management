# Backend Mutation Progress

調査日: 2026-09-13

## 1. 確認した資料

- `docs/testing_policy.md`
- `docs/test_policy.md`
- `docs/test_report_guideline.md`
- `docs/attendance_api_design.md`
- `docs/attendance_validation_rules.md`
- `backend/services/auth_service.py`
- `backend/services/work_time_calculation_service.py`
- `backend/tests/test_auth_service.py`
- `backend/tests/test_work_time_calculation_service.py`
- `backend/tests/metadata/auth_service.metadata.json`
- `backend/tests/metadata/work_time_calculation.metadata.json`

## 2. 使用ツール

- Backend通常テスト: `pytest`
- Backendテストレポート: `npm run test:report:backend`
- Backend Coverage: `pytest-cov` / `coverage.py`
- Mutation Testing: `cosmic-ray, version 8.7.0`
- Distributor: `local`

## 3. cosmic-ray選定理由

Windowsネイティブ環境で `mutmut` は扱いにくいため、導入済みの `cosmic-ray==8.7.0` を使用した。
`cosmic-ray 8.7.0` は `baseline`, `init`, `exec`, `dump` によるセッション管理が可能で、対象ファイル単位で安全に実行できる。

## 4. Backend通常テスト結果

実行コマンド:

```powershell
npm run test:report:backend
```

結果:

- PASS: 115
- FAIL: 0
- SKIP: 6
- Warnings: 6 (`jwt` の短いHMACキー警告。テスト用キーによる既存警告)

## 5. Backend Coverage結果

実行コマンド:

```powershell
npm run test:coverage:backend
```

Coverage JSON: `backend/coverage/coverage.json`

全体:

- Statements: 1641 / 2132, 77%
- Branches: 498 / 804, 62%
- Lines: 1641 / 2132, 73%
- Functions相当: coverage.pyのJSONには総Functions率は出ない。対象2ファイルの関数別サマリは全関数100%。

対象ファイル:

| File | Statements | Branches | Lines |
|---|---:|---:|---:|
| `backend/services/auth_service.py` | 14 / 14, 100% | 6 / 6, 100% | 14 / 14, 100% |
| `backend/services/work_time_calculation_service.py` | 64 / 64, 100% | 28 / 28, 100% | 64 / 64, 100% |

## 6. Mutation対象ファイル

1. `backend/services/auth_service.py`
2. `backend/services/work_time_calculation_service.py`

全Backendへの拡大は行わず、認証処理と勤務時間計算処理に限定した。

## 7. cosmic-ray設定

作成ファイル:

- `backend/cosmic-ray-auth-service.toml`
- `backend/cosmic-ray-work-time-calculation-service.toml`

設定内容:

- `module-path`: 対象サービスファイル
- `test-command`: 対象サービスのpytestファイルのみ
- `timeout`: 60秒
- `distributor.name`: `local`
- `excluded-modules`: tests, test-results, coverage, `__pycache__`, `.pytest_cache`, 一時ファイル

注意:

- `cosmic-ray 8.7.0` の設定にはworking directory専用キーがないため、プロジェクトルートから実行する運用とした。

## 8. Baseline結果

実行コマンド:

```powershell
cosmic-ray baseline backend\cosmic-ray-auth-service.toml --session-file backend\test-results\mutation\auth-baseline.sqlite
cosmic-ray baseline backend\cosmic-ray-work-time-calculation-service.toml --session-file backend\test-results\mutation\work-time-baseline.sqlite
```

結果:

- `auth_service.py`: 成功
- `work_time_calculation_service.py`: 成功
- import errorなし
- 対象テストはFake中心で、本番DBや外部サービスへの接続なし

## 9. ファイル別Mutation結果

Mutation Scoreは `Killed / (Killed + Survived)` で算出し、Incompetentは別記録とした。

### auth_service.py

| Run | Total | Killed | Survived | Timeout | Incompetent | Mutation Score | 実行時間 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 初回 | 10 | 6 | 0 | 0 | 4 | 100.00% | 約34秒 |
| 再Mutation | 10 | 6 | 0 | 0 | 4 | 100.00% | 約34秒 |

Incompetent 4件は `if not user or not user.password` 周辺の構文/実行不能変異であり、Survivedではない。

### work_time_calculation_service.py

| Run | Total | Killed | Survived | Timeout | Incompetent | Mutation Score | 実行時間 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 初回 | 330 | 286 | 44 | 0 | 0 | 86.67% | 約298秒 |
| 再Mutation | 330 | 324 | 6 | 0 | 0 | 98.18% | 約298秒 |

## 10. Survived一覧

### 初回Survivedの主な内容

- `parse_time`: `00:00`, `23:59`, `23:59`の分境界、空文字ガード、負値境界
- `format_time`: 60分、61分、23:59、24時間超過時の剰余と時分変換
- `actual_work_minutes`: 0分勤務、開始=終了、終了時刻不正、休憩過大の境界
- `is_same_day`: 開始=終了境界
- `required_break_minutes`: 無効終了時刻、通常休憩未設定、6時間、8時間、12時間、日跨ぎ境界
- `has_break_shortage`: 必要休憩より長い休憩を不足扱いにしない確認

### 最終Survived

最終Survivedは6件。

| 分類 | 内容 | 判断 |
|---|---|---|
| Equivalent | `parse_time` の空文字チェック `== ""` が `< ""`, `<= ""`, `is ""`, `or`→`and` へ変異 | 空文字またはNoneは後続の正規表現不一致でも最終的に `None` になるため処理結果が変わらない |
| Equivalent | `parse_time` の `hour < 0` が `hour < -1` へ変異 | 正規表現が数字のみを許可するため負のhourは到達不能 |
| Equivalent | `parse_time` の `minute < 0` が `minute < -1` へ変異 | 正規表現が数字のみを許可するため負のminuteは到達不能 |

## 11. 優先度分類

- 高: 38件
  - 勤務時間計算、時刻境界、休憩閾値、日跨ぎ、0分勤務、過大休憩に関係するSurvived。
  - 全て追加テストでKilledへ改善。
- 中: 0件
- 低: 0件
- Equivalent: 6件
  - 最終Survivedとして残存。追加テスト不要。

## 12. 追加したテスト

追加テスト件数: 9件

追加ファイル:

- `backend/tests/test_work_time_calculation_service.py`
- `backend/tests/metadata/work_time_calculation.metadata.json`

追加テスト:

- `test_parse_time_accepts_start_and_end_of_day_boundaries`
- `test_format_time_preserves_hour_and_minute_boundaries`
- `test_actual_work_minutes_covers_zero_equal_and_invalid_end_boundaries`
- `test_same_day_rejects_equal_start_and_end`
- `test_required_break_minutes_rejects_invalid_end_and_missing_normal_break`
- `test_required_break_minutes_covers_six_hour_boundaries`
- `test_required_break_minutes_covers_eight_and_twelve_hour_net_boundaries`
- `test_required_break_minutes_treats_equal_start_end_as_overnight_full_day`
- `test_break_shortage_allows_break_longer_than_required`

## 13. 改善前後

### work_time_calculation_service.py

- Total: 330 -> 330
- Killed: 286 -> 324
- Survived: 44 -> 6
- Timeout: 0 -> 0
- Mutation Score: 86.67% -> 98.18%
- Killed増加: +38
- Survived削減: -38
- Mutation Score改善: +11.51ポイント

### 今回全体

- Total: 340
- Killed: 330
- Survived: 6
- Timeout: 0
- Incompetent: 4
- Mutation Score: 98.21%

## 14. 次のMutation候補

優先度順:

1. `backend/common/auth.py`
   - JWT/認証デコレータ相当の共通処理で重要度が高い。
2. `backend/routes/auth.py`
   - `/auth/me` 周辺の認証レスポンス、role解決、権限制御に関係する。
3. `backend/api/login/login.py`
   - login APIのステータス、payload、認証エラー処理に関係する。
4. `backend/services/attendance_validation_service.py`
   - 勤怠Validationの中心。E001-E020、境界値、業務ルールが多い。
5. `backend/services/attendance_monthly_service.py`
   - 勤怠登録、保存、提出、状態遷移の中心。
6. `backend/services/midnight_work_service.py`
   - 深夜勤務計算で境界時刻の重要度が高い。
7. `backend/services/role_service.py`
   - 権限判定、メニュー制御、ロール差分に関係する。

## 15. アプリケーションコード整理候補

今回、アプリケーションコードは意図的に変更していない。

整理候補として記録のみ:

- `backend/services/auth_service.py` に重複したコメントアウト `#if not user:` がある。
- `backend/services/work_time_calculation_service.py` の `parse_time` では、正規表現が数字のみを受け付けるため `hour < 0` と `minute < 0` は到達不能条件に近い。
- `parse_time` の空文字チェックは早期returnとしては有効だが、空文字は後続の正規表現でも `None` になるため、Mutation上はEquivalentになりやすい。

## 16. 残課題

- Coverage全体はStatements 77%、Branches 62%で、対象2ファイル以外には未確認分岐が残る。
- 今回は対象2ファイルに限定したため、認証共通処理、login API、勤怠Validation/登録サービスのMutationは未実行。
- `jwt` の短いHMACキー警告は既存テスト用キーによるもの。セキュリティ上、本番キーは使用していない。
- cosmic-ray実行中にタイムアウトで変異が一時的に残ったため、最終的に対象サービス差分が残っていないことを確認した。今後も中断時は `git diff` または対象ファイル確認を必須にする。

## 17. 保存した結果

- `backend/test-results/mutation/auth-service-initial.sqlite`
- `backend/test-results/mutation/auth-service-initial.jsonl`
- `backend/test-results/mutation/auth-service-final.sqlite`
- `backend/test-results/mutation/auth-service-final.jsonl`
- `backend/test-results/mutation/work-time-calculation-service-initial.sqlite`
- `backend/test-results/mutation/work-time-calculation-service-initial.jsonl`
- `backend/test-results/mutation/work-time-calculation-service-final.sqlite`
- `backend/test-results/mutation/work-time-calculation-service-final.jsonl`
- `backend/test-results/mutation/mutation-summary.json`
- `backend/test-results/mutation/mutation-summary.txt`

## 18. Backend Mutation初期導入判断

初期導入は完了。

理由:

- Coverage結果を記録済み。
- cosmic-ray Baseline成功。
- `auth_service.py` Mutation完了。
- `work_time_calculation_service.py` Mutation完了。
- Survived分析完了。
- 高優先度Survivedへのテスト追加完了。
- 再Mutation完了。
- 高優先度Survivedは0件。
- 結果を `backend/test-results/mutation/` と本ドキュメントに保存済み。
