import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect } from "vitest";
import manifest from "../../fixtures/attendance_excel_remaining.json";
import finalManifest from "../../fixtures/attendance_excel_final.json";
import reviewManifest from "../../fixtures/attendance_excel_review.json";
import completionManifest from "../../fixtures/attendance_excel_completion.json";
import conformanceManifest from "../../fixtures/attendance_excel_conformance.json";
import classAManifest from "../../fixtures/attendance_excel_class_a.json";
import priorityManifest from "../../fixtures/attendance_excel_priority.json";
import remaining52Manifest from "../../fixtures/attendance_excel_remaining52.json";

export type Target = [string, "error" | "warning", string, number | null];
export type Row = {
  attendanceDay: number;
  startTime: string;
  endTime: string;
  breakMinutes: string;
  workTypeCode: string;
  workDescription: string;
  lateEarlyMinutes: string;
  actualWorkMinutes?: number | null;
  midnightMinutes?: number | null;
  holidayFlag?: number;
  workDate?: string;
  weekHolidayFlag?: boolean;
};
type Setting = {
  effective_from_day: number;
  effective_to_day: number;
  start_time: string | null;
  end_time: string | null;
  break_minutes: number | null;
};
export type Case = {
  title: string;
  layer: "FE" | "IT";
  spec: string;
  mode: string;
  year: number;
  month: number;
  rows: Row[];
  targets: Target[];
  settings?: Setting[];
  multi_fields?: boolean;
  partialSettingCell?: string;
  seed?: "normal" | "empty" | "approved";
  directType?: boolean;
  expectedActualWorkMinutes?: number | null;
  completionLabel?: string;
  completionTotalMinutes?: number;
};
export type RequestRecord = { path: string; method: string; body?: any; status: number; response: any };

export const cases = [
  ...Object.values(manifest), ...Object.values(finalManifest), ...Object.values(reviewManifest), ...Object.values(completionManifest),
  ...Object.values(conformanceManifest).filter(c => c.layer === "IT"),
  ...Object.values(classAManifest).filter(c => c.layer === "IT"),
  ...Object.values(priorityManifest),
  ...Object.values(remaining52Manifest),
] as Case[];
export const conformanceCases = Object.values(conformanceManifest) as Case[];
export const missingInputCases = Object.values(classAManifest).filter(c => c.layer === "FE") as Case[];
export const MONTHLY = "/api/attendance/monthly";
const FIELD_LABELS = {
  startTime: "始業", endTime: "終業", breakMinutes: "休憩",
  workTypeCode: "勤務区分", workDescription: "作業内容", lateEarlyMinutes: "遅刻早退時間",
};

export const WORK_FIELDS = Object.keys(FIELD_LABELS) as (keyof typeof FIELD_LABELS)[];
export const WORK_TYPES = ["休出", "有休", "前休", "後休", "特休", "振休", "振予", "欠勤",
  "遅刻", "早退", "遅延", "ｼﾌﾄ", "休業"];
export const AUTH = { authenticated: true, user: { user_id: "0000000001", employee_id: "U001", role_id: "USER" } };

export function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

export function fieldFor(c: Case, day: number, field: keyof typeof FIELD_LABELS) {
  const date = [c.year, c.month, day].map(n => String(n).padStart(2, "0")).join("-");
  return screen.getByLabelText(date + " " + FIELD_LABELS[field]) as HTMLInputElement | HTMLSelectElement;
}

export async function waitForRow(c: Case) {
  await waitFor(() => expect(fieldFor(c, c.rows[0].attendanceDay, "startTime").disabled).toBe(false));
}

export function editRows(c: Case) {
  for (const row of c.rows) {
    for (const field of WORK_FIELDS) {
      const control = fieldFor(c, row.attendanceDay, field);
      if (control.value !== row[field]) {
        fireEvent.change(control, { target: { value: row[field] } });
      }
      expect(control.value).toBe(row[field]);
    }
  }
}

export function click(name: string) {
  fireEvent.click(screen.getByRole("button", { name, exact: true }));
}

export async function dialog() {
  return screen.findByRole("dialog");
}

export function errorAt(day: number, field: string) {
  return document.querySelector(
    ".attendance-error-summary [data-field='" + field + "'][data-attendance-day='" + day + "']",
  )?.textContent ?? "";
}

export function checkTargetLinks(targets: Target[]) {
  for (const [, severity, field, day] of targets) {
    expect(document.querySelector(
      ".attendance-result-" + severity + " [data-field='" + field + "'][data-attendance-day='" + day + "']",
    )).not.toBeNull();
  }
}

export function checkDialogCount(panel: HTMLElement, count: number) {
  expect(within(panel).getAllByRole("listitem")).toHaveLength(count);
}

export function checkTargets(results: { code: string; severity: string; field: string; attendanceDay: number }[], targets: Target[]) {
  const actual = results.map(({ code, severity, field, attendanceDay }) =>
    JSON.stringify([code, severity, field, attendanceDay]));
  expect(actual.sort()).toEqual(targets.map(target => JSON.stringify(target)).sort());
}
