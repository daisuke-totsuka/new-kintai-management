# Node.js更新と最初のMutation Testing結果

作成日: 2026-09-09

## 1. Node更新前後

### 更新前

```powershell
node -v
# v22.14.0

npm -v
# 11.2.0

where.exe node
# C:\Program Files\nodejs\node.exe

where.exe npm
# C:\Program Files\nodejs\npm
# C:\Program Files\nodejs\npm.cmd
# C:\Users\Totsuka20200531\AppData\Roaming\npm\npm
# C:\Users\Totsuka20200531\AppData\Roaming\npm\npm.cmd
```

更新前のGit差分:

```text
 M backend/requirements.txt
 M backend/tests/test_branch_integration.py
 M backend/tests/test_new_user_integration.py
 M frontend/package-lock.json
 M frontend/package.json
 M frontend/vitest.config.ts
 M package.json
 M pytest.ini
?? .coverage
?? .coveragerc
?? AGENTS.md
?? backend/tests/metadata/auth_service.metadata.json
?? backend/tests/metadata/work_time_calculation.metadata.json
?? backend/tests/test_auth_service.py
?? backend/tests/test_work_time_calculation_service.py
?? docs/frontend_mutation_investigation.md
?? docs/mutation_next_step_plan.md
?? docs/node_upgrade_investigation.md
?? docs/test_coverage_summary.md
?? docs/testing_policy.md
?? frontend/.stryker-tmp/
?? frontend/stryker.conf.json
?? frontend/tests/lib/
?? frontend/tests/metadata/LibUtilities.metadata.json
```

### 更新試行

使用したMSI:

```text
https://nodejs.org/dist/v22.22.0/node-v22.22.0-x64.msi
```

ダウンロード後のSHA256:

```text
B10F88C6DED24CA487839B3ECCB8870A08D7F9FC2B9BB3B463FC72A3A40BCDB1
```

期待値と一致した。

最初のMSI実行:

```text
msiexec exit code: 1603
```

ログ付き再実行:

```text
msiexec exit code: 1603
log: C:\Users\TOTSUK~1\AppData\Local\Temp\node-v22.22.0-install.log
```

MSIログの主要原因:

```text
MSI_LUA: Installation UI level is silent, no credential elevation is possible
Error 1730. You must be an Administrator to remove this application.
Action ended: InstallInitialize. Return value 3.
Action ended: RemoveExistingProducts. Return value 3.
```

判断:

- 既存Node.js 22.14.0はmachine scopeのMSI製品として入っている。
- 22.22.0 MSIは既存22.14.0を置換するため、管理者権限で既存製品を削除する必要がある。
- 非昇格のsilent installではUAC昇格できず失敗した。

UAC昇格実行:

```text
Start-Process msiexec.exe -Verb RunAs ...
```

結果:

```text
The operation was canceled by the user.
```

### 更新後

UAC昇格がキャンセルされたため、Node更新は未適用。

```powershell
node -v
# v22.14.0

npm -v
# 11.2.0

where.exe node
# C:\Program Files\nodejs\node.exe

where.exe npm
# C:\Program Files\nodejs\npm
# C:\Program Files\nodejs\npm.cmd
# C:\Users\Totsuka20200531\AppData\Roaming\npm\npm
# C:\Users\Totsuka20200531\AppData\Roaming\npm\npm.cmd
```

必須条件 `node -v -> v22.22.0` は未達。

## 2. npm確認結果

Node更新が未適用のため、npm環境も更新前から変化なし。

- npm version: `11.2.0`
- npm path:
  - `C:\Program Files\nodejs\npm`
  - `C:\Program Files\nodejs\npm.cmd`
  - `C:\Users\Totsuka20200531\AppData\Roaming\npm\npm`
  - `C:\Users\Totsuka20200531\AppData\Roaming\npm\npm.cmd`

既知の注意:

- 現在の `npm -v` はユーザーglobal npm `11.2.0` が優先されている。
- Node.js 22.22.0同梱npm `10.9.4` の確認には進めていない。

## 3. npm ci結果

未実行。

理由:

- Step 2のNode更新が完了していない。
- 重要ルールに従い、重大エラー発生後は次Stepへ進まない。

## 4. Build結果

未実行。

理由:

- Node更新未完了のため。

## 5. 通常テスト結果

未実行。

理由:

- Node更新未完了のため。

前回参考値:

- 84件PASS

今回比較:

- 未実行のため比較不可。

## 6. Coverage結果

未実行。

理由:

- Node更新未完了のため。

前回参考値:

| 指標 | 参考値 |
|---|---:|
| Statements | 74.13% |
| Branches | 59.71% |
| Functions | 71.78% |
| Lines | 77.07% |

今回比較:

- 未実行のため比較不可。

## 7. Next.js起動確認

未実行。

理由:

- Node更新未完了のため。

## 8. Stryker dry run結果

未実行。

理由:

- Node更新未完了のため。

## 9. 1ファイルMutation結果

未実行。

対象予定:

- mutation対象: `frontend/lib/normalWorkTimeSettings.ts`
- 関連テスト: `frontend/tests/lib/normalWorkTimeSettings.test.ts`

理由:

- Step 9のStryker dry runまで到達していないため。

## 10. Mutation Score

未取得。

| 項目 | 結果 |
|---|---:|
| Total Mutants | 未実行 |
| Killed | 未実行 |
| Survived | 未実行 |
| Timeout | 未実行 |
| No Coverage | 未実行 |
| Mutation Score | 未取得 |
| 実行時間 | 未取得 |

## 11. Survived Mutation分析

未実行のため分析対象なし。

| No | Mutation内容 | 対象箇所 | 検知できなかった理由 | 追加テスト必要性 | 優先度 |
|---:|---|---|---|---|---|
| - | 未実行 | - | - | - | - |

## 12. 次へ進めるかの判定

次のMutation対象へは進行不可。

理由:

- Node.js 22.22.0への更新が完了していない。
- `node -v` が `v22.14.0` のまま。
- npm ci、Build、通常テスト、Coverage、Next.js起動、Stryker dry run、1ファイルFull Mutationの確認に進んでいない。

Backend Mutation Testingへも進行不可。

## 13. 残課題

- 管理者権限でNode.js 22.22.0 MSIを実行する必要がある。
- UAC昇格を許可した状態で再実行する必要がある。
- Node更新後に、新しいPowerShellで `node -v`, `npm -v`, `where.exe node`, `where.exe npm` を確認する。
- Node更新後、順番どおり `npm --prefix frontend ci` から再開する。
- npm ci後にBabel 8の `EBADENGINE` 警告が解消したか確認する。
- package-lock差分、Build、通常テスト、Coverage、Next.js起動、Stryker dry run、`lib/normalWorkTimeSettings.ts` のFull Mutationを順番に確認する。

## 実行しなかったこと

- npm更新
- Node管理ツール導入
- `npm install`
- `package.json`変更
- `package-lock.json`変更
- アプリケーションコード変更
- テストコード変更
- Stryker設定変更
- Backend Mutation Testing

---

## 14. 2026-09-12追記: Frontend Coverage / Mutation Testing結果

### 14.1 実行前確認

確認した資料と設定:

- `AGENTS.md`
- `docs/testing_policy.md`
- `docs/node_upgrade_and_first_mutation_result.md`
- `docs/frontend_mutation_investigation.md`
- `docs/mutation_next_step_plan.md`
- `frontend/package.json`
- `frontend/vitest.config.ts`
- `frontend/stryker.conf.json`

環境:

| 項目 | 結果 |
|---|---|
| Node.js | `v22.22.0` |
| npm | `11.2.0` |
| Git差分 | 既存差分あり。ユーザ作業を削除・上書きしない方針で作業 |

今回、アプリケーションコード、テストコード、`package.json`、`package-lock.json`、`vitest.config.ts`、`stryker.conf.json`、Backend設定、業務仕様は変更していない。

### 14.2 正しいFrontend Coverage結果

実行コマンド:

```powershell
npm run test:coverage -- --exclude ".stryker-tmp/**"
```

sandbox内では `vitest.config.ts` 読み込み時に `Error: spawn EPERM` が発生したため、同じコマンドをspawn可能な権限付き環境で再実行した。

権限付き実行結果:

| 項目 | 結果 |
|---|---:|
| Test Files | 14 passed / 14 |
| Total Tests | 84 |
| PASS | 84 |
| FAIL | 0 |
| SKIP | 0 |
| Statements | 74.13% |
| Branches | 59.71% |
| Functions | 71.78% |
| Lines | 77.07% |
| 実行時間 | 71.69s |

`.stryker-tmp` 配下の複製テストは実行されず、Coverage対象テスト件数は84件になった。前回の誤計測値である168件は正式なCoverage結果として扱わない。

### 14.3 Node更新前後Coverage比較

| 指標 | Node更新前参考値 | 今回値 | 判定 |
|---|---:|---:|---|
| Statements | 74.13% | 74.13% | 同等 |
| Branches | 59.71% | 59.71% | 同等 |
| Functions | 71.78% | 71.78% | 同等 |
| Lines | 77.07% | 77.07% | 同等 |

Coverageに重大な悪化はない。数値はNode更新前参考値と一致しており、今回のNode更新によるCoverage上の悪化は確認されなかった。

### 14.4 Stryker dry run結果

実行コマンド:

```powershell
npm run test:mutation -- --dryRunOnly --reporters clear-text --logLevel debug
```

既存の `frontend/stryker.conf.json` を使用し、恒久的な設定変更は行っていない。

| 確認項目 | 結果 |
|---|---|
| dry run | 成功 |
| test runner起動 | 成功 |
| initial test run | 成功。10 tests / 12s |
| spawn EPERM | 権限付き実行では発生なし |
| timeout | なし |
| Mutation対象ファイル数 | 6 |
| Mutant候補数 | 286 |
| Test files | 4 |
| 実行時間 | Strykerログ上は約22s |

対象ファイル:

- `app/api/login/route.ts`
- `app/api/me/route.ts`
- `app/api/roles/[roleId]/menus/route.ts`
- `lib/attendanceValidation.ts`
- `lib/auth.ts`
- `lib/normalWorkTimeSettings.ts`

### 14.5 1ファイルFull Mutation Testing結果

対象:

- Mutation対象: `frontend/lib/normalWorkTimeSettings.ts`
- 関連テスト: `frontend/tests/lib/normalWorkTimeSettings.test.ts`

実行コマンド:

```powershell
npm run test:mutation -- --mutate lib/normalWorkTimeSettings.ts --testFiles tests/lib/normalWorkTimeSettings.test.ts --reporters clear-text,json --concurrency 1
```

既存の `frontend/stryker.conf.json` は変更せず、CLI引数で一時的に対象を限定した。

| 項目 | 結果 |
|---|---:|
| Total Mutants | 12 |
| Killed | 10 |
| Survived | 2 |
| Timeout | 0 |
| No Coverage | 0 |
| Ignored | 0 |
| Mutation Score | 83.33% |
| 実行時間 | Strykerログ上は34s |

Initial test run:

- 2 tests
- 2s

Mutation Scoreは80%を超えており、この小さなユーティリティでは多くの意図的な変更を既存テストが検出できている。ただし、Survivedが2件あるため、Scoreだけで品質を断定しない。今回のSurvivedはclone結果の完全性確認不足を示している。

### 14.6 Survived Mutation一覧

| No | Mutation内容 | 対象コード | 見逃した理由 | テスト追加必要 | 優先度 |
|---:|---|---|---|---|---|
| 1 | `until: { ...settings.until }` が `until: {}` に変更 | `lib/normalWorkTimeSettings.ts:45` | 既存テストは `cloned.until.startHour` を更新して独立性だけを確認している。clone直後に `until` の全フィールドが保持されることを確認していないため、空オブジェクトでも代入後の確認が通る。 | 必要 | 中 |
| 2 | `from: { ...settings.from }` が `from: {}` に変更 | `lib/normalWorkTimeSettings.ts:46` | 既存テストは `cloned.from.breakMinutes` を更新して独立性だけを確認している。clone直後に `from` の全フィールドが保持されることを確認していないため、空オブジェクトでも代入後の確認が通る。 | 必要 | 中 |

### 14.7 Survived Mutation分析

分類:

- No.1: A 追加テスト必要
- No.2: A 追加テスト必要

理由:

- `cloneNormalWorkTimeSettings` は通常勤務時間設定の値を複製するユーティリティであり、`until` / `from` のフィールド欠落は実際の不具合につながる。
- 既存テストは「元データと独立して更新できること」は確認しているが、「複製時点で全プロパティが保持されていること」は確認していない。
- Equivalent Mutationではない。
- 業務影響は小とは言い切れない。

推奨される追加テスト:

- `cloneNormalWorkTimeSettings(original)` の戻り値がclone直後に `original` とdeep equalであることを確認する。
- そのうえで、cloneを変更してもoriginalが変わらないことを確認する。

ただし、今回はCoverage改善やSurvived解消目的のテスト追加は実施しない方針のため、テストコードは変更していない。

### 14.8 次へ進めるか判定

判定:

```text
次のMutation対象へ進行可能
```

根拠:

- Frontend通常テスト84件前後PASS: 満たす。Coverage実行で84件PASS。
- 正しいCoverage取得成功: 満たす。`.stryker-tmp` 除外済み。
- Coverageに重大な悪化なし: 満たす。Node更新前参考値と同等。
- Stryker dry run成功: 満たす。
- `normalWorkTimeSettings.ts` Full Mutation成功: 満たす。
- Mutation Score取得成功: 満たす。83.33%。
- Survived Mutation分析完了: 満たす。

次のFrontend Mutation対象候補は、既存計画どおり `lib/auth.ts` が妥当。

Backend Mutation Testingは今回は実施しない。Frontendの段階実行とSurvived対応方針を進めてから判断する。

### 14.9 Stryker設定改善候補

今回のdry runでは、Stryker入力ファイルに `coverage/`、`test-results/`、`next-dev*.log` が含まれていた。Mutation対象ファイル自体は6件に限定されているが、sandboxへ渡す入力ファイル削減と安定化のため、次回以降に以下を `ignorePatterns` へ追加する価値がある。

| 候補 | 判定 | 理由 |
|---|---|---|
| `.stryker-tmp/**` | 低から中 | Stryker自体はtemp dirを既定で扱うため必須ではない。ただしVitest通常実行・Coverageでは `.stryker-tmp` 除外が重要。 |
| `coverage/**` | 中 | Coverage生成物がStryker入力に含まれていたため、除外候補。 |
| `test-results/**` | 中 | Excel/JSONなどのテスト結果生成物がStryker入力に含まれていたため、除外候補。 |
| `next-dev*.log` | 中 | dev serverログがStryker入力に含まれていたため、除外候補。 |

今回の成功条件を満たすためのStryker設定変更は不要。恒久設定変更は次回実装候補として扱う。

### 14.10 残課題

- `normalWorkTimeSettings.ts` のSurvived 2件は、clone直後の完全性確認テストで検知可能。
- 次のFrontend Mutation対象として `lib/auth.ts` へ進める。
- `coverage/**`、`test-results/**`、`next-dev*.log` の `ignorePatterns` 追加を次回候補として検討する。
- Backend Mutation Testingは今回未実施。Frontendの段階実行と設定方針が固まってから判断する。

---

## 15. 2026-09-12追記: normalWorkTimeSettings改善とauth.ts Mutation結果

### 15.1 実行前確認

確認した資料と設定:

- `AGENTS.md`
- `docs/testing_policy.md`
- `docs/node_upgrade_and_first_mutation_result.md`
- `frontend/lib/normalWorkTimeSettings.ts`
- `frontend/tests/lib/normalWorkTimeSettings.test.ts`
- `frontend/lib/auth.ts`
- `frontend/tests/lib/auth.test.ts`
- `frontend/stryker.conf.json`

今回変更したファイル:

- `frontend/tests/lib/normalWorkTimeSettings.test.ts`
- `frontend/tests/metadata/LibUtilities.metadata.json`
- `docs/node_upgrade_and_first_mutation_result.md`

アプリケーションコード、Backendコード、`package.json`、`package-lock.json`、`stryker.conf.json`、`vitest.config.ts`、業務仕様は変更していない。

### 15.2 前回Survived 2件の再確認

前回のStryker JSON結果を根拠に確認した。

| No | 対象行 | 元コード | Mutation後コード | 対象 | 現在のテストで検出できなかった理由 |
|---:|---:|---|---|---|---|
| 1 | 45 | `until: { ...settings.until },` | `until: {},` | `until` | 既存テストはclone後に `cloned.until.startHour = 8` と代入し、その代入後の値だけを確認していた。clone直後の `until` 全フィールド保持を確認していなかったため、空オブジェクトでも通過した。 |
| 2 | 46 | `from: { ...settings.from },` | `from: {},` | `from` | 既存テストはclone後に `cloned.from.breakMinutes = 45` と代入し、その代入後の値だけを確認していた。clone直後の `from` 全フィールド保持を確認していなかったため、空オブジェクトでも通過した。 |

どちらもEquivalent Mutationではなく、通常勤務時間設定の値欠落につながるため、追加テストが必要と判断した。

### 15.3 追加したテスト

追加テスト:

```text
複製した通常勤務時間設定は変更前後の値を保持する
```

確認内容:

- `cloneNormalWorkTimeSettings(original)` の戻り値がclone直後に `original` とdeep equalであること。
- clone結果のroot objectが元オブジェクトと別参照であること。
- `until` と `from` のネストした設定も元オブジェクトと別参照であること。

metadata:

- `LIB_NWT003` を `frontend/tests/metadata/LibUtilities.metadata.json` に追加した。

このテストはMutation Scoreだけを上げるためではなく、clone関数の正常な仕様である「値保持」と「別オブジェクト化」を確認するためのテストである。

### 15.4 通常テスト結果

実行コマンド:

```powershell
npm test -- --run --exclude ".stryker-tmp/**" --no-file-parallelism --maxWorkers=1 --maxConcurrency=1
```

結果:

| 項目 | 結果 |
|---|---:|
| Test Files | 14 passed / 14 |
| Total | 85 |
| PASS | 85 |
| FAIL | 0 |
| SKIP | 0 |
| 実行時間 | 41.41s |

前回84件から追加テスト1件分だけ増加した。

### 15.5 Coverage結果

実行コマンド:

```powershell
npm run test:coverage -- --exclude ".stryker-tmp/**"
```

sandbox内では `vitest.config.ts` 読み込み時に `Error: spawn EPERM` が発生したため、spawn可能な権限付き環境で同じコマンドを再実行した。

結果:

| 項目 | 結果 |
|---|---:|
| Test Files | 14 passed / 14 |
| Total Tests | 85 |
| PASS | 85 |
| FAIL | 0 |
| SKIP | 0 |
| Statements | 74.13% |
| Branches | 59.71% |
| Functions | 71.78% |
| Lines | 77.07% |
| 実行時間 | 47.99s |

前回Coverage値から変化なし。Coverage改善自体を目的とした追加テストではない。

### 15.6 normalWorkTimeSettings Mutation再実行結果

実行コマンド:

```powershell
npm run test:mutation -- --mutate lib/normalWorkTimeSettings.ts --testFiles tests/lib/normalWorkTimeSettings.test.ts --reporters clear-text,json --concurrency 1
```

結果:

| 項目 | 前回 | 今回 |
|---|---:|---:|
| Total Mutants | 12 | 12 |
| Killed | 10 | 12 |
| Survived | 2 | 0 |
| Timeout | 0 | 0 |
| No Coverage | 0 | 0 |
| Mutation Score | 83.33% | 100.00% |
| 実行時間 | 34s | 33s |

Initial test run:

- 3 tests
- 3s

前回Survivedしていた以下2件は、Stryker JSON上でも `Killed` になった。

| Mutant id | 対象行 | Mutation内容 | 今回status | killedBy |
|---:|---:|---|---|---|
| 10 | 45 | `until: { ...settings.until }` -> `until: {}` | Killed | 追加テスト |
| 11 | 46 | `from: { ...settings.from }` -> `from: {}` | Killed | 追加テスト |

判定:

```text
normalWorkTimeSettings.tsのMutation改善完了
```

### 15.7 auth.ts Mutation結果

Step 7まで正常だったため、次対象として `frontend/lib/auth.ts` のみをMutation対象にした。

実行コマンド:

```powershell
npm run test:mutation -- --mutate lib/auth.ts --testFiles tests/lib/auth.test.ts --reporters clear-text,json --concurrency 1
```

結果:

| 項目 | 結果 |
|---|---:|
| Total Mutants | 16 |
| Killed | 16 |
| Survived | 0 |
| Timeout | 0 |
| No Coverage | 0 |
| Mutation Score | 100.00% |
| 実行時間 | 39s |

Initial test run:

- 2 tests
- 1s

### 15.8 auth.ts Survived Mutation分析

Survived Mutationは0件だった。

| No | Mutation内容 | 対象処理 | 見逃した理由 | テスト追加必要 | 優先度 |
|---:|---|---|---|---|---|
| - | なし | 認証成功/失敗、Cookie、redirect、APIエラー、status、response、console error | 既存テストで全mutantを検出 | 不要 | - |

現時点で `auth.ts` に追加テストが必要なSurvivedはない。

### 15.9 Stryker ignorePatterns評価

今回もStrykerは `Found 1 of 410 file(s) to be mutated.` としており、Mutation対象はCLIで1ファイルに限定できている。一方で、入力ファイル集合には生成物が含まれる状態が続いている。

| 候補 | 判定 | 理由 |
|---|---|---|
| `coverage/**` | 追加推奨 | Coverage生成物であり、Mutation対象にもテストソースにも不要。除外しても既存テスト・Mutation結果への悪影響は想定しにくい。 |
| `test-results/**` | 追加推奨 | Excel/JSONレポート生成物であり、Stryker sandbox入力に不要。 |
| `next-dev*.log` | 追加推奨 | dev serverログであり、Stryker入力に不要。 |
| `.stryker-tmp/**` | 検討 | Stryker自体はtemp dirを既定で扱うため今回のMutationには必須ではない。ただしVitest通常実行やCoverageでは除外しないと複製テストを拾うため、運用上の除外候補。 |

今回は依頼どおり `frontend/stryker.conf.json` は変更していない。次回、生成物除外のみの安全な設定変更として `ignorePatterns` 追加を検討する。

### 15.10 次へ進めるか判定

Frontend Mutation Testingは次の対象へ進行可能。

理由:

- 追加テストは通常テストでPASSした。
- Coverage取得は成功し、重大な悪化はない。
- `normalWorkTimeSettings.ts` の前回Survived 2件はKilledになった。
- `normalWorkTimeSettings.ts` のMutation Scoreは100.00%になった。
- `auth.ts` のMutationも100.00%で、Survivedは0件だった。

次のMutation対象候補:

1. `app/api/login/route.ts`
2. `app/api/me/route.ts`
3. `app/api/roles/[roleId]/menus/route.ts`
4. `lib/attendanceValidation.ts`

Backend Mutation Testingはまだ進めない。FrontendのAPI routeと高mutant数の `attendanceValidation.ts` を段階的に確認してから判断する。

### 15.11 残課題

- `frontend/stryker.conf.json` の `ignorePatterns` に生成物除外を追加するか次回判断する。
- 次のFrontend Mutation対象として `app/api/login/route.ts` から段階実行する。
- Backend Mutation Testingは未実施。
