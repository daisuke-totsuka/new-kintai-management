# テスト結果出力仕様

作成日: 2026-09-16

## 1. 各テストツール

| 種別 | 対象 | ツール | 実行コマンド |
| -- | -- | -- | -- |
| 通常テスト | Frontend | Vitest | `npm run test:report:frontend` |
| 通常テスト | Backend | pytest / pytest-json-report | `npm run test:report:backend` |
| Coverage | Frontend | Vitest Coverage / v8 | `npm run test:coverage:frontend` |
| Coverage | Backend | pytest-cov / coverage.py | `npm run test:coverage:backend` |
| Mutation | Frontend | StrykerJS | `npm run test:mutation:frontend` |
| Mutation | Backend | cosmic-ray集約結果 | `test-results/backend/mutation/raw/mutation-summary.json` をExcel化 |
| 仕様カバレッジ | 全体 | Python / openpyxl | `npm run test:spec-report` |
| 成果物生成 | 全体 | Python / openpyxl | `npm run test:artifacts` |
| 一括実行 | 全体 | npm script | `npm run test:report:all` |
| 完全実行 | 全体 | npm script | `npm run test:report:full` |

## 2. 現在の出力状況

| 種別 | 対象 | JSON | HTML | Excel | 現在の出力先 | 現在の出力単位 |
| -- | -- | ---- | ---- | ----- | ------ | ------- |
| 通常テスト | Frontend | あり | 追加生成 | あり | `test-results/frontend/unit/result.json`, `test-results/frontend/unit/excel/` | JSONはテスト実行単位、Excelは画面単位と統合 |
| 通常テスト | Backend | あり | 追加生成 | あり | `test-results/backend/unit/result.json`, `test-results/backend/unit/excel/` | JSONはテスト実行単位、Excelは画面/API分類単位と統合 |
| Coverage | Frontend | あり | あり | 追加生成 | `test-results/frontend/coverage/raw/`, `test-results/frontend/coverage/latest/`, `test-results/frontend/coverage/history/` | Frontend全体、ファイル別詳細 |
| Coverage | Backend | あり | あり | 追加生成 | `test-results/backend/coverage/raw/`, `test-results/backend/coverage/latest/`, `test-results/backend/coverage/history/` | Backend全体、ファイル別詳細 |
| Mutation Testing | Frontend | あり | あり | 追加生成 | `test-results/frontend/mutation/raw/`, `test-results/frontend/mutation/latest/`, `test-results/frontend/mutation/history/` | Frontend Mutation対象全体、mutant別詳細 |
| Mutation Testing | Backend | あり | 追加生成 | 追加生成 | `test-results/backend/mutation/raw/`, `test-results/backend/mutation/latest/`, `test-results/backend/mutation/history/` | cosmic-ray集約結果、final結果優先 |
| 仕様カバレッジ | 全体 | あり | なし | あり | `test-results/summary/spec_test_coverage.json`, `test-results/summary/spec_test_coverage.xlsx` | 仕様ID単位 |

## 3. 出力形式

### JSON

JSONはAI / Codex分析、前回比較、Coverage増減、Mutation Score増減、FAIL増加検知、不足テスト分析の元データとして扱う。
Excel生成後も削除しない。

正式ツールが出力するJSONは次をそのまま保存する。

| 対象 | JSON |
| -- | -- |
| Frontend通常テスト | `test-results/frontend/unit/result.json` |
| Backend通常テスト | `test-results/backend/unit/result.json` |
| Frontend Coverage | `test-results/frontend/coverage/raw/coverage-summary.json`, `test-results/frontend/coverage/raw/coverage-final.json`, `test-results/frontend/coverage/latest/coverage-summary.json` |
| Backend Coverage | `test-results/backend/coverage/raw/coverage.json`, `test-results/backend/coverage/latest/coverage.json` |
| Frontend Mutation | `test-results/frontend/mutation/raw/mutation.json`, `test-results/frontend/mutation/latest/mutation.json`, `test-results/frontend/mutation/latest/mutation-summary.json` |
| Backend Mutation | `test-results/backend/mutation/raw/mutation-summary.json`, `test-results/backend/mutation/latest/mutation-summary.json` |
| 全体成果物一覧 | `test-results/summary/test_artifacts.json` |
| 仕様カバレッジ | `test-results/summary/spec_test_coverage.json` |

### HTML

HTMLは開発者の詳細確認用とする。
Coverage / Mutationは詳細確認のためHTMLを保存する。
通常テストは新規依存を追加せず、既存JSONから簡易HTMLを生成する。

| 対象 | HTML |
| -- | -- |
| Frontend通常テスト | `test-results/frontend/unit/html/index.html` |
| Backend通常テスト | `test-results/backend/unit/html/index.html` |
| Frontend Coverage | `test-results/frontend/coverage/latest/html/index.html` |
| Backend Coverage | `test-results/backend/coverage/latest/html/index.html` |
| Frontend Mutation | `test-results/frontend/mutation/latest/html/index.html` |
| Backend Mutation | `test-results/backend/mutation/latest/html/index.html` |

### Excel

Excelは人間によるレビュー、上司への報告、テスト品質の全体把握に使う。
画面単位Excelは `test-results/frontend/unit/excel/*.xlsx` と `test-results/backend/unit/excel/*.xlsx` に保存する。

| 対象 | Excel |
| -- | -- |
| Frontend通常テスト画面単位 | `test-results/frontend/unit/excel/<画面名>_<timestamp>.xlsx` |
| Backend通常テスト画面/API分類単位 | `test-results/backend/unit/excel/<分類名>_<timestamp>.xlsx` |
| Frontend通常テスト統合 | `test-results/frontend/unit/excel/frontend_test_results.xlsx` |
| Backend通常テスト統合 | `test-results/backend/unit/excel/backend_test_results.xlsx` |
| Frontend Coverage | `test-results/frontend/coverage/latest/coverage.xlsx` |
| Backend Coverage | `test-results/backend/coverage/latest/coverage.xlsx` |
| Frontend Mutation | `test-results/frontend/mutation/latest/mutation.xlsx` |
| Backend Mutation | `test-results/backend/mutation/latest/mutation.xlsx` |
| 全体サマリー | `test-results/summary/test_summary.xlsx` |
| 仕様カバレッジ | `test-results/summary/spec_test_coverage.xlsx` |

## 4. 出力先

```text
test-results/
  frontend/
    unit/
      result.json
      excel/
        <画面名>_<timestamp>.xlsx
        frontend_test_results.xlsx
      html/
        index.html
    coverage/
      raw/
        coverage-summary.json
        coverage-final.json
        html/
      latest/
        coverage-summary.json
        coverage-final.json
        coverage.xlsx
      history/
        <timestamp>/
    mutation/
      raw/
        mutation.json
        execution.json
      latest/
        mutation.json
        mutation-summary.json
        html/
        mutation.xlsx
      history/
        <timestamp>/

  backend/
    unit/
      result.json
      excel/
        <分類名>_<timestamp>.xlsx
        backend_test_results.xlsx
      html/
        index.html
    coverage/
      raw/
        coverage.json
        html/
      latest/
        coverage.json
        html/
        coverage.xlsx
      history/
        <timestamp>/
    mutation/
      raw/
        mutation-summary.json
        mutation-summary.txt
        progress.json
        execution.json
      latest/
        mutation-summary.json
        mutation-summary.txt
        html/
        mutation.xlsx
      history/
        <timestamp>/
    integration/
  summary/
    steps/
    test_summary.xlsx
    test_artifacts.json
    execution_summary.json
    spec_test_coverage.json
    spec_test_coverage.xlsx
```

既存の直下出力は互換性維持のため移動しない。
`unit/`, `coverage/`, `mutation/` 配下は整理済み成果物として追加生成する。

## 5. 出力単位

| 種別 | 出力単位 |
| -- | -- |
| 通常テストJSON | テスト実行単位 |
| 通常テストHTML | テスト実行単位 |
| 通常テストExcel | 画面/API分類単位と統合単位 |
| Coverage JSON/HTML/Excel | Frontend全体、Backend全体、ファイル別詳細 |
| Mutation JSON/HTML/Excel | Frontend全体、Backend集約結果、mutant別詳細 |
| `test_summary.xlsx` | プロジェクト全体 |
| `spec_test_coverage.xlsx` | 仕様ID単位 |

## 6. Excel項目

通常テストExcelは次の列を基本とする。

- テストID
- 種別
- 画面名
- テスト項目
- 入力値
- 期待結果
- 実際結果
- 判定
- 実行日時

Coverage Excelは `Summary` と `FileDetail` を持つ。

- `Summary`: Statements %, Branches %, Functions %, Lines %, 実行日時, テスト総数, PASS, FAIL, SKIP
- Frontend `FileDetail`: ファイル名, Statements %, Branches %, Functions %, Lines %, 未Coverage行
- Backend `FileDetail`: ファイル名, Coverage %, Branch Coverage %, 未Coverage行。取得できないFunctions等は `N/A` とする

Mutation Excelは `Summary` と `Detail` を持つ。

- `Summary`: Total Mutants, Killed, Survived, Timeout, No Coverage, Ignored, Mutation Score, 実行日時
- `Detail`: 対象ファイル, 行番号, Mutator, Mutation内容, Status, KilledBy, 優先度, テスト追加要否, 分析メモ

仕様カバレッジExcelは既存シートを維持し、次を出力する。

- `仕様サマリー`: 仕様総数、有効仕様、廃止仕様、完了、一部不足、未テスト、仕様ID割当済みテスト、仕様未登録テスト、仕様ID未割当、仕様管理対象外、種別別不足件数
- `仕様ID未割当`: 対象, テストファイル, テストID, テスト内容, feature, 理由, 候補仕様ID
- `仕様管理対象外`: 対象, テストファイル, テストID, テスト内容, feature category, 理由

Excelは人間が確認しやすいよう、可能な範囲で次を適用する。

- 1行目を見出しとして強調
- オートフィルタ
- 先頭行固定
- 列幅調整
- `OK` / `PASS` / `Killed` は緑系、`NG` / `FAIL` / `Survived` は赤系、`SKIP` は黄系で識別

## 7. 実行コマンド

通常の一括実行は次を使う。

```powershell
npm run test:report:all
```

このコマンドは次を順に実行する。

1. Frontend通常テストと画面単位Excel生成
2. Backend通常テストと画面/API分類単位Excel生成
3. Frontend Coverage JSON/HTML生成
4. Backend Coverage JSON/HTML生成
5. 既存Mutation JSONを使ったMutation Excel生成
6. Coverage Excel、通常テスト統合Excel、Mutation Excel、`test_summary.xlsx` 生成
7. 仕様マスタと通常テスト結果を突合し、`spec_test_coverage.xlsx` を生成

Mutation Testing全体の再実行は重いため、一括実行では既存Mutation JSONのExcel化を行う。
Frontend Mutationを再実行する場合は別途次を使う。

```powershell
npm run test:mutation:frontend
```

`npm run test:report:all` は通常テスト、Coverage、仕様ID別レポート、成果物集約を実行する。`npm run test:report:full` は `test:report:all` 相当の base 処理に加えて Backend Integration、Frontend Mutation、Backend Mutation、成果物集約を順番に実行する。Mutation は `scripts/mutation-freshness.js` で `test-results/*/mutation/raw/` の有効な結果を確認し、再利用可能な場合は再実行せず `test-results/summary/steps/*_mutation.json` に reused として記録する。

## 8. History管理

Frontend Mutationは `latest` と `history/<timestamp>` を持つ。
Backend Mutationも `latest` と `history/<timestamp>` を持つ。
Coverageも比較可能にするため `history/<timestamp>` を保存する。

履歴timestampは `yyyyMMdd_HHmmss` とする。

`latest` は現在確認用、`history` は前回比較と品質推移確認用に使う。

## 9. AI分析方法

Codex / AIは次の順で分析する。

1. `test-results/summary/test_artifacts.json` で成果物一覧を確認する。
2. 通常テストの `result.json` からPASS / FAIL / SKIP増減を確認する。
3. Coverage JSONからStatements / Branches / Functions / Linesの増減を確認する。
4. Mutation JSONからMutation Score、Survived、No Coverageの増減を確認する。
5. 仕様カバレッジJSONから仕様総数、有効仕様、廃止仕様、完了、一部不足、未テスト、仕様ID割当済み、仕様未登録、仕様ID未割当、仕様管理対象外を確認する。
6. Excelは人間向け確認資料として参照し、JSONを破棄しない。
7. Survived Mutationのうち高優先度、仕様未確認、境界値不足、異常系不足を残課題化する。

## 10. 全体サマリーExcel

`test-results/summary/test_summary.xlsx` は次の8シートで構成する。

1. 全体サマリー
2. Frontend通常テスト
3. Backend通常テスト
4. Frontend Coverage
5. Backend Coverage
6. Frontend Mutation
7. Backend Mutation
8. 残課題

`全体サマリー` は `項目 / Frontend / Backend` の3列で、テスト総数、PASS、FAIL、SKIP、Statements、Branches、Functions、Lines、Mutation Score、Survived、No Coverageを表示する。

`残課題` は実際のJSON結果を根拠として、FAILテスト、SKIPテスト、Coverage不足、Survived Mutation、No Coverage Mutation、未実施テスト、E2E未導入、Visual Regression未導入、Integration Test環境依存、その他Codexが確認した残課題を出力する。

## 11. 依存関係

今回の成果物生成では新規npm/Pythonパッケージを追加しない。
Excel生成は既存依存の `openpyxl` を使用する。
