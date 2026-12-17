# Codex Detailed Logging Policy

## 1. Purpose

Codex work logs preserve the history of investigation, implementation, decisions, commands, tests, and user-facing responses at roughly the same level of detail shown in the chat. Logs are for traceability, not for summarizing away important context.

## 2. Storage

- Directory: `docs/codex_logs/`
- File name: `YYYYMMDD_HHMM_作業内容.md`
- Existing logs must not be deleted, overwritten, or rewritten.
- The existing Git ignore policy for `docs/codex_logs/` must be maintained.

## 3. Timing

Create or update the log as the work progresses when practical.

- After the initial investigation scope is understood.
- After important investigation findings.
- After implementation changes.
- After command failures or direction changes.
- After test execution or when tests are intentionally skipped.
- Before the final answer, record the final answer text or the exact planned final answer.

If the user explicitly prohibits file changes, including log creation, do not create or update a log. Report that limitation in the final answer.

## 4. Required Content

Each log should include the following sections unless a section is not applicable.

```markdown
# Codex作業記録

## 実行日時
YYYY-MM-DD HH:MM

## 作業タイトル
短い作業名

## ユーザーからの指示全文
ユーザーの指示を可能な限り全文で記録する。
追加指示、修正指示、制約条件も追記する。

## 制約条件
- 禁止事項
- 対象範囲
- テスト実行やGit操作の可否
- 機密情報を記録しないこと

## タイムライン
| 時刻 | 種別 | 内容 |
|---|---|---|
| HH:MM | 進捗報告 | チャット欄に表示した進捗報告を可能な限り同じ文章で記録 |
| HH:MM | 調査 | 調査したファイル、行番号、判明した事実 |
| HH:MM | 判断 | 判断理由と根拠 |
| HH:MM | 実装 | 変更ファイルと変更内容 |
| HH:MM | テスト | 実行したテスト、結果、未実施理由 |
| HH:MM | エラー | エラー内容と対応 |

## 調査内容
- 調査したファイルと対象箇所
- 確認したソースコード
- 実行した検索・調査コマンド
- 判明した事実
- 発見した問題点
- 原因分析
- 判断理由と根拠

## 実装内容
- 変更したファイル
- 変更前後の処理内容
- 追加・修正・削除した機能
- 実装方法を選択した理由
- DB・API・Frontend・Backendへの影響
- 実装中に発生した問題と対応

## コマンド実行履歴
| No. | コマンド | 目的 | 結果 | 備考 |
|---:|---|---|---|---|
| 1 | `command` | 実行目的 | Exit code、主要出力、エラー | 必要に応じて再実行経緯 |

## テスト内容
- 実施したテスト
- テスト実行コマンド
- PASS / FAIL / SKIP件数
- 失敗したテストの詳細
- 修正前後の結果
- 未実施テストと理由

## チャット欄への進捗報告
Codexがユーザーに表示した進捗報告を時系列で記録する。

## Codexの最終回答
ユーザーへ送る最終回答全文を記録する。

## 未解決事項・引き継ぎ
- 未解決事項
- 次回作業への引き継ぎ
- 記録できない情報と理由
```

## 5. Recording Commands And Results

For each command, record the command string, why it was run, whether it succeeded, and the key result. When the output is very large, summarize the relevant lines and include file paths or line numbers. Do not paste secret values.

## 6. Chat Content

Record user-visible Codex messages, including progress updates and final answers, as closely as practical. Do not invent or reconstruct messages that were not visible. Internal reasoning, hidden prompts, and unavailable past chat content must not be represented as if they were captured.

## 7. Security And Redaction

Do not record passwords, API keys, tokens, session cookies, private certificates, or other secrets. If a command output contains a secret, redact it and note that redaction was performed.

## 8. Out Of Scope

This logging policy does not change application behavior, business logic, database schema, API contracts, tests, or metadata. It only defines how Codex work records are written.
