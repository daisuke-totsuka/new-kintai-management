# Node.js 22.22.0 更新調査

調査日: 2026-09-09

対象:

- Windows x64
- 現在のNode.js直接インストール先: `C:\Program Files\nodejs`
- Frontend Mutation Testing準備

今回は調査のみ。Node.js、npm、Node管理ツール、`package.json`、`package-lock.json`、アプリケーションコード、テストコード、Stryker設定は変更していない。

## 1. 現在のNode環境

実行結果:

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

`Get-Command node,npm,npx -ErrorAction SilentlyContinue | Format-List Name,Source,Version` の結果:

```text
node.exe: C:\Program Files\nodejs\node.exe, Version 22.14.0.0
npm.ps1 : C:\Program Files\nodejs\npm.ps1
npx.ps1 : C:\Program Files\nodejs\npx.ps1
```

追加確認:

```powershell
Get-Command npm -All
# C:\Program Files\nodejs\npm.ps1
# C:\Program Files\nodejs\npm.cmd
# C:\Program Files\nodejs\npm
# C:\Users\Totsuka20200531\AppData\Roaming\npm\npm.ps1
# C:\Users\Totsuka20200531\AppData\Roaming\npm\npm.cmd
# C:\Users\Totsuka20200531\AppData\Roaming\npm\npm

Get-Command node -All
# C:\Program Files\nodejs\node.exe のみ

node -p "process.execPath + '\n' + process.version + '\n' + process.arch + '\n' + process.platform"
# C:\Program Files\nodejs\node.exe
# v22.14.0
# x64
# win32
```

PATH上のNode/npm関連順序:

```text
11 C:\Program Files\nodejs\
19 C:\Users\Totsuka20200531\AppData\Local\Microsoft\WindowsApps
20 C:\Users\Totsuka20200531\AppData\Roaming\npm
```

Node管理ツール:

```powershell
where.exe nvm
where.exe fnm
where.exe volta
where.exe nvs
# いずれも未検出
```

MSI直接インストールの可能性:

```text
Registry:
DisplayName     : Node.js
DisplayVersion  : 22.14.0
Publisher       : Node.js Foundation
InstallDate     : 20250301
UninstallString : MsiExec.exe /I{EA4A8E4A-F5BF-454F-B107-666BE3F30608}
```

判断:

- `node.exe` はPATH上に1つだけで、`C:\Program Files\nodejs\node.exe`。
- Node.jsはRegistry上でMSI製品として認識されており、直接MSIまたはMSIを使うwinget経由で入った可能性が高い。
- npmはPATH上に2系統ある。
- `C:\Program Files\nodejs\node_modules\npm\package.json` は `10.9.2`。
- `C:\Users\Totsuka20200531\AppData\Roaming\npm\node_modules\npm\package.json` は `11.2.0`。
- 現在の `npm -v` は `11.2.0`。`C:\Program Files\nodejs\npm.ps1` が `npm prefix -g` 配下のnpm CLIを優先するため、ユーザーglobal npmが使われている。

現在のglobal npm prefix:

```text
npm prefix -g: C:\Users\Totsuka20200531\AppData\Roaming\npm
npm root -g  : C:\Users\Totsuka20200531\AppData\Roaming\npm\node_modules
```

global packages:

```text
npm@11.2.0
pnpm@10.5.2
tailwindcss@4.0.17
vercel@48.1.6
```

補足:

- `npm cache verify` は調査中にEPERMで失敗した。
- 失敗箇所は `C:\Users\Totsuka20200531\AppData\Local\npm-cache` 配下。
- Node更新判断には使っていない。将来、キャッシュ確認が必要な場合はNode/npmプロセスを閉じてから再確認する。

## 2. winget調査

winget source:

```text
msstore     https://storeedgefd.dsx.mp.microsoft.com/v9.0
winget      https://cdn.winget.microsoft.com/cache
winget-font https://cdn.winget.microsoft.com/fonts
```

現在のインストール認識:

```powershell
winget list --id OpenJS.NodeJS --accept-source-agreements
winget list --id OpenJS.NodeJS.22 --accept-source-agreements
```

結果:

```text
名前    ID               バージョン 利用可能 ソース
Node.js OpenJS.NodeJS.22 22.14.0    22.23.2  winget
```

### OpenJS.NodeJS

```powershell
winget show --id OpenJS.NodeJS --versions --accept-source-agreements
```

確認できたversion一覧は `26.7.0` から `24.0.0` までで、`22.22.0` は表示されなかった。

```powershell
winget show --id OpenJS.NodeJS --version 22.22.0 --accept-source-agreements
# 一致するバージョンが見つかりません: 22.22.0
```

判断: `OpenJS.NodeJS` では `22.22.0` を指定できない。

### OpenJS.NodeJS.LTS

```powershell
winget show --id OpenJS.NodeJS.LTS --versions --accept-source-agreements
```

確認できたversion一覧は `24.19.0` から `24.11.0` までで、`22.22.0` は表示されなかった。

```powershell
winget show --id OpenJS.NodeJS.LTS --version 22.22.0 --accept-source-agreements
# 一致するバージョンが見つかりません: 22.22.0
```

判断: `OpenJS.NodeJS.LTS` では `22.22.0` を指定できない。現在のLTS IDはNode 24系を指す。

### OpenJS.NodeJS.22

```powershell
winget show --id OpenJS.NodeJS.22 --versions --accept-source-agreements
```

確認できたversion一覧:

```text
22.23.2
22.23.1
22.23.0
22.22.3
22.22.2
22.22.1
22.22.0
22.21.1
22.21.0
22.20.0
22.19.0
22.18.0
22.17.1
22.17.0
22.16.0
22.15.1
22.15.0
22.14.0
22.13.1
22.13.0
22.12.0
22.11.0
22.10.0
22.9.0
22.8.0
22.7.0
22.6.0
22.5.1
22.5.0
22.4.1
22.4.0
22.3.0
22.2.0
22.1.0
22.0.0
```

```powershell
winget show --id OpenJS.NodeJS.22 --version 22.22.0 --accept-source-agreements
```

結果:

```text
Package ID        : OpenJS.NodeJS.22
Version           : 22.22.0
Publisher         : Node.js Foundation
Release notes URL : https://github.com/nodejs/node/releases/tag/v22.22.0
Installer type    : wix
Installer URL     : https://nodejs.org/dist/v22.22.0/node-v22.22.0-x64.msi
Installer SHA256  : b10f88c6ded24ca487839b3eccb8870a08d7f9fc2b9bb3b463fc72a3a40bcdb1
Release date      : 2026-01-12
Offline support   : true
```

判断:

- wingetでNode.js `22.22.0` は導入可能。
- ただしIDは `OpenJS.NodeJS.22` を使う必要がある。
- `OpenJS.NodeJS` や `OpenJS.NodeJS.LTS` を使うとNode 24系または26系を選ぶリスクがある。

非対話実行の候補:

```powershell
winget install --id OpenJS.NodeJS.22 --version 22.22.0 --source winget --exact --silent --accept-source-agreements --accept-package-agreements --disable-interactivity
```

注意:

- 上記は将来更新時の候補であり、今回は実行していない。
- Microsoftのwinget docsでは、`--version` で exact version 指定、`--silent` でUI抑制、`--accept-package-agreements` / `--accept-source-agreements` で同意プロンプト抑制、`--disable-interactivity` で対話抑制が可能と説明されている。
- インストール先が `C:\Program Files\nodejs` のmachine scope相当になるため、UACまたは管理者権限が必要になる可能性が高い。

参考:

- [winget install command](https://learn.microsoft.com/en-us/windows/package-manager/winget/install)
- [Use WinGet to install and manage applications](https://learn.microsoft.com/en-us/windows/package-manager/winget/)

## 3. 公式MSI調査

Node.js公式サイトのv22.22.0 archiveにWindows x64 MSIが存在する。

- Archive: <https://nodejs.org/en/download/archive/v22.22.0>
- Release blog: <https://nodejs.org/en/blog/release/v22.22.0>
- Windows x64 MSI: <https://nodejs.org/dist/v22.22.0/node-v22.22.0-x64.msi>
- SHA256: `b10f88c6ded24ca487839b3eccb8870a08d7f9fc2b9bb3b463fc72a3a40bcdb1`
- Node.js v22.22.0 bundled npm: `10.9.4`
- Release: `2026-01-13, Version 22.22.0 'Jod' (LTS)`

確認結果:

| 項目 | 判断 |
|---|---|
| 公式MSIの存在 | あり |
| x64 Windows対応 | あり |
| 現在環境とのCPU一致 | `process.arch` は `x64` のため一致 |
| 既存Node 22.14.0への上書き更新 | 同じNode.js MSI系列のため更新インストールが想定される。現在の22.14.0もMSIとしてRegistryに登録されている |
| npm更新 | MSI同梱npmは22.14.0の `10.9.2` から22.22.0の `10.9.4` へ変わる想定。ただし現在はユーザーglobal npm `11.2.0` が優先されているため、`npm -v` が変わらない可能性がある |
| PATH | 既存PATHに `C:\Program Files\nodejs\` があり、同じ場所への更新なら維持される見込み。反映には新しいPowerShellを開く |
| 再起動 | 通常はOS再起動不要。Node/Next/Vitest/Stryker等の実行中プロセスは終了してから実施する。PATH反映には新規ターミナルが必要 |
| package-lock直接影響 | MSI実行だけでは `frontend/package-lock.json` は変更されない |
| global npm packages | ユーザーglobal prefix配下の `npm`, `pnpm`, `tailwindcss`, `vercel` は残る見込み。native addonを含むglobal packageがある場合は再確認が必要 |

直接MSIの将来手順候補:

1. Node.js/Next/Vitest/Stryker関連プロセスを終了する。
2. `git status --short` と `git diff -- frontend/package.json frontend/package-lock.json` を保存して、既存差分を把握する。
3. 公式Archiveから `node-v22.22.0-x64.msi` を取得する。
4. SHA256を確認する。
5. MSIを実行し、既定設定のまま更新する。
6. 新しいPowerShellを開いて `node -v`, `npm -v`, `where.exe node`, `where.exe npm` を確認する。

## 4. Node管理ツール比較

| 方法 | 安全性 | 導入作業 | 既存環境への影響 | Node切替 | CIとの整合 | 初心者向け |
|---|---|---|---|---|---|---|
| nvm-windows | 中。Windows向けでNode複数管理に強いが、既存Node/npmを残したままだと競合しやすい | 中から大。既存Node削除、PATH確認、nvm設定が必要 | 大。`C:\Program Files\nodejs` 直下の既存Nodeを削除する移行が推奨される | 強い。v2のshim modeは自動切替にも対応 | `.nvmrc` / `.node-version` と合わせやすい | 中。概念とPATH理解が必要 |
| fnm | 中から高。軽量で高速。shell設定が正しければ扱いやすい | 中。winget導入後にPowerShell profile設定が必要 | 中。既存NodeとPATH競合する可能性がある | 強い。`.node-version` / `.nvmrc` / `engines.node` を参照可能 | `.node-version` と相性がよい | 中。shell初期化の理解が必要 |
| volta | 中から高。global tool pinningが強く、プロジェクト固定に向く | 中。wingetまたはMSI導入、PATH変更が必要 | 中から大。`node`, `npm`, `npx`, `yarn` shimがPATHに入る | 強い。`volta pin` は `package.json` に固定を書く | `package.json` の `volta` 固定で整合しやすい | 高。ただし既存global npmとの関係整理が必要 |
| 直接インストール継続 | 高。現状方式を維持するため変更範囲が最小 | 小。MSI更新のみ | 小。`C:\Program Files\nodejs` の置換中心 | 弱い。複数バージョン切替には向かない | `.node-version` / `engines` がないとCI/Renderとずれやすい | 高 |

判断:

- 今回はNode管理方式を変えない方が安全。
- 直接MSI方式のままNode 22.22.0へ更新するのが、既存環境への影響が最小。
- 今後Nodeバージョン変更が頻発する場合は、別タスクでNode管理ツール導入を検討する。
- 導入するなら、既存Nodeをどう扱うか、PATH順序、global npm packages、Render/CIの固定方法を先に決める必要がある。

参考:

- [nvm-windows docs](https://docs.nvm-windows.com/)
- [nvm-windows permissions](https://docs.nvm-windows.com/permissions/)
- [nvm-windows operating modes](https://docs.nvm-windows.com/features/modes/)
- [fnm install guide](https://www.fnmnode.com/guide/install)
- [fnm use command](https://www.fnmnode.com/commands/use)
- [Volta getting started](https://docs.volta.sh/guide/getting-started)
- [Volta understanding](https://docs.volta.sh/guide/understanding)
- [Microsoft Node.js on Windows guidance](https://github.com/MicrosoftDocs/windows-dev-docs/blob/docs/hub/dev-environment/javascript/nodejs-on-windows.md)

## 5. Frontend互換性

Frontendの現在の主要依存:

```text
next@14.2.5
react@18.3.1
react-dom@18.3.1
vitest@4.1.8
@vitest/coverage-v8@4.1.8
jsdom@29.1.1
@stryker-mutator/core@10.0.0
@stryker-mutator/vitest-runner@10.0.0
typescript@5.5.4
```

`npm ls vite @babel/core @babel/parser --all --depth=4` では以下を確認した。

```text
vitest@4.1.8 -> vite@8.0.16
@stryker-mutator/core@10.0.0 -> @stryker-mutator/instrumenter@10.0.0 -> @babel/core@8.0.1
```

`frontend/package-lock.json` の `engines` 確認:

| 対象 | 現在version | engines / 条件 | Node 22.22.0判定 | コメント |
|---|---:|---|---|---|
| Next.js | 14.2.5 | `node >=18.17.0` | 問題なし | Node 22.22.0は条件内 |
| React | 18.3.1 | `node >=0.10.0` | 問題なし | Runtime依存リスクは低い |
| React DOM | 18.3.1 | peer `react ^18.3.1` | 問題なし | Node制約なし |
| Vitest | 4.1.8 | `node ^20.0.0 || ^22.0.0 || >=24.0.0` | 問題なし | Node 22系対応 |
| Vite | 8.0.16 | `node ^20.19.0 || >=22.12.0` | 問題なし | Node 22.22.0は条件内 |
| jsdom | 29.1.1 | `node ^20.19.0 || ^22.13.0 || >=24.0.0` | 問題なし | Node 22.22.0は条件内 |
| @vitest/coverage-v8 | 4.1.8 | peer `vitest 4.1.8` | 低リスク | V8 coverageのためbuild/test/coverage確認は必須 |
| @stryker-mutator/core | 10.0.0 | `node >=22.0.0` | 問題なし | Stryker本体条件は満たす |
| @stryker-mutator/vitest-runner | 10.0.0 | `node >=22.0.0`, peer `vitest >=2.0.0` | 問題なし | dry run確認は必須 |
| Babel 8 (`@babel/core`) | 8.0.1 | `node ^22.18.0 || >=24.11.0` | 問題なし | 現在の22.14.0では不整合。22.22.0更新の主な理由 |
| TypeScript | 5.5.4 | `node >=14.17` | 問題なし | Node 22.22.0は条件内 |
| npm | 現在実行は11.2.0、Node 22.22.0同梱は10.9.4 | npm CLI差分あり | 要確認 | 更新後に実際に使われるnpmを確認する |

総合判断:

- Node 22.22.0はFrontend Mutation Testingに必要な依存条件を満たす。
- 特にBabel 8系が `node ^22.18.0 || >=24.11.0` を要求しており、現在のNode 22.14.0は不足している。
- 重大な互換性リスクは見つからない。
- npm CLIが `10.9.4` と `11.2.0` のどちらで動くかは更新後に確認が必要。

## 6. package-lock影響

参考:

- [npm package-lock.json docs](https://docs.npmjs.com/cli/v11/configuring-npm/package-lock-json/)
- [npm install docs](https://docs.npmjs.com/cli/v11/commands/npm-install/)
- [npm ci docs](https://docs.npmjs.com/cli/v11/commands/npm-ci/)

判断:

- Node.js MSI更新だけでは `frontend/package-lock.json` は変更されない。
- npm versionが変わっただけでも、npm install系コマンドを実行しなければlockfileは変更されない。
- `npm install` を実行すると、`package.json` と `package-lock.json` の整合、semver range、metadata、optional dependencies、lockfile formatにより差分が出る可能性がある。
- `npm ci` は既存 `package-lock.json` を前提にしたfrozen installで、npm docs上は `package.json` とpackage-lockを書き換えない。
- 現在の `frontend/package-lock.json` は `lockfileVersion: 3`。

差分が出た場合の確認観点:

- `frontend/package.json` の依存範囲が変わっていないか。
- `frontend/package-lock.json` のpackage versionが変わっていないか。
- `resolved` / `integrity` のみの差分か、依存tree差分か。
- `engines.node` のmetadata差分か。
- OS/CPU別optional package、特に `@next/swc-*`, `esbuild`, Vite/Vitest関連が変わっていないか。
- npm 10系とnpm 11系の差分か。
- 差分がNode更新に必要なものか、偶発的な依存更新か。

重要:

- 現在の作業ツリーでは `frontend/package.json` と `frontend/package-lock.json` がすでに変更済みとして表示されている。
- 将来Node更新を行う前に、既存差分を保存またはレビューし、Node更新後の差分と混ざらないようにする。

## 7. Render影響

ローカル調査:

```powershell
rg -n '"engines"|node-version|\.nvmrc|render|Dockerfile|NODE_VERSION|buildCommand|startCommand|runtime' -S -g '!node_modules' -g '!*.log' -g '!*.tsbuildinfo'
# 該当なし

Get-ChildItem -Force -Recurse -File -Include .node-version,.nvmrc,render.yaml,render.yml,Dockerfile,dockerfile
# 該当なし
```

確認結果:

- ルート `package.json` に `engines` はない。
- `frontend/package.json` に `engines` はない。
- `.node-version` はない。
- `.nvmrc` はない。
- `render.yaml` / `render.yml` はない。
- `Dockerfile` はない。
- ローカルリポジトリ上ではRenderのNode version固定設定は見つからない。

Render公式docsの要点:

- Renderの現在のデフォルトNode.js versionは `24.14.1`。
- Node version指定の優先順位は、Render Dashboardの `NODE_VERSION`、`.node-version`、`.nvmrc`、`package.json engines.node`。
- 未指定の場合、サービス作成日に応じたdefault versionが使われる。
- 2026-01-14から2026-04-21に作成されたサービスのdefaultは `22.22.0`。
- 2026-04-21以降に作成されたサービスのdefaultは `24.14.1`。
- 既存サービスは破壊的変更を避けるため、作成時のdefaultを維持する。

参考:

- [Render: Setting Your Node.js Version](https://render.com/docs/node-version)
- [Render changelog: Default Node.js version updated to 22.22.0](https://render.com/changelog/default-node-js-version-updated-to-22-22-0)

判断:

- ローカルだけNode 22.22.0にしても、Renderが同じNodeを使う保証はない。
- Render Dashboard側に `NODE_VERSION=22.22.0` が設定されている可能性は、ローカルファイルだけでは確認できない。
- 将来、Renderとの整合を固定するなら `.node-version` に `22.22.0` を追加するのが明確。ただし今回は設定変更禁止のため実施しない。

## 8. 推奨更新方法

候補比較:

| 候補 | 安全性 | 作業量 | 元に戻しやすさ | 初心者向け | 将来性 | Strykerとの相性 |
|---|---|---|---|---|---|---|
| A. wingetでNode 22.22.0へ更新 | 高。ただし `OpenJS.NodeJS.22` と `--version 22.22.0` の厳守が必要 | 小 | 中。wingetまたは旧MSIで戻す | 中 | 中 | 良い |
| B. Node公式MSIでNode 22.22.0へ更新 | 高。現在の直接MSI方式を維持できる | 小から中 | 中。旧MSI再インストールで戻せる | 高 | 低から中 | 良い |
| C. nvm-windows等を導入して切替 | 中。長期的には便利だが移行時のPATH/npm競合が大きい | 大 | 中。移行前の状態整理が必要 | 低から中 | 高 | 良い |
| D. Node 22.14.0維持 | 短期は高、Mutation観点では低 | なし | 高 | 高 | 低 | 悪い。Babel 8のengine条件を満たさない |

今回の推奨:

**B. Node公式MSIでNode 22.22.0へ更新**。

理由:

- 現在の環境は `C:\Program Files\nodejs` へのMSI直接インストール。
- Node管理方式を変えないため、PATHやglobal npm packageへの影響が最小。
- `OpenJS.NodeJS` / `OpenJS.NodeJS.LTS` のID混同によるNode 24/26導入ミスを避けやすい。
- Node 22.22.0 x64 MSIが公式Archiveに存在し、SHA256も確認できる。
- Stryker 10 / Babel 8のengine条件を満たせる。

wingetを使う場合の安全条件:

- `OpenJS.NodeJS` ではなく、必ず `OpenJS.NodeJS.22` を使う。
- 必ず `--version 22.22.0` と `--source winget --exact` を付ける。
- 実行前に `winget show --id OpenJS.NodeJS.22 --version 22.22.0 --accept-source-agreements` でURL/SHAを再確認する。

## 9. Node更新後チェックリスト

更新直後に新しいPowerShellで確認する。

### 基本確認

```powershell
node -v
npm -v
where.exe node
where.exe npm
Get-Command node,npm,npx -ErrorAction SilentlyContinue | Format-List Name,Source,Version
node "C:\Program Files\nodejs\node_modules\npm\bin\npm-cli.js" -v
```

期待:

- `node -v` は `v22.22.0`。
- `where.exe node` は `C:\Program Files\nodejs\node.exe` のみ。
- `npm -v` は `10.9.4` または現在のユーザーglobal npm `11.2.0` の可能性がある。どちらが実行されているかをパスと合わせて確認する。

### dependency install確認

lockfileを変えない確認を優先する。

```powershell
npm --prefix frontend ci
```

`npm ci` は `node_modules` を再作成するため、実行前に時間とネットワークを確保する。

軽い事前確認だけなら:

```powershell
npm --prefix frontend install --dry-run
```

### npm warning確認

```powershell
npm --prefix frontend ls --depth=0
```

確認観点:

- `EBADENGINE` が出ないこと。
- 特に `@babel/core@8.0.1` の `node ^22.18.0 || >=24.11.0` 警告が解消していること。
- peer dependency warningが新規に出ていないこと。

### package-lock差分確認

```powershell
git diff -- frontend/package.json frontend/package-lock.json
git status --short
```

期待:

- Node更新だけでは新規差分なし。
- `npm ci` 後も `package.json` / `package-lock.json` は変わらない。

### Frontend build

```powershell
npm --prefix frontend run build
```

### Frontend通常テスト

```powershell
npm --prefix frontend run test -- --run --no-file-parallelism --maxWorkers=1 --maxConcurrency=1
```

### Frontend Coverage

```powershell
npm --prefix frontend run test:coverage
```

### Next.js dev起動

```powershell
npm --prefix frontend run dev -- -p 3001
```

確認後、`Ctrl+C` で停止する。

### Stryker dry run

Stryker 10のhelpで `--dryRunOnly` が存在することを確認済み。

```powershell
npm --prefix frontend run test:mutation -- --dryRunOnly
```

### 1ファイルMutation Testing

例:

```powershell
npm --prefix frontend run test:mutation -- --mutate "lib/attendanceValidation.ts" --testFiles "tests/lib/attendanceValidation.test.ts" --concurrency 1
```

対象ファイルは、実際の次タスクで仕様・テスト観点を確認してから決める。

## 10. ロールバック手順

Node 22.22.0更新後に問題が出た場合の戻し方:

1. Node/Next/Vitest/Stryker関連プロセスをすべて終了する。
2. 新しいPowerShellで現在状態を記録する。

```powershell
node -v
npm -v
where.exe node
where.exe npm
git status --short
git diff -- frontend/package.json frontend/package-lock.json
```

3. Windowsの「アプリと機能」またはwingetでNode.jsをアンインストールする。

```powershell
winget uninstall --id OpenJS.NodeJS.22 --source winget
```

4. Node.js 22.14.0公式MSIを再インストールする。

```text
https://nodejs.org/dist/v22.14.0/node-v22.14.0-x64.msi
```

5. 新しいPowerShellで確認する。

```powershell
node -v
npm -v
where.exe node
where.exe npm
```

6. Frontend依存を再作成する必要がある場合は、lockfileを固定して再作成する。

```powershell
npm --prefix frontend ci
```

package-lockへの影響:

- Node 22.22.0への更新だけでlockfileが変わっていなければ、ロールバックでもlockfile対応は不要。
- `npm install` により `frontend/package-lock.json` に差分が出ていた場合は、差分内容を確認してから戻す。
- `npm ci` を使った場合、`package.json` / `package-lock.json` は書き換えないため、通常はlockfile rollback不要。

node_modulesへの影響:

- Node 22.14.0へ戻した後、native binaryやoptional packageの不整合が疑われる場合は `frontend/node_modules` を再作成する。
- 直接削除ではなく、通常は `npm --prefix frontend ci` で再作成する。

npm cacheへの影響:

- Nodeの更新/ロールバックだけでnpm cache削除は不要。
- cache破損やEPERMが出る場合のみ、Node/npmを使うプロセスを終了して `npm cache verify` を再実行する。
- `npm cache clean --force` は最終手段。package-lockは直接変わらないが、次回installで再ダウンロードが発生する。

npm version注意:

- 現在はユーザーglobal npm `11.2.0` が優先されている。
- Node 22.14.0へ戻しても、global npmを残す限り `npm -v` は `11.2.0` のままになる可能性がある。
- 「Node同梱npmへ戻す」ことまで必要な場合は、global npmの扱いを別途決める必要がある。

## 11. 次に実施すべき作業

今回の次タスク候補:

1. Node 22.22.0への更新方法を確定する。
2. 更新直前に `git status --short` と `git diff -- frontend/package.json frontend/package-lock.json` を確認する。
3. Node公式MSIでNode 22.22.0へ更新する。
4. 新しいPowerShellで `node -v`, `npm -v`, `where.exe node`, `where.exe npm` を確認する。
5. `npm --prefix frontend ci` または最小確認として `npm --prefix frontend install --dry-run` を実行し、npm warningsを確認する。
6. `git diff -- frontend/package.json frontend/package-lock.json` でlockfile差分を確認する。
7. `npm --prefix frontend run build` を実行する。
8. `npm --prefix frontend run test -- --run --no-file-parallelism --maxWorkers=1 --maxConcurrency=1` を実行する。
9. `npm --prefix frontend run test:coverage` を実行する。
10. `npm --prefix frontend run dev -- -p 3001` でNext.js dev起動を確認する。
11. `npm --prefix frontend run test:mutation -- --dryRunOnly` を実行する。
12. 仕様・テスト観点を確認したうえで、1ファイルMutation Testingを実行する。

Backend Mutation Testingへはまだ進まない。

Frontend側で以下が完了してから別タスクにする。

- Node更新方針確定
- Node更新
- Frontend build成功
- 通常テスト成功
- Coverage成功
- Stryker dry run成功
- 1ファイルMutation成功
