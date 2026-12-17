# Frontend Mutation Testing Progress

更新日: 2026-09-12

## 1. 確認した資料

- `AGENTS.md`
- `docs/testing_policy.md`
- `docs/node_upgrade_and_first_mutation_result.md`
- `docs/frontend_mutation_investigation.md`
- `docs/mutation_next_step_plan.md`
- `frontend/stryker.conf.json`
- Frontend対象ソース、既存テスト、Mutation結果JSON

## 2. 変更範囲

アプリケーションコードは変更していない。

変更したファイル:

- `frontend/tests/api/NextApiRoutes.test.ts`
- `frontend/tests/lib/attendanceValidation.test.ts`
- `frontend/tests/metadata/NextApiRoutes.metadata.json`
- `frontend/tests/metadata/LibUtilities.metadata.json`
- `frontend/stryker.conf.json`
- `docs/frontend_mutation_progress.md`

## 3. 追加したテスト

Mutation改善で追加したテストは14件。今回の再確認では、高優先度Survivedが残っていないため追加テストは行っていない。

| No | ファイル | テスト名 | 目的 |
| --: | ---- | ---- | ---- |
| 1 | `frontend/tests/api/NextApiRoutes.test.ts` | ログインプロキシはクッキー未発行の成功レスポンスも維持する | `Set-Cookie`なしのログイン成功分岐を確認 |
| 2 | `frontend/tests/api/NextApiRoutes.test.ts` | 認証確認プロキシはCookieなしと非JSON本文を維持する | Cookie未送信、非JSON fallback、status、no-storeを確認 |
| 3 | `frontend/tests/api/NextApiRoutes.test.ts` | 権限メニュープロキシはCookieなしと非JSON本文を維持する | Cookie未送信、非JSON fallback、status、no-storeを確認 |
| 4 | `frontend/tests/lib/attendanceValidation.test.ts` | 平日の通常勤務時間と一致する行は差異を返さない | 正常系、非0分時刻、差異なしを確認 |
| 5 | `frontend/tests/lib/attendanceValidation.test.ts` | 不正な時刻形式と範囲外時刻は差異チェックから除外する | 時刻形式、24:00、60分を確認 |
| 6 | `frontend/tests/lib/attendanceValidation.test.ts` | 23時台と59分の境界時刻も通常勤務時間と比較する | 23時、59分境界を確認 |
| 7 | `frontend/tests/lib/attendanceValidation.test.ts` | 0時台の境界時刻も通常勤務時間と比較する | 0時境界を確認 |
| 8 | `frontend/tests/lib/attendanceValidation.test.ts` | 未来日の平日と日曜日は除外し本日は差異チェックする | 未来日、休日、本日境界を確認 |
| 9 | `frontend/tests/lib/attendanceValidation.test.ts` | 通常勤務時間設定の必須数値が欠ける場合は差異チェックから除外する | 設定欠落、非整数を確認 |
| 10 | `frontend/tests/lib/attendanceValidation.test.ts` | 適用日未設定と適用日間の空白期間は変更前の通常勤務時間で判定する | 適用日未設定、空白期間を確認 |
| 11 | `frontend/tests/lib/attendanceValidation.test.ts` | 月末適用日と範囲外勤怠日は通常勤務時間選択を誤らない | 月末、範囲外日を確認 |
| 12 | `frontend/tests/lib/attendanceValidation.test.ts` | 変更前適用日未設定と重複適用日は変更前の通常勤務時間を優先する | 適用日未設定、重複適用日の優先順位を確認 |
| 13 | `frontend/tests/lib/attendanceValidation.test.ts` | 勤務区分と時刻入力の前後空白を正規化し空欄は除外する | trim、空欄除外を確認 |
| 14 | `frontend/tests/lib/attendanceValidation.test.ts` | 休憩時間と勤務時間の境界値を検証する | 負の休憩、過大休憩、0分勤務、勤務時間=休憩を確認 |

前回までに追加済みのSurvived対応テスト:

- `frontend/tests/lib/normalWorkTimeSettings.test.ts`
  - `複製した通常勤務時間設定は変更前後の値を保持する`

## 4. 通常テスト結果

実行コマンド:

```powershell
npm test -- --run --exclude ".stryker-tmp/**" --no-file-parallelism --maxWorkers=1 --maxConcurrency=1
```

| Total | PASS | FAIL | SKIP | 実行時間 |
| ----: | ---: | ---: | ---: | ---- |
| 99 | 99 | 0 | 0 | 50.27s |

## 5. Coverage結果

最初のsandbox内実行は `Error: spawn EPERM` で失敗したため、同じコマンドをspawn可能な権限付き環境で再実行した。

実行コマンド:

```powershell
npm run test:coverage -- --exclude ".stryker-tmp/**"
```

| Statements | Branches | Functions | Lines |
| ---------: | -------: | --------: | ----: |
| 74.44% | 60.29% | 71.78% | 77.30% |

前回基準値との比較:

| 指標 | 前回基準値 | 今回 |
| ---- | ----: | ----: |
| Statements | 74.13% | 74.44% |
| Branches | 59.71% | 60.29% |
| Functions | 71.78% | 71.78% |
| Lines | 77.07% | 77.30% |

Coverage率の向上自体ではなく、API/Cookie/非JSON分岐と勤務時間・日付・入力境界の重要ロジック確認を優先した。

## 6. ファイル別Mutation結果

対象6ファイル:

1. `frontend/lib/normalWorkTimeSettings.ts`
2. `frontend/lib/auth.ts`
3. `frontend/app/api/login/route.ts`
4. `frontend/app/api/me/route.ts`
5. `frontend/app/api/roles/[roleId]/menus/route.ts`
6. `frontend/lib/attendanceValidation.ts`

| ファイル | Total | Killed | Survived | Timeout | No Coverage | Mutation Score | 状態 | 実行時間 |
| ---- | ----: | -----: | -------: | ------: | ----------: | -------------: | -- | ---- |
| `frontend/lib/normalWorkTimeSettings.ts` | 12 | 12 | 0 | 0 | 0 | 100.00% | 完了 | 33s |
| `frontend/lib/auth.ts` | 16 | 16 | 0 | 0 | 0 | 100.00% | 完了 | 39s |
| `frontend/app/api/login/route.ts` | 17 | 14 | 3 | 0 | 0 | 82.35% | 完了 | 48s |
| `frontend/app/api/me/route.ts` | 18 | 18 | 0 | 0 | 0 | 100.00% | 完了 | 49s |
| `frontend/app/api/roles/[roleId]/menus/route.ts` | 18 | 18 | 0 | 0 | 0 | 100.00% | 完了 | 51s |
| `frontend/lib/attendanceValidation.ts` | 205 | 187 | 18 | 0 | 0 | 91.22% | 完了 | 8m19s |

`frontend/lib/normalWorkTimeSettings.ts` と `frontend/lib/auth.ts` は前回完了済みの記録を利用した。未実施分のみ今回再実行した。

`frontend/app/api/roles/[roleId]/menus/route.ts` はglob指定 `app/api/roles/**/menus/route.ts` で実ファイル1件を対象に再Mutation済み。Cookieなし・非JSONレスポンス分岐は追加テストでCoverage済み、18/18 Killedになった。

## 6.1 attendanceValidation改善前後

| 項目 | 初回 | 追加前再実行 | 追加後・最終 |
| ---- | --: | -----: | --: |
| Total | 205 | 205 | 205 |
| Killed | 121 | 176 | 187 |
| Survived | 83 | 29 | 18 |
| Timeout | 0 | 0 | 0 |
| No Coverage | 1 | 0 | 0 |
| Mutation Score | 59.02% | 85.85% | 91.22% |

改善量:

- Killed: +66
- Survived: -65
- No Coverage: -1
- Mutation Score: +32.20ポイント

## 7. Frontend全体Mutation結果

実行コマンド:

```powershell
npm run test:mutation -- --concurrency 1
```

| Total Mutants | Killed | Survived | Timeout | No Coverage | Mutation Score | 実行時間 |
| ----: | -----: | -------: | ------: | ----------: | -------------: | ---- |
| 286 | 265 | 21 | 0 | 0 | 92.66% | 12m01s |

個別結果との大きな差はない。全体結果のSurvived 21件は、個別結果の `login` 3件と `attendanceValidation` 18件の合計と一致する。

## 8. Survived Mutation一覧

| No | ファイル | Mutation内容 | 対象処理 | 見逃した理由 | テスト追加 | 優先度 |
| --: | ---- | ---- | ---- | ---- | ---- | ---- |
| 1 | `app/api/login/route.ts` | `access_token` 正規表現の `+` が弱化 | 未使用のCookie parse変数 | `match` の結果が実装上使われていない | 追加不要 | Equivalent |
| 2 | `app/api/login/route.ts` | `access_token` 正規表現の文字クラス変更 | 未使用のCookie parse変数 | `match` の結果が実装上使われていない | 追加不要 | Equivalent |
| 3 | `app/api/login/route.ts` | 内側 `if (setCookie)` が常にtrue | Cookie転送 | 外側 `if (setCookie)` 内の重複条件で、挙動差がない | 追加不要 | Equivalent |
| 4 | `lib/attendanceValidation.ts` | `Number.isNaN(hour/minute)` 判定を無効化 | 時刻parse | 直前の正規表現で数値以外は除外済み | 追加不要 | Equivalent |
| 5 | `lib/attendanceValidation.ts` | `Number.isNaN(hour) || Number.isNaN(minute)` を `&&` に変更 | 時刻parse | 直前の正規表現で片方だけNaNになる入力に到達しない | 追加不要 | Equivalent |
| 6 | `lib/attendanceValidation.ts` | `hour < 0` 判定を無効化 | 時刻範囲 | 正規表現が負数を受け付けない | 追加不要 | Equivalent |
| 7 | `lib/attendanceValidation.ts` | `minute < 0` 判定を無効化 | 時刻範囲 | 正規表現が負数を受け付けない | 追加不要 | Equivalent |
| 8 | `lib/attendanceValidation.ts` | `typeof value !== "number"` 判定を無効化 | 設定値整数判定 | `Number.isInteger` が非numberもfalseにするため同じ結果になる | 追加不要 | Equivalent |
| 9 | `lib/attendanceValidation.ts` | 日付整数判定の一部をtrue化 | 勤怠日範囲 | 有効な業務入力では後続選択結果が変わらない | 追加不要 | Equivalent |
| 10 | `lib/attendanceValidation.ts` | 日付範囲の論理演算を弱化 | 勤怠日範囲 | 有効な業務入力では後続選択結果が変わらない | 追加不要 | Equivalent |
| 11 | `lib/attendanceValidation.ts` | `day >= 1` 判定をtrue化 | 勤怠日範囲 | 有効な業務入力では後続選択結果が変わらない | 追加不要 | Equivalent |
| 12 | `lib/attendanceValidation.ts` | `day >= 1` を `day > 1` に変更 | 勤怠日範囲 | 現行仕様範囲では差異が表面化しない | 追加不要 | Equivalent |
| 13 | `lib/attendanceValidation.ts` | `day === null` 判定を無効化 | 通常勤務時間選択 | `null <= untilApplyDay` が変更前設定に流れ、現行分岐と同じ結果になる | 追加不要 | Equivalent |
| 14 | `lib/attendanceValidation.ts` | 空欄判定の一部を無効化 | 入力空欄 | 後続の時刻parse/数値計算で同じ除外結果になる | 追加不要 | Equivalent |
| 15 | `lib/attendanceValidation.ts` | 空欄判定の `||` を一部 `&&` に変更 | 入力空欄 | 後続の時刻parseで同じ除外結果になる | 追加不要 | Equivalent |
| 16 | `lib/attendanceValidation.ts` | 開始時刻空欄文字列を変更 | 入力空欄 | 後続の時刻parseで同じ除外結果になる | 追加不要 | Equivalent |
| 17 | `lib/attendanceValidation.ts` | 終了時刻空欄文字列を変更 | 入力空欄 | 後続の時刻parseで同じ除外結果になる | 追加不要 | Equivalent |
| 18 | `lib/attendanceValidation.ts` | `actualEnd === null` 判定を無効化 | 終了時刻parse | 後続の比較で同じ除外結果になる | 追加不要 | Equivalent |
| 19 | `lib/attendanceValidation.ts` | `actualEnd < actualStart` 判定を無効化 | 勤務時間範囲 | 後続の勤務時間計算で同じ除外結果になる | 追加不要 | Equivalent |
| 20 | `lib/attendanceValidation.ts` | 空欄判定の一部を無効化 | 入力空欄 | 後続のparse/計算で同じ除外結果になる | 追加不要 | Equivalent |
| 21 | `lib/attendanceValidation.ts` | 空欄判定の一部を無効化 | 入力空欄 | 後続のparse/計算で同じ除外結果になる | 追加不要 | Equivalent |

優先度別件数:

| 高 | 中 | 低 | Equivalent |
| --: | --: | --: | ---------: |
| 0 | 0 | 0 | 21 |

## 9. Stryker設定変更

`frontend/stryker.conf.json` に `ignorePatterns` を追加した。

```json
"ignorePatterns": [
  "coverage/**",
  "test-results/**",
  "next-dev*.log",
  ".stryker-tmp/**"
]
```

理由:

- `coverage/**` はCoverage生成物でありMutation対象・テストソースではない。
- `test-results/**` はExcel/JSONレポート生成物でありMutation対象ではない。
- `next-dev*.log` はdev serverログでありMutation対象ではない。
- `.stryker-tmp/**` はStryker一時生成物であり、通常テスト/Coverageで二重実行を誘発し得る。

設定変更後、Full Mutationでは `Found 6 of 83 file(s) to be mutated.` となり、生成物を含む入力ファイルが削減された。

## 10. Frontend Mutation初期導入完了判定

判定:

```text
Frontend Mutation Testingの初期導入完了
```

根拠:

- 通常テストPASS: 99/99 PASS
- Coverage取得成功: Statements 74.44%、Branches 60.29%、Functions 71.78%、Lines 77.30%
- 対象6ファイルの個別Mutation完了
- Frontend対象6ファイル全体のFull Mutation完了
- Mutation Score取得成功: 92.66%
- 高優先度Survived分析完了: 高優先度0件
- 必要な高優先度テスト追加完了
- Timeout / No Coverage: 0 / 0 で重大問題なし

Mutation Score 100%は完了条件にしていない。残Survived 21件はEquivalentまたは低影響として分類済み。

## 11. Backend Mutation開始可否

判定:

```text
Backend Mutation Testing開始可能
```

根拠:

- Frontend通常テストPASS: 99/99 PASS
- Coverage取得成功: Statements 74.44%、Branches 60.29%、Functions 71.78%、Lines 77.30%
- 6ファイルの個別Mutation Testing完了
- Frontend全体Mutation成功
- Mutation Score取得成功: 92.66%
- 高優先度Survived分析完了: 高優先度0件
- 必要な重要テスト追加完了: API/Cookie/非JSON/status、勤務時間、日付境界、入力バリデーション、設定欠落、休憩境界
- Stryker設定は生成物除外により安定化済み

Backend Mutation Testing自体は今回実行していない。

## 12. 残課題

- `app/api/login/route.ts` には未使用の `match` と重複した `if (setCookie)` がある。Mutation上はEquivalent扱いだが、将来アプリケーションコード整理の候補。
- `attendanceValidation.ts` の残Survived 18件はEquivalent寄りとして分類した。今後仕様が変わり、負数時刻、非整数日、範囲外日を別扱いする場合は再評価が必要。
- Coverage/Coverage付きVitestはsandbox内で `spawn EPERM` が出るため、現状はspawn可能な権限付き環境で実行する必要がある。
- Backend Mutation設計と実行は次工程。
