# Testing Policy

## 1. 目的

この文書は、Codexが本プロジェクトでテストを作成、修正、評価する際の正式な方針を定める。

テストは単に既存ケースをPASSさせるためではなく、仕様と実装の対応、業務上重要な異常系、境界値、権限制御、状態遷移、潜在的なコードリスクを確認するために作成する。

## 2. 適用範囲

この方針は、Frontend、Backend、API、DB、テスト結果Excel出力、将来導入されるCoverage、Mutation Testing、E2E、Visual Regressionに適用する。

既存のテストレポート運用、metadata、Excel出力ルールは `docs/test_policy.md` と `docs/test_report_guideline.md` も参照する。

## 3. 5つのテスト方針

### 方針1: 仕様からテストケースを作る

仕様書、画面仕様、API仕様、入力チェック仕様を確認してからテストケースを作成する。仕様とテストの対応関係を明確にし、仕様未確認のまま期待値を実装都合で決めない。

### 方針2: 正常系だけでなく必要な観点を確認する

正常系に加えて、異常系、境界値、権限制御、状態遷移の必要性を必ず検討する。正常系テストがPASSしたことだけを完了条件にしない。

### 方針3: コードから仕様書にない危険箇所を探す

実装後は仕様書だけでなく実装コードを確認し、null / undefined、空文字、型変換、APIエラー、DBエラー、認証切れ、権限不足、二重送信、同時更新、想定外レスポンス、例外処理不足、日付・時刻境界、FrontendのみまたはBackendのみのチェックを抽出する。

### 方針4: Coverage不足を分析する

Coverageツールが利用可能な場合は、Line Coverage、Branch Coverage、Function Coverage、Statement Coverageを確認する。特にBranch Coverageを重視する。Coverage率だけを上げるための無意味なテスト追加は禁止する。

### 方針5: Mutation Testingでテスト自体の品質を検証する

Mutation Testing環境が利用可能な場合は、重要ロジックに対して実施する。バリデーション、権限判定、状態遷移、金額計算、勤務時間計算、日付判定、エラー判定を優先する。MutationがSurviveした場合は、期待結果またはテストケースが弱い可能性を確認する。

## 4. テストケース作成ルール

- 仕様とテストケースの対応を明示する。
- 新規または変更したテストには、既存運用に従ってmetadataを追加または更新する。
- Frontendでは画面表示、入力補助、操作導線、利用者向けメッセージを確認する。
- Backendでは業務ルール、HTTPステータス、payload、DB反映、DB未更新、例外処理を確認する。
- テスト名、metadata、Excelレポートの内容が一致するようにする。
- 既存テストを削除する場合は、削除理由と代替確認を明確にする。

## 5. 正常系・異常系・境界値ルール

- 正常系は代表的な業務入力、保存、更新、取得、削除、表示を確認する。
- 異常系は必須未入力、不正形式、範囲外、存在しない参照値、API失敗、DB失敗、認証切れを確認する。
- 境界値は最小値、最大値、最大値+1、空値、0、日付や時刻の境界を確認する。
- エラー時は副作用が発生しないことを確認する。
- FrontendとBackendのどちらで防ぐべきかを明確にする。

## 6. 権限制御テスト

- 認証済み、未認証、権限不足、ロール差分の必要性を確認する。
- Backendでは許可されない操作がHTTPステータスとエラー内容で拒否されることを確認する。
- Frontendでは権限に応じたメニュー、ボタン、画面遷移、エラー表示を確認する。
- 権限制御が未実装または仕様未確定の場合は、未確認事項として報告する。

## 7. 状態遷移テスト

- draft、submitted、validated、confirmedなどの業務状態がある場合は、許可される遷移と拒否される遷移を確認する。
- 状態遷移時の副作用、集計、ロック、解除、再保存、排他制御を確認する。
- 二重送信、同時更新、古い更新日時による保存など、競合状態を検討する。

## 8. コードリスク分析

テスト作成後または実装修正後は、対象コードを確認し、仕様に明記されていない危険箇所を抽出する。

重点確認項目:

- null / undefined / None
- 空文字、空配列、欠落キー
- 型変換、数値変換、日付変換
- APIエラー、非JSONレスポンス、タイムアウト
- DBエラー、DB未接続、DB制約違反
- 認証切れ、権限不足
- 二重送信、同時更新、排他エラー
- 想定外レスポンス、例外処理不足
- Frontendだけに存在するチェック
- Backendだけに存在するチェック

## 9. Coverage評価ルール

- Coverageツールが導入済みの場合は、既存設定を変更せずCoverageを実行する。
- Line Coverage、Branch Coverage、Function Coverage、Statement Coverageを記録する。
- Branch Coverageを重視し、条件分岐、例外分岐、権限分岐、状態分岐を確認する。
- Coverage閾値が設定されている場合は、その結果を記録する。
- Coverageツールが未導入の場合は、未導入であることと測定不可項目を報告する。
- Coverage率だけを上げるための意味の薄いテストは禁止する。

## 10. Mutation Testingルール

- Mutation Testingツールが導入済みで、安全に実行可能な場合のみ実行する。
- 実行負荷が高い、大量の一時ファイルが発生する、設定が未整備である場合は、導入済みでも未実行理由を記録する。
- 重要ロジックを優先し、全量実行を当然の前提にしない。
- Survived mutationがある場合は、テスト期待値、境界値、異常系、分岐確認が不足していないか確認する。
- Mutation Testingツールが未導入の場合は、未導入であることを報告し、将来導入時の候補を示す。

## 11. テスト完了条件

Codexは原則として、次を満たした場合にテスト完了と判断する。

1. 対象仕様を確認済み。
2. 正常系を確認済み。
3. 異常系を確認済み。
4. 境界値を確認済み。
5. 権限制御の必要性を確認済み。
6. 状態遷移の必要性を確認済み。
7. コードリスク分析済み。
8. 既存テストがPASSしている、または失敗理由と影響を記録済み。
9. Coverage確認済み、または未導入理由を記録済み。
10. Mutation Testing確認済み、または未導入理由を記録済み。
11. 不足テストを報告済み。

## 12. Codexの作業ルール

- 作業前に関連仕様と既存テストを確認する。
- アプリケーションコードをテストに合わせて不当に変更しない。
- 既存テストを不用意に削除しない。
- 変更範囲に応じて必要なテストを選ぶ。
- テスト結果だけでなく、未確認事項、不足テスト、残リスクを報告する。
- Coverage / Mutation Testingツールを新規導入する場合は、依存関係、実行時間、CI影響、レポート保存場所を事前に整理する。
- 実DBテストを行う場合は、テストDB、作成データ、Cleanup、再実行性を確認する。

## 13. テスト結果報告フォーマット

テスト作成、修正、評価を行った場合は、次の項目を報告する。

| 項目 | 内容 |
|---|---|
| 対象 | Frontend / Backend / API / DB / E2Eなど |
| 仕様確認 | 確認した仕様書、画面、API、入力チェック |
| 実行コマンド | 実行したコマンド |
| 結果 | PASS / FAIL / SKIP / NOT_RUN |
| Coverage | Line / Branch / Function / Statement、または未導入 |
| Mutation Testing | 実行結果、未実行理由、または未導入 |
| 不足テスト | 今回追加しなかったが必要性があるもの |
| 残リスク | 環境依存、実DB未確認、仕様未確定など |

## 14. 仕様単位テスト管理ルール

仕様単位のテスト実施状況は `docs/test_specifications.json` を仕様マスタとして管理する。

- 仕様IDは既存仕様書に定義済みの管理番号を使用する。勤務実績入力チェックは `E001` から `E020` を仕様IDとして扱う。
- 新しい仕様IDを推測で追加しない。仕様書に管理番号がない場合は、対応関係を報告して仕様ID未割当として扱う。
- テストIDは既存の `testId` を維持する。仕様IDとは別物として扱う。
- 仕様との紐付けはmetadataの `specId` / `specIds`、`testKind` / `testKinds` を優先する。
- metadataに仕様IDがない場合でも、テスト名や期待結果に `E001` などが明記されている場合だけ仕様IDとして抽出できる。
- テスト種別は `normal`、`abnormal`、`boundary`、`permission`、`state_transition` を使用する。
- 総合判定は、必要なテスト種別がすべて存在し、該当テストがすべてPASSなら「完了」とする。
- 必要なテスト種別不足、FAIL、SKIPがある場合は「一部不足」とする。
- 仕様マスタに存在するが対応テストが1件もない場合は「未テスト」とする。
- テストに仕様IDがあるが仕様マスタに存在しない場合は「仕様未登録テスト」として報告する。
- テストに仕様IDを判断できない場合は「仕様ID未割当」として報告し、推測で紐付けない。
- 仕様単位の完了判定とCoverage / Mutation Scoreは別指標として扱う。
- 仕様カバレッジExcelは `npm run test:spec-report` で生成し、`test-results/summary/spec_test_coverage.xlsx` に出力する。
- `npm run test:report:all` は通常テスト、Coverage、既存成果物生成に加えて仕様カバレッジも生成する。

仕様、テストケース、テストコード、テスト結果の関係は `docs/spec_test_traceability.md` も参照する。

### 勤務実績のテストIDと実行結果の管理

勤務実績の正式なテストIDは、[Excelテスト仕様書](../reference/勤務実績_TDD仕様_E010_E013_E015_VBA原本照合修正版.xlsx) に記載されたテストIDのみとする。結合テストにも同じルールを適用する。この節に従い、勤務実績の既存 `testId` は根拠のあるケースから段階的に正式IDへ移行する。

- Codexによる新規採番、採番の提案、仮採番は禁止する。Excel側にIDがないことを確認したテストは「ExcelテストID未登録」として報告し、正式IDが必要な場合はユーザーによるExcel側の仕様とIDの確定まで保留する。
- 移行前にExcelとテストコードを照合し、対象層、入力値・前提、操作、境界値、期待結果の一致を確認する。対応する自動テストを特定できない場合は「未特定」、存在しないことを確認できた場合は「未実装」とする。
- metadataの `testId` に正式IDを登録し、pytestの `nodeid` やVitestのテストファイルとフルネームで実行結果を照合する。共通のテスト関数を使う場合も、各IDのPASS／FAIL／SKIPを独立した結果として取得できる構成にする。
- 正式IDでの実行と集計を確認してから旧IDを現行管理から除外する。旧ID、正式ID、元Excelの該当箇所、コード、移行日時、対応の根拠は履歴に残す。既存テストの検証内容を維持する。
- 現在の対象コード、テストコードとmetadataの対応、実行対象・条件、IDごとの結果をすべて確認できる実行結果のみを有効とする。複数あれば最新を採用する。実行日時に加えてコードのバージョンまたはファイルのハッシュを記録し、未コミット変更がある場合は実行時のファイル内容も照合する。対象コード変更前の結果や整合性を確認できない過去の結果は履歴として扱う。
- テストID統合では、対象層、前提条件、入力値、操作、チェック対象、エラー・警告を含む期待結果、合否判定の唯一の基準をExcelテスト仕様書とする。VBA原本は差異調査の参考資料とし、VBA原本や現行Webの動作との差異は記録・報告する。差異を理由にExcelの条件・期待結果を変更しない。Excelの記載が未確定の場合は仕様確認待ちとする。
- Excelの内容を再現する自動テストの正式ID登録と、その実行結果を別々に管理する。期待結果に反した実行はFAILとして記録する。スタブを使用する場合は、Excelの指定と代用範囲を明記する。

## 15. 現在のテスト環境

調査日: 2026-10-05

### 導入状況サマリー

| 対象 | Coverageツール | 導入状況 | 実行可能 | Coverage取得結果 | Mutation Tool | 導入状況 | 実行可能 |
|---|---|---|---|---|---|---|---|
| Frontend | @vitest/coverage-v8 | 導入済み | 可 | `npm run test:coverage:frontend` で取得 | Stryker | 導入済み | 可 |
| Backend | pytest-cov / coverage.py | 導入済み | 可 | `npm run test:coverage:backend` で取得 | cosmic-ray | 導入済み | 可 |

### Frontend

| 項目 | 現状 |
|---|---|
| テストフレームワーク | Vitest |
| DOM / UIテストライブラリ | jsdom、`@testing-library/react`、`@testing-library/jest-dom` |
| Mockライブラリ | Vitest標準の `vi.mock` / `vi.spyOn`、fetch mock |
| 設定ファイル | `frontend/vitest.config.ts`。`environment: "jsdom"`、`globals: true`、alias `@` を設定 |
| 通常テストscript | `frontend/package.json` の `test: vitest` |
| テスト結果出力 | `frontend/scripts/run-test-report.js` がVitest JSONを `test-results/frontend/unit/result.json` に出力し、`frontend/scripts/export-test-result.js` がmetadataと突合してExcelを生成 |
| Excel出力処理 | あり。`test-results/frontend/unit/excel/*.xlsx` に出力 |
| Coverage | 導入済み。`@vitest/coverage-v8` と `test:coverage` scriptで取得する |
| Mutation Testing | 導入済み。`@stryker-mutator/core`、`@stryker-mutator/vitest-runner`、`stryker.conf.json`、`test:mutation` scriptを使用する |
| E2E | 未導入。Playwright / Cypressの設定、script、実体依存は存在しない |
| Visual Regression | 未導入。画像比較、Percy、Chromatic等の設定、scriptは存在しない |

### Backend

| 項目 | 現状 |
|---|---|
| テストフレームワーク | pytest |
| Mock方法 | pytest `monkeypatch`、Fake Repository / Fake DB、Flask test client |
| APIテスト方法 | Flask app / Blueprint をtest clientで呼び出すテストがある |
| DBテスト方法 | Fake DB / Fake Repository中心。Supabase実DB前提のintegration testも存在する |
| 設定ファイル | ルート `pytest.ini`。`pythonpath = backend`、`testpaths = backend/tests` |
| 通常テストscript | ルート `package.json` の `test:report:backend` から `scripts/run-test-report-backend.js` を実行 |
| テスト結果出力 | `pytest-json-report` でJSONを出力し、`backend/scripts/export-test-result.py` がmetadataと突合してExcelを生成 |
| Excel出力処理 | あり。`test-results/backend/unit/excel/*.xlsx` に出力。`openpyxl` を使用 |
| Coverage | 導入済み。`pytest-cov` / `coverage.py` と `.coveragerc`、`test:coverage:backend` scriptで取得する |
| Mutation Testing | 導入済み。`cosmic-ray` と `backend/cosmic-ray-*.toml`、`test:mutation:backend` scriptを使用する |

### CI / GitHub Actions

`.github/workflows/` は存在しない。通常テスト、Coverage、Coverage閾値チェック、Mutation TestingはいずれもCI上で自動実行されていない。

### 今後追加・代替導入が必要な場合のツール候補

| 対象 | 目的 | 候補 |
|---|---|---|
| Frontend Coverage | Vitest Coverage測定 | 既存: `@vitest/coverage-v8`。代替候補: `@vitest/coverage-istanbul` |
| Backend Coverage | pytest Coverage測定 | 既存: `pytest-cov`、`coverage.py` |
| Frontend Mutation Testing | TypeScript / ReactのMutation Testing | 既存: `@stryker-mutator/core`、`@stryker-mutator/vitest-runner` |
| Backend Mutation Testing | PythonのMutation Testing | 既存: `cosmic-ray`。代替候補: `mutmut` |
