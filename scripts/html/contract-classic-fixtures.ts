import fs from "node:fs";
import path from "node:path";
import { sourceCode } from "./harness-contract-graph";

export const classicFactsCaller = "scripts/runtime-bundles/runtime-unused-rust-classic.ts";

export const classicFactsSource = fs.readFileSync(
  path.join(import.meta.dir, "../runtime-bundles/runtime-unused-rust-classic.ts"),
  "utf8",
);

export const classicJustfile = fs.readFileSync(
  path.join(import.meta.dir, "../../Justfile"),
  "utf8",
);

export const factsGuardSource = fs.readFileSync(
  path.join(import.meta.dir, "../build/cargo_capacity_guard.py"),
  "utf8",
);

export const classicFactsReferences = (
  source = classicFactsSource,
  justfile = classicJustfile,
  guard = true,
) =>
  sourceCode(source, {
    name: classicFactsCaller,
    read: (name) =>
      name === "Justfile"
        ? justfile
        : name === "scripts/build/cargo_capacity_guard.py" && guard
          ? factsGuardSource
          : undefined,
  });
