import { Link } from "react-router";

/** The ID of an event from a log holds a long fingerprint; eight characters of it are enough to read. */
const shortEventId = (id: string) => id.replace(/\b([0-9a-f]{8})[0-9a-f]{16}\b/, "$1…");

/** An event ID that fits a sentence; the whole one is the tooltip. */
export const EventId = ({ id }: { id: string }) => <span title={id}>{shortEventId(id)}</span>;

/** A link to one event on the timeline of its incident. */
export const EventRef = ({ incidentId, id }: { incidentId: string; id: string }) => (
  <Link to={`/incidents/${encodeURIComponent(incidentId)}#event-${encodeURIComponent(id)}`}>
    <EventId id={id} />
  </Link>
);
