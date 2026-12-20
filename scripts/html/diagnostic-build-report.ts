import fs from "node:fs";
import path from "node:path";
import type { JsonValue } from "./dynamic-state";

const DIAGNOSTIC_TARGETS = new Set(["katana_render_runtime", "katana_render_html"]);

function runtimeTestExecutable(
  value: JsonValue,
): { target: string; executable: string } | undefined {
  if (typeof value !== "object" || value === null) return undefined;
  const report = value as Record<string, JsonValue>;
  if (report.reason !== "compiler-artifact" || typeof report.executable !== "string")
    return undefined;
  if (
    typeof report.target !== "object" ||
    report.target === null ||
    typeof report.profile !== "object" ||
    report.profile === null
  )
    return undefined;
  const target = report.target as Record<string, JsonValue>;
  const profile = report.profile as Record<string, JsonValue>;
  if (
    typeof target.name !== "string" ||
    !DIAGNOSTIC_TARGETS.has(target.name) ||
    profile.test !== true
  )
    return undefined;
  if (!Array.isArray(target.kind) || !target.kind.includes("lib")) return undefined;
  return { target: target.name, executable: report.executable };
}

function buildReportExecutables(reportPath: string): string[] {
  const candidates = fs
    .readFileSync(reportPath, "utf8")
    .split(/\r?\n/)
    .filter(Boolean)
    .map((line) => runtimeTestExecutable(JSON.parse(line) as JsonValue))
    .filter(
      (candidate): candidate is { target: string; executable: string } => candidate !== undefined,
    );
  if (new Set(candidates.map((candidate) => candidate.target)).size > 1)
    throw new Error("Mixed diagnostic build targets");
  return candidates.map(({ executable }) => executable);
}

function onlyBuildExecutable(candidates: string[]): string {
  if (candidates.length !== 1 || !candidates[0])
    throw new Error("Expected one KRR runtime test executable");
  return candidates[0];
}

export function tocBinaryPathFromBuildReport(reportPath: string): string {
  const executable = onlyBuildExecutable(buildReportExecutables(reportPath));
  if (!path.posix.isAbsolute(executable) && !path.win32.isAbsolute(executable))
    throw new Error("Expected an absolute KRR runtime test executable");
  return executable;
}

export function tocBinaryFromBuildReport(reportPath: string): string {
  return onlyBuildExecutable(
    buildReportExecutables(reportPath)
      .map((candidate) => path.resolve(candidate))
      .filter((candidate) => fs.existsSync(candidate) && fs.statSync(candidate).isFile()),
  );
}
