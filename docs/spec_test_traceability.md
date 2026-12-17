# 仕様単位テストトレーサビリティ

## 目的

仕様、テストケース、テストコード、テスト結果を仕様ID単位で追跡する。

既存のFrontend / Backendテスト実行、`result.json` 生成、画面別Excel出力は維持し、追加の仕様カバレッジレポートとして出力する。

## 参照元

| 種別 | パス |
|---|---|
| 仕様マスタ | `docs/test_specifications.json` |
| Frontend結果JSON | `test-results/frontend/unit/result.json` |
| Backend結果JSON | `test-results/backend/unit/result.json` |
| Frontend metadata | `frontend/tests/metadata/*.metadata.json` |
| Backend metadata | `backend/tests/metadata/*.metadata.json` |
| 仕様カバレッジExcel | `test-results/summary/spec_test_coverage.xlsx` |
| 仕様カバレッジJSON | `test-results/summary/spec_test_coverage.json` |

## 仕様マスタ

`docs/test_specifications.json` は次の項目を持つ。

| 項目 | 内容 |
|---|---|
| `spec_id` | 仕様ID。勤務実績入力チェックでは `E001` から `E020` を使う |
| `spec_name` | 仕様内容 |
| `category` | 仕様分類 |
| `status` | 仕様状態。廃止仕様は `deprecated` |
| `test_required` | テスト判定対象かどうか。廃止仕様は `false` |
| `required_tests` | 必須テスト種別 |
| `source` | 根拠資料 |
| `note` | 未解析、未確定などの補足 |
| `vba_process` | VBA一次資料で対応する処理・行番号 |
| `frontend_required` | Frontendで表示・操作確認が必要な仕様かどうか |
| `backend_required` | Backendで計算・判定・状態遷移確認が必要な仕様かどうか |

## metadata紐付け

既存metadataの必須項目は変更しない。仕様カバレッジ用に、任意項目として次を追加できる。

```json
{
  "testId": "ATT_SVC017",
  "testName": "休日出勤は休日条件かつ360分以上で判定する",
  "specId": "E011",
  "testKinds": ["normal", "abnormal", "boundary"]
}
```

複数仕様を1つのテストで確認する場合は `specIds` を使う。

```json
{
  "specIds": ["E001", "E002", "E003"],
  "testKind": "abnormal"
}
```

正式な仕様IDをまだ付与できないが候補を残す場合は `candidateSpecIds` を使う。
E001-E024対象外のテストは `specScope: "out_of_scope"` を指定できる。

## テスト種別

| 内部コード | 表示名 |
|---|---|
| `normal` | 正常系 |
| `abnormal` | 異常系 |
| `boundary` | 境界値 |
| `permission` | 権限 |
| `state_transition` | 状態遷移 |

## 判定ルール

| 判定 | 条件 |
|---|---|
| 完了 | 仕様マスタの必須テスト種別がすべて存在し、対応テストがすべてPASS |
| 一部不足 | 必須テスト種別不足、FAIL、SKIPのいずれかがある |
| 未テスト | 仕様マスタに存在するが対応テストが1件もない |
| 廃止 | 仕様マスタの `status` が `deprecated`。完了/一部不足/未テストの母数から除外 |
| 仕様未登録テスト | テストに仕様IDがあるが、仕様マスタに存在しない |
| 仕様ID未割当 | テストから仕様IDを判断できない |
| 仕様管理対象外 | E001-E024の勤怠仕様の管理対象外 |

## Excel出力

`npm run test:spec-report` は次のシートを出力する。

| シート | 内容 |
|---|---|
| 仕様サマリー | 仕様総数、有効仕様、廃止仕様、完了、一部不足、未テスト、割当済み、未登録、未割当、管理対象外、種別別不足件数 |
| 仕様カバレッジ | 仕様IDごとのFrontend / Backend、テスト種別、PASS / FAIL / SKIP、総合判定 |
| 仕様別対応表 | 仕様ID、VBA対応処理、Frontend担当、FrontendテストID、Frontend結果、Backend担当、BackendテストID、Backend結果、状態 |
| 仕様別テスト詳細 | 仕様ID、テストID、テスト内容、種別、対象、結果、テストファイル |
| 不足テスト一覧 | 仕様IDごとの不足内容と推奨対応 |
| 仕様未登録テスト | 仕様マスタに存在しない仕様IDを持つテスト |
| 仕様ID未割当 | 対象、テストファイル、テストID、テスト内容、feature、理由、候補仕様ID |
| 仕様管理対象外 | 対象、テストファイル、テストID、テスト内容、feature category、理由 |

## 注意

仕様IDは推測で補完しない。既存仕様書またはmetadata・テスト名に明記されたIDだけを正式な割当として扱う。
候補仕様IDは未割当整理用の参考情報であり、完了/一部不足/未テスト判定には使わない。

CoverageとMutation Testingは品質指標として維持するが、仕様単位の完了判定とは別に扱う。
