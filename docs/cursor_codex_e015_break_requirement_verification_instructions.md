# Cursor Codex Verification Instructions: E015 VBA Break Requirement

## Purpose

Verify and maintain the E015 break shortage rule so it matches the Excel VBA `check_input` behavior.

Do not replace this rule with an independently designed actual-work-time threshold. The source of truth for E015 is the extracted VBA analysis in `docs/attendance_vba_analysis.md` and the error-code definition in `docs/attendance_error_codes.md`.

## Official VBA-Compatible Rule

Use the applicable normal work time setting as the base break time.

| VBA condition | Required break |
|---|---|
| Gross elapsed work time is 6 hours or less | 0 minutes |
| Gross elapsed work time is more than 6 hours, and `gross elapsed - base break` is 8 hours or less | Base break |
| `gross elapsed - base break` is more than 8 hours and up to 12 hours | Base break + 30 minutes |
| `gross elapsed - base break` is more than 12 hours | Base break + 60 minutes |

E015 occurs when:

```text
input break minutes < required break minutes
```

The same-day and overnight elapsed-time handling must match the existing `WorkTimeCalculationService.required_break_minutes` behavior:

- Parse `HH:mm` and `HH:mm:ss`.
- If end time is less than or equal to start time, treat it as next-day end time.
- Use the normal work time setting's break minutes as the base break.

## Implementation Checkpoints

- Backend:
  - `backend/services/work_time_calculation_service.py`
  - `required_break_minutes`
  - `has_break_shortage`
  - `backend/services/attendance_validation_service.py`
  - `_validate_break`
  - Work-type-specific callers of `_validate_break`

- Frontend:
  - `frontend/lib/attendanceValidation.ts`
  - `frontend/app/attendance/ClientPage.tsx`
  - Ensure the same VBA-compatible thresholds are used for client-side E015 display.
  - Backend-returned E015 results must still be displayed in the error summary and target break cell.

## Work Type Scope

E015 applies only to work types where the VBA flow performs break shortage validation.

Current Backend behavior applies `_validate_break` to:

- Blank normal work
- Holiday work
- Paid leave
- Front-half leave
- Back-half leave
- Special leave
- Compensatory leave
- Late arrival
- Early leave
- Delay
- Shift

Current Backend behavior does not apply `_validate_break` to:

- Compensatory leave plan
- Absence
- Closure

If VBA source evidence changes this scope, update Backend, Frontend, specs, and tests together.

## Required Boundary Tests

Use base break 60 minutes unless the test specifically proves the value is not hard-coded.

| Start | End | Base break | Required break |
|---|---:|---:|---:|
| 09:00 | 15:00 | 60 | 0 |
| 09:00 | 15:01 | 60 | 60 |
| 09:00 | 18:00 | 60 | 60 |
| 09:00 | 18:01 | 60 | 90 |
| 09:00 | 22:00 | 60 | 90 |
| 09:00 | 22:01 | 60 | 120 |
| 22:00 | 04:00 | 60 | 0 |
| 22:00 | 04:01 | 60 | 60 |
| 22:00 | 07:01 | 60 | 90 |
| 22:00 | 11:01 | 60 | 120 |

Also include a non-60-minute base break case, for example:

| Start | End | Base break | Required break |
|---|---:|---:|---:|
| 09:00 | 17:45 | 45 | 45 |
| 09:00 | 17:46 | 45 | 75 |

For shortage checks, verify that exactly the required break is valid and one minute below it triggers E015.

## Reporting

Report:

- Changed files
- Backend and Frontend E015 calculation paths
- Work type scope
- Added or updated tests and their `specId: E015` linkage
- PASS / FAIL / SKIP counts
- Coverage and Mutation Testing results, or why they were skipped
