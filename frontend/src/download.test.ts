import { expect, it } from "vitest";
import { csv, csvCell } from "./download";

it("quotes what a CSV file needs quoted", () => {
  expect(csv([["a", 'say "x"', "b,c"], [1, null, "two\nlines"]])).toBe('a,"say ""x""","b,c"\r\n1,,"two\nlines"\r\n');
});

it.each(["=1+1", "+1", "-1", "@SUM(A1)"])("does not let %s run in a spreadsheet", (value) => {
  expect(csvCell(value)).toBe(`'${value}`);
});
