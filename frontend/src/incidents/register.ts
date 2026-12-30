import type { Risk } from "../api/c1";
import type { Level } from "../api/contracts";
import type { Tone } from "../components/Page";

export const RISK_STATES: Record<Risk["state"], [string, Tone]> = {
  pending: ["Waits for a signature", "warn"],
  open: ["No treatment yet", "bad"],
  treated: ["Being treated", "accent"],
  accepted: ["Accepted", "violet"],
  closed: ["Closed", "ok"],
};
export const CHOICES: Record<Risk["treatments"][number]["choice"], [string, string]> = {
  mitigate: ["Mitigate", "Lower it, for example with a repair or a new control"],
  transfer: ["Transfer", "Let someone else carry it, such as an insurer or a provider"],
  avoid: ["Avoid", "Stop what causes it, for example switch the service off"],
  accept: ["Accept", "Live with it until a day. Another Risk Owner has to sign"],
};
export const LEVEL_TONES: Record<Level, Tone> = { very_low: "quiet", low: "accent", moderate: "warn", high: "high", very_high: "bad" };

/** A day some days from today, as a date field wants it. */
export function dayFromToday(days: number): string {
  const day = new Date();
  day.setDate(day.getDate() + days);
  return day.toLocaleDateString("en-CA");
}
