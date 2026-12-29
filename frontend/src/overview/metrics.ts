import type { HourCount } from "../api/c1";
import type { IncidentStatus, RiskLevel } from "../api/contracts";

// Order and time buckets of the Overview page (SOC UI phase 3). The database counts
// (GET /incident-counts); no score, level or state is computed or changed here.

export type LevelKey = RiskLevel | "none";

export const LEVEL_ORDER: LevelKey[] = ["high", "medium", "low", "none"];

export const STATUS_ORDER: IncidentStatus[] = [
  "new",
  "under_analysis",
  "awaiting_human_decision",
  "response_in_progress",
  "escalated",
  "resolved",
  "closed",
];

export type TimeBucket = { start: number; count: number };
export type TimeSeries = { unit: "hour" | "day"; buckets: TimeBucket[] };

/** At most this many hourly buckets; a longer span is counted per day. */
export const MAX_HOUR_BUCKETS = 48;

const HOUR_MS = 3_600_000;

/**
 * Incidents per hour of their first event, as counted by the API (dataset time, decision D10), in local time, with empty
 * hours filled in so gaps show. Per day when the span is longer than MAX_HOUR_BUCKETS hours.
 */
export function perTimeBucket(hours: HourCount[]): TimeSeries {
  const times = hours.map(({ hour }) => Date.parse(hour));
  if (times.length === 0) return { unit: "hour", buckets: [] };

  const floorHour = (ms: number) => {
    const date = new Date(ms);
    date.setMinutes(0, 0, 0);
    return date.getTime();
  };
  const floorDay = (ms: number) => {
    const date = new Date(ms);
    date.setHours(0, 0, 0, 0);
    return date.getTime();
  };
  const first = floorHour(Math.min(...times));
  const last = floorHour(Math.max(...times));
  const unit = (last - first) / HOUR_MS + 1 > MAX_HOUR_BUCKETS ? "day" : "hour";
  const floor = unit === "hour" ? floorHour : floorDay;

  const counts = new Map<number, number>();
  for (const { hour, count } of hours) {
    const start = floor(Date.parse(hour));
    counts.set(start, (counts.get(start) ?? 0) + count);
  }

  const buckets: TimeBucket[] = [];
  const end = floor(Math.max(...times));
  for (let start = floor(Math.min(...times)); start <= end; ) {
    buckets.push({ start, count: counts.get(start) ?? 0 });
    const next = new Date(start);
    if (unit === "hour") next.setHours(next.getHours() + 1);
    else next.setDate(next.getDate() + 1);
    start = next.getTime();
  }
  return { unit, buckets };
}

/** One bucket per day between the first and the last day, so that a quiet day shows as zero. */
export function perDay(days: { day: string; count: number }[]): TimeSeries {
  const counts = new Map(days.map(({ day, count }) => [new Date(`${day}T00:00:00`).getTime(), count]));
  const starts = [...counts.keys()];
  const buckets: TimeBucket[] = [];
  if (starts.length > 0) {
    const last = Math.max(...starts);
    for (const date = new Date(Math.min(...starts)); date.getTime() <= last; date.setDate(date.getDate() + 1)) {
      buckets.push({ start: date.getTime(), count: counts.get(date.getTime()) ?? 0 });
    }
  }
  return { unit: "day", buckets };
}
