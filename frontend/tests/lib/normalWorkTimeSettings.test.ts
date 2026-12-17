import { describe, expect, it } from "vitest";
import {
  cloneNormalWorkTimeSettings,
  createDefaultNormalWorkTimeSettings,
} from "@/lib/normalWorkTimeSettings";

describe("通常勤務時間設定ユーティリティ", () => {
  it("初期値として変更前後の通常勤務時間を作成する", () => {
    expect(createDefaultNormalWorkTimeSettings()).toEqual({
      until: {
        applyType: "until",
        applyDay: "",
        startHour: 9,
        startMinute: 0,
        endHour: 18,
        endMinute: 0,
        breakMinutes: 60,
      },
      from: {
        applyType: "from",
        applyDay: "",
        startHour: 10,
        startMinute: 0,
        endHour: 19,
        endMinute: 0,
        breakMinutes: 60,
      },
    });
  });

  it("複製した通常勤務時間設定は変更前後の値を保持する", () => {
    const original = createDefaultNormalWorkTimeSettings();
    const cloned = cloneNormalWorkTimeSettings(original);

    expect(cloned).toEqual(original);
    expect(cloned).not.toBe(original);
    expect(cloned.until).not.toBe(original.until);
    expect(cloned.from).not.toBe(original.from);
  });

  it("複製した通常勤務時間設定は元データと独立して更新できる", () => {
    const original = createDefaultNormalWorkTimeSettings();
    const cloned = cloneNormalWorkTimeSettings(original);

    cloned.until.startHour = 8;
    cloned.from.breakMinutes = 45;

    expect(original.until.startHour).toBe(9);
    expect(original.from.breakMinutes).toBe(60);
    expect(cloned.until.startHour).toBe(8);
    expect(cloned.from.breakMinutes).toBe(45);
  });
});
