/** A count with its noun: "1 alert", "2 alerts", "1 delivery". */
export const counted = (count: number, one: string, many = `${one}s`): string => `${count} ${count === 1 ? one : many}`;
