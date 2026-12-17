# new-kintai-management

## テスト実行

通常確認:

```powershell
npm run test:report:all
```

完全確認をメモリ負荷の低い分割方式で実施:

```powershell
npm run test:report:base
npm run test:report:integration
npm run test:mutation:frontend
npm run test:mutation:backend
npm run test:artifacts
```

一括完全確認:

```powershell
npm run test:report:full
```

`test:report:full` は上記5ステップを並列化せず、1つずつ順番に実行します。メモリ不足が発生する環境では、分割実行を推奨します。

各ステップの実行結果は `test-results/summary/steps/` に保存されます。Backend Mutation は `test-results/backend/mutation/raw/progress.json` に対象ごとの完了状態を記録し、途中終了後の再実行では完了済み対象をスキップします。完全にやり直す場合は `BACKEND_MUTATION_FORCE=1` を付けて実行してください。

## Test Results Output

All generated test results are consolidated under `test-results/`, which is ignored by Git.

- Frontend unit: `test-results/frontend/unit/result.json`, `test-results/frontend/unit/excel/`
- Backend unit: `test-results/backend/unit/result.json`, `test-results/backend/unit/excel/`
- Frontend coverage: `test-results/frontend/coverage/raw/`, organized to `latest/` and `history/`
- Backend coverage: `test-results/backend/coverage/raw/`, organized to `latest/` and `history/`
- Frontend mutation: `test-results/frontend/mutation/raw/`, organized to `latest/` and `history/`
- Backend mutation: `test-results/backend/mutation/raw/`, organized to `latest/` and `history/`
- Backend integration: `test-results/backend/integration/`
- Summary and spec reports: `test-results/summary/`

`npm run test:report:all` runs unit tests, coverage, the spec report, and artifact aggregation. `npm run test:report:full` runs those steps sequentially, adds integration and Mutation Testing steps, and reuses valid mutation results through the freshness check instead of rerunning Mutation Testing.
