import { cleanup, configure, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest";
import AttendancePage from "@/app/attendance/ClientPage";
import { FlaskBridge } from "./attendanceFlaskBridge";
import { AUTH, checkTargetLinks, click, conformanceCases, dialog, editRows, errorAt, fieldFor, missingInputCases, MONTHLY,
  response, waitForRow, type Case, type RequestRecord } from "./attendanceExcelHarness";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

const enabled = Boolean(process.env.ATTENDANCE_BRIDGE_DIR);
let backend: FlaskBridge;
beforeAll(() => {
  if (enabled) {
    backend = new FlaskBridge();
    configure({ asyncUtilTimeout: 4500 });
  }
});
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-10-15T12:00:00+09:00"));
  vi.stubEnv("NEXT_PUBLIC_API_URL", "http://attendance.test");
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

const state = () => backend.call({ action: "state" });
const request = (path: string, method: string, body?: unknown) =>
  backend.call({ action: "request", path, method, body });

function connect(c: Case, log: RequestRecord[], transportErrors: Error[]) {
  vi.stubGlobal("fetch", async (input: string | URL, init?: RequestInit) => {
    const url = new URL(String(input));
    if (url.pathname.endsWith("/auth/me")) return response(AUTH);
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    try {
      const answer = await request(url.pathname + url.search, method, body);
      if (url.pathname === MONTHLY && method === "GET") {
        // Excel FE rows explicitly supply calculation and calendar fixture values.
        answer.body.rows = answer.body.rows.map((row: { attendanceDay: number }) => {
          const setup = c.rows.find(item => item.attendanceDay === row.attendanceDay);
          return setup ? { ...row, holidayFlag: setup.holidayFlag ?? 0,
            weekHolidayFlag: setup.weekHolidayFlag ?? false,
            actualWorkMinutes: setup.actualWorkMinutes ?? null } : row;
        });
      }
      log.push({ path: url.pathname, method, body, status: answer.http, response: answer.body });
      return response(answer.body, answer.http);
    } catch (error) {
      transportErrors.push(error as Error);
      throw error;
    }
  });
}

function checkErrors(responseBody: any, code: string, wanted: boolean) {
  const results = responseBody.validationResults ?? [];
  expect(results.some((item: any) => item.code === code)).toBe(wanted);
}

async function confirmDraft(initial: any, requests: () => RequestRecord[], code: string, message: RegExp) {
  const first = await dialog();
  expect(within(first).getAllByText(message).length).toBeGreaterThan(0);
  expect(requests()[0].status).toBe(409);
  checkErrors(requests()[0].response, code, true);
  expect(await state()).toEqual(initial);
  click("キャンセル");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(requests()).toHaveLength(1);
  expect(await state()).toEqual(initial);
  click("保存");
  await dialog();
  click("内容を承認して下書き保存");
  expect(await screen.findByText("保存しました。")).toBeTruthy();
  expect(requests().map(r => r.status)).toEqual([409, 409, 200]);
  expect(requests()[2].body.confirmBusinessErrors).toBe(true);
  expect((await state()).header.status).toBe("draft");
}

it.skipIf(!enabled).each(conformanceCases.filter(c => c.layer === "FE").map(c => [c.title, c] as const))(
  "%s", async (_, c) => {
    await backend.call({ action: "reset", case: c });
    const initial = await state();
    const log: RequestRecord[] = [];
    const transportErrors: Error[] = [];
    const posts = () => log.filter(r => r.method === "POST");
    connect(c, log, transportErrors);
    render(<AttendancePage />);
    try {
      await waitForRow(c);
      const row = c.rows[0];
      const isSubmit = c.mode.endsWith("_submit");
      const positive = c.targets.length > 0;
      if (row.workDate || c.mode.startsWith("work_type")) click("日付・勤務区分を直接入力");
      if (row.workDate) {
        const date = screen.getByLabelText("2026-10-01 出勤日");
        fireEvent.change(date, { target: { value: row.workDate } });
        expect((date as HTMLInputElement).value).toBe(row.workDate);
      }
      if (c.mode.startsWith("settings")) {
        const initialLoad = log.find(r => r.method === "GET" && r.path === MONTHLY)!;
        const received = initialLoad.response.normalWorkTime.map((item: any) => [
          item.effectiveFromDay, item.startTime, item.endTime, item.breakMinutes,
        ]);
        const expected = c.settings!.map(item => [
          item.effective_from_day, item.start_time ?? "", item.end_time ?? "", item.break_minutes,
        ]);
        expect(received).toHaveLength(expected.length);
        expect(received).toEqual(expect.arrayContaining(expected));
        // The blank row is the final input state at the instant of the save.
        if (Object.values(row).every(v => !v || v === row.attendanceDay)) {
          fireEvent.change(fieldFor(c, row.attendanceDay, "workDescription"), { target: { value: "入力途中" } });
        }
      }
      editRows(c);
      click(isSubmit ? "提出" : "保存");

      if (c.mode.startsWith("partial_")) {
        const field = row.startTime ? "startTime" : "endTime";
        await screen.findByRole("alert");
        expect(fieldFor(c, row.attendanceDay, field).value).toBe(row[field]);
        expect(errorAt(row.attendanceDay, field)).toMatch(/HH:mm形式/);
        expect(screen.queryByText(/勤務時間は入力できません。/)).toBeNull();
        expect(posts()).toEqual([]);
        expect(await state()).toEqual(initial);
        return;
      }

      if (row.workDate) {
        if (positive) {
          await screen.findByRole("alert");
          checkTargetLinks(c.targets);
          expect(errorAt(1, "attendanceDay")).toMatch(/有効な出勤日/);
          if (!isSubmit) {
            const panel = await dialog();
            expect(within(panel).getByText(/有効な出勤日/)).toBeTruthy();
            expect(within(panel).queryByRole("button", { name: "内容を承認して下書き保存" })).toBeNull();
            click("キャンセル");
          }
          expect(posts()).toEqual([]);
          expect(await state()).toEqual(initial);
          const rejected = await request(MONTHLY, "POST", {
            userId: AUTH.user.user_id, targetYear: c.year, targetMonth: c.month,
            baseUpdatedAt: initial.header?.updated_at ?? null, changedRows: c.rows, confirmBusinessErrors: true,
          });
          expect(rejected.http).toBe(400);
          checkErrors(rejected.body, "E002", true);
          expect(await state()).toEqual(initial);
        } else {
          await waitFor(() => expect(posts().length).toBeGreaterThan(0));
          expect(posts()[0].body.changedRows).toEqual([]);
          if (isSubmit) await waitFor(() => expect(posts().at(-1)?.path).toBe(MONTHLY + "/submit"));
          expect(posts().every(req => !(req.response.validationResults ?? []).some((r: any) => r.code === "E002"))).toBe(true);
          expect(errorAt(1, "attendanceDay")).toBe("");
        }
        return;
      }

      const code = c.spec;
      const message = code === "E001" ? /通常勤務時間が設定されていません。/ : /登録済みの勤務区分を選択してください。/;
      if (positive && !isSubmit) {
        await confirmDraft(initial, posts, code, message);
        if (code === "E018") {
          expect(posts()[0].body.changedRows[0].workTypeCode).toBe(row.workTypeCode);
          expect((await state()).rows.find((r: any) => r.attendance_day === 1).work_type_code).toBe(row.workTypeCode);
        }
        return;
      }
      await waitFor(() => expect(posts().length).toBeGreaterThan(0));
      if (positive) {
        expect((await screen.findByRole("alert")).textContent).toMatch(message);
        checkErrors(posts()[0].response, code, true);
        expect(posts()[0].response.validationResults.some((item: any) =>
          item.code === code && item.field === c.targets[0][2] && item.severity === "error")).toBe(true);
        expect(await state()).toEqual(initial);
      } else {
        if (isSubmit) await waitFor(() => expect(posts().at(-1)?.path).toBe(MONTHLY + "/submit"));
        else expect(await screen.findByText("保存しました。")).toBeTruthy();
        for (const post of posts()) checkErrors(post.response, code, false);
      }
      if (code === "E018") {
        expect(posts()[0].body.changedRows[0].workTypeCode).toBe(row.workTypeCode);
        if (positive) checkTargetLinks(c.targets);
      }
    } finally {
      if (transportErrors.length) throw transportErrors[0];
    }
  }, 18000,
);

it.skipIf(!enabled).each(missingInputCases.map(c => [c.title, c] as const))(
  "%s", async (_, c) => {
    await backend.call({ action: "reset", case: c });
    const initial = await state();
    const log: RequestRecord[] = [];
    const transportErrors: Error[] = [];
    const posts = () => log.filter(r => r.method === "POST");
    connect(c, log, transportErrors);
    render(<AttendancePage />);
    try {
      await waitForRow(c);
      const row = c.rows[0];
      const { actualWorkMinutes, holidayFlag, weekHolidayFlag, ...requestRow } = row;
      expect(actualWorkMinutes).toBeNull();
      expect(holidayFlag).toBe(0);
      expect(weekHolidayFlag).toBe(true);
      editRows(c);
      const submit = c.mode === "submit";
      click(submit ? "提出" : "保存");
      await waitFor(() => expect(posts().length).toBeGreaterThan(0));
      const first = posts()[0];
      expect(first.path).toBe(MONTHLY);
      expect(first.body.changedRows).toEqual([expect.objectContaining(requestRow)]);
      checkErrors(first.response, c.spec, false);
      if (first.status === 409) {
        await dialog();
        expect(await state()).toEqual(initial);
        click("キャンセル");
        expect(await state()).toEqual(initial);
        click(submit ? "提出" : "保存");
        await dialog();
        click("内容を承認して下書き保存");
      } else {
        expect(first.status).toBe(200);
      }
      if (submit) {
        await waitFor(() => expect(posts().at(-1)?.path).toBe(MONTHLY + "/submit"));
        const attempt = posts().at(-1)!;
        if (attempt.status === 400) await screen.findByRole("alert");
        else {
          expect(attempt.status).toBe(200);
          await screen.findByText("提出しました。");
        }
      } else {
        await screen.findByText("保存しました。");
        expect((await state()).header.status).toBe("draft");
      }
      for (const post of posts()) checkErrors(post.response, c.spec, false);
      const savedRow = (await state()).rows.find((item: any) => item.attendance_day === row.attendanceDay);
      expect(savedRow.actual_work_minutes).toBeNull();
      expect(savedRow.start_time ?? "").toBe(row.startTime);
      expect(savedRow.end_time ?? "").toBe(row.endTime);
      expect(String(savedRow.break_minutes ?? "")).toBe(row.breakMinutes);
      const shownMessage = c.spec === "E013" ? /勤務時間が6時間未満/ : /基準の休憩時間に達していません/;
      expect(screen.queryByText(shownMessage)).toBeNull();
    } finally {
      if (transportErrors.length) throw transportErrors[0];
    }
  }, 18_000,
);
