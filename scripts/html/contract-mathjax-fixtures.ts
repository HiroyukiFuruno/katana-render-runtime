import fs from "node:fs";
import path from "node:path";
import { classicJustfile, factsGuardSource } from "./contract-classic-fixtures";
import { sourceCode } from "./harness-contract-graph";

export const mathjaxFactsCaller = "scripts/runtime-bundles/runtime-unused-mathjax.ts";

export const mathjaxFactsSource = fs.readFileSync(
  path.join(import.meta.dir, "../runtime-bundles/runtime-unused-mathjax.ts"),
  "utf8",
);

export const mathjaxFactsReferences = (source = mathjaxFactsSource, justfile = classicJustfile) =>
  sourceCode(source, {
    name: mathjaxFactsCaller,
    read: (name) =>
      name === "Justfile"
        ? justfile
        : name === "scripts/build/cargo_capacity_guard.py"
          ? factsGuardSource
          : undefined,
  });
