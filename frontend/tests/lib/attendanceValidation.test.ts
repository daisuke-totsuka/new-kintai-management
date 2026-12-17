import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  hasBreakShortageByVbaRule,
  requiredBreakMinutesByVbaRule,
  validateE003WorkTimeUnit,
  validateNormalWorkTimeDifferences,
  type AttendanceWorkRowForNormalTimeCheck,
} from "@/lib/attendanceValidation";
import {
  createDefaultNormalWorkTimeSettings,
  type NumericField,
  type NormalWorkTimeSettings,
} from "@/lib/normalWorkTimeSettings";

describe("勤怠通常勤務時間差異チェック", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 6, 31));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("平日の通常勤務時間差異を開始終了休憩ごとに検出する", () => {
    const errors = validateNormalWorkTimeDifferences([
      row({
        attendanceDay: 14,
        startTime: "09:30",
        endTime: "17:30",
        breakMinutes: "45",
      }),
    ]);

    expect(errors).toEqual([
      expect.objectContaining({ attendanceDay: 14, field: "startTime" }),
      expect.objectContaining({ attendanceDay: 14, field: "endTime" }),
      expect.objectContaining({ attendanceDay: 14, field: "breakMinutes" }),
    ]);
    expect(errors.map((error) => error.message).join("\n")).toContain("09:00");
    expect(errors.map((error) => error.message).join("\n")).toContain("18:00");
    expect(errors.map((error) => error.message).join("\n")).toContain("60");
  });

  it("平日の通常勤務時間と一致する行は差異を返さない", () => {
    const settings = createDefaultNormalWorkTimeSettings();
    settings.until.applyDay = 31;
    settings.from.applyDay = 31;
    settings.until.startHour = 9;
    settings.until.startMinute = 30;
    settings.until.endHour = 17;
    settings.until.endMinute = 45;
    settings.until.breakMinutes = 45;

    const errors = validateNormalWorkTimeDifferences(
      [
        row({
          startTime: "09:30",
          endTime: "17:45",
          breakMinutes: "45",
        }),
      ],
      settings,
    );

    expect(errors).toEqual([]);
  });

  it("不正な時刻形式と範囲外時刻は差異チェックから除外する", () => {
    const errors = validateNormalWorkTimeDifferences([
      row({ attendanceDay: 14, startTime: "009:30" }),
      row({ attendanceDay: 15, startTime: "09:30.5" }),
      row({ attendanceDay: 16, endTime: "24:00" }),
      row({ attendanceDay: 17, endTime: "18:60" }),
    ]);

    expect(errors).toEqual([]);
  });

  it("23時台と59分の境界時刻も通常勤務時間と比較する", () => {
    const settings = createDefaultNormalWorkTimeSettings();
    settings.until.applyDay = 31;
    settings.from.applyDay = 31;
    settings.until.startHour = 23;
    settings.until.startMinute = 0;
    settings.until.endHour = 23;
    settings.until.endMinute = 58;
    settings.until.breakMinutes = 0;

    const errors = validateNormalWorkTimeDifferences(
      [
        row({
          startTime: "23:00",
          endTime: "23:59",
          breakMinutes: "0",
        }),
      ],
      settings,
    );

    expect(errors).toEqual([
      expect.objectContaining({ attendanceDay: 14, field: "endTime" }),
    ]);
  });

  it("0時台の境界時刻も通常勤務時間と比較する", () => {
    const settings = createDefaultNormalWorkTimeSettings();
    settings.until.applyDay = 31;
    settings.from.applyDay = 31;
    settings.until.startHour = 0;
    settings.until.startMinute = 0;
    settings.until.endHour = 0;
    settings.until.endMinute = 30;
    settings.until.breakMinutes = 0;

    const errors = validateNormalWorkTimeDifferences(
      [
        row({
          startTime: "00:00",
          endTime: "00:31",
          breakMinutes: "0",
        }),
      ],
      settings,
    );

    expect(errors).toEqual([
      expect.objectContaining({ attendanceDay: 14, field: "endTime" }),
    ]);
  });

  it("未来日休日勤務区分あり不完全入力は差異チェックから除外する", () => {
    const errors = validateNormalWorkTimeDifferences([
      row({
        targetMonth: 8,
        attendanceDay: 1,
        startTime: "10:00",
        endTime: "17:00",
        breakMinutes: "30",
      }),
      row({ attendanceDay: 11, startTime: "10:00", endTime: "17:00", breakMinutes: "30" }),
      row({
        attendanceDay: 14,
        startTime: "10:00",
        endTime: "17:00",
        breakMinutes: "30",
        workTypeCode: "PAID_LEAVE",
      }),
      row({ attendanceDay: 14, startTime: "", endTime: "17:00", breakMinutes: "30" }),
      row({ attendanceDay: 14, startTime: "invalid", endTime: "17:00", breakMinutes: "30" }),
      row({ attendanceDay: 14, startTime: "18:00", endTime: "09:00", breakMinutes: "30" }),
    ]);

    expect(errors).toEqual([]);
  });

  it("未来日の平日と日曜日は除外し本日は差異チェックする", () => {
    const errors = validateNormalWorkTimeDifferences([
      row({
        targetMonth: 8,
        attendanceDay: 3,
        startTime: "10:00",
        endTime: "17:00",
        breakMinutes: "30",
      }),
      row({
        attendanceDay: 12,
        startTime: "10:00",
        endTime: "17:00",
        breakMinutes: "30",
      }),
      row({
        attendanceDay: 31,
        startTime: "10:00",
        endTime: "17:00",
        breakMinutes: "30",
      }),
    ]);

    expect(errors).toEqual([
      expect.objectContaining({ attendanceDay: 31, field: "startTime" }),
      expect.objectContaining({ attendanceDay: 31, field: "endTime" }),
      expect.objectContaining({ attendanceDay: 31, field: "breakMinutes" }),
    ]);
  });

  it("適用日以前以後の通常勤務時間設定を選択する", () => {
    const settings: NormalWorkTimeSettings = createDefaultNormalWorkTimeSettings();
    settings.until.applyDay = 15;
    settings.from.applyDay = 16;

    const errors = validateNormalWorkTimeDifferences(
      [
        row({ attendanceDay: 15, startTime: "10:00", endTime: "18:00", breakMinutes: "60" }),
        row({ attendanceDay: 16, startTime: "09:00", endTime: "19:00", breakMinutes: "60" }),
      ],
      settings,
    );

    expect(errors).toEqual([
      expect.objectContaining({ attendanceDay: 15, field: "startTime" }),
      expect.objectContaining({ attendanceDay: 16, field: "startTime" }),
    ]);
    expect(errors[0].message).toContain("09:00");
    expect(errors[1].message).toContain("10:00");
  });

  it("通常勤務時間設定の必須数値が欠ける場合は差異チェックから除外する", () => {
    const invalidCases: Array<{ field: NumericField; value: number | "" }> = [
      { field: "startHour", value: "" },
      { field: "startMinute", value: "" },
      { field: "endHour", value: "" },
      { field: "endMinute", value: "" },
      { field: "breakMinutes", value: "" },
      { field: "startMinute", value: 0.5 },
    ];

    invalidCases.forEach(({ field, value }) => {
      const settings = createDefaultNormalWorkTimeSettings();
      settings.until.applyDay = 31;
      settings.from.applyDay = 31;
      settings.until[field] = value;

      const errors = validateNormalWorkTimeDifferences(
        [
          row({
            startTime: "10:00",
            endTime: "17:00",
            breakMinutes: "30",
          }),
        ],
        settings,
      );

      expect(errors, field).toEqual([]);
    });
  });

  it("適用日未設定と適用日間の空白期間は変更前の通常勤務時間で判定する", () => {
    const missingApplyDaySettings = createDefaultNormalWorkTimeSettings();
    missingApplyDaySettings.until.applyDay = 10;
    missingApplyDaySettings.from.applyDay = "";

    const gapSettings = createDefaultNormalWorkTimeSettings();
    gapSettings.until.applyDay = 10;
    gapSettings.from.applyDay = 20;

    const errors = [
      ...validateNormalWorkTimeDifferences(
        [
          row({
            attendanceDay: 20,
            startTime: "10:00",
            endTime: "19:00",
          }),
        ],
        missingApplyDaySettings,
      ),
      ...validateNormalWorkTimeDifferences(
        [
          row({
            attendanceDay: 15,
            startTime: "10:00",
            endTime: "19:00",
          }),
        ],
        gapSettings,
      ),
    ];

    expect(errors).toEqual([
      expect.objectContaining({ attendanceDay: 20, field: "startTime" }),
      expect.objectContaining({ attendanceDay: 20, field: "endTime" }),
      expect.objectContaining({ attendanceDay: 15, field: "startTime" }),
      expect.objectContaining({ attendanceDay: 15, field: "endTime" }),
    ]);
  });

  it("月末適用日と範囲外勤怠日は通常勤務時間選択を誤らない", () => {
    const settings = createDefaultNormalWorkTimeSettings();
    settings.until.applyDay = 30;
    settings.from.applyDay = 31;

    const errors = validateNormalWorkTimeDifferences(
      [
        row({
          attendanceDay: 31,
          startTime: "10:00",
          endTime: "19:00",
        }),
        row({
          targetMonth: 6,
          attendanceDay: 32,
          startTime: "10:00",
          endTime: "19:00",
        }),
      ],
      settings,
    );

    expect(errors).toEqual([
      expect.objectContaining({ attendanceDay: 32, field: "startTime" }),
      expect.objectContaining({ attendanceDay: 32, field: "endTime" }),
    ]);
  });

  it("変更前適用日未設定と重複適用日は変更前の通常勤務時間を優先する", () => {
    const missingUntilSettings = createDefaultNormalWorkTimeSettings();
    missingUntilSettings.until.applyDay = "";
    missingUntilSettings.from.applyDay = 16;

    const overlapSettings = createDefaultNormalWorkTimeSettings();
    overlapSettings.until.applyDay = 15;
    overlapSettings.from.applyDay = 10;

    const errors = [
      ...validateNormalWorkTimeDifferences(
        [
          row({
            attendanceDay: 16,
            startTime: "10:00",
            endTime: "19:00",
          }),
        ],
        missingUntilSettings,
      ),
      ...validateNormalWorkTimeDifferences(
        [
          row({
            attendanceDay: 15,
            startTime: "10:00",
            endTime: "19:00",
          }),
        ],
        overlapSettings,
      ),
    ];

    expect(errors).toEqual([
      expect.objectContaining({ attendanceDay: 16, field: "startTime" }),
      expect.objectContaining({ attendanceDay: 16, field: "endTime" }),
      expect.objectContaining({ attendanceDay: 15, field: "startTime" }),
      expect.objectContaining({ attendanceDay: 15, field: "endTime" }),
    ]);
  });

  it("勤務区分と時刻入力の前後空白を正規化し空欄は除外する", () => {
    const errors = validateNormalWorkTimeDifferences([
      row({
        attendanceDay: 14,
        startTime: "10:00",
        endTime: "17:00",
        breakMinutes: "30",
        workTypeCode: "   ",
      }),
      row({ attendanceDay: 15, startTime: " 10:00 " }),
      row({ attendanceDay: 16, endTime: " 17:00 " }),
      row({ attendanceDay: 17, breakMinutes: "   " }),
      row({ attendanceDay: 20, endTime: "" }),
      row({ attendanceDay: 21, breakMinutes: "" }),
    ]);

    expect(errors).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ attendanceDay: 14, field: "startTime" }),
        expect.objectContaining({ attendanceDay: 14, field: "endTime" }),
        expect.objectContaining({ attendanceDay: 14, field: "breakMinutes" }),
        expect.objectContaining({ attendanceDay: 15, field: "startTime" }),
        expect.objectContaining({ attendanceDay: 16, field: "endTime" }),
      ]),
    );
    expect(errors.some((error) => error.attendanceDay === 17)).toBe(false);
    expect(errors.some((error) => error.attendanceDay === 20)).toBe(false);
    expect(errors.some((error) => error.attendanceDay === 21)).toBe(false);
  });

  it("休憩時間と勤務時間の境界値を検証する", () => {
    const errors = validateNormalWorkTimeDifferences([
      row({ attendanceDay: 14, endTime: "10:00", breakMinutes: "-1" }),
      row({ attendanceDay: 15, endTime: "10:00", breakMinutes: "90" }),
      row({ attendanceDay: 16, endTime: "09:00", breakMinutes: "0" }),
      row({ attendanceDay: 17, endTime: "10:00", breakMinutes: "60" }),
    ]);

    expect(errors.some((error) => error.attendanceDay === 14)).toBe(false);
    expect(errors.some((error) => error.attendanceDay === 15)).toBe(false);
    expect(errors).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ attendanceDay: 16, field: "endTime" }),
        expect.objectContaining({ attendanceDay: 16, field: "breakMinutes" }),
        expect.objectContaining({ attendanceDay: 17, field: "endTime" }),
      ]),
    );
  });

  it("VBA休憩不足判定は6時間、通常休憩控除後8時間・12時間の境界を検証する", () => {
    const cases = [
      ["09:00", "15:00", 60, 0],
      ["09:00", "15:01", 60, 60],
      ["09:00", "18:00", 60, 60],
      ["09:00", "18:01", 60, 90],
      ["09:00", "22:00", 60, 90],
      ["09:00", "22:01", 60, 120],
      ["09:00", "09:30", 60, 120],
      ["09:00", "17:45", 45, 45],
      ["09:00", "17:46", 45, 75],
      ["22:00", "04:00", 60, 0],
      ["22:00", "04:01", 60, 60],
      ["22:00", "11:01", 60, 120],
    ] as const;

    cases.forEach(([startTime, endTime, normalBreak, expected]) => {
      expect(
        requiredBreakMinutesByVbaRule(startTime, endTime, normalBreak),
        `${startTime}-${endTime}`,
      ).toBe(expected);
    });
  });

  it("VBA休憩不足判定は必要休憩ちょうどを正常、1分不足をE015相当とする", () => {
    expect(hasBreakShortageByVbaRule("09:00", "18:01", "89", 60)).toBe(true);
    expect(hasBreakShortageByVbaRule("09:00", "18:01", "90", 60)).toBe(false);
    expect(hasBreakShortageByVbaRule("09:00", "22:01", "119", 60)).toBe(true);
    expect(hasBreakShortageByVbaRule("09:00", "22:01", "120", 60)).toBe(false);
    expect(hasBreakShortageByVbaRule("09:00", "17:46", "74", 45)).toBe(true);
    expect(hasBreakShortageByVbaRule("09:00", "17:46", "75", 45)).toBe(false);
  });

  it("E003は休憩控除後の実働を5分エラーと15分警告に分ける", () => {
    const cases = [
      ["17:00", null],
      ["17:05", "WARNING_15_MINUTES"],
      ["17:10", "WARNING_15_MINUTES"],
      ["17:15", null],
      ["17:07", "E003"],
      ["17:13", "E003"],
    ] as const;

    cases.forEach(([endTime, expectedCode]) => {
      expect(
        validateE003WorkTimeUnit("09:00", endTime, "60")?.code ?? null,
        endTime,
      ).toBe(expectedCode);
    });
  });

  it("E003は始業・終業・休憩のいずれかが未入力なら判定を保留する", () => {
    const cases = [
      ["09:00", "", "60"],
      ["", "17:00", "60"],
      ["", "", "60"],
      ["09:00", "17:00", ""],
    ] as const;

    cases.forEach(([startTime, endTime, breakMinutes]) => {
      expect(
        validateE003WorkTimeUnit(startTime, endTime, breakMinutes),
        `${startTime}-${endTime}-${breakMinutes}`,
      ).toBeNull();
    });
  });
  it("E003の返却内容と計算境界を固定する", () => {
    expect(validateE003WorkTimeUnit("09:00", "17:07", "60")).toEqual({
      code: "E003",
      severity: "error",
      message: "5分単位で入力してください。",
    });
    expect(validateE003WorkTimeUnit("09:00", "17:05", "60")).toEqual({
      code: "WARNING_15_MINUTES",
      severity: "warning",
      message: "実働時間が15分単位ではありません。",
    });

    expect(validateE003WorkTimeUnit("09:00", "17:07", "0")?.code).toBe("E003");
    expect(validateE003WorkTimeUnit("09:01", "17:02", "61")).toBeNull();
    expect(validateE003WorkTimeUnit("22:00", "06:07", "60")?.code).toBe("E003");
    expect(validateE003WorkTimeUnit("09:00", "09:00", "58")?.code).toBe("E003");
    expect(validateE003WorkTimeUnit("09:00", "09:30", "61")?.code).toBe("E003");
    expect(validateE003WorkTimeUnit("09:59", "10:00", "2")).toBeNull();
  });

  it("E003は休憩時間の未入力・不正値を判定保留にする", () => {
    [null, undefined, "", "   ", "60.5", "-1", "invalid"].forEach((breakMinutes) => {
      expect(
        validateE003WorkTimeUnit("09:00", "17:07", breakMinutes),
        String(breakMinutes),
      ).toBeNull();
    });
  });
});

function row(
  overrides: Partial<AttendanceWorkRowForNormalTimeCheck>,
): AttendanceWorkRowForNormalTimeCheck {
  return {
    targetYear: 2026,
    targetMonth: 7,
    attendanceDay: 14,
    startTime: "09:00",
    endTime: "18:00",
    breakMinutes: "60",
    workTypeCode: "",
    ...overrides,
  };
}
