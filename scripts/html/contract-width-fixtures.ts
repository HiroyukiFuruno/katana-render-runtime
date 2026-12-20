import fs from "node:fs";
import path from "node:path";
import {
  classicFactsReferences,
  classicFactsSource,
  classicJustfile,
} from "./contract-classic-fixtures";
import { mathjaxFactsReferences, mathjaxFactsSource } from "./contract-mathjax-fixtures";
import { sourceCode } from "./harness-contract-graph";

export const nativeWidthFactsCaller = "scripts/runtime-bundles/runtime-unused-native-width-hash.ts";

export const nativeWidthFactsSource = fs.readFileSync(
  path.join(import.meta.dir, "../runtime-bundles/runtime-unused-native-width-hash.ts"),
  "utf8",
);

export const nativeWidthFactsRead = (name: string) => {
  if (name === nativeWidthFactsCaller) return nativeWidthFactsSource;
  if (name === "Justfile") return classicJustfile;
  return undefined;
};

export const factsPositionCases = [
  [
    "Classic",
    classicFactsSource,
    classicFactsReferences,
    "validateOutput(value, before)",
    [
      "validateOutput(...value, before)",
      "validateOutput(other, before)",
      "validateOutput(before, value)",
    ],
  ],
  [
    "MathJax",
    mathjaxFactsSource,
    mathjaxFactsReferences,
    "[...MATHJAX_RUST_INPUT_PATHS].sort()",
    [
      "[MATHJAX_RUST_INPUT_PATHS].sort()",
      "[...MATHJAX_RUST_FACT_IDS].sort()",
      "[...MATHJAX_RUST_INPUT_PATHS, other].sort()",
    ],
  ],
  [
    "NativeWidth",
    nativeWidthFactsSource,
    (source: string) =>
      sourceCode(source, { name: nativeWidthFactsCaller, read: nativeWidthFactsRead }),
    "new Map([...classicBefore, ...hashBefore])",
    [
      "new Map([classicBefore, ...hashBefore])",
      "new Map([...other, ...hashBefore])",
      "new Map([...hashBefore, ...classicBefore])",
    ],
  ],
] as const;
