import { afterAll } from "bun:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { RuntimeBundleDefinition, type RuntimeFragmentTransform } from "#shared/runtime_bundle";
import { RuntimeFragmentLoader } from "./runtime-fragment-loader";
import {
  physicalUnusedSource,
  RuntimeUnusedOrigin,
  type UnusedDiagnostic,
} from "./runtime-unused-origin";

export const directory = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "unused-origin-")));
let next = 0;
afterAll(() => fs.rmSync(directory, { recursive: true, force: true }));
export function nextFixtureId() {
  return next++;
}
export function fixture(
  source: string,
  transform: RuntimeFragmentTransform = "verbatim",
  entrypoint = "",
  occurrences = 1,
) {
  const sourcePath = `raw-${nextFixtureId()}.js`;
  fs.writeFileSync(path.join(directory, sourcePath), source);
  const definition = new RuntimeBundleDefinition(
    "drawio",
    "test.js",
    Array.from({ length: occurrences }, () => ({ label: "fixture.js", sourcePath, transform })),
    entrypoint,
  );
  const provenance = new RuntimeFragmentLoader(directory).loadDefinitionWithProvenance(definition);
  const raw = new Map([
    [sourcePath, physicalUnusedSource(fs.readFileSync(path.join(directory, sourcePath)))],
  ]);
  const rawSource = raw.get(sourcePath);
  if (!rawSource) throw new Error("missing fixture raw source");
  return {
    sourcePath,
    provenance,
    raw,
    rawSource,
    origin: new RuntimeUnusedOrigin(provenance, raw),
  };
}
export function diagnosticAt(code: string, start: number, length = 12): UnusedDiagnostic {
  const point = (offset: number) => {
    const prefix = code.slice(0, offset);
    return {
      line: prefix.split("\n").length,
      column: Array.from(prefix.slice(prefix.lastIndexOf("\n") + 1)).length + 1,
    };
  };
  return {
    severity: "warning",
    category: "lint/correctness/noUnusedVariables",
    message: "unused",
    location: { path: "context.js", start: point(start), end: point(start + length) },
  };
}

export const repositoryRoot = path.resolve(import.meta.dir, "../..");
// 外部facts準備の子プロセス予算だけを既存の120秒契約へ合わせる。各assertionの5秒予算は変更しない。
export const EXTERNAL_FACTS_SETUP_TIMEOUT_MS = 120_000;
