import { cleanup, configure, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest";
import AttendancePage from "@/app/attendance/ClientPage";
import NormalWorkTimeSettingsPage from "@/app/NormalWorkTimeSettings/ClientPage";
import { AUTH, cases, checkDialogCount, checkTargetLinks, checkTargets, click, dialog, editRows, errorAt, fieldFor, MONTHLY,
  response, waitForRow, WORK_FIELDS, type Case, type RequestRecord, type Target } from "./attendanceExcelHarness";

import { FlaskBridge } from "./attendanceFlaskBridge";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));


let backend: FlaskBridge;
const integrationEnabled = Boolean(process.env.ATTENDANCE_BRIDGE_DIR);
beforeAll(() => {
  if (!integrationEnabled) return;
  configure({ asyncUtilTimeout: 4500 });
  backend = new FlaskBridge();
});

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

const trim = (value: unknown) => String(value ?? "");
const state = () => backend.call({ action: "state" });

function expectStored(c: Case, stored: any) {
  expect(stored.header?.status).toBe("draft");
  const storage = ["start_time", "end_time", "break_minutes", "work_type_code", "work_description", "late_early_minutes"];
  for (const row of c.rows) {
    const record = stored.rows.find((r: any) => r.attendance_day === row.attendanceDay);
    expect(record).toBeDefined();
    storage.forEach((key, index) => expect(trim(record[key])).toBe(row[WORK_FIELDS[index]]));
  }
  expect(stored.validation).toEqual({});
}

function checkObserved(req: RequestRecord, targets: Target[]) {
  const results = req.response.validationResults;
  expect(Array.isArray(results)).toBe(true);
  for (const target of targets) {
    checkTargets(results.filter((r: any) => r.code === target[0] && r.attendanceDay === target[3]), [target]);
  }
  if (!targets.length) checkTargets(results, []);
}

function checkRetained(c: Case) {
  for (const row of c.rows) {
    for (const key of WORK_FIELDS) expect(fieldFor(c, row.attendanceDay, key).value).toBe(row[key]);
  }
}

async function remaining52Flow(c: Case, initial: any, requests: RequestRecord[], view: ReturnType<typeof render>) {
  const posts = () => requests.filter(r => r.method === "POST");
  const submitting = c.mode.endsWith("_submit");
  if (c.mode.startsWith("remaining_partial_")) {
    // Make day 3 part of the dirty payload by editing and clearing it.
    fireEvent.change(fieldFor(c, 3, "workDescription"), { target: { value: "途中入力" } });
    editRows(c);
    click(submitting ? "提出" : "保存");
    await screen.findByRole("alert");
    checkTargetLinks(c.targets);
    expect(fieldFor(c, 2, "startTime").value).toBe("09:");
    expect(screen.queryByRole("dialog")).toBeNull();
    if (submitting) {
      expect(posts().map(r => [r.path, r.status])).toEqual([[MONTHLY + "/submit", 400]]);
      expect(posts()[0].body.changedRows.map((row: any) =>
        Object.fromEntries(["attendanceDay", ...WORK_FIELDS].map(field => [field, row[field]])),
      )).toEqual(c.rows);
      checkTargets(posts()[0].response.validationResults, c.targets);
    } else {
      expect(posts()).toHaveLength(0);
    }
    expect(await state()).toEqual(initial);
    view.unmount();
    render(<AttendancePage />);
    await waitForRow(c);
    expect(fieldFor(c, 1, "workDescription").value).toBe("開発");
    expect(fieldFor(c, 2, "startTime").value).toBe("09:00");
    expect(fieldFor(c, 3, "startTime").value).toBe("");
    return;
  }

  editRows(c);
  const button = submitting ? "提出" : "保存";
  click(button);
  const panel = await dialog();
  expect(posts().map(r => [r.path, r.status])).toEqual([[MONTHLY, 409]]);
  checkTargets(posts()[0].response.validationResults, c.targets);
  checkTargetLinks(c.targets);
  checkDialogCount(panel, c.targets.length);
  if (c.spec === "E003") {
    const warnings = document.querySelector(".attendance-warning-summary") as HTMLElement;
    expect(within(warnings).getByText(/☆/)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  }
  if (c.spec === "E017") expect(panel.textContent).toContain("基準の休憩時間に達していません");
  expect(await state()).toEqual(initial);
  click("キャンセル");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(posts()).toHaveLength(1);
  expect(await state()).toEqual(initial);
  checkRetained(c);
  click(button);
  await dialog();
  click("内容を承認して下書き保存");
  if (submitting) {
    expect(await screen.findByText("提出しました。")).toBeTruthy();
    expect(posts().map(r => [r.path, r.status])).toEqual([
      [MONTHLY, 409], [MONTHLY, 409], [MONTHLY, 200], [MONTHLY + "/submit", 200],
    ]);
    checkTargets(posts()[3].response.validationResults, c.targets);
    const warning = document.querySelector(".attendance-warning-summary") as HTMLElement;
    expect(within(warning).getByText(/☆/)).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    const submitted = await state();
    expect(submitted.header.status).toBe("submitted");
    expect(submitted.rows.find((row: any) => row.attendance_day === 1).actual_work_minutes).toBe(425);
    return;
  }
  expect(await screen.findByText("保存しました。")).toBeTruthy();
  expect(posts().map(r => r.status)).toEqual([409, 409, 200]);
  expect(posts()[2].body.confirmBusinessErrors).toBe(true);
  expectStored(c, await state());
  if (c.spec === "E003") {
    expect((await state()).rows.find((row: any) => row.attendance_day === 1).actual_work_minutes).toBe(425);
  }
  view.unmount();
  render(<AttendancePage />);
  await waitForRow(c);
  checkRetained(c);
}


async function finalFlow(c: Case, initial: any, requests: RequestRecord[]) {
  const posts = () => requests.filter(r => r.method === "POST");
  const writable = () => screen.getByRole("button", { name: "保存", exact: true }) as HTMLButtonElement;
  const noMessages = () => {
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByText(/旧E003の検証メッセージ/)).toBeNull();
  };
  if (c.mode === "settings_screen_block") {
    render(<NormalWorkTimeSettingsPage />);
    const start = await screen.findByLabelText("1行目 通常出勤時刻");
    expect(start).toHaveProperty("value", "09:00");
    const end = screen.getByLabelText("1行目 通常退勤時刻");
    const rest = screen.getByLabelText("1行目 休憩時間");
    fireEvent.change(end, { target: { value: "" } });
    fireEvent.change(rest, { target: { value: "" } });
    expect(end).toHaveProperty("value", "");
    expect(rest).toHaveProperty("value", "");
    click("保存");
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toMatch(/通常退勤時刻[：は]必須です。/);
    expect(screen.getByRole("alert").textContent).toMatch(/休憩時間[：は]必須です。/);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(requests.map(r => [r.path, r.method, r.status])).toEqual([["/api/attendance/normal-work-time", "GET", 200]]);
    expect(await state()).toEqual(initial);
    return;
  }

  render(<AttendancePage />);
  await waitForRow(c);
  const load = requests.find(r => r.path === MONTHLY && r.method === "GET")!;
  if (c.mode.startsWith("normal_config_")) {
    expect(load.response.normalWorkTime.map((x: any) => ({
      effective_from_day: x.effectiveFromDay, effective_to_day: x.effectiveToDay,
      start_time: x.startTime || null, end_time: x.endTime || null, break_minutes: x.breakMinutes,
    }))).toEqual(c.settings);
    const partialCell = c.partialSettingCell;
    const settingRow = partialCell?.endsWith("44") ? 2 : 1;
    const missingField = partialCell && /^[CD]/.test(partialCell) ? "startTime" : "endTime";
    if (partialCell) {
      const setting = load.response.normalWorkTime[settingRow - 1];
      const settingDisplay = document.querySelectorAll<HTMLElement>(".attendance-normal-item")[settingRow - 1];
      expect(within(settingDisplay).getByText(`${setting.startTime}-${setting.endTime}`, { exact: true })).toBeTruthy();
      const rejected = await backend.call({ action: "request", method: "PUT", path: "/api/attendance/normal-work-time",
        body: { userId: AUTH.user.user_id, normalWorkTime: [setting] } });
      expect(rejected.http).toBe(400);
      expect(rejected.body.validationResults).toEqual([
        expect.objectContaining({ severity: "error", field: missingField, message: "HH:mm形式で入力してください。" }),
      ]);
      expect(await state()).toEqual(initial);
    }
    if (c.mode === "normal_config_save") {
      // Re-enter the normal value to make the fixture row eligible for a save.
      const note = fieldFor(c, c.rows[0].attendanceDay, "workDescription");
      fireEvent.change(note, { target: { value: "入力中" } });
      if (!partialCell) editRows(c);
      expect(writable().disabled).toBe(false);
      click("保存");
      const panel = await dialog();
      checkObserved(posts()[0], c.targets);
      checkTargetLinks(c.targets);
      checkDialogCount(panel, posts()[0].response.validationResults.length);
      expect(posts()[0].status).toBe(409);
      expect(await state()).toEqual(initial);
      click("キャンセル");
      expect(screen.queryByRole("dialog")).toBeNull();
      expect(posts()).toHaveLength(1);
      expect(await state()).toEqual(initial);
      click("保存");
      await dialog();
      click("内容を承認して下書き保存");
      expect(await screen.findByText("保存しました。")).toBeTruthy();
      expect(posts().map(r => r.status)).toEqual([409, 409, 200]);
      expect(posts().at(-1)?.body.confirmBusinessErrors).toBe(true);
      const saved = await state();
      if (partialCell) {
        expect(saved.header.status).toBe("draft");
        expect(saved.settings).toEqual(initial.settings);
        expect(saved.rows.find((row: any) => row.attendance_day === c.rows[0].attendanceDay))
          .toMatchObject({ work_description: "入力中", start_time: "09:00", end_time: "18:00", break_minutes: 60 });
        cleanup();
        render(<AttendancePage />);
        await waitForRow(c);
        expect(fieldFor(c, c.rows[0].attendanceDay, "workDescription").value).toBe("入力中");
        expect(screen.getByText("状態: draft")).toBeTruthy();
      } else {
        expectStored(c, saved);
      }
    } else {
      click("提出");
      await waitFor(() => expect(posts().length).toBe(1));
      expect(posts()[0].status).toBe(400);
      expect(await screen.findByRole("alert")).toBeTruthy();
      checkObserved(posts()[0], c.targets);
      checkTargetLinks(c.targets);
      if (partialCell) {
        const label = missingField === "startTime" ? "通常勤務の始業時刻" : "通常勤務の終業時刻";
        expect(screen.getByRole("alert").textContent).toContain(label);
        expect(screen.getByText("状態: draft")).toBeTruthy();
      }
      expect(await state()).toEqual(initial);
    }
    const beforeDirect = await state();
    const direct = await backend.call({ action: "request", path: MONTHLY + "/submit", method: "POST",
      body: { userId: AUTH.user.user_id, targetYear: c.year, targetMonth: c.month, baseUpdatedAt: beforeDirect.header.updated_at } });
    expect(direct.http).toBe(400);
    expect((await state())).toEqual(beforeDirect);
    expect(direct.body.validationResults.some((r: any) => r.code === "E001")).toBe(true);
    if (partialCell) {
      const results = direct.body.validationResults;
      expect(results.every((result: any) => result.code === "E001")).toBe(true);
      expect(results.filter((result: any) => result.rowNo)).toEqual([
        expect.objectContaining({ code: "E001", severity: "error", field: missingField, rowNo: settingRow }),
      ]);
    }
    if (c.multi_fields) {
      const fieldDetails = direct.body.validationResults.filter((v: any) => v.code === "E001").map((v: any) => v.field);
      expect(fieldDetails).toEqual(expect.arrayContaining(["endTime", "breakMinutes"]));
    }
    return;
  }

  const legacy = c.mode.startsWith("legacy_");
  if (legacy) {
    expect(JSON.stringify(initial.validation)).toContain("旧E003の検証メッセージ");
    expect(load.response.validationResults).toEqual([]);
    noMessages();
  }
  editRows(c);
  click("保存");
  expect(await screen.findByText("保存しました。")).toBeTruthy();
  expect(posts().map(r => r.status)).toEqual([200]);
  expect(posts()[0].body.confirmBusinessErrors).toBe(false);
  checkObserved(posts()[0], []);
  noMessages();
  const stored = await state();
  expect(stored.header.status).toBe("draft");
  if (legacy) {
    expect(stored.rows.find((r: any) => r.attendance_day === 1).work_description).toBe(c.rows[0].workDescription);
    expect(stored.validation).toEqual(initial.validation);
  } else {
    expect(stored.rows.find((r: any) => r.attendance_day === 1).actual_work_minutes).toBe(480);
    expect(stored.rows.some((r: any) => r.attendance_day === 2)).toBe(false);
    expect(posts()[0].response.rows.find((r: any) => r.attendanceDay === 2).actualWorkMinutes).toBeNull();
    expect(fieldFor(c, 2, "startTime").value).toBe("");
    expect(fieldFor(c, 2, "endTime").value).toBe("");
  }

  if (c.mode.endsWith("_submit")) {
    click("提出");
    await waitFor(() => expect(posts().at(-1)?.path).toBe(MONTHLY + "/submit"));
    if (legacy) {
      expect(posts().at(-1)?.status).toBe(200);
      checkObserved(posts().at(-1)!, []);
      expect(await screen.findByText("提出しました。")).toBeTruthy();
      const submitted = await state();
      expect(submitted.header.status).toBe("submitted");
      expect(submitted.validation).toEqual(initial.validation);
      noMessages();
    } else {
      expect(posts().at(-1)?.status).toBe(400);
      checkTargets(posts().at(-1)!.response.validationResults.filter((r: any) => r.code === "E007" && r.attendanceDay === 2),
        [["E007", "error", "startTime", 2], ["E007", "error", "endTime", 2]]);
      expect(await screen.findByRole("alert")).toBeTruthy();
      checkTargetLinks([["E007", "error", "startTime", 2], ["E007", "error", "endTime", 2]]);
      expect(await state()).toEqual(stored);
    }
  }
}
it.skipIf(!integrationEnabled).each(cases.filter(c => c.layer === "IT").map(c => [c.title, c] as const))("%s", async (_title, c) => {
  const boot = await backend.call({ action: "reset", case: c });
  const initial = await state();
  if (c.seed === "approved") expect(boot.http).toBe(200);
  const requests: RequestRecord[] = [];
  const transportErrors: Error[] = [];
  vi.stubGlobal("fetch", async (input: string | URL, init?: RequestInit) => {
    const url = new URL(String(input));
    if (url.pathname.endsWith("/auth/me")) return response(AUTH);
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    try {
      const answer = await backend.call({ action: "request", path: url.pathname + url.search, method, body });
      requests.push({ path: url.pathname, method, body, status: answer.http, response: answer.body });
      return response(answer.body, answer.http);
    } catch (error: any) {
      transportErrors.push(error);
      throw error;
    }
  });

  try {
    if (/^(?:normal_config_|blank_day_|legacy_|settings_screen_block)/.test(c.mode)) {
      await finalFlow(c, initial, requests);
      return;
    }
    const view = render(<AttendancePage />);
    await waitForRow(c);
    if (c.mode.startsWith("remaining_")) {
      await remaining52Flow(c, initial, requests, view);
      return;
    }
    if (c.mode === "submit_warning_confirmation" || c.mode === "save_then_submit_warning") {
      let draft = initial;
      if (c.mode === "save_then_submit_warning") {
        editRows(c);
        click("保存");
        const savePanel = await dialog();
        expect(savePanel.textContent).toContain(c.targets[0][0]);
        expect(await state()).toEqual(initial);
        click("内容を承認して下書き保存");
        expect(await screen.findByText("保存しました。")).toBeTruthy();
        draft = await state();
        expectStored(c, draft);
      }
      click("提出");
      const panel = await screen.findByRole("dialog", { name: "提出前の警告確認" });
      const attempt = requests.at(-1)!;
      expect(attempt.status).toBe(409);
      checkObserved(attempt, c.targets);
      checkDialogCount(panel, attempt.response.validationResults.length);
      expect(await state()).toEqual(draft);
      click("キャンセルする");
      expect(screen.getByText("状態: draft")).toBeTruthy();
      expect(await state()).toEqual(draft);
      click("提出");
      await screen.findByRole("dialog", { name: "提出前の警告確認" });
      click("提出する");
      expect(await screen.findByText("提出しました。")).toBeTruthy();
      expect((await state()).header.status).toBe("submitted");
      expect(requests.at(-1)?.body).toMatchObject({ confirmWarnings: true, baseUpdatedAt: draft.header.updated_at });
      return;
    }
    if (c.directType) {
      const direct = await backend.call({ action: "request", path: MONTHLY, method: "POST",
        body: { userId: AUTH.user.user_id, targetYear: c.year, targetMonth: c.month,
          baseUpdatedAt: initial.header.updated_at, changedRows: c.rows, confirmBusinessErrors: false } });
      expect(direct.http).toBe(409);
      expect(direct.body.confirmationRequired).toBe(true);
      checkTargets(direct.body.validationResults, c.targets);
      expect(await state()).toEqual(initial);
      click("日付・勤務区分を直接入力");
    }
    if (c.seed !== "approved") editRows(c);
    if (c.mode === "conformance_partial_submit") {
      click("提出");
      await screen.findByRole("alert");
      const attempts = requests.filter(r => r.method === "POST");
      expect(attempts).toHaveLength(1);
      expect(attempts[0].path).toBe(MONTHLY + "/submit");
      expect(attempts[0].status).toBe(400);
      expect(attempts[0].body.changedRows[0]).toMatchObject(c.rows[0]);
      checkObserved(attempts[0], c.targets);
      checkTargetLinks(c.targets);
      expect(fieldFor(c, c.rows[0].attendanceDay, "startTime").value).toBe(c.rows[0].startTime);
      expect(await state()).toEqual(initial);
      const direct = await backend.call({ action: "request", path: attempts[0].path, method: "POST",
        body: attempts[0].body });
      expect(direct.http).toBe(400);
      expect(direct.body.validationResults).toEqual(attempts[0].response.validationResults);
      expect(await state()).toEqual(initial);
      return;
    }
    if (c.mode === "reject_submit_direct_seed") {
      checkTargets(boot.validation, c.targets);
      const load = requests.find(r => r.method === "GET" && r.path === MONTHLY);
      const row = load?.response.rows.find((r: any) => r.attendanceDay === c.rows[0].attendanceDay);
      expect(row.workTypeCode).toBe(c.rows[0].workTypeCode);
    }
    if (c.mode === "partial_e008_save") {
      const day = c.rows[0].attendanceDay;
      expect(requests.some(r => r.method === "GET" && r.path === MONTHLY && r.status === 200)).toBe(true);
      click("保存");
      await screen.findByRole("alert");
      expect(fieldFor(c, day, "startTime").value).toBe(c.rows[0].startTime);
      const uiError = errorAt(day, "startTime");
      const afterScreen = await state();

      // The Excel procedure also requires the direct API check when the UI blocks transmission.
      // Use the same raw input and an unmodified Flask route.
      const answer = await backend.call({ action: "request", path: MONTHLY, method: "POST",
        body: { userId: AUTH.user.user_id, targetYear: c.year, targetMonth: c.month,
          baseUpdatedAt: afterScreen.header.updated_at, changedRows: c.rows, confirmBusinessErrors: false } });
      expect(await state()).toEqual(afterScreen);
      expect(afterScreen).toEqual(initial);
      expect(answer.http).toBeGreaterThanOrEqual(400);
      const apiErrors = answer.body.validationResults.map((r: any) => [r.code, r.severity, r.field, r.attendanceDay]);
      expect({ uiShowsE008: /E008|勤務時間は入力できません|勤務時間が入力されて/.test(uiError), apiErrors },
        JSON.stringify({ uiError, apiStatus: answer.http, apiErrors })).toEqual({
        uiShowsE008: true, apiErrors: expect.arrayContaining(c.targets),
      });
      return;
    }
    const posts = () => requests.filter(r => r.method === "POST");
    const submitting = c.mode.startsWith("reject_submit") || c.mode === "code_absent_submit";
    click(submitting ? "提出" : "保存");
    if (c.mode.startsWith("code_absent_")) {
      await waitFor(() => expect(posts().length).toBeGreaterThan(0));
      const first = posts()[0];
      expect(first.response.validationResults.some((r: any) => r.code === c.spec)).toBe(false);
      if (first.status === 409) {
        await dialog();
        expect(await state()).toEqual(initial);
        click("内容を承認して下書き保存");
      } else {
        expect(first.status).toBe(200);
      }
      if (submitting) {
        await waitFor(() => expect(posts().at(-1)?.path).toBe(MONTHLY + "/submit"));
        const attempt = posts().at(-1)!;
        expect(attempt.response.validationResults.some((r: any) => r.code === c.spec)).toBe(false);
        const expectedState = attempt.response.validationResults.some((r: any) => r.severity === "error") ? "draft" : "submitted";
        expect(attempt.status).toBe(expectedState === "draft" ? 400 : 200);
        await waitFor(() => expect(screen.getByText(new RegExp(
          "^状態: " + expectedState + "(?: / .+)?$",
        ))).toBeTruthy());
      } else {
        expect(await screen.findByText("保存しました。")).toBeTruthy();
        expectStored(c, await state());
      }
      return;
    }
    if (c.mode === "save") {
      expect(await screen.findByText("保存しました。")).toBeTruthy();
      expect(posts().map(r => r.status)).toEqual([200]);
      expect(posts()[0].body.confirmBusinessErrors).toBe(false);
      checkObserved(posts()[0], []);
      expect(screen.queryByRole("dialog")).toBeNull();
      expectStored(c, await state());
      return;
    }
    if (c.seed !== "approved") {
      const panel = await dialog();
      expect(posts()).toHaveLength(1);
      expect(posts()[0].status).toBe(409);
      expect(posts()[0].body.confirmBusinessErrors).toBe(false);
      checkObserved(posts()[0], c.targets);
      checkTargetLinks(c.targets);
      checkDialogCount(panel, posts()[0].response.validationResults.length);
      expect(await state()).toEqual(initial);
      if (c.mode === "pending") return;
      if (c.mode === "cancel" || c.mode === "save_confirm") {
        click("キャンセル");
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(posts()).toHaveLength(1);
        expect(await state()).toEqual(initial);
        checkRetained(c);
        if (c.mode === "cancel") return;
        click("保存");
        await dialog();
        expect(posts()).toHaveLength(2);
      }
      click("内容を承認して下書き保存");
    }
    if (submitting) {
      await waitFor(() => expect(posts().at(-1)?.path).toBe(MONTHLY + "/submit"));
      const attempted = posts().at(-1)!;
      expect(attempted.status).toBe(400);
      expect(attempted.body).not.toHaveProperty("confirmBusinessErrors");
      expect(await screen.findByRole("alert")).toBeTruthy();
      checkObserved(attempted, c.targets);
      checkTargetLinks(c.targets);
      expect(screen.getByText("状態: draft")).toBeTruthy();
      const stored = await state();
      expectStored(c, stored);
      if (c.seed === "approved") expect(stored).toEqual(initial);
      else expect(stored.header.updated_at).toBe(posts().find(r => r.status === 200)?.response.header.updatedAt);
    } else {
      expect(await screen.findByText("保存しました。")).toBeTruthy();
      expect(posts().at(-1)?.body.confirmBusinessErrors).toBe(true);
      expect(posts().at(-1)?.status).toBe(200);
      expectStored(c, await state());
    }
    if (c.expectedActualWorkMinutes !== undefined) {
      const stored = await state();
      expect(stored.header.status).toBe("draft");
      const day = c.rows[0].attendanceDay;
      expect(stored.rows.find((row: any) => row.attendance_day === day).actual_work_minutes)
        .toBe(c.expectedActualWorkMinutes);
      view.unmount();
      render(<AttendancePage />);
      await waitForRow(c);
      checkRetained(c);
      const load = requests.filter(r => r.method === "GET" && r.path === MONTHLY).at(-1)!;
      expect(load.response.rows.find((row: any) => row.attendanceDay === day).actualWorkMinutes)
        .toBe(c.expectedActualWorkMinutes);
      if (c.spec === "E007") {
        const direct = await backend.call({ action: "request", path: MONTHLY + "/submit", method: "POST",
          body: { userId: AUTH.user.user_id, targetYear: c.year, targetMonth: c.month, baseUpdatedAt: stored.header.updated_at } });
        expect(direct.http).toBe(400);
        expect(direct.body.validationResults).toEqual(expect.arrayContaining([
          expect.objectContaining({ code: "E007", field: "endTime", attendanceDay: day }),
        ]));
        expect(await state()).toEqual(stored);
      }
    }
    if (c.mode === "reload") {
      view.unmount();
      render(<AttendancePage />);
      await waitForRow(c);
      checkRetained(c);
      expect(screen.queryByRole("alert")).toBeNull();
      expect(document.querySelector(".attendance-warning-summary")).toBeNull();
      click("提出");
      await waitFor(() => expect(posts().at(-1)?.path).toBe(MONTHLY + "/submit"));
      expect(posts().at(-1)?.status).toBe(400);
      checkObserved(posts().at(-1)!, c.targets);
    }
  } finally {
    if (transportErrors.length) throw transportErrors[0];
  }
}, 24_000);
