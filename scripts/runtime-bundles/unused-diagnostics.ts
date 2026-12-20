import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { inspectUnusedBiomeReport } from "./runtime-unused-biome";

export function artifactConfiguration(root: string, directory: string): string {
  const raw: unknown = JSON.parse(fs.readFileSync(path.join(root, "biome.json"), "utf8"));
  const config = z.record(z.string(), z.unknown()).parse(raw);
  // raw sourceの設定は変更せず、同rulesを検証専用中間入力にだけ適用する。
  config.files = { includes: ["**/*.js"] };
  const target = path.join(directory, "biome-context-probe.json");
  fs.writeFileSync(target, JSON.stringify(config));
  return target;
}

export function contextDiagnostics(
  root: string,
  directory: string,
  config: string,
  name: string,
  code: string,
) {
  const file = path.join(directory, `${name}.js`);
  const report = path.join(directory, `${name}.json`);
  const expectedBytes = Buffer.from(code);
  fs.writeFileSync(file, expectedBytes);
  const assertInput = () => {
    if (
      !fs.lstatSync(file).isFile() ||
      fs.lstatSync(file).isSymbolicLink() ||
      !fs.readFileSync(file).equals(expectedBytes)
    )
      throw new Error("Biome context bytes changed");
  };
  assertInput();
  const argv = [
    "bunx",
    "--no-install",
    "biome",
    "lint",
    `--config-path=${config}`,
    "--only=correctness/noUnusedVariables",
    "--only=correctness/noUnusedFunctionParameters",
    "--error-on-warnings",
    "--max-diagnostics=none",
    "--reporter=json",
    `--reporter-file=${report}`,
    file,
  ];
  const child = Bun.spawnSync(argv, { cwd: root, timeout: 5000 });
  if (child.exitCode === null) throw new Error("Biome lint terminated without an exit code");
  fs.writeFileSync(path.join(directory, `${name}.stdout`), child.stdout);
  fs.writeFileSync(path.join(directory, `${name}.stderr`), child.stderr);
  assertInput();
  const diagnostics = inspectUnusedBiomeReport(
    JSON.parse(fs.readFileSync(report, "utf8")),
    child.exitCode,
  );
  for (const diagnostic of diagnostics)
    if (path.resolve(root, diagnostic.location.path) !== file)
      throw new Error("diagnostic source does not match actual context");
  return {
    diagnostics,
    argv,
    exit: child.exitCode,
    codeSha256: createHash("sha256").update(expectedBytes).digest("hex"),
  };
}

export function createUnusedBiomeConfiguration(root: string, directory: string): string {
  return artifactConfiguration(root, directory);
}

export function runUnusedContextDiagnostics(
  root: string,
  directory: string,
  config: string,
  name: string,
  code: string,
) {
  return contextDiagnostics(root, directory, config, name, code);
}
