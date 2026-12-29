// @vitest-environment node
/// <reference types="node" />
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, it } from "vitest";
import { ROLES_WITH, rolesText } from "./roles";

it("has the same roles and permissions as the server's matrix", () => {
  const source = readFileSync(resolve(import.meta.dirname, "../../../backend/app/auth/permissions.py"), "utf8");
  const roleOf = Object.fromEntries(
    [...source.matchAll(/^([A-Z]+) = UserRole\.([A-Z_]+)/gm)].map(([, name, role]) => [name, role!.toLowerCase()]),
  );
  const nameOf = Object.fromEntries([...source.matchAll(/^ {4}([A-Z_]+) = "([a-z._]+)"/gm)].map(([, key, value]) => [key, value]));
  const server = Object.fromEntries(
    [...source.matchAll(/^ {4}P\.([A-Z_]+): frozenset\(\{([^}]+)\}\)/gm)].map(([, key, roles]) => [
      nameOf[key!],
      roles!.split(",").map((role) => roleOf[role.trim()]).sort(),
    ]),
  );
  expect(Object.keys(server).length).toBeGreaterThan(10);
  expect(Object.fromEntries(Object.entries(ROLES_WITH).map(([key, roles]) => [key, [...roles].sort()]))).toEqual(server);
});

it("writes role lists as text", () => {
  expect(rolesText(["soc_analyst"])).toBe("Security Analyst");
  expect(rolesText(["soc_analyst", "soc_manager", "auditor"])).toBe("Security Analyst, Security Manager and Auditor");
});
