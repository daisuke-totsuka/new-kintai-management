# Frontend Mutation Testing 次ステップ調査計画

作成日: 2026-09-04

## 0. 調査範囲と前提

今回の目的は、Frontend Mutation Testing を本実行する前の調査と次ステップ整理である。以下は実施していない。

- Node.js / npm の更新
- npm パッケージの追加、削除、バージョン変更
- `package.json` / `package-lock.json` の変更
- `stryker.conf.json` / `vitest.config.ts` の変更
- アプリケーションコード、既存テストコード、Backend Mutation 設定の変更

参照した主な情報:

- `docs/testing_policy.md`
- `docs/frontend_mutation_investigation.md`
- `docs/test_coverage_summary.md`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/stryker.conf.json`
- `frontend/vitest.config.ts`
- Node.js release index: https://nodejs.org/dist/index.json
- Node.js release schedule: https://github.com/nodejs/release#release-schedule

`docs/test_coverage_analysis.md` は見つからなかったため、Coverage の既存整理資料として `docs/test_coverage_summary.md` を参照した。

## 1. Node 更新影響

### 現在環境

| 項目 | 現在値 | 判定 |
| ---- | ---- | ---- |
| Node.js | `v22.14.0` | Stryker 本体の engines は満たすが、Babel 8 系の一部依存で警告対象 |
| npm | `11.2.0` | 現在の作業環境で使用中 |
| Next.js | `14.2.5` | Node `>=18.17.0` のため Node 22.18+ / 22.22.0 で問題なし |
| React | `18.3.1` | Node 更新による直接リスクは低い |
| Vitest | `4.1.8` | Node `^20.0.0 || ^22.0.0 || >=24.0.0` のため Node 22.18+ / 22.22.0 で問題なし |
| Vite | `8.0.16` | Node `^20.19.0 || >=22.12.0` のため Node 22.14.0 でも条件内 |
| jsdom | `29.1.1` | Node `^20.19.0 || ^22.13.0 || >=24.0.0` のため Node 22.14.0 でも条件内 |
| `@vitest/coverage-v8` | `4.1.8` | `vitest 4.1.8` と一致 |
| `@stryker-mutator/core` | `10.0.0` | engines は Node `>=22.0.0` |
| `@stryker-mutator/vitest-runner` | `10.0.0` | engines は Node `>=22.0.0`、peer は Stryker Core `10.0.0` |

### Node 22.14.0 の問題点

Stryker 10 の依存に含まれる Babel 8 系パッケージが、Node.js `^22.18.0 || >=24.11.0` を要求している。`npm install --dry-run --ignore-scripts --no-audit --fund=false` で `EBADENGINE` 警告が再現している。

代表例:

- `@babel/core@8.0.1`
- `@babel/parser@8.0.4`
- `@babel/types@8.0.4`
- `@babel/generator@8.0.0`
- `@babel/preset-react@8.0.1`
- `@babel/preset-typescript@8.0.1`

分類:

| 対象 | Node 22.14.0 での分類 | 根拠 |
| ---- | ---- | ---- |
| Next.js 14.2.5 | 問題なし | engines が Node `>=18.17.0` |
| Vitest 4.1.8 | 問題なし | engines が Node 22 系を許容 |
| Vite 8.0.16 | 問題なし | Node `>=22.12.0` 相当を許容 |
| jsdom 29.1.1 | 問題なし | Node `^22.13.0` を許容 |
| Stryker Core / Vitest Runner 10.0.0 | 本体は問題なし | engines は Node `>=22.0.0` |
| Stryker 経由の Babel 8 依存 | 動作保証外 | engines が Node `^22.18.0 || >=24.11.0` |
| sandbox の `spawn EPERM` | Node 更新では解消しない可能性が高い | OS / 実行権限制約であり、Node engines 警告とは別系統 |

### Node 更新による既存 Frontend への影響

Node 22.14.0 から Node 22.18+ / 22.22.0 への更新は、既存 Frontend に対して大きな破壊的変更になる可能性は低い。理由は、Next.js / Vitest / Vite / jsdom / Stryker 本体の engines が Node 22 系を許容しているためである。

ただし、以下は確認が必要である。

- Node に同梱される npm バージョンが変わる可能性がある。
- `package-lock.json` が npm バージョン差分や optional dependency 解決差分で変化する可能性がある。
- Next.js のビルド、SWC、optional native dependency の解決は実環境で確認する必要がある。
- sandbox の `spawn EPERM` は Node 更新とは別問題として残る可能性が高い。

## 2. 推奨 Node バージョン

推奨は **Node.js 22.22.0**、またはその時点の最新 Node 22 LTS patch である。

理由:

- Node 22.18 以上という Babel 8 系依存の engines 要件を満たす。
- 2026-09-04 時点の Node 22 系最新として `v22.22.0` が確認できる。
- Node 22 系に留まるため、Node 24 へ上げるより既存 Frontend への影響範囲が小さい。
- Next.js 14.2.5 / Vitest 4.1.8 / Vite 8.0.16 / Stryker 10.0.0 の engines 範囲と整合する。

補足:

- Node 22 は Maintenance LTS、EOL は 2027-04-30。
- Node 24 は Active LTS、EOL は 2028-04-30。
- Node 24.20.0 も候補にはなるが、今回の Babel 8 警告解消には Node 22.18+ で十分であり、現段階で Node major を上げる必要性は低い。

## 3. Node 更新後チェックリスト

Node 更新を実施する場合は、以下を別タスクとして順番に確認する。

1. 更新前の状態を記録する。
   - `node -v`
   - `npm -v`
   - `npm config get engine-strict`
   - `git status --short`
2. Node を Node 22.22.0、または最新 Node 22 LTS patch に更新する。
3. 更新後のバージョンを確認する。
   - `node -v`
   - `npm -v`
4. `frontend` で依存関係を再確認する。
   - `npm install` または `npm ci`
   - `EBADENGINE` 警告が Babel 8 系で消えるか確認する。
   - `package-lock.json` 差分が出た場合は内容を確認する。
5. Frontend build を確認する。
   - `npm --prefix frontend run build`
6. Frontend 通常テストを確認する。
   - 既存の test script
   - 必要に応じて `--run --no-file-parallelism --maxWorkers=1 --maxConcurrency=1`
7. Frontend Coverage を確認する。
   - 既存の coverage script
8. Stryker dry run を確認する。
   - `npm --prefix frontend run test:mutation -- --dryRunOnly --reporters clear-text`
9. Stryker 1ファイル本実行を確認する。
   - 最初は `lib/normalWorkTimeSettings.ts`
10. Next.js dev 起動と主要画面の smoke test を確認する。
11. Render などのデプロイ環境がある場合、Node バージョン指定と build/start log を確認する。
12. sandbox 実行ではなく、spawn 可能な権限付き環境で Stryker を実行できることを確認する。

## 4. Mutation 段階実行計画

現時点の Stryker 対象は 6 ファイル、合計 286 mutants である。`attendanceValidation.ts` に 205 mutants が集中しているため、最初から全体実行するより、低負荷ファイルから段階的に実行する方が安全である。

| 推奨順 | 対象ファイル | 行数 | Mutants | 関連テスト | 複雑度 | 判断 |
| ---- | ---- | ----: | ----: | ---- | ---- | ---- |
| 1 | `lib/normalWorkTimeSettings.ts` | 49 | 12 | `tests/lib/normalWorkTimeSettings.test.ts` | 低 | 最初の full mutation 確認に最適 |
| 2 | `lib/auth.ts` | 32 | 16 | `tests/lib/auth.test.ts` | 中 | cookie / redirect / fetch mock が絡むため 2番目 |
| 3 | `app/api/login/route.ts` | 42 | 17 | `tests/api/NextApiRoutes.test.ts` | 中 | API route の最小単位 |
| 4 | `app/api/me/route.ts` | 34 | 18 | `tests/api/NextApiRoutes.test.ts` | 中 | 認証系 API として確認 |
| 5 | `app/api/roles/[roleId]/menus/route.ts` | 44 | 18 | `tests/api/NextApiRoutes.test.ts` | 中 | 動的 segment の path quoting に注意 |
| 6 | `lib/attendanceValidation.ts` | 183 | 205 | `tests/lib/attendanceValidation.test.ts` | 高 | mutants が集中しているため最後に単独実行 |
| 7 | 6ファイル全体 | - | 286 | 4 test files | 高 | staged 実行が安定してから実施 |

### 段階実行コマンド案

以下は将来実行用の案であり、今回の調査では実行しない。

```powershell
.\node_modules\.bin\stryker.cmd run --mutate lib/normalWorkTimeSettings.ts --testFiles tests/lib/normalWorkTimeSettings.test.ts --reporters clear-text,json --concurrency 1
```

```powershell
.\node_modules\.bin\stryker.cmd run --mutate lib/auth.ts --testFiles tests/lib/auth.test.ts --reporters clear-text,json --concurrency 1
```

```powershell
.\node_modules\.bin\stryker.cmd run --mutate app/api/login/route.ts --testFiles tests/api/NextApiRoutes.test.ts --reporters clear-text,json --concurrency 1
```

```powershell
.\node_modules\.bin\stryker.cmd run --mutate app/api/me/route.ts --testFiles tests/api/NextApiRoutes.test.ts --reporters clear-text,json --concurrency 1
```

```powershell
.\node_modules\.bin\stryker.cmd run --mutate "app/api/roles/[roleId]/menus/route.ts" --testFiles tests/api/NextApiRoutes.test.ts --reporters clear-text,json --concurrency 1
```

```powershell
.\node_modules\.bin\stryker.cmd run --mutate lib/attendanceValidation.ts --testFiles tests/lib/attendanceValidation.test.ts --reporters clear-text,json --concurrency 1
```

全体実行は、上記の単独実行が成立してから行う。

```powershell
.\node_modules\.bin\stryker.cmd run --reporters clear-text,progress,html,json --concurrency 1
```

## 5. Mutation Score 評価方法

Mutation Score は単純に 100% を目標にするのではなく、業務上重要な処理に対する Survived / Timeout / No Coverage の内容で評価する。

| 結果 | 意味 | 評価方針 |
| ---- | ---- | ---- |
| Killed | テストが変異を検出した | 良好 |
| Survived | テストが変異を検出できなかった | 仕様上重要ならテスト追加候補 |
| Timeout | 変異後のテストが時間内に終わらなかった | 実ハングか環境要因かを切り分ける |
| No Coverage | 対象 mutation を通るテストがない | 重要処理なら優先的にテスト追加候補 |
| Ignored | 明示的に除外された | 除外理由が必要 |

優先度:

| 優先度 | 対象 |
| ---- | ---- |
| 高 | 認証、権限制御、状態遷移、勤務時間計算、金額計算、入力チェック、API エラー、DB 更新、他ユーザー情報アクセス、セキュリティ |
| 中 | 通常分岐、日付境界、UI 制御、エラーメッセージ |
| 低 | 表示文言、ログ、業務影響がほぼない内部処理 |

判断ルール:

- 高優先度の Survived / No Coverage は原則としてテスト追加または仕様確認対象にする。
- Timeout は、無限ループ・過度な処理・環境 timeout のどれかを切り分ける。
- Equivalent mutant と判断できる場合は、無理にテストを追加しない。
- Mutation Score は全体値だけでなく、ファイル単位・重要処理単位で見る。

## 6. Stryker 設定改善候補

現行 `frontend/stryker.conf.json` の概要:

| 項目 | 現在値 | 評価 |
| ---- | ---- | ---- |
| `mutate` | `lib/**/*.ts`, `app/api/**/*.ts` | 対象は重要ロジック中心。ただし `attendanceValidation.ts` に mutants が集中 |
| `testFiles` | `tests/lib/**/*.test.ts`, `tests/api/**/*.test.ts` | 対象テストは限定されている |
| `testRunner` | `vitest` | 適切 |
| `coverageAnalysis` | `perTest` | 適切。実行効率に有利 |
| `concurrency` | `1` | 現在の環境では安全寄り |
| `reporters` | `clear-text`, `progress`, `html`, `json` | 本実行の成果物として適切 |
| timeout 関連 | 明示設定なし | dry run 成功済みのため、現時点で変更必須ではない |
| tempDir | 明示設定なし | Stryker default の `.stryker-tmp` 系挙動 |

改善候補:

| 候補 | 目的 | 必要度 | 備考 |
| ---- | ---- | ---- | ---- |
| `ignorePatterns` に生成物を追加 | sandbox 入力を減らす | 中 | `coverage/**`, `test-results/**`, `*.log`, `next-dev*.log` など |
| staged 実行では `--reporters clear-text,json` を使う | 出力と処理を軽くする | 中 | 本設定変更ではなく CLI override で十分 |
| `concurrency` は当面 `1` 維持 | worker 数を抑える | 高 | spawn 制約があるため上げるのは安定後 |
| timeout 値の調整 | mutation timeout の誤判定回避 | 低から中 | dry run では不要。full mutation で Timeout が多い場合のみ検討 |
| `mutate` をさらに分割 | 本実行の安定化 | 中 | 永続設定変更より CLI で段階実行する方が安全 |

現時点では、Stryker 設定変更は必須ではない。まず Node 方針確定、通常テスト、Coverage、dry run、1ファイル full mutation の順に確認し、その後に `ignorePatterns` などの設定改善を別タスクで検討するのが安全である。

## 7. `@vitejs/plugin-react` 調査

`frontend/vitest.config.ts` は `@vitejs/plugin-react` を import しているが、`frontend/package.json` / `frontend/package-lock.json` には `@vitejs/plugin-react` が記録されていない。

現在は、プロジェクト外の `C:\Users\Totsuka20200531\node_modules\@vitejs\plugin-react` から解決されている。確認できたバージョンは `6.0.2` で、Vite 8 系と整合する。

判定:

| 観点 | 判定 |
| ---- | ---- |
| 現環境での実行 | 現在は解決できている |
| 再現性 | 低い。別 PC / CI / clean install では解決できない可能性がある |
| Stryker timeout との直接関係 | 低い |
| 対応要否 | 将来の依存関係整理タスクで devDependency に明示追加を検討 |

今回の調査では追加しない。Mutation Testing の安定実行前に、依存関係の再現性を高める目的で追加検討する価値がある。

## 8. `@types/node` 調査

現在の `@types/node` は `20.14.11` である。

Vitest 4.1.8 の peer 条件では Node 20 系 types も許容されるため、Vitest 単体としては直ちに問題ではない。一方で Vite 8.0.16 の optional peer 条件は `@types/node` に対して `^20.19.0 || >=22.12.0` 相当を要求しており、`@types/node@20.14.11` はこの条件を満たさない。

判定:

| 観点 | 判定 |
| ---- | ---- |
| Runtime への影響 | 低い。型定義パッケージであり直接の実行依存ではない |
| TypeScript / install warning | 中。`npm ls` で peer invalid が出る |
| Stryker timeout との直接関係 | 低い |
| 対応要否 | Node 更新後に `@types/node` を Node 22 系へ揃えることを検討 |

今回の調査では更新しない。Node を 22.22.0 にする場合は、別タスクで `@types/node` も 22 系に揃えるのが自然である。

## 9. Backend Mutation 開始条件

Frontend 側で以下を満たすまでは、Backend Mutation Testing には進まない。

1. Node 方針を確定している。
2. Frontend build が PASS している。
3. Frontend 通常テストが PASS している。
4. Frontend Coverage が取得できている。
5. Stryker dry run が spawn 可能な環境で PASS している。
6. 1ファイル full mutation が PASS し、mutation report を確認できている。
7. Survived / Timeout / No Coverage の評価基準が合意されている。
8. `attendanceValidation.ts` など高価値対象について、少なくとも一度は単独 mutation 結果を分析している。
9. Stryker 設定改善、特に `ignorePatterns` の要否を判断している。
10. Backend の通常テスト・Coverage baseline を確認し、DB 依存 failure / skip と通常 failure を分離できている。

## 10. 推奨実行順

推奨する次作業順は以下である。

1. Node 方針を確定する。
2. 別タスクで Node.js を Node 22.22.0、または最新 Node 22 LTS patch に更新する。
3. `frontend` の依存関係を再確認し、`EBADENGINE` 警告と lockfile 差分を確認する。
4. Frontend build を実行する。
5. Frontend 通常テストを実行する。
6. Frontend Coverage を実行する。
7. Stryker dry run を spawn 可能な権限付き環境で再実行する。
8. 必要なら `ignorePatterns` などの Stryker 設定改善を別タスクで行う。
9. `lib/normalWorkTimeSettings.ts` の 1ファイル full mutation を実行する。
10. `lib/auth.ts`、API route 3ファイルの順に staged mutation を広げる。
11. `lib/attendanceValidation.ts` を単独で実行する。
12. Survived / Timeout / No Coverage を優先度別に分類する。
13. 必要なテスト追加・修正を別タスクで行う。
14. Frontend full mutation を実行する。
15. Frontend の方針と結果が固まってから Backend Mutation の設計に入る。

## 11. Node 更新 vs Stryker バージョン変更

| 比較項目 | A: Node.js を更新して Stryker 10 を使用 | B: Node.js は維持して Stryker 旧バージョンへ変更 |
| ---- | ---- | ---- |
| 安全性 | 中から高。Node 22 系 patch 更新に留めれば影響は比較的小さい | 中。Stryker 旧版と Vitest 4 / Vite 8 の組み合わせ検証が必要 |
| 既存 Frontend への影響 | 低から中。build/test/coverage の回帰確認は必要 | 中。mutation runner の挙動差、設定差、依存差が出る可能性 |
| 作業量 | 中。Node 更新と回帰確認が中心 | 中から高。互換 Stryker 版の選定、lockfile 更新、dry run 再確認が必要 |
| 将来性 | 高。Babel 8 / Stryker 10 の前提に合わせられる | 低から中。旧版固定は後で再移行が必要になりやすい |
| 推奨度 | 高 | 低から中 |

推奨は A である。Node 22.22.0 へ更新し、現在の Stryker 10 を使う方が、Babel 8 engines 警告の根本原因に合っている。Stryker downgrade は、Node 更新が組織・運用上できない場合の代替案として扱う。
