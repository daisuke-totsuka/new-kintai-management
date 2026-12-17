import { readFileSync } from "node:fs";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import AttendancePage from "@/app/attendance/ClientPage";
import { AUTH, cases, checkDialogCount, checkTargetLinks, click, dialog, editRows, errorAt, fieldFor, MONTHLY, response,
  waitForRow, WORK_FIELDS, WORK_TYPES, type Case, type RequestRecord, type Row } from "./attendanceExcelHarness";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-10-15T12:00:00+09:00"));
  vi.stubEnv("NEXT_PUBLIC_API_URL", "http://attendance.test");
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

const empty = { startTime: "", endTime: "", breakMinutes: "", workTypeCode: "", workDescription: "", lateEarlyMinutes: "" };
const summary = { totalWorkDays: 0, normalWorkDays: 0, holidayWorkDays: 0, absenceDays: 0, paidLeaveDays: 0,
  totalActualWorkMinutes: 0, lateEarlyMinutes: 0, midnightMinutes: 0 };
const legacy = { code: "E003", severity: "error", field: "actualWorkMinutes", attendanceDay: 1,
  message: "旧E003の検証メッセージ" };
const displayedCodeMessages: Record<string, string> = {
  E007: "必須です。", E006: "必須です。", E015: "基準の休憩時間に達していません。",
  E014: "勤務時間が8時間未満です。", E017: "基準の休憩時間に達していません。",
};
const performsSubmit = (c: Case) => ["matrix_submit", "empty_q_submit", "partial_e008_submit"].includes(c.mode);

function frontendApi(c: Case, log: RequestRecord[]) {
  const wanted = new Map(c.rows.map(row => [row.attendanceDay, row]));
  // Use the whole calendar when the Excel fixture requires every day to be empty.
  const days = c.title.endsWith("WSV-FE-S-002") || c.mode === "remaining_work_types_reopen"
    ? Array.from({ length: 31 }, (_, i) => i + 1)
    : [...new Set([...wanted.keys(), 2])];
  let rows = days.map(day => {
    const input = wanted.get(day);
    const start = ["legacy_read", "warning_presentation"].includes(c.mode) && input ? input :
      input && WORK_FIELDS.every(field => !input[field]) && !c.title.endsWith("WSV-FE-S-002")
      ? { ...empty, workDescription: "既存入力" } : empty;
    return { ...start, attendanceDay: day, dayOfWeek: "", holidayFlag: input?.holidayFlag ?? 0,
      weekHolidayFlag: input?.weekHolidayFlag ?? false,
      actualWorkMinutes: input?.actualWorkMinutes ?? null, midnightMinutes: c.mode === "remaining_midnight_display" ? null : 0, warningFlag: false };
  });
  const normalWorkTime = (c.settings ?? [{ effective_from_day: 1, effective_to_day: 31,
    start_time: "09:00", end_time: "18:00", break_minutes: 60 }]).map(({ effective_from_day, effective_to_day,
    start_time, end_time, break_minutes }) => ({ effectiveFromDay: effective_from_day, effectiveToDay: effective_to_day,
    startTime: start_time ?? "", endTime: end_time ?? "", breakMinutes: break_minutes }));
  let status = c.mode === "remaining_work_types_reopen" ? "validated" : "draft";
  let version = 0;
  const validationResults = c.targets.map(([code, severity, field, attendanceDay]) => ({
    code, severity, field, attendanceDay,
    message: ["display_codes", "warning_presentation"].includes(c.mode)
      ? displayedCodeMessages[code] : "受信した勤務実績の判定 " + code,
  }));
  const monthly = () => ({
    success: true, header: { id: "h1", userId: "0000000001", employeeNo: "U001", employeeName: "検証用",
      targetYear: c.year, targetMonth: c.month, status, completionLabel: status !== "draft" ? c.completionLabel ?? null : null,
      printable: false, updatedAt: "version-" + version },
    rows, normalWorkTime, summary: { ...summary, totalActualWorkMinutes: c.completionTotalMinutes ?? 0 }, validationResults: [],
  });

  return async (input: string | URL, init?: RequestInit) => {
    const url = new URL(String(input));
    if (url.pathname.endsWith("/auth/me")) return response(AUTH);
    if (url.pathname.endsWith("/work-types")) return response({ success: true,
      workTypes: WORK_TYPES.map(code => ({ code, displayName: code })) });
    if (url.pathname === MONTHLY && init?.method !== "POST") {
      expect(url.searchParams.get("targetYear")).toBe(String(c.year));
      expect(url.searchParams.get("targetMonth")).toBe(String(c.month));
      const initial = monthly();
      const result = c.mode === "legacy_read" ? { ...initial, validationResults: [legacy] } : initial;
      if (c.mode === "legacy_read") log.push({ path: url.pathname, method: "GET", status: 200, response: result });
      return response(result);
    }
    const body = JSON.parse(String(init?.body));
    let http: number, result: any;
    if (url.pathname === MONTHLY) {
      const corrected = c.mode === "recheck_end" && body.changedRows[0]?.endTime === "18:00";
      const warningsAtSave = performsSubmit(c) || corrected ? [] : validationResults;
      if (warningsAtSave.length && body.confirmBusinessErrors !== true) {
        http = 409;
        result = { success: false, confirmationRequired: true, validationResults: warningsAtSave };
      } else {
        version += 1;
        rows = rows.map(row => ({ ...row, ...body.changedRows.find((changed: Row) => changed.attendanceDay === row.attendanceDay) }));
        http = 200;
        result = { ...monthly(), validationResults: warningsAtSave };
      }
    } else if (url.pathname === MONTHLY + "/unlock" && c.mode === "remaining_work_types_reopen") {
      expect(body.baseUpdatedAt).toBe("version-0");
      status = "draft";
      version += 1;
      http = 200;
      result = monthly();
    } else if (url.pathname === MONTHLY + "/submit") {
      const hasError = validationResults.some(r => r.severity === "error");
      if (c.mode === "warning_presentation" && body.confirmWarnings !== true) {
        http = 409;
        result = { success: false, submissionConfirmationRequired: true, validationResults };
      } else {
        if (!hasError) status = "submitted";
        if (c.mode === "remaining_midnight_display") {
          rows = rows.map(row => ({ ...row, midnightMinutes: wanted.get(row.attendanceDay)?.midnightMinutes ?? null }));
        }
        http = hasError ? 400 : 200;
        result = { ...monthly(), success: !hasError, validationResults };
      }
    } else {
      throw new Error("Unexpected attendance API " + url.pathname);
    }
    log.push({ path: url.pathname, method: init?.method ?? "GET", body, status: http, response: result });
    return response(result, http);
  };
}

function verifyInput(c: Case, req: RequestRecord) {
  expect(req.body.targetYear).toBe(c.year);
  expect(req.body.targetMonth).toBe(c.month);
  expect(req.body.changedRows).toHaveLength(c.rows.length);
  for (const row of c.rows) {
    const actual = req.body.changedRows.find((sent: Row) => sent.attendanceDay === row.attendanceDay);
    expect(actual).toBeDefined();
    for (const field of WORK_FIELDS) {
      expect(String(actual[field] ?? "")).toBe(row[field]);
    }
    if (c.mode.startsWith("empty_q_")) expect(actual.lateEarlyMinutes).toBe("");
  }
}

it.each(cases.filter(c => c.layer === "FE").map(c => [c.title, c] as const))("%s", async (_title, c) => {
  const traces: RequestRecord[] = [];
  vi.stubGlobal("fetch", frontendApi(c, traces));
  render(<AttendancePage />);
  if (c.mode === "remaining_midnight_display") {
    await screen.findByText("状態: draft");
    const day = () => within(fieldFor(c, 1, "startTime").closest("tr") as HTMLElement);
    expect(day().queryByRole("img", { name: "深夜勤務あり" })).toBeNull();
    click("提出");
    await screen.findByText("状態: submitted / 完了*");
    expect(day().getByRole("img", { name: "深夜勤務あり" }).textContent).toBe("○");
    expect(day().getByText("6:00")).toBeTruthy();
    expect(traces.map(r => [r.path, r.status])).toEqual([[MONTHLY + "/submit", 200]]);
    return;
  }
  if (c.mode === "remaining_work_types_reopen") {
    await screen.findByText("状態: validated");
    const select = fieldFor(c, 1, "workTypeCode") as HTMLSelectElement;
    expect(select.disabled).toBe(true);
    click("編集再開");
    await screen.findByText("編集再開しました。");
    const selects = screen.getAllByRole("combobox", { name: /勤務区分$/ }) as HTMLSelectElement[];
    expect(selects).toHaveLength(31);
    for (const select of selects) {
      expect(select.disabled).toBe(false);
      expect(Array.from(select.options, option => option.value)).toEqual(["", ...WORK_TYPES]);
    }
    fireEvent.change(selects[0], { target: { value: WORK_TYPES[12] } });
    expect(selects[0].value).toBe(WORK_TYPES[12]);
    expect(traces.map(r => [r.path, r.status])).toEqual([[MONTHLY + "/unlock", 200]]);
    return;
  }
  await waitForRow(c);
  if (c.mode === "warning_presentation") {
    const row = c.rows[0];
    for (const field of WORK_FIELDS) expect(fieldFor(c, row.attendanceDay, field).value).toBe(row[field]);
    click("提出");
    await waitFor(() => expect(traces.map(req => req.path)).toEqual([MONTHLY + "/submit"]));
    expect(traces[0].body.targetYear).toBe(c.year);
    expect(traces[0].body.targetMonth).toBe(c.month);
    const [code, , field, day] = c.targets[0];
    await waitFor(() => checkTargetLinks(c.targets));
    const warning = document.querySelector(".attendance-warning-summary");
    const link = within(warning as HTMLElement).getByRole("button", { name: new RegExp(displayedCodeMessages[code]) });
    expect(link.getAttribute("data-field")).toBe(field);
    expect(errorAt(day, field)).toBe("");
    const panel = await screen.findByRole("dialog", { name: "提出前の警告確認" });
    checkDialogCount(panel, c.targets.length);
    expect(screen.getByText("状態: draft")).toBeTruthy();
    click("キャンセルする");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByText("状態: draft")).toBeTruthy();
    expect(traces).toHaveLength(1);
    click("提出");
    await screen.findByRole("dialog", { name: "提出前の警告確認" });
    click("提出する");
    expect(await screen.findByText("提出しました。")).toBeTruthy();
    expect(traces.map(req => req.status)).toEqual([409, 409, 200]);
    expect(traces[2].body).toMatchObject({ confirmWarnings: true, baseUpdatedAt: traces[0].body.baseUpdatedAt });
    expect(screen.getByText("状態: submitted")).toBeTruthy();
    return;
  }
  if (c.mode === "completion_label") {
    click("提出");
    expect(await screen.findByText(`状態: submitted / ${c.completionLabel}`)).toBeTruthy();
    return;
  }
  if (c.mode === "legacy_read") {
    for (const key of WORK_FIELDS) expect(fieldFor(c, 1, key).value).toBe(c.rows[0][key]);
    expect(traces[0].response.validationResults).toEqual([legacy]);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText(/旧E003の検証メッセージ/)).toBeNull();
    return;
  }
  if (c.mode === "recheck_end") {
    editRows({ ...c, rows: c.rows.map(row => ({ ...row, endTime: "" })) });
    click("保存");
    await dialog();
    expect(traces[0].status).toBe(409);
    checkTargetLinks(c.targets);
    click("キャンセル");
    editRows(c);
    click("保存");
    expect(await screen.findByText("保存しました。")).toBeTruthy();
    expect(traces.map(req => req.status)).toEqual([409, 200]);
    expect(traces[1].body.changedRows[0].endTime).toBe("18:00");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
    return;
  }
  if (c.title.endsWith("WSV-FE-S-002")) {
    const content = fieldFor(c, 1, "workDescription");
    expect(content.value).toBe("");
    fireEvent.change(content, { target: { value: "入力後に削除" } });
    fireEvent.change(content, { target: { value: "" } });
    for (let day = 1; day <= 31; day += 1) {
      for (const field of WORK_FIELDS) expect(fieldFor(c, day, field).value).toBe("");
    }
  }
  editRows(c);
  const submitting = performsSubmit(c);
  click(submitting ? "提出" : "保存");

  if (c.mode.startsWith("partial_e008_")) {
    const row = c.rows[0];
    await screen.findByRole("alert");
    expect(fieldFor(c, row.attendanceDay, "startTime").value).toBe(row.startTime);
    expect(errorAt(row.attendanceDay, "startTime")).toMatch(/E008|勤務時間は入力できません|勤務時間が入力されて/);
    expect(errorAt(row.attendanceDay, "endTime")).not.toMatch(/E008|勤務時間は入力できません/);
    expect(errorAt(row.attendanceDay, "breakMinutes")).not.toMatch(/E008|勤務時間は入力できません/);
    expect(screen.getByText(/^状態: draft/)).toBeTruthy();
    if (screen.queryByRole("dialog")) {
      click("キャンセル");
      expect(traces.some(req => req.body.confirmBusinessErrors)).toBe(false);
      expect(screen.queryByText("保存しました。")).toBeNull();
    }
    return;
  }

  await waitFor(() => expect(traces).not.toHaveLength(0));
  verifyInput(c, traces[0]);
  expect(traces[0].body.confirmBusinessErrors).toBe(false);
  if (submitting) {
    await waitFor(() => expect(traces.map(t => t.path)).toEqual([MONTHLY, MONTHLY + "/submit"]));
    expect(traces[1].body).not.toHaveProperty("confirmBusinessErrors");
    if (c.targets.some(([, level]) => level === "error")) {
      expect(await screen.findByRole("alert")).toBeTruthy();
      expect(screen.getByText("状態: draft")).toBeTruthy();
    } else {
      expect(await screen.findByText("提出しました。")).toBeTruthy();
      expect(screen.getByText("状態: submitted")).toBeTruthy();
    }
    checkTargetLinks(c.targets);
    return;
  }
  if (!c.targets.length) {
    expect(await screen.findByText("保存しました。")).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(document.querySelector(".attendance-warning-summary")).toBeNull();
    return;
  }

  const panel = await dialog();
  checkDialogCount(panel, c.targets.length);
  checkTargetLinks(c.targets);
  if (c.mode === "display_codes") {
    expect(traces).toHaveLength(1);
    expect(screen.queryByText("保存しました。")).toBeNull();
    const listed = within(panel).getAllByRole("listitem").map(item => item.textContent);
    expect(listed).toEqual(expect.arrayContaining(c.targets.map(([code, , , day]) =>
      expect.stringMatching(new RegExp("^10月" + day + "日 .*" + code)))));
    return;
  }
  for (const [code] of c.targets) {
    expect(within(panel).getAllByText(new RegExp("受信した勤務実績の判定 " + code)).length).toBeGreaterThan(0);
  }
  expect(traces).toHaveLength(1);
  expect(screen.queryByText("保存しました。")).toBeNull();
  if (c.mode === "notice") {
    expect(within(panel).getByText(/1行すべて未入力の日は/)).toBeTruthy();
  } else if (c.mode === "cancel") {
    click("キャンセル");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(traces).toHaveLength(1);
    for (const row of c.rows) {
      expect(fieldFor(c, row.attendanceDay, "startTime").value).toBe(row.startTime);
    }
  } else if (c.mode !== "pending") {
    click("内容を承認して下書き保存");
    expect(await screen.findByText("保存しました。")).toBeTruthy();
    expect(traces.map(t => t.body.confirmBusinessErrors)).toEqual([false, true]);
    verifyInput(c, traces[1]);
    expect(screen.getByText("状態: draft")).toBeTruthy();
  }
});

const probeFile = process.env.ATTENDANCE_FORMAT_PROBE;
if (probeFile) {
  const { completion_probes } = JSON.parse(readFileSync(probeFile, "utf8")) as { completion_probes: Record<string, Case> };
  it.each(Object.values(completion_probes).map(c => [c.title, c] as const))("形式経路の補足観測 %s", async (_, c) => {
    const traces: RequestRecord[] = [];
    vi.stubGlobal("fetch", frontendApi(c, traces));
    render(<AttendancePage />);
    await waitForRow(c);
    editRows(c);
    const row = c.rows[0];
    const field = row.startTime ? "startTime" : "endTime";
    click(c.mode.endsWith("_submit") ? "提出" : "保存");
    await screen.findByRole("alert");
    const observed = errorAt(row.attendanceDay, field);
    expect(fieldFor(c, row.attendanceDay, field).value).toBe(row[field]);
    expect(observed).toContain("HH:mm形式で入力してください。");
    expect(traces).toEqual([]);
    console.log(JSON.stringify({ caseId: c.title, field, input: row[field], observed, requests: traces.length }));
  });
}
