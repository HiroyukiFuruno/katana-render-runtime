import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { z } from "zod";
import { readUnusedPhysicalSource } from "./runtime-unused-contexts";

import {
  collectedRawRuns,
  type StandardUnusedRawRun,
  standardRawSchema,
  unusedGateDirectory,
} from "./unused-raw-schema";
import { standardBiomeTools } from "./unused-tool-pins";

export function standardRawSnapshot(root: string) {
  const config = readUnusedPhysicalSource(root, "biome.json"),
    packageSource = readUnusedPhysicalSource(root, "package.json"),
    pkg = z
      .object({ scripts: z.object({ biome: z.literal("biome check --error-on-warnings") }) })
      .parse(JSON.parse(packageSource.code)),
    parsed = z
      .object({ files: z.object({ includes: z.array(z.string()).nonempty() }) })
      .parse(JSON.parse(config.code));
  const excluded = parsed.files.includes
    .filter((item) => item.startsWith("!"))
    .map((item) => item.slice(1));
  if (excluded.some((item) => /[?*{}[\\]/u.test(item)) || "extends" in JSON.parse(config.code))
    throw new Error("unknown standard Biome input/config shape");
  const paths = new Set(["biome.json"]);
  for (const pattern of parsed.files.includes.filter((item) => !item.startsWith("!"))) {
    for (const name of new Bun.Glob(pattern).scanSync({
      cwd: root,
      onlyFiles: true,
      followSymlinks: false,
      dot: true,
    }))
      if (!excluded.some((item) => name === item || name.startsWith(`${item}/`))) paths.add(name);
  }
  const sources = [...paths].sort().map((sourcePath) => ({
    sourcePath,
    sourceSha256: readUnusedPhysicalSource(root, sourcePath).sha256,
  }));
  return {
    script: pkg.scripts.biome,
    configSha256: config.sha256,
    packageSha256: packageSource.sha256,
    sources,
    tools: standardBiomeTools(root),
  };
}

export function collectStandardUnusedRawBiome(
  root: string,
  directory: string,
): StandardUnusedRawRun {
  unusedGateDirectory(root, directory);
  const snapshot = standardRawSnapshot(root),
    reportPath = path.join(directory, "raw-biome.json");
  if (fs.existsSync(reportPath)) throw new Error("unused gate raw report already exists");
  const argv = [
    "bun",
    "run",
    "biome",
    "--reporter=json",
    `--reporter-file=${reportPath}`,
    "--max-diagnostics=none",
  ];
  const started = performance.now(),
    child = Bun.spawnSync(argv, { cwd: root }),
    elapsedMs = performance.now() - started;
  if (child.exitCode === null)
    throw new Error("standard Biome scan terminated without an exit code");
  fs.writeFileSync(path.join(directory, "raw-biome.stdout"), child.stdout, { flag: "wx" });
  fs.writeFileSync(path.join(directory, "raw-biome.stderr"), child.stderr, { flag: "wx" });
  fs.writeFileSync(
    path.join(directory, "raw-biome-process.json"),
    JSON.stringify({ argv, exitCode: child.exitCode, elapsedMs }, null, 2),
    { flag: "wx" },
  );
  if (JSON.stringify(snapshot) !== JSON.stringify(standardRawSnapshot(root)))
    throw new Error("standard Biome source/config/script changed during scan");
  const raw = readUnusedPhysicalSource(
    root,
    path.relative(root, reportPath).split(path.sep).join("/"),
  );
  const run = Object.freeze({
    root,
    directory,
    reportPath,
    reportSha256: raw.sha256,
    exitCode: child.exitCode,
    argv: Object.freeze(argv),
    snapshot,
    elapsedMs,
  });
  collectedRawRuns.set(run, JSON.stringify(run));
  fs.writeFileSync(
    path.join(directory, "raw-biome-inputs.json"),
    JSON.stringify(snapshot, null, 2),
    { flag: "wx" },
  );
  return run;
}

export function inspectStandardUnusedRawReport(
  value: unknown,
  exitCode: number,
  sourceCount: number,
) {
  const report = standardRawSchema.parse(value),
    counts = { error: 0, warning: 0, information: 0 };
  for (const diagnostic of report.diagnostics)
    counts[diagnostic.severity === "info" ? "information" : diagnostic.severity]++;
  if (
    ![0, 1].includes(exitCode) ||
    report.summary.diagnosticsNotPrinted !== 0 ||
    report.summary.skipped !== 0 ||
    report.summary.changed !== 0 ||
    report.summary.unchanged !== sourceCount ||
    counts.error !== report.summary.errors ||
    counts.warning !== report.summary.warnings ||
    counts.information !== report.summary.infos ||
    (counts.error + counts.warning === 0) !== (exitCode === 0)
  )
    throw new Error("incomplete/failed standard Biome report/exit/input counts");
  return report;
}

export function gateRawReport(root: string, run: StandardUnusedRawRun) {
  if (run.root !== root || collectedRawRuns.get(run) !== JSON.stringify(run))
    throw new Error("missing/changed actual standard Biome execution");
  if (JSON.stringify(run.snapshot) !== JSON.stringify(standardRawSnapshot(root)))
    throw new Error("stale standard Biome source/config/script pins");
  const raw = readUnusedPhysicalSource(
    root,
    path.relative(root, run.reportPath).split(path.sep).join("/"),
  );
  if (raw.sha256 !== run.reportSha256) throw new Error("changed actual standard Biome raw report");
  return inspectStandardUnusedRawReport(
    JSON.parse(raw.code),
    run.exitCode,
    run.snapshot.sources.length,
  );
}
