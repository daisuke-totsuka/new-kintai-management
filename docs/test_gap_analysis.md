# テストギャップ分析

更新日: 2026-09-14

## 1. 現在の前提

通常テスト:

- Frontend: 100 PASS / 0 FAIL / 0 SKIP
- Backend: 124 PASS / 0 FAIL / 6 SKIP
- 全体: 224 PASS / 0 FAIL / 6 SKIP

Coverage:

- Frontend: Statements 74.44%、Branches 60.29%、Functions 71.78%、Lines 77.30%
- Backend: Statements 77.58%、Branches 63.31%、Overall 73.67%

Mutation:

- Frontend: Total 286、Killed 265、Survived 21、Mutation Score 92.66%、高優先度Survived 0
- Backend: Total 340、Killed 330、Survived 6、Incompetent 4、Mutation Score 98.21%、高優先度Survived 0

## 2. ギャップ再評価

| 観点 | 状態 | 今回の整理後の状況 | 次の対応 |
|---|---|---|---|
| Coverage | 対応済み | Frontend / Backendとも再取得済み。 | 数値だけを目的にせず、重要テスト追加に伴って改善する。 |
| Mutation Testing | 対応済み | 初期導入済み。今回追加範囲は既存Mutation対象外のため再実行なし。 | 次の重要ファイルへ段階的に拡大する。 |
| 権限制御 | 一部補強 | JWT異常、未認証の管理API更新拒否、USERロールの管理メニュー非表示を追加。 | ロール別サーバーサイド認可は仕様・実装確認後に追加。 |
| E2E | 未対応 | Playwright / Cypress等のE2E環境は未導入。 | 主要業務フローを少数から導入する。 |
| Visual Regression | 未対応 | 画像比較やスクリーンショット差分検知は未導入。 | E2E安定後に主要画面から導入する。 |
| APIエラー | 一部対応 | 勤務実績保存、Next API proxyの一部、非JSON応答の一部はテスト済み。 | 管理系APIの一覧取得/登録/更新/削除失敗を追加。 |
| DBエラー | 一部対応 | Fake Repository中心。実DB integrationはskip運用。 | 安全なテストDBと実行条件を整備してから拡張。 |
| 更新処理 | 一部対応 | 勤怠保存、支店更新、権限更新はテストあり。 | ユーザ編集、更新失敗、排他を追加。 |
| 削除処理 | 一部対応 | 支店論理削除と未認証拒否はテストあり。 | ユーザ無効化、削除キャンセル、削除失敗を追加。 |
| 入力Validation | 一部対応 | 勤怠、通常勤務時間、権限桁数、勤務時間計算は手厚い。 | 管理系Frontendの必須/重複/形式を仕様に沿って追加。 |
| 画面遷移 | 一部対応 | ログイン成功遷移や一部ページ表示は確認済み。 | 未認証、直接URL、権限不足、戻る/キャンセルを追加。 |
| 状態遷移 | 一部対応 | 勤怠提出、解除、draft以外の入力不可は一部確認済み。 | validated/confirmed周辺の副作用を追加。 |

## 3. 今回埋めた不足

| 領域 | 追加した確認 | テスト |
|---|---|---|
| Backend認証 | Cookieなしの `/auth/me` を401にする | `test_auth_me_returns_401_without_cookie` |
| Backend認証 | 不正JWTの `/auth/me` を401にする | `test_auth_me_returns_401_for_invalid_jwt` |
| Backend認証 | 期限切れJWTの `/auth/me` を401にする | `test_auth_me_returns_401_for_expired_jwt` |
| Backend権限管理 | 未認証の権限作成・更新を401にする | `test_create_role_requires_authentication`, `test_update_role_requires_authentication` |
| Backend支店管理 | 未認証の支店作成・更新・削除を401にする | `test_create_branch_requires_authentication`, `test_update_branch_requires_authentication`, `test_delete_branch_requires_authentication` |
| Backendユーザー作成 | 未認証のユーザー作成を401にし、作成処理へ進まない | `test_create_new_user_requires_authentication` |
| Frontend SideNav | `USER` ロールでは管理メニューを表示しない | `does not render admin menus for the USER role` |

## 4. 権限制御の残不足

| 不足観点 | 現状 | 備考 |
|---|---|---|
| 管理者ロール限定のBackend認可 | 未実装のため未テスト | 現在の実装は多くの更新APIで「認証済みか」だけを見ている。仕様確認なしにADMIN必須を期待化しない。 |
| 非管理者による管理API操作拒否 | 未実装のため未テスト | `role_id=USER` でのPOST/PUT/DELETE拒否は、実装追加または仕様確定後に追加する。 |
| 保護画面の未認証リダイレクト | 一部のみ | `requireAuth` の401 redirectはあるが、各画面の直接URL確認は不足。 |
| ロール別画面アクセス | 不足 | SideNav非表示だけでは直接URLアクセス制御を保証しない。 |
| セッション失効後の画面操作 | 不足 | 画面表示後に401となるAPI応答時の利用者向け表示が不足。 |

## 5. 領域別不足

### Frontend

- 未認証時の各保護画面リダイレクト。
- role別の画面アクセス可否と直接URL制御。
- 管理系のAPI取得失敗、保存失敗、削除失敗時の利用者向け表示。
- ユーザ編集、ユーザ無効化、`/admin/users/new` / `/admin/users/edit` の遷移。
- 経費請求、業務請求明細、年度設定、提出状況、確定画面はスモーク中心で業務操作が薄い。
- Visual Regressionなし。

### Backend

- `backend/common/auth.py`, `backend/routes/auth.py`, `backend/api/login/login.py` のMutationは未実行。
- 勤怠Validation/登録サービスのMutationは未拡大。
- DB接続失敗、DB制約違反、Repository例外の体系的な異常系が不足。
- 実DB integrationはskip運用で、CIや安全なテストDB運用は未整備。
- ロール別サーバーサイド認可は現行実装にないため、仕様確定と実装後にテスト追加が必要。

## 6. 次フェーズ優先順位

| 優先度 | テスト課題 | 具体例 |
|---:|---|---|
| 1 | 権限制御の仕様確定と追加 | ADMIN専用API、USER拒否、直接URLアクセス、セッション失効。 |
| 2 | API / DBエラー系 | 管理系一覧取得失敗、保存失敗、削除失敗、非JSON、500、DB接続失敗、Repository例外。 |
| 3 | 状態遷移テスト | 勤怠のdraft/submitted/validated/confirmed、解除、再提出、印刷可否、二重送信。 |
| 4 | 更新・削除処理 | ユーザ編集、ユーザ無効化、支店/権限の更新失敗、削除キャンセル。 |
| 5 | E2E | ログイン、勤怠入力保存、提出、管理系登録までの代表フロー。 |
| 6 | Visual Regression | ログイン、勤怠、管理系一覧/フォーム、エラー表示領域。 |
| 7 | 画面遷移 | 直接URL、未認証、権限なし、戻る/キャンセル、モーダル遷移。 |
| 8 | Coverage不足部分 | `ClientLayout`, edit/new page, repository/DB driverなど。ただし重要テストに紐づく範囲を優先。 |

## 7. 残リスク

- 実DBを使うテストは現時点で通常実行されないため、Supabase実環境との接続、制約、権限、監査列の完全性は通常テストだけでは保証しない。
- Coverage / Mutationの生成果物をGit管理するかどうかが未確定。
- E2E / Visual Regressionが未導入のため、実ブラウザ上の画面遷移や見た目崩れは自動検知できない。
