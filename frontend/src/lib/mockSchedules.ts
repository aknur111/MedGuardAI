// Demo-mode stand-in for the schedule endpoints, with the same rules as the backend.

import { mockGetPrescription } from "./mockChecks";
import { formatTime, parseTime, presetTimes, violations, type Meal } from "./scheduleRules";
import { addDays, type ScheduleIn, type ScheduleOut } from "./schedules";

const schedules = new Map<number, ScheduleOut & { meta: Record<number, { ingredient: string; timesPerDay: number }> }>();
let nextId = 9000;

function fail(status: number, message: string): never {
  throw Object.assign(new Error(message), { status });
}

function wait(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function out(schedule: ScheduleOut): ScheduleOut {
  const { meta: _meta, ...rest } = schedule as ScheduleOut & { meta?: unknown };
  void _meta;
  return structuredClone(rest);
}

export async function mockCreateSchedule(patientId: number, body: ScheduleIn): Promise<ScheduleOut> {
  await wait(400);
  const items: ScheduleOut["items"] = [];
  const meta: Record<number, { ingredient: string; timesPerDay: number }> = {};
  const blocking: ScheduleOut["blocking_alerts"] = [];
  for (const prescriptionId of body.prescription_ids) {
    const p = await mockGetPrescription(prescriptionId);
    if (p.alerts.some((a) => a.decision && a.decision.action !== "accept_risk")) fail(409, "A prescription of this schedule was changed or cancelled");
    const meal: Meal = body.relations[prescriptionId] ?? "any";
    const times = presetTimes({ ingredient: p.drug, timesPerDay: p.times_per_day, meal });
    if (!times) fail(422, `${p.drug} cannot be taken ${p.times_per_day} times a day ${meal}`);
    const id = nextId++;
    meta[id] = { ingredient: p.drug, timesPerDay: p.times_per_day };
    items.push({
      id,
      prescription_id: p.id,
      drug: p.drug,
      dose_mg: p.dose_mg,
      meal,
      times: times.map(formatTime),
      start_date: body.start_date,
      end_date: addDays(body.start_date, p.duration_days - 1),
    });
    for (const a of p.alerts) {
      if (a.level === "critical" && a.decision?.action !== "accept_risk") {
        blocking.push({ id: a.id, prescription_id: p.id, rule_code: a.rule_code, drug: p.drug, conflicting: a.conflicting, mechanism: a.mechanism, recommendation: a.recommendation });
      }
    }
  }
  const schedule = { id: nextId++, patient_id: patientId, status: "draft" as const, start_date: body.start_date, approved_at: null, items, blocking_alerts: blocking, meta };
  schedules.set(schedule.id, schedule);
  return out(schedule);
}

export async function mockEditTimes(scheduleId: number, itemId: number, times: string[]): Promise<ScheduleOut> {
  await wait(200);
  const schedule = schedules.get(scheduleId) ?? fail(403, "No access to this schedule");
  if (schedule.status !== "draft") fail(409, "Only a draft can be changed or approved");
  const item = schedule.items.find((i) => i.id === itemId) ?? fail(422, "The item does not belong to this schedule");
  const minutes = times.map((value) => parseTime(value) ?? fail(422, `${value} is not a time of the form HH:MM`)).sort((a, b) => a - b);
  const problems = violations({ ...schedule.meta[itemId], meal: item.meal }, minutes);
  if (problems.length) fail(422, problems.join("; "));
  item.times = minutes.map(formatTime);
  return out(schedule);
}

export async function mockApproveSchedule(scheduleId: number): Promise<ScheduleOut> {
  await wait(300);
  const schedule = schedules.get(scheduleId) ?? fail(403, "No access to this schedule");
  if (schedule.status !== "draft") fail(409, "Only a draft can be changed or approved");
  // A risk accepted on the check screen after the draft was made unblocks it.
  const open = [];
  for (const alert of schedule.blocking_alerts) {
    const p = await mockGetPrescription(alert.prescription_id);
    if (p.alerts.find((a) => a.id === alert.id)?.decision?.action !== "accept_risk") open.push(alert);
  }
  schedule.blocking_alerts = open;
  if (open.length) fail(409, "Critical alerts need a decision before approval");
  for (const other of schedules.values()) {
    if (other.id !== schedule.id && other.patient_id === schedule.patient_id && other.status === "approved") other.status = "superseded";
  }
  schedule.status = "approved";
  schedule.approved_at = new Date().toISOString();
  return out(schedule);
}

export async function mockGetSchedule(scheduleId: number): Promise<ScheduleOut> {
  await wait(80);
  return out(schedules.get(scheduleId) ?? fail(403, "No access to this schedule"));
}
