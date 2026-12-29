/** "51 to 100 of 230" with Previous and Next, for lists the server pages. */
export function Pager({
  total,
  limit,
  offset,
  what,
  onOffset,
}: {
  total: number;
  limit: number;
  offset: number;
  what: string;
  onOffset: (offset: number) => void;
}) {
  if (total === 0) return null;
  return (
    <nav className="pager" aria-label={`Pages of ${what}`}>
      <span role="status">
        {Math.min(offset + 1, total)} to {Math.min(offset + limit, total)} of {total} {what}
      </span>
      {total > limit && (
        <>
          <button type="button" disabled={offset === 0} onClick={() => onOffset(Math.max(0, offset - limit))}>
            Previous
          </button>
          <button type="button" disabled={offset + limit >= total} onClick={() => onOffset(offset + limit)}>
            Next
          </button>
        </>
      )}
    </nav>
  );
}
