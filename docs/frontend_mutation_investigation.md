# Frontend Mutation Testing Investigation

調査日: 2026-09-04

## 1. 現在環境

| 項目 | 確認結果 | 根拠 |
|---|---:|---|
| Node.js | v22.14.0 | `node -v` |
| npm | 11.2.0 | `npm -v` |
| Vitest | 4.1.8 | `vitest --version`, `npm ls` |
| @stryker-mutator/core | 10.0.0 | `stryker --version`, `npm ls` |
| @stryker-mutator/vitest-runner | 10.0.0 | `npm ls` |
| @vitest/coverage-v8 | 4.1.8 | `npm ls` |
| jsdom | 29.1.1 | `npm ls` |
| Next.js | 14.2.5 | `frontend/node_modules/next/package.json` |

確認した重要事実:

- sandbox内の通常Vitestは、`vitest.config.ts`読み込み時に `Error: spawn EPERM` で失敗した。
- 同じVitest対象テストは、権限付き実行では成功した。
- sandbox内のStryker dry runは、mutant生成後にStrykerのworker生成で `Error: spawn EPERM` になった。
- 権限付きStryker dry runは、既存設定のまま成功した。

## 2. Stryker設定

対象ファイル: `frontend/stryker.conf.json`

| 設定 | 値 | 評価 |
|---|---|---|
| `mutate` | `lib/**/*.ts`, `app/api/**/*.ts` | Mutation対象は6ファイルに限定されている。 |
| `testFiles` | `tests/lib/**/*.test.ts`, `tests/api/**/*.test.ts` | `.ts`テストのみ対象。`tests/api/ExportTestResult.test.js`は対象外。 |
| `testRunner` | `vitest` | 導入済みrunnerと一致。 |
| `coverageAnalysis` | `perTest` | Vitest runnerの推奨寄り。dry run成功確認済み。 |
| `vitest.configFile` | `vitest.config.ts` | 設定としては妥当。ただしsandbox内ではconfig bundlingでspawn制約を受ける。 |
| `vitest.related` | `false` | 関連テスト自動選択なし。testFilesで限定している。 |
| `concurrency` | `1` | worker数は最小。過負荷よりspawn権限の影響が大きい。 |
| `reporters` | `clear-text`, `progress`, `html`, `json` | 調査時はCLIで`clear-text`へ一時上書き。 |
| `timeoutMS` | 5000 | Stryker defaultとしてロードされた。 |
| `timeoutFactor` | 1.5 | Stryker defaultとしてロードされた。 |
| `dryRunTimeoutMinutes` | 5 | dry run timeoutは300000msとしてログ出力された。 |
| `tempDirName` | `.stryker-tmp` | Stryker default。 |
| `cleanTempDir` | `true` | 成功時はsandbox削除、失敗時は残る。 |
| `symlinkNodeModules` | `true` | sandbox内へ`node_modules` symlinkを作成する。 |
| `ignorePatterns` | `[]` | `coverage/`, `test-results/`,ログ類がStryker入力ファイルに含まれている。 |

Stryker debug logで確認した内容:

- `Found 6 of 410 file(s) to be mutated.`
- `Found 4 test file(s) matching --testFiles patterns.`
- input filesには`coverage/`, `test-results/`, `next-dev*.log`相当の生成物が含まれていた。
- Strykerが常時ignoreする`.stryker-tmp`, `node_modules`, `.git`, `/reports`, `*.tsbuildinfo`は対象外。

評価:

- Mutation対象そのものは6ファイルで限定されている。
- ただしsandboxへ渡す入力ファイルが410件あり、生成物もコピー対象になっている。
- 今回のdry run失敗は対象範囲よりspawn権限の影響が大きいが、`coverage/`と`test-results/`除外は今後の安定化候補。

## 3. Mutation対象

Stryker instrumentationで確認したmutant数:

| Mutation対象ファイル | 行数 | Mutant候補数 | 関連テスト | テスト数 | 処理の複雑度 |
|---|---:|---:|---|---:|---|
| `lib/attendanceValidation.ts` | 183 | 205 | `tests/lib/attendanceValidation.test.ts` | 3 | 高。`if` 16、logical operator 22、日付/時刻/境界/除外条件が集中。 |
| `lib/auth.ts` | 32 | 16 | `tests/lib/auth.test.ts` | 2 | 中。fetch、cookie転送、redirect、console error。 |
| `lib/normalWorkTimeSettings.ts` | 49 | 12 | `tests/lib/normalWorkTimeSettings.test.ts` | 2 | 低。初期値生成とclone中心。 |
| `app/api/login/route.ts` | 42 | 17 | `tests/api/NextApiRoutes.test.ts` | 1相当 | 中。POST proxy、JSON body、status、set-cookie。 |
| `app/api/me/route.ts` | 34 | 18 | `tests/api/NextApiRoutes.test.ts` | 1相当 | 中。GET proxy、JSON parse成功/失敗分岐。 |
| `app/api/roles/[roleId]/menus/route.ts` | 44 | 18 | `tests/api/NextApiRoutes.test.ts` | 1相当 | 中。roleId encode、GET proxy、JSON parse成功/失敗分岐。 |

補足:

- Stryker設定の`testFiles`は`.ts`のみなので、`tests/api/ExportTestResult.test.js`の6件はStryker対象外。
- `tests/api/NextApiRoutes.test.ts`は3 API routeを1ファイルで検証している。
- `attendanceValidation.ts`だけで205/286 mutants、全体の約72%を占める。

段階実行する場合の推奨順:

1. `lib/normalWorkTimeSettings.ts`
2. `lib/auth.ts`
3. `app/api/login/route.ts`
4. `app/api/me/route.ts`
5. `app/api/roles/[roleId]/menus/route.ts`
6. `lib/attendanceValidation.ts`

## 4. dry run調査

### 通常Vitest

実行コマンド:

```powershell
.\node_modules\.bin\vitest.cmd run tests/lib tests/api --reporter=verbose
```

sandbox内結果:

- 失敗。
- `failed to load config ... vitest.config.ts`
- `Error: spawn EPERM`
- 発生箇所はVite/Vitestのconfig bundling中の`child_process.spawn`。

権限付き結果:

- 成功。
- ただし既存の`.stryker-tmp/sandbox-nk5veD/tests/...`も拾い、10 test files / 32 testsを実行した。

`.stryker-tmp`をCLIで除外した再計測:

```powershell
.\node_modules\.bin\vitest.cmd run tests/lib tests/api --exclude .stryker-tmp/** --reporter=verbose
```

- 成功。
- 5 test files / 16 tests。
- Duration: 3.26s。
- ハングする通常Vitestテストは確認されなかった。

### Stryker dry run: 既存設定

実行コマンド:

```powershell
.\node_modules\.bin\stryker.cmd run --dryRunOnly --reporters clear-text --logLevel debug
```

sandbox内結果:

- 失敗。
- Strykerは設定読み込みとmutant生成までは進んだ。
- 6 source files / 286 mutantsのinstrumentationは完了。
- `Creating 1 test runner process(es).` の直後に `Error: spawn EPERM`。
- stack traceは `child_process.fork` -> `ChildProcessProxy` -> `CheckerChildProcessProxy`。

権限付き結果:

- 成功。
- 6 source files / 286 mutants。
- 4 test files。
- initial test run: 10 tests。
- `Initial test run succeeded. Ran 10 tests in 11 seconds`。
- Stryker process全体の実行時間は約20.4秒。
- dry run timeoutは300000msで、実測11秒で完了。
- dry runの5分timeoutは再現しなかった。

### Stryker dry run: 1ファイル限定

既存設定は変更せず、CLI引数で一時的に上書きした。

`lib/normalWorkTimeSettings.ts`:

```powershell
.\node_modules\.bin\stryker.cmd run --dryRunOnly --mutate lib/normalWorkTimeSettings.ts --testFiles tests/lib/normalWorkTimeSettings.test.ts --reporters clear-text --logLevel debug
```

- 権限付きで成功。
- 1 source file / 12 mutants。
- 1 test file / 2 tests。
- initial test run: 3秒。

`lib/attendanceValidation.ts`:

```powershell
.\node_modules\.bin\stryker.cmd run --dryRunOnly --mutate lib/attendanceValidation.ts --testFiles tests/lib/attendanceValidation.test.ts --reporters clear-text --logLevel debug
```

- 権限付きで成功。
- 1 source file / 205 mutants。
- 1 test file / 3 tests。
- initial test run: 2秒。

判断:

- 1ファイルなら成功する。
- 最大対象ファイルでもdry runは成功する。
- 特定ファイルでdry runが止まる事象は確認されなかった。
- Vitest runner初期化は権限付きでは成功する。
- worker生成はsandbox内で失敗する。
- timeout値は今回の再現環境では主因ではない。

## 5. Node互換性

| パッケージ | Version | engines / peer | Node 22.14.0分類 |
|---|---:|---|---|
| `@stryker-mutator/core` | 10.0.0 | `node >=22.0.0` | 問題なし |
| `@stryker-mutator/vitest-runner` | 10.0.0 | `node >=22.0.0`, peer `vitest >=2.0.0` | 問題なし |
| `@stryker-mutator/instrumenter` | 10.0.0 | `node >=22.0.0` | 本体は問題なし |
| `vitest` | 4.1.8 | `^20.0.0 || ^22.0.0 || >=24.0.0` | 問題なし |
| `vite` | 8.0.16 | `^20.19.0 || >=22.12.0` | 問題なし |
| `jsdom` | 29.1.1 | `^20.19.0 || ^22.13.0 || >=24.0.0` | 問題なし |
| `next` | 14.2.5 | `>=18.17.0` | 問題なし |
| `@babel/*` 8系 | 8.0.x | `^22.18.0 || >=24.11.0` | 動作保証外 |
| `@types/node` | 20.14.11 | Vite peerOptional `^20.19.0 || >=22.12.0` | 警告のみ |

Babel 8系について:

- `npm install --dry-run --ignore-scripts --no-audit --fund=false`で`EBADENGINE`が再現した。
- 例: `@babel/core@8.0.1`, `@babel/parser@8.0.4`, `@babel/types@8.0.4`, `@babel/generator@8.0.0`, `@babel/preset-react@8.0.1`, `@babel/preset-typescript@8.0.1`。
- lockfile上、`^22.18.0 || >=24.11.0`を要求するBabel 8系エントリは77件、ユニークなパッケージ/バージョン単位では37件。
- `npm ls`では主に`@stryker-mutator/core -> @stryker-mutator/instrumenter@10.0.0 -> @babel/*@8`として入っている。

Node 22.14.0の扱い:

- Stryker 10本体、Vitest 4、Vite 8、jsdom 29、Next 14の範囲では使用可能。
- ただしStryker instrumenterの実依存であるBabel 8系はNode 22.18以上を要求しており、Node 22.14.0は正式サポート外。
- 今回の権限付きdry runではBabel 8による実行不能は再現しなかった。
- 即時実行不能ではないが、現在のStryker 10依存ツリー全体としてはNode 22.18以上が推奨。

## 6. spawn / sandbox調査

| 対象 | sandbox内 | 権限付き | 判断 |
|---|---|---|---|
| 通常Vitest | `vitest.config.ts` load時に`spawn EPERM` | 成功 | Vitest/Vite自体がsandboxのprocess spawn制約を受ける。 |
| Stryker dry run | mutant生成後、worker生成で`spawn EPERM` | 成功 | Stryker worker/child process生成がsandbox制約を受ける。 |
| Stryker 1ファイルdry run | sandboxでは同種制約が予想される | 成功 | ファイル数よりspawn可否が支配的。 |
| npm dry-run | sandboxで`ENOTCACHED` | 権限付きで成功 | registry/cache制約。Mutation timeoutの直接原因ではない。 |

Strykerは`concurrency: 1`でもworker processを作成する。したがって、concurrencyを下げてもsandbox内のspawn禁止は回避できない。

## 7. 原因候補

| 原因候補 | 可能性 | 根拠 | 推奨対応 | 変更必要 |
|---|---|---|---|---|
| sandbox / OS権限によるprocess spawn制約 | 高 | 通常VitestもStrykerもsandbox内で`spawn EPERM`。権限付きではdry run成功。Stryker stack traceは`child_process.fork`。 | Stryker/Vitestの調査・実行は権限付き実行またはspawn可能なローカル/CI環境で行う。 | 実行環境の変更が必要。コード変更不要。 |
| Stryker dry run timeout値不足 | 低 | 権限付きdry runは既存設定で10 tests/11秒。dryRun timeoutは300000ms。 | 現時点ではtimeout値変更不要。再現時のみログ付きで再測定。 | 不要。 |
| Node 22.14.0とBabel 8系のengine不一致 | 中 | npm dry-runでBabel 8系`EBADENGINE`。`@stryker-mutator/instrumenter`がBabel 8を使用。 | Node 22.18以上への更新を推奨。ただし今回のdry run失敗主因ではない。 | Node更新する場合は必要。今回は変更しない。 |
| Stryker 10本体のNode互換性不足 | 低 | core/vitest-runner/instrumenter本体の`engines.node`は`>=22.0.0`。Node 22.14.0は満たす。 | Stryker本体だけを理由に旧版へ戻す必要は低い。 | 不要。 |
| Vitest runner問題 | 低から中 | 権限付きStryker dry runでVitest runner初期化とinitial test runは成功。sandbox内ではVitest単体もspawn EPERM。 | runner起因として扱う前にspawn可能環境でfull mutationを段階実行する。 | 不要。 |
| Mutation対象が広すぎる | 中 | Mutation対象は6ファイル286 mutantsで過大ではないが、`attendanceValidation.ts`が205 mutantsで偏っている。 | 初回full mutationは1ファイルずつ段階実行。`attendanceValidation.ts`は最後に単独実行。 | 設定変更は任意。CLI上書きで可能。 |
| Stryker sandbox入力ファイルが広い | 中 | `Found 6 of 410 file(s)`。debug log上、`coverage/`と`test-results/`がinput filesに含まれる。 | `ignorePatterns`で生成物除外を検討。ただし今回は変更しない。 | 設定変更が必要。今回は提案のみ。 |
| `.stryker-tmp`残存による通常Vitest二重実行 | 低から中 | 通常Vitestを`tests/lib tests/api`で実行すると`.stryker-tmp/sandbox-nk5veD/tests/...`も拾った。 | 通常Vitest調査時はCLIで`.stryker-tmp/**`除外、または不要なStryker tempを整理。 | 運用変更。必要に応じて清掃。 |
| `@vitejs/plugin-react`がproject依存にない | 低 | `vitest.config.ts`のみimport。`frontend/package.json`/lockfileに存在せず、`C:\Users\Totsuka20200531\node_modules`から解決された。今回dry runは成功。 | 再現性リスクとして別途依存追加を検討。今回のtimeout主因ではない。 | package変更が必要。今回は変更しない。 |
| `@types/node` peerOptional不一致 | 低 | Vite 8 peerOptionalは`^20.19.0 || >=22.12.0`、現行は20.14.11。runtimeではない。 | 型検査やinstall警告対策として別途更新検討。Mutation timeout主因ではない。 | package変更が必要。今回は変更しない。 |

## 8. 推奨対応

優先順:

1. Stryker dry run / full mutationはspawn可能な権限付き環境で実行する。
2. full mutationへ進む前に、CLI上書きで1ファイルずつ段階実行する。
3. まず`lib/normalWorkTimeSettings.ts`でStryker/Vitest runnerの通しを確認する。
4. 次に`lib/auth.ts`とAPI routeを個別実行する。
5. 最後に`lib/attendanceValidation.ts`を単独実行する。
6. その後、全6ファイルを実行する。
7. Stryker設定の恒久変更を行う段階で、`ignorePatterns`に`coverage/**`, `test-results/**`, `next-dev*.log`相当を追加するか検討する。
8. Nodeは、現在のStryker 10を継続するなら22.18.0以上へ更新推奨。ただし今回の調査では更新は実施しない。

今回の時点で変更しないもの:

- Node.jsバージョン
- Strykerバージョン
- `package.json`
- `package-lock.json`
- `stryker.conf.json`
- アプリケーションコード
- 既存テストコード

## 9. Node更新 vs Stryker変更比較

| 比較項目 | A: Node.jsを22.18以上へ更新して現在のStryker 10を使用 | B: Node.js 22.14を維持してStryker 9系など互換版へ変更 |
|---|---|---|
| 安全性 | 中から高。Babel 8のengine警告を解消できる。Next/Vitest/jsdomの現行範囲にも収まる。Node更新後の回帰確認は必要。 | 中。Stryker 9系はregistry metadata上`node >=20.0.0`でBabel 7系。ただしStryker/Vitest runnerの挙動差とlockfile変更が発生する。 |
| 既存Frontendへの影響 | Node runtime差分の影響確認が必要。Next 14.2.5は`>=18.17.0`なのでengine上は問題なし。Vitest/Vite/jsdomも22.18を許容。 | Stryker関連のみの変更に見えるが、package-lockとStryker挙動が変わる。mutation結果の差分が出る可能性がある。 |
| 作業量 | Node更新、`npm install`、通常テスト、coverage、Stryker dry run/fullの再確認が必要。 | Stryker core/vitest-runnerの版選定、install、config互換確認、dry run/fullの再確認が必要。 |
| 将来性 | 高。現行Stryker 10とBabel 8の要求に合わせるため、今後の依存更新と整合しやすい。 | 中から低。旧版固定は短期回避にはなるが、今後のVitest/Vite/Node更新で再調整が必要。 |
| 推奨度 | 推奨。現在の依存ツリーを維持するならこちら。 | 次点。Node更新が組織都合でできない場合の代替案。 |

推奨バージョン:

- 最低ライン: Node.js 22.18.0以上。
- 推奨: Node.js 22系の22.18.0以上で、既存開発/CI環境と合わせたパッチバージョン。
- Node 24系はBabel 8の`>=24.11.0`には合うが、Next.js 14.2.5や既存運用との回帰確認範囲が広がるため、今回の第一候補にはしない。

## 10. 次に実施すべき作業

Frontend方針確定までBackend Mutation Testingへは進めない。

次の作業案:

1. spawn可能な権限付き環境で、`--dryRunOnly`なしの1ファイルmutationを`lib/normalWorkTimeSettings.ts`から実行する。
2. 1ファイルfull mutationが成功したら、`lib/auth.ts`、API route、`attendanceValidation.ts`の順に拡大する。
3. full mutationの実行時間とtimeout発生有無を記録する。
4. `attendanceValidation.ts`でtimeoutやsurvivedが多い場合、テスト不足観点を整理する。
5. 恒久対応前に、Node 22.18以上へ更新する方針か、Stryker 9系へ下げる方針かを決める。
6. Stryker設定変更を行う場合は、`ignorePatterns`で生成物除外を追加する変更を別タスクとして扱う。
7. `@vitejs/plugin-react`がproject依存に存在しない再現性リスクと、`@types/node` peerOptional不一致は、Mutation timeoutとは別件として依存整理タスクに切り出す。

## 結論

- 最有力原因はsandbox / OS権限によるprocess spawn制約。
- Node 22.14.0はStryker 10本体のengine範囲内だが、Babel 8系依存の正式サポート範囲外。
- Node 22.18以上への更新は、dry run成功のために即時必須ではないが、現在のStryker 10依存ツリーを正式サポート範囲に入れるため推奨。
- 現在のStryker 10は、Node 22.18以上へ上げられる前提では適切。Node 22.14維持が絶対条件ならStryker 9系などの検討余地がある。
- Mutation対象は全体として広すぎないが、`attendanceValidation.ts`にmutantsが集中しているため段階実行が必要。
