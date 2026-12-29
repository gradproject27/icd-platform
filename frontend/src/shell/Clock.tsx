import { useEffect, useState } from "react";

const TIME = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const DAY = new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" });

/** The local time. Hidden from screen readers: a value that changes every second is only noise. */
export function Clock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="clock" aria-hidden="true">
      <span className="clock__time">{TIME.format(now)}</span>
      <span className="clock__day">{DAY.format(now)}</span>
    </div>
  );
}
