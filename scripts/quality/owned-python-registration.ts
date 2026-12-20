import { execFileSync } from "node:child_process";
import path from "node:path";
import { add, type ContractContext } from "./owned-context";
import { pythonRecords } from "./owned-policy-schemas";
import { pythonPerformanceTestSelection } from "./owned-python";
import { pythonSelection } from "./owned-unit-commands";
import { registeredRecipe } from "./owned-unit-recipes";

export function pythonUnits(context: ContractContext, names: string[]): string[] {
  if (names.length === 0) return [];
  const output = execFileSync(
    "python3",
    [path.join(import.meta.dir, "owned-python-test-inventory.py"), "--root", context.root],
    { input: JSON.stringify(names), encoding: "utf8" },
  );
  const records = pythonRecords.parse(JSON.parse(output));
  if (records.length !== names.length || records.some((row, index) => row.path !== names[index]))
    throw new Error("Python classifier input/output inventory differs");
  for (const row of records)
    if (row.kind === "unknown") add(context, "python-unit-classification-unknown", row.path);
  context.pythonEntries = new Map(
    records.flatMap((row) => (row.entry ? [[row.path, row.entry] as const] : [])),
  );
  return records.filter((row) => row.kind === "unittest").map((row) => row.path);
}

export function pythonRegistered(
  context: ContractContext,
  name: string,
  lane: Set<string>,
): boolean {
  const entry = context.pythonEntries?.get(name) ?? name;
  return registeredRecipe(
    context,
    lane,
    (words) =>
      pythonSelection(context, words, entry) ||
      pythonPerformanceTestSelection(context, words, entry),
  );
}
