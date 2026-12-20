import fs from "node:fs";
import path from "node:path";
import { z } from "zod";

export function currentMoonConfig(): Record<string, unknown> {
  const source = fs.readFileSync(path.resolve(import.meta.dir, "../../moon.yml"), "utf8");
  return z.record(z.string(), z.unknown()).parse(Bun.YAML.parse(source));
}
