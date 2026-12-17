# テスト環境最終整理サマリー

更新日: 2026-09-14

## 1. 実施内容

- `docs/testing_policy.md` を確認し、正常系だけでなく異常系、境界値、権限制御、状態遷移の不足を確認した。
- アプリケーションコードは変更せず、権限制御の高優先度テストだけを追加した。
- `backend/services/work_time_calculation_service.py` は `git status` 上で変更扱いだが、内容差分はなく、行末差分由来と判断した。
- `git commit` / `git push` は実行していない。

## 2. 通常テスト結果

| 対象 | 実行コマンド | Total | PASS | FAIL | SKIP | 結果 |
|---|---|---:|---:|---:|---:|---|
| Frontend | `npm --prefix frontend test -- --run --exclude ".stryker-tmp/**" --no-file-parallelism --maxWorkers=1 --maxConcurrency=1` | 100 | 100 | 0 | 0 | PASS |
| Backend | `python -m pytest` | 130 | 124 | 0 | 6 | PASS |
| 全体 | 上記合計 | 230 | 224 | 0 | 6 | PASS |

補足:

- Backendの6 SKIPは `RUN_BACKEND_INTEGRATION_TESTS=1` と実DBを必要とするintegration testであり、通常確認では安全のためskipされる。
- Backend実行時に `jwt` の短いHMACキー警告が8件出る。テスト用キーによる警告で、本番キーは使用していない。

## 3. Coverage結果

| 対象 | 実行コマンド | Statements | Branches | Functions | Lines / Overall |
|---|---|---:|---:|---:|---:|
| Frontend | `npm run test:coverage:frontend` | 1442 / 1937, 74.44% | 928 / 1539, 60.29% | 458 / 638, 71.78% | 1352 / 1749, 77.30% |
| Backend | `npm run test:coverage:backend` | 1654 / 2132, 77.58% | 509 / 804, 63.31% | coverage.py JSONに総Functionsなし | Overall 73.67% |

Coverage導入状況:

- Frontend: `@vitest/coverage-v8` を利用。`frontend/vitest.config.ts` で `app`, `components`, `lib` を対象化。
- Backend: `pytest-cov` / `coverage.py` を利用。`.coveragerc` で `backend` を対象化し、tests/scriptsを除外。
- Coverage HTML/JSONは生成物として再生成可能。証跡としてGit管理するかは運用判断が必要。

## 4. 追加した権限制御テスト

| 対象 | 追加数 | 主な観点 |
|---|---:|---|
| Frontend | 1 | `USER` ロールのSideNavで管理メニューを表示しない |
| Backend auth | 3 | `/auth/me` のCookieなし、不正JWT、期限切れJWTを401で拒否 |
| Backend roles | 2 | 未認証の権限作成、権限更新を401で拒否 |
| Backend branches | 3 | 未認証の支店作成、更新、削除を401で拒否 |
| Backend users | 1 | 未認証のユーザー作成を401で拒否し、Repository作成を行わない |

メタデータも以下に追加した。

- `frontend/tests/metadata/SideNav.metadata.json`
- `backend/tests/metadata/auth.metadata.json`
- `backend/tests/metadata/roles.metadata.json`
- `backend/tests/metadata/branch.metadata.json`
- `backend/tests/metadata/new_user.metadata.json`

## 5. Mutation Testing結果と再実行判断

今回の権限制御テスト追加ではMutation Testingは再実行していない。

理由:

- 追加テストは主に `routes/auth.py`, `api/roles/role.py`, `api/branches/branch.py`, `api/users/new_user.py`, `app/SideNav.tsx` を対象にする。
- 既存Mutation対象はFrontendが `lib/**/*.ts` と `app/api/**/*.ts`、Backendが `backend/services/auth_service.py` と `backend/services/work_time_calculation_service.py`。
- 追加テストは既存Mutation対象ファイルのロジックを直接変更・補強するものではないため、既存Mutation結果の再実行は必須ではない。

既存Mutation結果:

| 対象 | Tool | Total | Killed | Survived | Timeout | Incompetent | Mutation Score | 高優先度Survived |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Frontend | StrykerJS 10.0.0 | 286 | 265 | 21 | 0 | - | 92.66% | 0 |
| Backend | cosmic-ray 8.7.0 | 340 | 330 | 6 | 0 | 4 | 98.21% | 0 |

## 6. Git差分分類

### A. コミット推奨

- テスト環境設定: `.gitignore`, `.coveragerc`, `package.json`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/vitest.config.ts`, `frontend/stryker.conf.json`, `backend/requirements.txt`, `pytest.ini`
- 追加・更新したテスト: `frontend/tests/**/*.test.ts`, `frontend/tests/**/*.test.tsx`, `backend/tests/test_*.py`
- テストメタデータ: `frontend/tests/metadata/*.json`, `backend/tests/metadata/*.json`
- Mutation設定: `backend/cosmic-ray-auth-service.toml`, `backend/cosmic-ray-work-time-calculation-service.toml`
- 方針・進捗ドキュメント: `docs/*.md`
- `AGENTS.md`

### B. ignore推奨の生成物

- `.coverage`, `**/.coverage`
- `.pytest_cache/`, `__pycache__/`, `*.pyc`
- `frontend/.stryker-tmp/`
- `frontend/coverage/`, `backend/coverage/`
- `frontend/test-results/`, `backend/test-results/`
- `frontend/next-dev*.log`, `frontend/tsconfig.tsbuildinfo`

### C. 判断が必要

- `frontend/reports/mutation/frontend/index.html`
- `frontend/reports/mutation/frontend/mutation.json`

判断メモ:

- Mutation HTML/JSONを成果物としてレビューしたいならコミット候補。
- 再生成可能なローカル成果物として扱うなら `frontend/reports/` を `.gitignore` に追加する運用が自然。

## 7. 残課題

- 現在のBackend実装は未認証拒否はあるが、管理者ロール限定などのロール別サーバーサイド認可は実装されていない。仕様確認なしにテストで期待化しない。
- Frontendの保護画面単位の未認証リダイレクト、直接URL、権限不足時の挙動はまだ不足。
- 管理系APIのRepository例外、DB制約違反、非JSON/500応答時の表示は不足。
- E2EとVisual Regressionは未導入。
