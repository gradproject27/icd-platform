import { describe, expect, it } from "vitest";
import { MAX_HOUR_BUCKETS, perTimeBucket } from "./metrics";

describe("overview metrics", () => {
  it("counts per hour of the first event and fills empty hours", () => {
    const series = perTimeBucket([
      { hour: "2026-01-15T10:00:00Z", count: 2 },
      { hour: "2026-01-15T13:00:00Z", count: 1 },
    ]);
    expect(series.unit).toBe("hour");
    expect(series.buckets.map((bucket) => bucket.count)).toEqual([2, 0, 0, 1]);
    expect(series.buckets[1]!.start - series.buckets[0]!.start).toBe(3_600_000);
  });

  it("counts per day when the span is longer than the hour limit", () => {
    const series = perTimeBucket([
      { hour: "2026-01-10T12:00:00Z", count: 1 },
      { hour: "2026-01-14T12:00:00Z", count: 1 },
    ]);
    expect(series.unit).toBe("day");
    expect(series.buckets.length).toBeGreaterThanOrEqual(5);
    expect(series.buckets.length).toBeLessThan(MAX_HOUR_BUCKETS);
    expect(series.buckets.reduce((sum, bucket) => sum + bucket.count, 0)).toBe(2);
  });

  it("returns no bucket for no incidents", () => {
    expect(perTimeBucket([])).toEqual({ unit: "hour", buckets: [] });
  });
});
