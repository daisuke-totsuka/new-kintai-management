# Excelマクロ・勤怠Webアプリ処理比較

## 1. 結論

Excel勤務表マクロと現在の勤怠Webアプリを比較した結果、勤怠入力チェック、勤務区分、祝日・休日判定、深夜勤務、深夜休憩、保存・提出時チェックの主要業務処理はWeb側で実装済みです。

Webでは、Excelのセル入力・VBA・数式・セルロックによる処理を、Backend業務ロジック、DBマスタ、Frontendの選択制御・disabled制御に置き換えています。特に祝日管理、勤務区分マスタ、深夜休憩の複数区間・重複区間処理はWeb側で強化されています。

一方で、E011休日出勤はWeb正式仕様として条件を変更しています。E012はExcelにメッセージ定義がありますが、VBA上の有効な発生処理を確認できず、Webでは廃止です。Excelと同一の印刷レイアウト再現はWebの現行実装対象外です。

## 2. 比較対象

調査対象:

- Excel: `docs/9999_勤務表yyyymm（名前）_xxxxx.xlsm`
- Excel既存解析資料: `docs/attendance_excel_analysis.md`, `docs/attendance_vba_analysis.md`, `docs/attendance_error_codes.md`, `docs/attendance_vba_mapping.md`
- Web Backend: `backend/services/attendance_validation_service.py`, `backend/services/attendance_monthly_service.py`, `backend/services/work_time_calculation_service.py`, `backend/services/midnight_work_service.py`, `backend/services/holiday_service.py`, `backend/repositories/attendance_repository.py`, `backend/api/attendance/attendance.py`
- Web Frontend: `frontend/lib/attendanceValidation.ts`, `frontend/app/attendance/ClientPage.tsx`, `frontend/app/AttendanceSettings/ClientPage.tsx`
- DB: `backend/db/schema/005_attendance.sql`
- Test: `backend/tests/test_attendance.py`, `backend/tests/test_work_time_calculation_service.py`, `frontend/tests/components/attendance/AttendancePage.test.tsx`, `frontend/tests/lib/attendanceValidation.test.ts`

Excel実ファイルで直接確認した事項:

- `エラーメッセージ一覧` には E001-E008、E010-E020 が存在し、E009 は存在しない。
- E012 はメッセージ定義あり。
- `勤務実績（月間）!J7:J37` は `$X$44:$X$56` の入力規則。
- `勤務実績（月間）!X44:X56` は `休出, 有休, 前休, 後休, 特休, 振休, 振予, 欠勤, 遅刻, 早退, 遅延, ｼﾌﾄ, 休業`。
- `勤務実績（月間）` はシート保護あり。C:G、J:Q、A43:G44などは入力用にロック解除されている。
- 実働は H/I 列の数式で始業・終業・休憩から算出。
- 印刷範囲は `勤務実績（月間）!$A$1:$Q$44`。
- `xl/vbaProject.bin` は存在する。VBA本文の行番号付き解析は既存解析資料を併用した。

判定基準:

| 記号 | 意味 |
| --- | --- |
| ○ | 同等 |
| ◎ | Webで強化 |
| △ | 仕様・実現方法が異なる |
| ― | 廃止・対象外 |
| × | 未実装 |
| ？ | 判定不能 |

## 3. Excel → Web処理比較一覧

| No | 機能 | Excel処理 | Web処理 | 判定 | 実装場所 | テスト | 差分・備考 |
| -- | -- | ------- | ----- | -- | ---- | --- | ----- |
| 1 | E001 基本時間未入力 | 通常出勤時間欄の未入力をVBAで検出 | 提出時に通常勤務時間設定がなければE001 | ○ | `AttendanceValidationService.validate_submit` | ○ | Excelは勤務表内通常勤務時間、Webは通常勤務時間設定を正とする |
| 2 | E002 範囲外日付 | 対象月外の日付行に入力があればエラー | UIは対象月日数のみ表示し、Backendでも日付範囲を防御 | ◎ | `validate_save`, `days_for_month` | ○ | Webは通常UIで発生しにくいよう強化 |
| 3 | E003 実働単位 | VBAは5分単位でなければE003、15分単位でなければ警告 | 実働が5分単位でなければE003、15分単位でなければWARNING_15_MINUTES | ○ | `validate_submit` | ○ | Excelメッセージは15分表記だが判定はVBA条件を踏襲 |
| 4 | E004 始業不一致 | 勤務区分別に始業と通常始業、遅刻補正を比較 | 勤務区分別に通常始業、遅刻時間を分単位で比較 | ○ | `_validate_start_equals`, `_validate_late` | ○ | 遅刻早退時間は30分単位 |
| 5 | E005 終業不一致 | 勤務区分別に終業と通常終業、早退補正を比較 | 勤務区分別に通常終業、早退時間、休憩補正を比較 | ○ | `_validate_end_equals`, `_validate_end_not_before`, `_validate_early` | ○ | 早退補正は下記No.21も参照 |
| 6 | E006 作業内容未入力 | 勤務区分別に作業内容必須を判定 | 勤務区分別にBackendで必須判定、Frontendで表示補助 | ○ | `_validate_*`各勤務区分 | ○ | Excelは結合セル、Webは単一項目 |
| 7 | E007 勤務時間未入力 | 始業・終業・休憩など勤務時間必須を判定 | 必須勤務区分で始業・終業・休憩をBackend判定 | ○ | `_validate_required_time_fields` | ○ | 形式チェックは保存時にも実施 |
| 8 | E008 勤務時間入力不可 | 振予・欠勤・休業で始業の「時」セルに入力があればE008。終業・休憩は直接参照しない | 該当勤務区分で `startTime` が非空なら保存時・提出時ともE008 | ○ | `validate_e008`, `_validate_e008`, `collectE008Errors` | ○ | Webの始業は単一 `HH:mm`。分だけの入力状態は表現不可 |
| 9 | E009 休日欠勤 | Excelメッセージ一覧には定義なし。VBAでは欠勤の休日チェックあり | Web標準メッセージで休日欠勤をE009として返す | △ | `_validate_absence` | ○ | Excelシート定義がないためメッセージ由来が異なる |
| 10 | E010 休日区分不整合 | 休日に休日以外の勤務区分を使用するとエラー | 休日に対象外勤務区分を指定するとE010 | ○ | `_validate_*`各勤務区分, `HolidayCalendarService.is_holiday` | ○ | 欠勤はE009を優先 |
| 11 | E011 休日出勤条件 | Excelは休出かつ休日出勤条件、6時間未満をエラー | Web正式仕様は（土曜 OR 日曜 OR 祝日）AND 実働360分以上 | △ | `_validate_holiday_work` | ○ | 仕様変更。未実装ではない |
| 12 | E012 通常出勤時間不一致 | Excelメッセージ定義あり。VBAで有効な発生処理は確認できない | 廃止。E013以降の番号は変更しない | ― | `ERROR_MESSAGES`にE012なし | ○ | 指示通り「Excel: 定義あり / VBA: 有効処理未確認 / Web: 廃止」 |
| 13 | E013 振休6時間未満 | 振休で実働6時間未満ならエラー | 振休で実働360分未満ならE013 | ○ | `_validate_comp_leave` | ○ | 分単位で判定 |
| 14 | E014 振休8時間未満 | 振休で8時間未満なら警告 | 振休で480分未満ならwarningのE014 | ○ | `_validate_comp_leave` | ○ | エラーではなく警告 |
| 15 | E015 休憩不足 | 実働時間別の休憩基準をVBAで判定 | `WorkTimeCalculationService.has_break_shortage`で判定 | ○ | `_validate_break`, `work_time_calculation_service.py` | ○ | 通常休憩、+30、+60基準を分で扱う |
| 16 | E016 遅刻早退未入力 | 遅刻・早退で遅刻早退時間未入力ならエラー | 遅刻・早退で`late_early_minutes`未入力ならE016 | ○ | `_validate_late`, `_validate_early` | ○ | Frontendにも入力補助あり |
| 17 | E017 遅刻早退30分単位 | Excelは0.5時間単位 | Web正式仕様は30分単位。保存時・提出時に検証 | ○ | `_is_thirty_minute_unit`, `collectDetailedFormatErrors` | ○ | 0.5時間=30分として統一 |
| 18 | E018 勤務区分リスト外 | Excel入力規則 `$X$44:$X$56` とVBA Select Case | DB勤務区分マスタの`code`, `display_name`を正とし、Frontend select + Backend validation | ◎ | `work_type_masters`, `list_work_types`, `_is_unknown_work_type` | ○ | マスタ化・無効区分防御あり |
| 19 | E019 祝日表入力年不正 | 年が数値でない、VBA範囲外ならエラー | targetYearを1-3000で検証 | ○ | `_validate_target_year_month`, `list_holiday_settings` | ○ | 保存時にも防御 |
| 20 | E020 祝日表入力月不正 | 月が数値でない、1-12外ならエラー | targetMonthを1-12で検証 | ○ | `_validate_target_year_month` | ○ | Excel内容欄は「入力年」表記だが月不正として扱う |
| 21 | E005早退補正 | 早退時、休憩0または未入力の場合に判定内部で1時間補正 | `_early_break_adjustment`でE005判定内部だけ1時間補正 | ○ | `_validate_early`, `_early_break_adjustment` | ○ | 画面・DBの休憩時間は変更しない |
| 22 | 15分警告 | 5分単位なら正常。ただし15分単位でなければ警告表示 | `WARNING_15_MINUTES`をwarningで返しセル警告表示 | ○ | `validate_submit`, `cellClass` | ○ | E003とは別の警告 |
| 23 | 休日カレンダー | `set_calendar`で土日・祝日・振替休日・休日出勤日を判定 | `HolidayCalendarService.days_for_month`で土曜1、祝日2、日曜3、ユーザー変更4等を返す | ◎ | `holiday_service.py` | ○ | Webは対象月のみ返却しDB連携 |
| 24 | 祝日初期登録 | Excel祝日表・データシートを利用 | 対象年にデータがなければ日本の祝日を初期登録 | ◎ | `_ensure_default_holidays`, `_default_holiday_rows` | ○ | 既存データがある年は自動上書きしない |
| 25 | 祝日編集 | Excelシート上で編集 | 年度設定画面から追加・変更・削除可能 | ◎ | `holiday-settings` API, `AttendanceSettings/ClientPage.tsx` | ○ | ユーザー変更を休日判定に反映 |
| 26 | 休日出勤判定との連携 | 休日フラグと休出区分をVBAで判定 | 休日フラグと`休出`、実働360分以上で判定 | △ | `_validate_holiday_work`, `HolidayCalendarService.is_holiday` | ○ | E011の仕様変更に伴う差分 |
| 27 | 深夜勤務 | 22:00～翌05:00をVBAで計算 | `MidnightWorkService`で22:00～翌05:00の勤務重複を算出 | ○ | `midnight_work_service.py` | ○ | 当日未明も前日22時帯として扱う |
| 28 | 深夜休憩 | 深夜帯と休憩時間帯の重複分を控除 | 深夜帯と休憩区間の重複だけを控除 | ◎ | `calculate_midnight_minutes` | ○ | 総休憩時間を単純控除しない |
| 29 | 複数休憩 | Excelは勤務表上の通常休憩中心。VBA解析上は深夜休憩控除あり | `break_intervals`をJSONで保持し複数休憩を計算 | ◎ | `break_intervals`, `_break_intervals_on_shift` | ○ | Webで複数休憩対応を強化 |
| 30 | 重複休憩 | Excel側の重複休憩入力制御は直接確認できない | 休憩区間をマージして二重控除を防止 | ◎ | `_merge_intervals` | ○ | Webで安全化 |
| 31 | 勤務区分入力 | Excel入力規則とX44:X56リスト | DB勤務区分マスタ + Frontend select + Backend validation | ◎ | `work_type_masters`, `ClientPage.tsx` | ○ | `code`と`display_name`を正とする |
| 32 | セルロック | VBAでLock/Unlock、シート保護 | statusと権限に応じてdisabled制御 | △ | `ClientPage.tsx` | △ | 目的は同じだが方式が異なる |
| 33 | 保存時チェック | Excelはマクロ実行時に一括チェック | Webは保存時に形式・範囲・勤務区分とE008を先行確認 | △ | `save_monthly`, `validate_save`, `validate_e008` | ○ | E008以外の提出用チェックは保存時に一括実行しない |
| 34 | 提出時チェック | Excelは`check_input`でE001-E020相当を確認 | Webは提出時に`validate_submit`でE001-E020相当、集計、深夜、印刷可否を確定 | △ | `submit_monthly`, `validate_submit` | ○ | 実行タイミング設計が異なる |
| 35 | 印刷制御 | `A40`が空の場合のみ月報・合計印刷可 | `printable=true`かつ印刷可能statusの場合に印刷ボタン表示 | △ | `printable`, `ClientPage.tsx` | △ | 制御目的は同等、実現方式は異なる |
| 36 | 印刷レイアウト | Excel専用の印刷範囲・ページ設定あり | Excel同一印刷レイアウトの再現は現行対象外 | ― | `window.print()` | × | 印刷可否制御とは別扱い |

## 4. Excelと同等の処理

- E001, E003-E008, E010, E013-E017, E019, E020 はWebで同等の業務判定を実装済み。
- E004/E005 は勤務区分別の通常始業・通常終業との整合判定をBackendで実装済み。
- E014 はエラーではなく警告として実装済み。
- 15分警告はE003とは別に `WARNING_15_MINUTES` として実装済み。
- 深夜勤務時間帯はExcel/Webともに 22:00～翌05:00。

## 5. Webで強化した処理

- E002はWeb UIで対象月の日数のみ表示し、Backendでも防御する。
- E018はExcel入力規則からDB勤務区分マスタへ移行し、Frontend select と Backend validation の二重防御になっている。
- 祝日は対象年に既存データがない場合のみ初期登録し、ユーザーが画面から追加・変更・削除できる。
- 深夜休憩は `break_intervals` により複数休憩、深夜帯外休憩、部分重複、重複休憩の二重控除防止、実働時間上限、0未満防止に対応している。

## 6. 仕様変更した処理

- E011休日出勤:
  - Excel仕様: 休出区分で休日出勤条件を満たさない、または6時間未満の場合にエラー。
  - Web仕様: （土曜日 OR 日曜日 OR 祝日）AND 実働時間 >= 360分。
  - 差分理由: Web正式仕様として休日判定対象を明確化し、分単位で境界値を管理するため。
- 保存/提出:
  - Excelはマクロ実行時の一括チェック。
  - Webは保存時`validate_save`/`validate_e008`と提出時`validate_submit`に分離。E008の行判定は共通化する。
- セルロック:
  - Excelはセルロック/アンロック。
  - Webはstatusと権限に応じたdisabled制御。
- 印刷制御:
  - ExcelはA40空判定。
  - WebはBackendの`printable`とstatusに応じた印刷ボタン表示。

## 7. 廃止した処理

- E012:
  - Excel: メッセージ定義あり。
  - VBA: `MsgNo:E012` の有効な発生処理を確認できない。
  - Web: 廃止。
  - E013以降の番号は変更しない。
- Excel同一印刷レイアウト:
  - Web現行仕様では再現対象外。

## 8. 現在未実装の処理

現行の勤怠Webアプリの比較対象内で、明確に「× 未実装」と判定した業務チェックはありません。

ただし、以下は対象外または残課題です。

- Excelと同一の印刷レイアウト再現は対象外。
- Excel VBA本文は `.xlsm` 内の `vbaProject.bin` として存在するが、今回の環境では直接ソース展開せず、既存VBA解析資料を併用して判定した。
- Mutation Testing上、深夜勤務関連にはSurvivedが残っている。これは機能未実装ではなくテスト品質上の残課題。

## 9. テスト状況

最新の通常テスト結果は `test-results/summary/test_artifacts.json` を確認した。

| 区分 | 総数 | PASS | FAIL | SKIP |
| --- | ---: | ---: | ---: | ---: |
| Frontend | 100 | 100 | 0 | 0 |
| Backend | 152 | 146 | 0 | 6 |

Coverage:

| 区分 | Statements | Branches | Functions | Lines |
| --- | ---: | ---: | ---: | ---: |
| Frontend | 74.43 | 60.03 | 71.14 | 77.33 |
| Backend | 80.54 | 67.90 | N/A | 77.05 |

テスト対応:

- E001-E020相当は `backend/tests/test_attendance.py::test_validation_service_covers_specified_error_codes` で確認済み。E012は返却しないことを確認済み。
- E005早退補正、E011 359/360/361分境界、遅刻早退30分単位、祝日初期登録・編集、深夜休憩は個別テストあり。
- Frontendは勤務区分select、保存/提出導線、入力形式、印刷ボタン表示など一部テストあり。
- 印刷レイアウトの再現テストはなし。現行対象外。

## 10. Mutation Testing状況

深夜勤務関連の最新SQLite再評価セッション `backend/.cosmic-ray/midnight-work-service.rerun-20260925_145434_after-test-fix.sqlite` を確認した。

| Total | Killed | Survived | Timeout | Incompetent | No Test | Mutation Score |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 421 | 376 | 42 | 0 | 0 | 3 | 89.95% |

補足:

- Mutation結果は機能が未実装という意味ではなく、テスト品質上の残課題。
- 前回基準値（Killed 359 / Survived 59 / No Test 3 / Score 85.89%）から、Killed +17、Survived -17、No Test ±0、Score +4.06pt。
- 残Survived 42件は、公開APIの入力範囲では結果が変わらない `_midnight_intervals` の探索範囲余裕・ゼロ重複区間追加、未使用引数、非負値保証の `max(0, ...)` 置換に集中している。

## 11. 残課題

- 深夜勤務関連のMutation Survived 59件、No Test 3件の追加分析。
- Excel VBA本文はバイナリ内にあり、今回の環境では既存VBA解析資料を併用した。必要ならVBAエクスポート済みソースで再照合する。
- Excel同一印刷レイアウトは現行Web対象外。必要になった場合は別仕様として設計が必要。
- セルロックと印刷制御は目的は同じだが実現方式が異なるため、運用受入観点での確認が必要。
