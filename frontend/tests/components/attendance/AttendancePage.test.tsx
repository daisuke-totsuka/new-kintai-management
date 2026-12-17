import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import AttendancePage from "@/app/attendance/ClientPage";

const pushMock = vi.fn();
const scrollIntoViewMock = vi.fn();
let consoleErrorMock: ReturnType<typeof vi.spyOn>;
const originalNodeEnv = process.env.NODE_ENV;
const workTypeFixtures = [
  { code: "HOLIDAY_WORK", displayName: "休出" },
  { code: "PAID_LEAVE", displayName: "有休" },
  { code: "AM_LEAVE", displayName: "前休" },
  { code: "PM_LEAVE", displayName: "後休" },
  { code: "SPECIAL_LEAVE", displayName: "特休" },
  { code: "COMP_LEAVE", displayName: "振休" },
  { code: "COMP_PLAN", displayName: "振予" },
  { code: "ABSENCE", displayName: "欠勤" },
  { code: "LATE", displayName: "遅刻" },
  { code: "EARLY", displayName: "早退" },
  { code: "DELAY", displayName: "遅延" },
  { code: "SHIFT", displayName: "ｼﾌﾄ" },
  { code: "SUSPENSION", displayName: "休業" },
];

type SaveApiFailure =
  | { kind: "throw"; error: unknown }
  | { kind: "http"; status: number; body?: any };

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: pushMock,
  }),
}));

describe("勤務実績画面", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.setSystemTime(new Date("2026-07-15T00:00:00+09:00"));
    pushMock.mockClear();
    scrollIntoViewMock.mockClear();
    consoleErrorMock = vi.spyOn(console, "error").mockImplementation(() => {});
    Object.defineProperty(HTMLElement.prototype, "scrollIntoView", {
      configurable: true,
      value: scrollIntoViewMock,
    });
    Object.defineProperty(window, "scrollTo", {
      configurable: true,
      value: vi.fn(),
    });
    process.env.NEXT_PUBLIC_API_URL = "http://api.example.test";
  });

  afterEach(() => {
    vi.useRealTimers();
    consoleErrorMock.mockRestore();
    if (originalNodeEnv === undefined) {
      delete process.env.NODE_ENV;
    } else {
      process.env.NODE_ENV = originalNodeEnv;
    }
  });

  it("Backend算出の実働を表示し、入力変更だけではFrontend再計算しない", async () => {
    vi.stubGlobal("fetch", createFetchMock());

    render(<AttendancePage />);

    await waitFor(() => {
      expect(screen.getAllByText("8:00").length).toBeGreaterThan(0);
    });

    fireEvent.change(screen.getByLabelText("2026-07-01 始業"), {
      target: { value: "10:00" },
    });

    expect(screen.getAllByText("8:00").length).toBeGreaterThan(0);
  });

  it("エラーがない場合はエラー表示領域を表示しない", async () => {
    vi.stubGlobal("fetch", createFetchMock());

    render(<AttendancePage />);

    await screen.findByLabelText("2026-07-01 作業内容");

    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("初期表示と再表示では月次GETの過去の検証結果を表示しない", async () => {
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        configureMonthly(monthly) {
          return {
            ...monthly,
            validationResults: [
              {
                code: "E006",
                severity: "error",
                attendanceDay: 1,
                field: "workDescription",
                message: "過去のエラー",
              },
              {
                code: "E014",
                severity: "warning",
                attendanceDay: 1,
                field: "endTime",
                message: "過去の警告",
              },
            ],
          };
        },
      }),
    );

    const firstRender = render(<AttendancePage />);
    const firstContent = await screen.findByLabelText("2026-07-01 作業内容");
    const firstEndTime = screen.getByLabelText("2026-07-01 終業");

    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.queryByText("7月1日 作業内容：過去のエラー")).toBeNull();
    expect(screen.queryByText("7月1日 終業：過去の警告")).toBeNull();
    expect(firstContent.className).not.toContain("cell-error");
    expect(firstEndTime.className).not.toContain("cell-warning");

    firstRender.unmount();
    render(<AttendancePage />);
    const secondContent = await screen.findByLabelText("2026-07-01 作業内容");
    const secondEndTime = screen.getByLabelText("2026-07-01 終業");

    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.queryByText("7月1日 作業内容：過去のエラー")).toBeNull();
    expect(screen.queryByText("7月1日 終業：過去の警告")).toBeNull();
    expect(secondContent.className).not.toContain("cell-error");
    expect(secondEndTime.className).not.toContain("cell-warning");
  });

  it("勤務区分プルダウンにAPIの表示名13件を表示する", async () => {
    vi.stubGlobal("fetch", createFetchMock());

    render(<AttendancePage />);

    const select = await screen.findByLabelText("2026-07-01 勤務区分") as HTMLSelectElement;
    const options = Array.from(select.options).slice(1);

    expect(options).toHaveLength(13);
    expect(options.map((option) => option.value)).toEqual(
      workTypeFixtures.map((workType) => workType.code),
    );
    expect(options.map((option) => option.textContent)).toEqual(
      workTypeFixtures.map((workType) => workType.displayName),
    );
  });

  it("保存時はdirtyRowsのみ送信し、保存成功後dirty表示を解除する", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    const content = await screen.findByLabelText("2026-07-01 作業内容");
    fireEvent.change(content, {
      target: { value: "変更後作業" },
    });
    expect(content.className).toContain("cell-dirty");

    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(savedPayload?.changedRows).toHaveLength(1);
    });
    expect(savedPayload.changedRows[0]).toMatchObject({
      attendanceDay: 1,
      workDescription: "変更後作業",
    });
    await waitFor(() => {
      expect(
        screen.getByLabelText("2026-07-01 作業内容").className,
      ).not.toContain("cell-dirty");
    });
  });

  it("dirty状態の月変更は確認ダイアログを表示し、キャンセルで切替しない", async () => {
    vi.stubGlobal("fetch", createFetchMock());

    render(<AttendancePage />);

    await screen.findByLabelText("2026-07-01 作業内容");
    fireEvent.change(screen.getByLabelText("2026-07-01 作業内容"), {
      target: { value: "未保存" },
    });
    fireEvent.change(screen.getByLabelText("対象年月"), {
      target: { value: "2026-08" },
    });

    expect(screen.getByRole("dialog")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "キャンセル" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByLabelText("対象年月")).toHaveProperty(
      "value",
      "2026-07",
    );
  });

  it("dirty状態の提出は保存成功後に提出APIを呼ぶ", async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        onRequest(url, init) {
          if (init?.method === "POST") calls.push(url);
        },
      }),
    );

    render(<AttendancePage />);

    await screen.findByLabelText("2026-07-01 作業内容");
    fireEvent.change(screen.getByLabelText("2026-07-01 作業内容"), {
      target: { value: "提出前保存" },
    });
    fireEvent.click(screen.getByRole("button", { name: "提出" }));

    await waitFor(() => {
      expect(calls).toEqual([
        "http://api.example.test/api/attendance/monthly",
        "http://api.example.test/api/attendance/monthly/submit",
      ]);
    });
  });

  it("提出前保存の業務エラーを承認しても提出時に再検査して拒否する", async () => {
    const calls: Array<{ url: string; payload: any }> = [];
    const businessError = {
      code: "E004",
      severity: "error",
      attendanceDay: 1,
      field: "startTime",
      message: "通常勤務開始時刻と一致しません。",
    };
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [businessError],
        validationResultsOnSubmit: [businessError],
        onRequest(url, init) {
          if (init?.method === "POST") {
            calls.push({
              url,
              payload: init.body ? JSON.parse(String(init.body)) : null,
            });
          }
        },
      }),
    );

    render(<AttendancePage />);

    fireEvent.change(await screen.findByLabelText("2026-07-01 始業"), {
      target: { value: "10:00" },
    });
    fireEvent.click(screen.getByRole("button", { name: "提出" }));

    await screen.findByRole("dialog");
    expect(calls.map((call) => call.url)).toEqual([
      "http://api.example.test/api/attendance/monthly",
    ]);
    expect(calls[0].payload.confirmBusinessErrors).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "内容を承認して下書き保存" }));

    await waitFor(() => {
      expect(calls.map((call) => call.url)).toEqual([
        "http://api.example.test/api/attendance/monthly",
        "http://api.example.test/api/attendance/monthly",
        "http://api.example.test/api/attendance/monthly/submit",
      ]);
      expect(calls[1].payload.confirmBusinessErrors).toBe(true);
      expect(calls[2].payload.confirmBusinessErrors).toBeUndefined();
      expectRedErrorMessage("7月1日 出勤時刻：通常勤務開始時刻と一致しません。");
      expect(screen.getByText("状態: draft")).toBeTruthy();
    });
  });

  it("排他エラーの差分セルを黄色表示対象にする", async () => {
    vi.stubGlobal("fetch", createFetchMock({ conflictOnSave: true }));

    render(<AttendancePage />);

    await editFirstRowContent("排他確認");
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(screen.getByLabelText("2026-07-01 始業").className).toContain(
        "cell-conflict",
      );
    });
  });

  it("保存APIの400はBackend入力チェックエラーを赤色領域に表示する", async () => {
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        saveError: {
          kind: "http",
          status: 400,
          body: {
            validationResults: [
              {
                attendanceDay: 3,
                field: "startTime",
                message: "必須です。",
              },
            ],
          },
        },
      }),
    );

    render(<AttendancePage />);

    await editFirstRowContent();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expectRedErrorMessage("7月3日 出勤時刻：必須です。");
      expect(screen.getByRole("heading", { name: "入力エラーがあります（1件）" })).toBeTruthy();
      expect(scrolledToErrorSummary()).toBe(true);
    });
    expectSaveApiErrorLog(400, { validationResults: expect.any(Array) });
  });

  it.each([
    {
      name: "ネットワークエラー",
      saveError: () => ({
        kind: "throw" as const,
        error: new TypeError("Failed to fetch"),
      }),
      expectedMessages: [
        "サーバーへ接続できませんでした。",
        "ネットワーク接続を確認して、再度お試しください。",
      ],
      hiddenMessages: ["Failed to fetch"],
      expectedStatus: null,
    },
    {
      name: "HTTP 401",
      saveError: () => ({
        kind: "http" as const,
        status: 401,
        body: { error: "token expired" },
      }),
      expectedMessages: [
        "ログインの有効期限が切れました。",
        "再度ログインしてください。",
      ],
      hiddenMessages: ["token expired"],
      expectedStatus: 401,
    },
    {
      name: "HTTP 403",
      saveError: () => ({
        kind: "http" as const,
        status: 403,
        body: { error: "forbidden" },
      }),
      expectedMessages: ["この操作を実行する権限がありません。"],
      hiddenMessages: ["forbidden"],
      expectedStatus: 403,
    },
    {
      name: "HTTP 404",
      saveError: () => ({
        kind: "http" as const,
        status: 404,
        body: { error: "not found" },
      }),
      expectedMessages: ["保存先が見つかりません。"],
      hiddenMessages: ["not found"],
      expectedStatus: 404,
    },
    {
      name: "HTTP 500",
      saveError: () => ({
        kind: "http" as const,
        status: 500,
        body: { error: "database error" },
      }),
      expectedMessages: [
        "サーバーでエラーが発生しました。",
        "しばらくしてから再度お試しください。",
        "（HTTP 500）",
      ],
      hiddenMessages: ["database error"],
      expectedStatus: 500,
    },
    {
      name: "タイムアウト",
      saveError: () => ({ kind: "throw" as const, error: timeoutError() }),
      expectedMessages: [
        "サーバーへ接続できませんでした。",
        "ネットワーク接続を確認して、再度お試しください。",
      ],
      hiddenMessages: ["The operation was aborted."],
      expectedStatus: null,
    },
    {
      name: "その他例外",
      saveError: () => ({
        kind: "throw" as const,
        error: new Error("unexpected save failure"),
      }),
      expectedMessages: ["保存に失敗しました。"],
      hiddenMessages: ["unexpected save failure"],
      expectedStatus: null,
    },
  ])(
    "保存APIの$nameは利用者向けメッセージだけを赤色領域に表示する",
    async ({ saveError, expectedMessages, hiddenMessages, expectedStatus }) => {
      vi.stubGlobal("fetch", createFetchMock({ saveError: saveError() }));

      render(<AttendancePage />);

      await editFirstRowContent();
      fireEvent.click(screen.getByRole("button", { name: "保存" }));

      await waitFor(() => {
        for (const message of expectedMessages) {
          expectRedErrorMessage(message);
        }
        for (const message of hiddenMessages) {
          expect(screen.queryByText(message, { exact: false })).toBeNull();
        }
        expect(screen.getByRole("heading", { name: "エラーがあります（1件）" })).toBeTruthy();
        expect(scrolledToErrorSummary()).toBe(true);
      });
      expectSaveApiErrorLog(expectedStatus);
    },
  );

  it("保存APIの500 detailは開発環境のみ赤色領域に表示する", async () => {
    process.env.NODE_ENV = "development";
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        saveError: {
          kind: "http",
          status: 500,
          body: {
            message: "保存処理でエラーが発生しました。",
            detail: "value too long for type character varying(20)",
          },
        },
      }),
    );

    render(<AttendancePage />);

    await editFirstRowContent();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expectRedErrorMessage("サーバーでエラーが発生しました。");
      expectRedErrorMessage("value too long for type character varying(20)");
    });
  });

  it("保存APIの500 detailは本番環境では表示しない", async () => {
    process.env.NODE_ENV = "production";
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        saveError: {
          kind: "http",
          status: 500,
          body: {
            message: "保存処理でエラーが発生しました。",
            detail: "value too long for type character varying(20)",
          },
        },
      }),
    );

    render(<AttendancePage />);

    await editFirstRowContent();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expectRedErrorMessage("サーバーでエラーが発生しました。");
      expect(screen.queryByText("value too long", { exact: false })).toBeNull();
    });
  });

  it("提出エラー時はBackendの検証結果を一覧とセル強調に反映する", async () => {
    vi.stubGlobal("fetch", createFetchMock({
      validationResultsOnSubmit: [
        {
          code: "E006",
          severity: "error",
          attendanceDay: 1,
          field: "workDescription",
          message: "必須です。",
        },
      ],
    }));

    render(<AttendancePage />);

    const content = await screen.findByLabelText("2026-07-01 作業内容");
    fireEvent.click(screen.getByRole("button", { name: "提出" }));

    await waitFor(() => {
      expect(screen.getByText("7月1日 備考：必須です。")).toBeTruthy();
      expect(content.className).toContain("error");
      expect(screen.getByRole("alert").className).toContain("attendance-error-summary");
      expect(screen.queryByRole("status")).toBeNull();
      expect(scrollIntoViewMock).toHaveBeenCalledWith({
        behavior: "smooth",
        block: "start",
      });
      expect(scrolledToErrorSummary()).toBe(true);
    });
  });

  it("排他エラー後は最新updatedAtをbaseUpdatedAtにして再保存できる", async () => {
    const savedPayloads: any[] = [];
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        conflictOnSave: "once",
        onSave(payload) {
          savedPayloads.push(payload);
        },
      }),
    );

    render(<AttendancePage />);

    const start = await screen.findByLabelText("2026-07-01 始業");
    await editFirstRowContent("排他確認");
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(start.className).toContain("cell-conflict");
    });

    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(savedPayloads).toHaveLength(2);
    });
    expect(savedPayloads[1].baseUpdatedAt).toBe("latest-at");
  });

  it("遅刻早退時間の範囲外は入力中でなくblur時に形式エラーにする", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    const lateEarly = await screen.findByLabelText("2026-07-01 遅刻早退時間");
    fireEvent.change(lateEarly, {
      target: { value: "1000" },
    });
    expect(screen.queryByText("-999.5以上999.5以下の数値で入力してください。", { exact: false })).toBeNull();
    fireEvent.blur(lateEarly);
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(
        screen.getByText("7月1日 遅刻早退時間：-999.5以上999.5以下の数値で入力してください。"),
      ).toBeTruthy();
      expect(screen.getByRole("alert").className).toContain("attendance-error-summary");
      expect(screen.queryByRole("status")).toBeNull();
      expect(scrollIntoViewMock).toHaveBeenCalledWith({
        behavior: "smooth",
        block: "start",
      });
      expect(scrolledToErrorSummary()).toBe(true);
    });
    expect(savedPayload).toBeNull();
  });

  it("遅刻早退時間の負の30分を保存APIに渡す", async () => {
    const onSave = vi.fn();
    vi.stubGlobal("fetch", createFetchMock({ onSave }));
    render(<AttendancePage />);

    const lateEarly = await screen.findByLabelText("2026-07-01 遅刻早退時間");
    fireEvent.change(lateEarly, { target: { value: "-30" } });
    fireEvent.blur(lateEarly);
    expect(lateEarly).toHaveProperty("value", "-30");
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => expect(onSave).toHaveBeenCalledWith(expect.objectContaining({
      changedRows: [expect.objectContaining({ attendanceDay: 1, lateEarlyMinutes: "-30" })],
    })));
  });

  it("退勤時刻が出勤時刻より前の業務エラーは保存時に表示する", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [{
          code: "TIME_ORDER",
          severity: "error",
          attendanceDay: 1,
          field: "endTime",
          message: "出勤時刻より前です。",
        }],
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    fireEvent.change(await screen.findByLabelText("2026-07-01 始業"), {
      target: { value: "18:00" },
    });
    fireEvent.change(screen.getByLabelText("2026-07-01 終業"), {
      target: { value: "09:00" },
    });
    expect(screen.queryByText("出勤時刻より前です。", { exact: false })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(screen.getAllByText("7月1日 退勤時刻：出勤時刻より前です。").length).toBeGreaterThan(0);
      expect(screen.getByRole("alert").className).toContain("attendance-error-summary");
      expect(screen.queryByRole("status")).toBeNull();
      expect(screen.getByRole("dialog")).toBeTruthy();
    });
    expect(savedPayload).not.toBeNull();
  });

  it("複数行エラーと同一行複数エラーを全件表示する", async () => {
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSubmit: [
          {
            attendanceDay: 3,
            field: "startTime",
            message: "必須です。",
          },
          {
            attendanceDay: 3,
            field: "endTime",
            message: "必須です。",
          },
          {
            attendanceDay: 5,
            field: "workTypeCode",
            message: "選択してください。",
          },
        ],
      }),
    );

    render(<AttendancePage />);

    await screen.findByLabelText("2026-07-01 作業内容");
    fireEvent.click(screen.getByRole("button", { name: "提出" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "入力エラーがあります（3件）" })).toBeTruthy();
      expect(screen.getByText("7月3日 出勤時刻：必須です。")).toBeTruthy();
      expect(screen.getByText("7月3日 退勤時刻：必須です。")).toBeTruthy();
      expect(screen.getByText("7月5日 勤務区分：選択してください。")).toBeTruthy();
      expect(screen.getByRole("alert").className).toContain("attendance-error-summary");
      expect(screen.queryByRole("status")).toBeNull();
    });
  });

  it("20件以上のエラーを赤色一覧内に全件表示する", async () => {
    const validationResults = Array.from({ length: 22 }, (_, index) => ({
      attendanceDay: index + 1,
      field: index % 2 === 0 ? "startTime" : "endTime",
      message: "必須です。",
    }));
    vi.stubGlobal("fetch", createFetchMock({ validationResultsOnSubmit: validationResults }));

    render(<AttendancePage />);

    await screen.findByLabelText("2026-07-01 作業内容");
    fireEvent.click(screen.getByRole("button", { name: "提出" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "入力エラーがあります（22件）" })).toBeTruthy();
      expect(screen.getByText("7月1日 出勤時刻：必須です。")).toBeTruthy();
      expect(screen.getByText("7月22日 退勤時刻：必須です。")).toBeTruthy();
      expect(screen.getByRole("alert").querySelector(".attendance-error-list")).toBeTruthy();
      expect(screen.queryByRole("status")).toBeNull();
    });
  });

  it("重複メッセージは1件にまとめて表示する", async () => {
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSubmit: [
          { attendanceDay: 3, field: "startTime", message: "必須です。" },
          { attendanceDay: 3, field: "startTime", message: "必須です。" },
        ],
      }),
    );

    render(<AttendancePage />);

    await screen.findByLabelText("2026-07-01 作業内容");
    fireEvent.click(screen.getByRole("button", { name: "提出" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "入力エラーがあります（1件）" })).toBeTruthy();
      expect(screen.getAllByText("7月3日 出勤時刻：必須です。")).toHaveLength(1);
    });
  });

  it("画面最下部から保存しても赤色エラー一覧の先頭へスクロールする", async () => {
    vi.stubGlobal("fetch", createFetchMock());
    window.scrollTo(0, 99999);

    render(<AttendancePage />);

    const lateEarly = await screen.findByLabelText("2026-07-01 遅刻早退時間");
    fireEvent.change(lateEarly, {
      target: { value: "1000" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(scrolledToErrorSummary()).toBe(true);
      expect(scrollIntoViewMock).toHaveBeenCalledWith({
        behavior: "smooth",
        block: "start",
      });
    });
  });

  it("エラー一覧領域だけがスクロールするCSSを持つ", () => {
    const css = readFileSync(resolve(process.cwd(), "app/globals.css"), "utf8");

    expect(css).toContain(".attendance-error-list");
    expect(css).toContain("max-height: min(42vh, 360px);");
    expect(css).toContain("overflow-y: auto;");
    expect(css).toContain("scroll-margin-top: calc(var(--app-header-height) + 72px);");
  });

  it("draft以外の状態では入力不可として表示する", async () => {
    vi.stubGlobal("fetch", createFetchMock({ status: "submitted" }));

    render(<AttendancePage />);

    const content = await screen.findByLabelText("2026-07-01 作業内容");

    expect(content).toHaveProperty("disabled", true);
    expect(content.className).toContain("cell-disabled");
    expect(screen.queryByRole("button", { name: "保存" })).toBeNull();
    expect(screen.getByRole("button", { name: "編集再開" })).toBeTruthy();
  });

  it("E001通常勤務時間未設定のBackendエラーを通常勤務時間として表示する", async () => {
    vi.stubGlobal("fetch", createFetchMock({
      validationResultsOnSubmit: [
        {
          code: "E001",
          severity: "error",
          attendanceDay: 1,
          field: "normal_work_time",
          message: "通常勤務時間が設定されていません。",
        },
      ],
    }));

    render(<AttendancePage />);

    await screen.findByLabelText("2026-07-01 作業内容");
    fireEvent.click(screen.getByRole("button", { name: "提出" }));

    await waitFor(() => {
      expectRedErrorMessage("7月1日 通常勤務時間：通常勤務時間が設定されていません。");
      expect(screen.getByRole("heading", { name: "入力エラーがあります（1件）" })).toBeTruthy();
    });
  });

  it("E008は入力中に表示せず保存時のBackend確認で始業時刻を強調する", async () => {
    let saveCount = 0;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [
          {
            code: "E008",
            severity: "error",
            attendanceDay: 1,
            field: "start_time",
            message: "勤務時間は入力できません。",
          },
        ],
        onSave() {
          saveCount += 1;
        },
      }),
    );
    render(<AttendancePage />);

    const workType = await screen.findByLabelText("2026-07-01 勤務区分");
    fireEvent.change(workType, { target: { value: "ABSENCE" } });
    expect(screen.queryByText("勤務時間は入力できません。", { exact: false })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expectRedErrorMessage("7月1日 出勤時刻：勤務時間は入力できません。");
      expect(screen.getByLabelText("2026-07-01 始業").className).toContain("error");
      expect(screen.getByRole("dialog")).toBeTruthy();
    });
    expect(saveCount).toBe(1);
  });

  it("E008確認をキャンセルすると保存せず、始業修正後に通常保存できる", async () => {
    const savedPayloads: any[] = [];
    vi.stubGlobal("fetch", createFetchMock({
      validationResultsOnSave(payload) {
        const row = payload.changedRows.find((item: any) => item.attendanceDay === 1);
        return row?.workTypeCode === "ABSENCE" && row?.startTime
          ? [{
              code: "E008",
              severity: "error",
              attendanceDay: 1,
              field: "startTime",
              message: "勤務時間は入力できません。",
            }]
          : [];
      },
      onSave(payload) {
        savedPayloads.push(payload);
      },
    }));
    render(<AttendancePage />);

    const workType = await screen.findByLabelText("2026-07-01 勤務区分");
    const startTime = screen.getByLabelText("2026-07-01 始業");
    fireEvent.change(workType, { target: { value: "ABSENCE" } });
    fireEvent.change(screen.getByLabelText("2026-07-01 終業"), {
      target: { value: "17:00" },
    });
    fireEvent.change(screen.getByLabelText("2026-07-01 休憩"), {
      target: { value: "0" },
    });
    expect(screen.queryByText("勤務時間は入力できません。", { exact: false })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await screen.findByRole("dialog");
    expect(screen.getAllByText("7月1日 出勤時刻：勤務時間は入力できません。").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: "キャンセル" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByText("保存しました。")).toBeNull();
    expect(startTime.className).toContain("cell-dirty");

    fireEvent.change(startTime, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));
    await waitFor(() => {
      expect(screen.getByText("保存しました。")).toBeTruthy();
    });
    expect(savedPayloads).toHaveLength(2);
  });

  it("保存時の複数日E008を一覧表示し、修正済みの日だけ確認対象から外す", async () => {
    vi.stubGlobal("fetch", createFetchMock({
      validationResultsOnSave(payload) {
        return payload.changedRows
          .filter((item: any) => item.workTypeCode === "ABSENCE" && item.startTime)
          .map((item: any) => ({
            code: "E008",
            severity: "error",
            attendanceDay: item.attendanceDay,
            field: "startTime",
            message: "勤務時間は入力できません。",
          }));
      },
    }));
    render(<AttendancePage />);

    const firstWorkType = await screen.findByLabelText("2026-07-01 勤務区分");
    const secondWorkType = screen.getByLabelText("2026-07-02 勤務区分");
    fireEvent.change(firstWorkType, { target: { value: "ABSENCE" } });
    fireEvent.change(screen.getByLabelText("2026-07-02 始業"), {
      target: { value: "09:00" },
    });
    fireEvent.change(secondWorkType, { target: { value: "ABSENCE" } });
    expect(screen.queryByText("勤務時間は入力できません。", { exact: false })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await screen.findByRole("dialog");
    expect(screen.getAllByText("7月1日 出勤時刻：勤務時間は入力できません。").length).toBeGreaterThan(0);
    expect(screen.getAllByText("7月2日 出勤時刻：勤務時間は入力できません。").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: "キャンセル" }));
    fireEvent.change(firstWorkType, { target: { value: "SHIFT" } });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await screen.findByRole("dialog");
    await waitFor(() => {
      expect(screen.queryByText("7月1日 出勤時刻：勤務時間は入力できません。")).toBeNull();
      expect(screen.getAllByText("7月2日 出勤時刻：勤務時間は入力できません。").length).toBeGreaterThan(0);
      expect(screen.getByLabelText("2026-07-02 始業").className).toContain("error");
    });
  });

  it("始業空欄で終業・休憩だけ入力した欠勤はE008なしで保存APIを呼ぶ", async () => {
    let saveCount = 0;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        onSave() {
          saveCount += 1;
        },
      }),
    );
    render(<AttendancePage />);

    const workType = await screen.findByLabelText("2026-07-02 勤務区分");
    fireEvent.change(workType, { target: { value: "ABSENCE" } });
    fireEvent.change(screen.getByLabelText("2026-07-02 終業"), {
      target: { value: "18:00" },
    });
    fireEvent.change(screen.getByLabelText("2026-07-02 休憩"), {
      target: { value: "0" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(saveCount).toBe(1);
      expect(screen.getByText("保存しました。")).toBeTruthy();
    });
    expect(screen.queryByText("勤務時間は入力できません。", { exact: false })).toBeNull();
  });

  it("E003は入力中に表示せず保存時のBackend確認で入力値を保持する", async () => {
    let saveCount = 0;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [{
          code: "E003",
          severity: "error",
          attendanceDay: 1,
          field: "actual_work_minutes",
          message: "5分単位で入力してください。",
        }],
        onSave() {
          saveCount += 1;
        },
      }),
    );
    render(<AttendancePage />);

    await editE003Row(1, { endTime: "17:07" });
    expect(screen.queryByText("5分単位で入力してください。", { exact: false })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expectRedErrorMessage("7月1日 実働時間：5分単位で入力してください。");
      expect(screen.getByRole("dialog")).toBeTruthy();
    });
    expect(saveCount).toBe(1);
    expect(screen.getByLabelText("2026-07-01 終業")).toHaveProperty("value", "17:07");
    expect(screen.getByLabelText("2026-07-01 終業").className).toContain("cell-dirty");
    expect(screen.queryByText("保存しました。")).toBeNull();
  });

  it("15分単位警告は保存時に確認し明示承認後に下書き保存する", async () => {
    let saveCount = 0;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [{
          code: "WARNING_15_MINUTES",
          severity: "warning",
          attendanceDay: 1,
          field: "actual_work_minutes",
          message: "実働時間が15分単位ではありません。",
        }],
        onSave() {
          saveCount += 1;
        },
      }),
    );
    render(<AttendancePage />);

    await editE003Row(1, { endTime: "17:05" });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(saveCount).toBe(1);
      expect(
        screen.getByRole("heading", { name: "確認が必要な項目があります（1件）" }),
      ).toBeTruthy();
      expect(screen.getAllByText("7月1日 実働時間：実働時間が15分単位ではありません。").length).toBeGreaterThan(0);
      expect(screen.getByRole("dialog")).toBeTruthy();
    });
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText("保存しました。")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "内容を承認して下書き保存" }));
    await waitFor(() => {
      expect(saveCount).toBe(2);
      expect(screen.getByText("保存しました。")).toBeTruthy();
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  it("保存前E003は終業未入力なら保留して保存する", async () => {
    let saveCount = 0;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        onSave() {
          saveCount += 1;
        },
      }),
    );
    render(<AttendancePage />);

    await editE003Row(1, { endTime: "" });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(saveCount).toBe(1);
      expect(screen.getByText("保存しました。")).toBeTruthy();
    });
    expect(screen.queryByText("5分単位で入力してください。", { exact: false })).toBeNull();
  });

  it("複数変更行のE003は保存時に確認し未承認では下書き保存しない", async () => {
    let saveCount = 0;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [{
          code: "E003",
          severity: "error",
          attendanceDay: 2,
          field: "actualWorkMinutes",
          message: "5分単位で入力してください。",
        }],
        onSave() {
          saveCount += 1;
        },
      }),
    );
    render(<AttendancePage />);

    await editE003Row(1, { endTime: "17:00" });
    await editE003Row(2, {
      startTime: "09:00",
      endTime: "17:07",
      breakMinutes: "60",
      workDescription: "作業",
    });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expectRedErrorMessage("7月2日 実働時間：5分単位で入力してください。");
      expect(screen.getByRole("dialog")).toBeTruthy();
    });
    expect(saveCount).toBe(1);
    fireEvent.click(screen.getByRole("button", { name: "キャンセル" }));
    expect(screen.queryByText("保存しました。")).toBeNull();
    expect(screen.getByLabelText("2026-07-01 終業")).toHaveProperty("value", "17:00");
    expect(screen.getByLabelText("2026-07-02 終業")).toHaveProperty("value", "17:07");
  });

  it("E003実働時間単位のBackendエラーを実働時間として表示する", async () => {
    vi.stubGlobal("fetch", createFetchMock({
      validationResultsOnSubmit: [
        {
          code: "E003",
          severity: "error",
          attendanceDay: 1,
          field: "actual_work_minutes",
          message: "5分単位で入力してください。",
        },
      ],
    }));

    render(<AttendancePage />);

    await screen.findByLabelText("2026-07-01 作業内容");
    fireEvent.click(screen.getByRole("button", { name: "提出" }));

    await waitFor(() => {
      expectRedErrorMessage("7月1日 実働時間：5分単位で入力してください。");
      expect(screen.getByRole("heading", { name: "入力エラーがあります（1件）" })).toBeTruthy();
    });
  });

  it("E014振休8時間未満のBackend警告を警告一覧に表示する", async () => {
    vi.stubGlobal("fetch", createFetchMock({
      validationResultsOnSubmit: [
        {
          code: "E014",
          severity: "warning",
          attendanceDay: 1,
          field: "actual_work_minutes",
          message: "勤務時間が8時間未満です。",
        },
      ],
    }));

    render(<AttendancePage />);

    await screen.findByLabelText("2026-07-01 作業内容");
    fireEvent.click(screen.getByRole("button", { name: "提出" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "確認が必要な項目があります（1件）" })).toBeTruthy();
      expect(screen.getByText("7月1日 実働時間：勤務時間が8時間未満です。")).toBeTruthy();
      expect(screen.queryByRole("alert")).toBeNull();
    });
  });

  it("E019対象年のBackendエラーを日付なしで表示する", async () => {
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        saveError: {
          kind: "http",
          status: 400,
          body: {
            validationResults: [
              {
                code: "E019",
                severity: "error",
                attendanceDay: null,
                field: "target_year",
                message: "対象年が不正です。",
              },
            ],
          },
        },
      }),
    );

    render(<AttendancePage />);

    await editFirstRowContent();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expectRedErrorMessage("対象年：対象年が不正です。");
      expect(screen.queryByText("7月", { exact: false })).toBeNull();
    });
  });

  it("E020対象月のBackendエラーを日付なしで表示する", async () => {
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        saveError: {
          kind: "http",
          status: 400,
          body: {
            validationResults: [
              {
                code: "E020",
                severity: "error",
                attendanceDay: null,
                field: "target_month",
                message: "対象月が不正です。",
              },
            ],
          },
        },
      }),
    );

    render(<AttendancePage />);

    await editFirstRowContent();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expectRedErrorMessage("対象月：対象月が不正です。");
      expect(screen.queryByText("7月", { exact: false })).toBeNull();
    });
  });

  it("Backendの勤務時間集計結果を集計欄に表示する", async () => {
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        configureMonthly(monthly) {
          return {
            ...monthly,
            summary: {
              totalWorkDays: 2,
              normalWorkDays: 1,
              holidayWorkDays: 1,
              absenceDays: 1,
              paidLeaveDays: 0.5,
              totalActualWorkMinutes: 615,
              lateEarlyMinutes: 1.5,
              midnightMinutes: 90,
            },
          };
        },
      }),
    );

    render(<AttendancePage />);

    await screen.findByLabelText("2026-07-01 作業内容");

    expect(infoValue("総勤務日数")).toBe("2");
    expect(infoValue("通常出勤")).toBe("1");
    expect(infoValue("休日出勤")).toBe("1");
    expect(infoValue("欠勤")).toBe("1");
    expect(infoValue("有休")).toBe("0.5");
    expect(infoValue("総実働")).toBe("10:15");
    expect(infoValue("遅刻早退")).toBe("1.5");
    expect(infoValue("深夜")).toBe("1:30");
  });

  it("Backend算出の深夜勤務時間を日別行に表示する", async () => {
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        configureMonthly(monthly) {
          return {
            ...monthly,
            rows: monthly.rows.map((row) =>
              row.attendanceDay === 1
                ? { ...row, midnightMinutes: 90 }
                : row,
            ),
          };
        },
      }),
    );

    render(<AttendancePage />);

    const row = await rowForDay("2026-07-01");

    const midnight = within(row.cells[10]);
    expect(midnight.getByRole("img", { name: "深夜勤務あり" }).textContent).toBe("○");
    expect(midnight.getByText("1:30")).toBeTruthy();
  });

  it("休日区分と休日行スタイルをBackend結果どおり表示する", async () => {
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        configureMonthly(monthly) {
          return {
            ...monthly,
            rows: monthly.rows.map((row) => {
              if (row.attendanceDay === 1) return { ...row, holidayFlag: 1 };
              if (row.attendanceDay === 2) return { ...row, holidayFlag: 3 };
              return row;
            }),
          };
        },
      }),
    );

    render(<AttendancePage />);

    const saturdayRow = await rowForDay("2026-07-01");
    const sundayRow = await rowForDay("2026-07-02");

    expect(saturdayRow.cells[2].textContent).toBe("1");
    expect(saturdayRow.className).toContain("attendance-row-saturday");
    expect(sundayRow.cells[2].textContent).toBe("3");
    expect(sundayRow.className).toContain("attendance-row-sunday");
  });

  it("編集再開後は入力可能状態に戻り保存できる", async () => {
    const calls: string[] = [];
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        status: "submitted",
        onRequest(url, init) {
          if (init?.method === "POST") calls.push(url);
        },
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    const disabledContent = await screen.findByLabelText("2026-07-01 作業内容");
    expect(disabledContent).toHaveProperty("disabled", true);

    fireEvent.click(screen.getByRole("button", { name: "編集再開" }));

    await waitFor(() => {
      expect(screen.getByRole("status").textContent).toContain("編集再開しました。");
      expect(screen.getByLabelText("2026-07-01 作業内容")).toHaveProperty("disabled", false);
      expect(screen.getByRole("button", { name: "保存" })).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("2026-07-01 作業内容"), {
      target: { value: "編集再開後の作業" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(savedPayload?.changedRows).toHaveLength(1);
    });
    expect(savedPayload.changedRows[0]).toMatchObject({
      attendanceDay: 1,
      workDescription: "編集再開後の作業",
    });
    expect(calls).toEqual([
      "http://api.example.test/api/attendance/monthly/unlock",
      "http://api.example.test/api/attendance/monthly",
    ]);
  });

  it("E015休憩不足は入力中に表示せず保存時のBackend確認に表示する", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [{
          code: "E015",
          severity: "error",
          attendanceDay: 1,
          field: "breakMinutes",
          message: "基準の休憩時間に達していません。",
        }],
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    const breakInput = await waitFor(() => {
      const input = document.getElementById("attendance-cell-1-breakMinutes");
      expect(input).toBeTruthy();
      return input as HTMLInputElement;
    });
    fireEvent.change(breakInput, {
      target: { value: "0" },
    });
    expect(screen.queryByText("基準の休憩時間に達していません。", { exact: false })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(screen.getByRole("alert").textContent).toContain(
        "基準の休憩時間に達していません。",
      );
      expect(screen.getByRole("dialog")).toBeTruthy();
      expect(breakInput.className).toContain("error");
    });
    expect(savedPayload).not.toBeNull();
  });

  it("E004通常勤務の始業不一致は入力中に表示せず保存時に確認する", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [{
          code: "E004",
          severity: "error",
          attendanceDay: 1,
          field: "startTime",
          message: "通常勤務開始時刻と一致しません。",
        }],
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    const start = await screen.findByLabelText("2026-07-01 始業");
    fireEvent.change(start, {
      target: { value: "10:00" },
    });
    expect(screen.queryByText("通常勤務開始時刻と一致しません。", { exact: false })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expectRedErrorMessage("7月1日 出勤時刻：通常勤務開始時刻と一致しません。");
      expect(start.className).toContain("error");
      expect(screen.getByRole("dialog")).toBeTruthy();
    });
    expect(savedPayload).not.toBeNull();
  });

  it("E005早退のVBA休憩補正後の終業不足は保存時に確認する", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [{
          code: "E005",
          severity: "error",
          attendanceDay: 1,
          field: "endTime",
          message: "通常勤務終了時刻と一致しません。",
        }],
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    fireEvent.change(await screen.findByLabelText("2026-07-01 勤務区分"), {
      target: { value: "EARLY" },
    });
    const end = screen.getByLabelText("2026-07-01 終業");
    fireEvent.change(end, {
      target: { value: "14:59" },
    });
    fireEvent.change(screen.getByLabelText("2026-07-01 休憩"), {
      target: { value: "0" },
    });
    fireEvent.change(screen.getByLabelText("2026-07-01 遅刻早退時間"), {
      target: { value: "120" },
    });
    expect(screen.queryByText("通常勤務終了時刻と一致しません。", { exact: false })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expectRedErrorMessage("7月1日 退勤時刻：通常勤務終了時刻と一致しません。");
      expect(end.className).toContain("error");
      expect(screen.getByRole("dialog")).toBeTruthy();
    });
    expect(savedPayload).not.toBeNull();
  });

  it("E005早退のVBA休憩補正後に終業が基準到達なら保存前チェックを通過する", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    fireEvent.change(await screen.findByLabelText("2026-07-01 勤務区分"), {
      target: { value: "EARLY" },
    });
    fireEvent.change(screen.getByLabelText("2026-07-01 終業"), {
      target: { value: "15:00" },
    });
    fireEvent.change(screen.getByLabelText("2026-07-01 休憩"), {
      target: { value: "0" },
    });
    fireEvent.change(screen.getByLabelText("2026-07-01 遅刻早退時間"), {
      target: { value: "120" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(savedPayload?.changedRows).toHaveLength(1);
    });
    expect(savedPayload.changedRows[0]).toMatchObject({
      attendanceDay: 1,
      workTypeCode: "EARLY",
      endTime: "15:00",
      breakMinutes: "0",
      lateEarlyMinutes: "120",
    });
    expect(screen.queryByText("7月1日 退勤時刻：通常勤務終了時刻と一致しません。")).toBeNull();
  });

  it("E006休日の作業内容不足は入力中に表示せず保存時に確認する", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [{
          code: "E006",
          severity: "error",
          attendanceDay: 1,
          field: "workDescription",
          message: "必須です。",
        }],
        configureMonthly(monthly) {
          return {
            ...monthly,
            rows: monthly.rows.map((row) =>
              row.attendanceDay === 1
                ? { ...row, holidayFlag: 1, workDescription: "" }
                : row,
            ),
          };
        },
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    const content = await screen.findByLabelText("2026-07-01 作業内容");
    fireEvent.change(content, {
      target: { value: " " },
    });
    expect(screen.queryByText("7月1日 備考：必須です。")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expectRedErrorMessage("7月1日 備考：必須です。");
      expect(content.className).toContain("error");
      expect(screen.getByRole("dialog")).toBeTruthy();
    });
    expect(savedPayload).not.toBeNull();
  });

  it("E006休日で勤務区分空欄かつ始業空欄なら作業内容不足を出さない", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        configureMonthly(monthly) {
          return {
            ...monthly,
            rows: monthly.rows.map((row) =>
              row.attendanceDay === 1
                ? {
                    ...row,
                    holidayFlag: 1,
                    startTime: "",
                    workDescription: "",
                  }
                : row,
            ),
          };
        },
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    fireEvent.change(await screen.findByLabelText("2026-07-01 作業内容"), {
      target: { value: " " },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(savedPayload?.changedRows).toHaveLength(1);
    });
    expect(screen.queryByText("7月1日 備考：必須です。")).toBeNull();
  });

  it("E017振休の休憩不足は保存時に警告確認し承認後に保存する", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [{
          code: "E017",
          severity: "warning",
          attendanceDay: 1,
          field: "breakMinutes",
          message: "基準の休憩時間に達していません。",
        }],
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    fireEvent.change(await screen.findByLabelText("2026-07-01 勤務区分"), {
      target: { value: "COMP_LEAVE" },
    });
    const breakInput = screen.getByLabelText("2026-07-01 休憩");
    fireEvent.change(breakInput, {
      target: { value: "0" },
    });
    expect(screen.queryByText("基準の休憩時間に達していません。", { exact: false })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(savedPayload?.changedRows).toHaveLength(1);
      expect(screen.getByRole("dialog")).toBeTruthy();
      expect(breakInput.className).toContain("warning");
    });
    expect(screen.queryByText("保存しました。")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "内容を承認して下書き保存" }));
    await waitFor(() => expect(screen.getByText("保存しました。")).toBeTruthy());
    expect(savedPayload.changedRows[0]).toMatchObject({
      attendanceDay: 1,
      workTypeCode: "COMP_LEAVE",
      breakMinutes: "0",
    });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("E006対象勤務区分で作業内容が入力済みなら保存前チェックを通過する", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    const workType = await screen.findByLabelText("2026-07-01 勤務区分");
    fireEvent.change(workType, {
      target: { value: "AM_LEAVE" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(savedPayload?.changedRows).toHaveLength(1);
    });
    expect(savedPayload.changedRows[0]).toMatchObject({
      attendanceDay: 1,
      workTypeCode: "AM_LEAVE",
      workDescription: "作業",
    });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("E006対象勤務区分の作業内容空欄は保存時に確認する", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        validationResultsOnSave: [{
          code: "E006",
          severity: "error",
          attendanceDay: 1,
          field: "workDescription",
          message: "必須です。",
        }],
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    const workType = await screen.findByLabelText("2026-07-01 勤務区分");
    const content = screen.getByLabelText("2026-07-01 作業内容");
    fireEvent.change(workType, {
      target: { value: "AM_LEAVE" },
    });
    fireEvent.change(content, {
      target: { value: "" },
    });
    expect(screen.queryByText("7月1日 備考：必須です。")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(screen.getAllByText("7月1日 備考：必須です。").length).toBeGreaterThan(0);
      expect(content.className).toContain("error");
      expect(screen.getByRole("alert").className).toContain("attendance-error-summary");
      expect(scrolledToErrorSummary()).toBe(true);
      expect(screen.getByRole("dialog")).toBeTruthy();
    });
    expect(savedPayload).not.toBeNull();
  });

  it("E006対象外勤務区分では作業内容が空欄でも保存前E006を出さない", async () => {
    let savedPayload: any = null;
    vi.stubGlobal(
      "fetch",
      createFetchMock({
        onSave(payload) {
          savedPayload = payload;
        },
      }),
    );

    render(<AttendancePage />);

    const workType = await screen.findByLabelText("2026-07-01 勤務区分");
    fireEvent.change(workType, {
      target: { value: "PAID_LEAVE" },
    });
    fireEvent.change(screen.getByLabelText("2026-07-01 作業内容"), {
      target: { value: "" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(savedPayload?.changedRows).toHaveLength(1);
    });
    expect(savedPayload.changedRows[0]).toMatchObject({
      attendanceDay: 1,
      workTypeCode: "PAID_LEAVE",
      workDescription: "",
    });
    expect(screen.queryByText("7月1日 備考：必須です。")).toBeNull();
  });
});

function scrolledToErrorSummary() {
  return scrollIntoViewMock.mock.contexts.some((context) =>
    context instanceof HTMLElement &&
    context.classList.contains("attendance-error-summary"),
  );
}

async function editFirstRowContent(value = "保存エラー確認") {
  const content = await screen.findByLabelText("2026-07-01 作業内容");
  fireEvent.change(content, {
    target: { value },
  });
}

function expectRedErrorMessage(message: string) {
  const alert = screen.getByRole("alert");
  expect(alert.className).toContain("attendance-error-summary");
  expect(alert.textContent).toContain(message);
  expect(screen.queryByRole("status")).toBeNull();
}

function expectSaveApiErrorLog(
  httpStatus: number | null,
  responseBody?: unknown,
) {
  expect(consoleErrorMock).toHaveBeenCalledWith(
    "Attendance save API error",
    expect.objectContaining({
      error: expect.anything(),
      httpStatus,
      responseBody: responseBody ?? (httpStatus === null ? null : expect.anything()),
      apiUrl: "http://api.example.test/api/attendance/monthly",
    }),
  );
}

async function editE003Row(
  attendanceDay: number,
  values: {
    startTime?: string;
    endTime?: string;
    breakMinutes?: string;
    workDescription?: string;
  },
) {
  const date = `2026-07-${String(attendanceDay).padStart(2, "0")}`;
  const workType = await screen.findByLabelText(`${date} 勤務区分`);
  fireEvent.change(workType, { target: { value: "SHIFT" } });
  if (values.workDescription !== undefined) {
    fireEvent.change(screen.getByLabelText(`${date} 作業内容`), {
      target: { value: values.workDescription },
    });
  }
  if (values.startTime !== undefined) {
    fireEvent.change(screen.getByLabelText(`${date} 始業`), {
      target: { value: values.startTime },
    });
  }
  if (values.endTime !== undefined) {
    fireEvent.change(screen.getByLabelText(`${date} 終業`), {
      target: { value: values.endTime },
    });
  }
  if (values.breakMinutes !== undefined) {
    fireEvent.change(screen.getByLabelText(`${date} 休憩`), {
      target: { value: values.breakMinutes },
    });
  }
}

function infoValue(label: string) {
  const labelElement = screen
    .getAllByText(label)
    .find((element) => element.closest(".attendance-info-item"));
  expect(labelElement).toBeTruthy();
  const container = labelElement?.closest(".attendance-info-item");
  expect(container).toBeTruthy();
  return within(container as HTMLElement).getByText((_, element) =>
    element?.tagName.toLowerCase() === "strong",
  ).textContent;
}

async function rowForDay(dayLabel: string) {
  const dayCell = await screen.findByText(dayLabel);
  const row = dayCell.closest("tr");
  expect(row).toBeTruthy();
  return row as HTMLTableRowElement;
}

function timeoutError() {
  const error = new Error("The operation was aborted.");
  error.name = "AbortError";
  return error;
}

function createFetchMock(options?: {
  conflictOnSave?: boolean | "once";
  status?: "draft" | "validated" | "submitted" | "approved" | "confirmed";
  saveError?: SaveApiFailure;
  validationResultsOnSave?: any[] | ((payload: any) => any[]);
  validationErrorOnSubmit?: boolean;
  validationResultsOnSubmit?: any[];
  configureMonthly?: (monthly: ReturnType<typeof monthlyBody>) => ReturnType<typeof monthlyBody>;
  onSave?: (payload: any) => void;
  onRequest?: (url: string, init?: RequestInit) => void;
}) {
  let monthly = monthlyBody();
  if (options?.status) {
    monthly = {
      ...monthly,
      header: {
        ...monthly.header,
        status: options.status,
        printable: options.status !== "draft",
      },
    };
  }
  if (options?.configureMonthly) {
    monthly = options.configureMonthly(monthly);
  }
  let conflictReturned = false;

  return vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    options?.onRequest?.(url, init);

    if (url.endsWith("/auth/me")) {
      return jsonResponse({
        authenticated: true,
        user: { user_id: "0000000001", employee_id: "U001", role_id: "USER" },
      });
    }

    if (url.includes("/api/attendance/work-types")) {
      return jsonResponse({
        success: true,
        workTypes: workTypeFixtures,
      });
    }

    if (url.includes("/api/attendance/monthly/submit")) {
      if (options?.validationResultsOnSubmit) {
        return jsonResponse(
          {
            ...monthly,
            success: false,
            errors: options.validationResultsOnSubmit,
            validationResults: options.validationResultsOnSubmit,
          },
          400,
        );
      }

      if (options?.validationErrorOnSubmit) {
        return jsonResponse(
          {
            ...monthly,
            success: false,
            validationResults: [
              {
                code: "E006",
                severity: "error",
                attendanceDay: 1,
                field: "workDescription",
                message: "1日の作業内容が未入力です。",
              },
            ],
          },
          400,
        );
      }

      monthly = {
        ...monthly,
        success: true,
        header: {
          ...monthly.header,
          status: "submitted",
          updatedAt: "submitted-at",
        },
      };
      return jsonResponse(monthly);
    }

    if (url.includes("/api/attendance/monthly/unlock") && init?.method === "POST") {
      monthly = {
        ...monthly,
        header: {
          ...monthly.header,
          status: "draft",
          printable: false,
          updatedAt: "unlocked-at",
        },
        validationResults: [],
      };
      return jsonResponse(monthly);
    }

    if (url.endsWith("/api/attendance/monthly") && init?.method === "POST") {
      const payload = JSON.parse(String(init.body));
      options?.onSave?.(payload);

      if (options?.saveError?.kind === "throw") {
        return Promise.reject(options.saveError.error);
      }

      if (options?.saveError?.kind === "http") {
        return jsonResponse(options.saveError.body ?? {}, options.saveError.status);
      }

      if (
        options?.conflictOnSave &&
        (options.conflictOnSave !== "once" || !conflictReturned)
      ) {
        conflictReturned = true;
        return jsonResponse(
          {
            success: false,
            error: "他の更新があります。最新内容を確認してください。",
            latestHeader: { ...monthly.header, updatedAt: "latest-at" },
            latestRows: monthly.rows,
            conflictCells: [
              {
                attendanceDay: 1,
                field: "startTime",
                latestValue: "09:00",
                submittedValue: "10:00",
              },
            ],
          },
          409,
        );
      }

      const saveValidationResults =
        typeof options?.validationResultsOnSave === "function"
          ? options.validationResultsOnSave(payload)
          : options?.validationResultsOnSave ?? [];
      if (
        saveValidationResults.length > 0 &&
        payload.confirmBusinessErrors !== true
      ) {
        return jsonResponse(
          {
            success: false,
            confirmationRequired: true,
            errors: saveValidationResults.filter(
              (result: any) => result.severity !== "warning",
            ),
            validationResults: saveValidationResults,
          },
          409,
        );
      }

      monthly = {
        ...monthly,
        header: { ...monthly.header, updatedAt: "saved-at" },
        rows: monthly.rows.map((row) => {
          const changed = payload.changedRows.find(
            (item: any) => item.attendanceDay === row.attendanceDay,
          );
          return changed ? { ...row, ...changed } : row;
        }),
        validationResults: saveValidationResults,
      };
      return jsonResponse(monthly);
    }

    if (url.includes("/api/attendance/monthly")) {
      return jsonResponse(monthly);
    }

    return jsonResponse({ success: true });
  });
}

function jsonResponse(body: any, status = 200) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  });
}

function monthlyBody() {
  return {
    success: true,
    header: {
      id: "h1",
      userId: "0000000001",
      employeeNo: "U001",
      employeeName: "山田 太郎",
      workplace: "東京本社",
      department: "一般ユーザ",
      targetYear: 2026,
      targetMonth: 7,
      status: "draft",
      completionLabel: null,
      printable: false,
      updatedAt: "base-at",
    },
    normalWorkTime: [
      {
        effectiveFromDay: 1,
        effectiveToDay: 31,
        startTime: "09:00",
        endTime: "18:00",
        breakMinutes: 60,
      },
    ],
    rows: [
      {
        id: "r1",
        attendanceDay: 1,
        dayOfWeek: "水",
        holidayFlag: 0,
        startTime: "09:00",
        endTime: "18:00",
        breakMinutes: "60",
        actualWorkMinutes: 480,
        workTypeCode: "",
        workDescription: "作業",
        lateEarlyMinutes: "",
        midnightMinutes: 0,
        warningFlag: false,
      },
      {
        id: "r2",
        attendanceDay: 2,
        dayOfWeek: "木",
        holidayFlag: 0,
        startTime: "",
        endTime: "",
        breakMinutes: "",
        actualWorkMinutes: null,
        workTypeCode: "",
        workDescription: "",
        lateEarlyMinutes: "",
        midnightMinutes: 0,
        warningFlag: false,
      },
    ],
    summary: {
      totalWorkDays: 1,
      normalWorkDays: 1,
      holidayWorkDays: 0,
      absenceDays: 0,
      paidLeaveDays: 0,
      totalActualWorkMinutes: 480,
      lateEarlyMinutes: 0,
      midnightMinutes: 0,
    },
    validationResults: [],
  };
}
