import { afterAll } from "bun:test";
import fs from "node:fs";
import path from "node:path";

export const root = fs.realpathSync(process.cwd());
const evidence = path.join(
  root,
  "tmp/quality/shared-classic-unused-semantic-adapter-implementation-r1",
);
fs.mkdirSync(evidence, { recursive: true });
export const suiteDirectory = fs.mkdtempSync(path.join(evidence, "unit-"));
afterAll(() => fs.rmSync(suiteDirectory, { recursive: true, force: true }));
