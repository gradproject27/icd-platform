import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// The claim at the top of tokens.css, checked: every text colour on every surface it stands on.
const css = readFileSync(`${process.cwd()}/src/styles/tokens.css`, "utf8");
const blockOf = (selector: string) => {
  const start = css.indexOf(`${selector} {`);
  return css.slice(start, css.indexOf("}", start));
};
const hexes = (block: string) =>
  Object.fromEntries([...block.matchAll(/--([\w-]+): (#[0-9a-f]{6});/g)].map((m) => [m[1]!, m[2]!]));

const luminance = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const value = parseInt(hex.slice(at, at + 2), 16) / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a: string, b: string) => {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (high + 0.05) / (low + 0.05);
};

const TEXT = ["text", "text-soft", "muted", "accent", "accent-strong", "sev-critical", "sev-high", "sev-medium",
  "sev-low", "ok", "warn", "bad", "idle", "violet", "cyan", "sim"];
const dark = hexes(blockOf(":root"));
const light = { ...dark, ...hexes(blockOf(':root[data-theme="light"]')) };

describe.each([["dark", dark], ["light", light]])("%s theme", (_, tokens) => {
  it.each(TEXT)("--%s is readable on every surface", (name) => {
    for (const surface of ["bg", "chrome", "surface", "raised"]) {
      expect(contrast(tokens[name]!, tokens[surface]!), `${name} on ${surface}`).toBeGreaterThanOrEqual(4.5);
    }
  });
  it("white is readable on the filled button", () => {
    expect(contrast("#ffffff", tokens["accent-fill"]!)).toBeGreaterThanOrEqual(4.5);
  });
});
