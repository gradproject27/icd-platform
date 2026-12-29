import { IconClock } from "../components/icons";
import { TIME_WINDOWS, useTimeWindow, type TimeWindow } from "./timeWindow";

export function TimeWindowSelect() {
  const { value, set } = useTimeWindow();
  return (
    <label className="time-window" title="Time range of every list and figure">
      <IconClock />
      <span className="sr-only">Time range</span>
      <select value={value} onChange={(event) => set(event.target.value as TimeWindow)}>
        {Object.entries(TIME_WINDOWS).map(([key, { label }]) => (
          <option key={key} value={key}>
            {label}
          </option>
        ))}
      </select>
    </label>
  );
}
