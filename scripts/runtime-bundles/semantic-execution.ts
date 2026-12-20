import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { entrypointOwnerPaths } from "./runtime-unused-entrypoint-owner";

import { type SemanticGroup, sha } from "./semantic-manifest";
import { resultSchema, verifySemanticResult } from "./semantic-physical";

export function executeSemanticGroup(
  root: string,
  directory: string,
  index: number,
  group: SemanticGroup,
  nodeVersion: string,
) {
  const stem = path.join(directory, `semantic-${index}`),
    file = `${stem}.js`,
    config = `${stem}.json`,
    request = `${stem}-request.json`;
  fs.writeFileSync(file, group.code, { flag: "wx" });
  fs.writeFileSync(
    config,
    JSON.stringify({
      compilerOptions: {
        allowJs: true,
        checkJs: false,
        noLib: true,
        types: [],
        moduleDetection: "legacy",
      },
      files: [file],
    }),
    { flag: "wx" },
  );
  const ownerConfig = `${stem}-owner.json`;
  if (group.owner)
    fs.writeFileSync(
      ownerConfig,
      JSON.stringify({
        compilerOptions: {
          target: "ESNext",
          module: "ESNext",
          moduleResolution: "bundler",
          noLib: true,
          types: [],
        },
        files: entrypointOwnerPaths.slice(0, 4).map((name) => path.join(root, name)),
      }),
      { flag: "wx" },
    );
  const vmConfig = `${stem}-vm-owner.json`;
  if (group.vmOwner)
    fs.writeFileSync(
      vmConfig,
      JSON.stringify({
        compilerOptions: {
          target: "ESNext",
          module: "ESNext",
          moduleResolution: "bundler",
          types: ["node", "bun"],
        },
        files: [path.join(root, group.vmOwner.pins[1]?.sourcePath ?? "")],
      }),
      { flag: "wx" },
    );
  fs.writeFileSync(
    request,
    JSON.stringify({
      cwd: root,
      config,
      file,
      codeSha256: sha(group.code),
      ...(group.owner
        ? {
            owner: {
              config: ownerConfig,
              pins: group.owner.pins,
              argumentStart: group.owner.argumentSpan.start,
              constructorStart: group.owner.constructorSpan.start,
              exportStart: group.owner.exportSpan.start,
              registryStart: group.owner.registrySpan.start,
              literalSpan: group.owner.literalSpan,
            },
          }
        : {}),
      ...(group.vmOwner ? { vmOwner: { config: vmConfig, ...group.vmOwner } } : {}),
      declarations: group.targets.map((target) => ({
        symbol: target.symbol,
        start: target.declaration.generatedStart,
        end: target.declaration.generatedEnd,
      })),
    }),
    { flag: "wx" },
  );
  const output = execFileSync(
    "node",
    [
      "--experimental-strip-types",
      path.join(import.meta.dir, "runtime-unused-semantic-node.ts"),
      request,
    ],
    { encoding: "utf8", timeout: 30000 },
  );
  const actual = resultSchema.parse(JSON.parse(output));
  if (!fs.readFileSync(file).equals(Buffer.from(group.code)))
    throw new Error("semantic projection bytes changed");
  if (
    actual.nodeVersion !== nodeVersion ||
    actual.rows.length !== group.targets.length ||
    actual.ownerVerified !== Boolean(group.owner) ||
    actual.vmOwnerVerified !== Boolean(group.vmOwner)
  )
    throw new Error("changed semantic group/tool");
  group.targets.forEach((target, rowIndex) => {
    const row = actual.rows[rowIndex];
    verifySemanticResult(row, target.symbol, target.reads);
    if (!row) throw new Error("missing semantic row");
    target.result.readCount = row.reads.length;
  });
  fs.writeFileSync(`${stem}-result.json`, output, { flag: "wx" });
}
