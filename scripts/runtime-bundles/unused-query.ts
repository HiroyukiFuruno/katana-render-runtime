import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { z } from "zod";
import type { RuntimeUnusedContext } from "./runtime-unused-contexts";
import { entrypointReads } from "./runtime-unused-entrypoint-owner";
import { sharedUnusedSemanticPoint } from "./runtime-unused-semantic-adapter";
import type { gateStageDeclarations } from "./unused-declarations";
import { digest } from "./unused-raw-schema";

const gateQuerySchema = z
  .object({
    nodeVersion: z.string(),
    typescriptVersion: z.literal("7.1.2"),
    api: z.literal("typescript/sync"),
    ownerVerified: z.literal(false),
    vmOwnerVerified: z.literal(false),
    rows: z.array(
      z
        .object({
          symbol: z.string(),
          reads: z.array(
            z
              .object({ start: z.number().int().nonnegative(), end: z.number().int().positive() })
              .strict(),
          ),
        })
        .strict(),
    ),
  })
  .strict();
export function queryGateStage(
  root: string,
  directory: string,
  context: RuntimeUnusedContext,
  stage: "assembled" | "normalized",
  targets: ReturnType<typeof gateStageDeclarations>,
) {
  const code = stage === "assembled" ? context.origin.assembled : context.origin.provenance.code,
    file = path.join(directory, "query.js"),
    config = path.join(directory, "query.json"),
    request = path.join(directory, "query-request.json");
  fs.writeFileSync(file, code, { flag: "wx" });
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
  fs.writeFileSync(
    request,
    JSON.stringify({
      cwd: root,
      config,
      file,
      codeSha256: digest(code),
      declarations: targets.map(({ row, binding }) => ({
        symbol: row.candidate?.symbol,
        start: binding.declaration.generatedStart,
        end: binding.declaration.generatedEnd,
      })),
    }),
    { flag: "wx" },
  );
  const started = performance.now(),
    output = execFileSync(
      "node",
      [
        "--experimental-strip-types",
        path.join(import.meta.dir, "runtime-unused-semantic-node.ts"),
        request,
      ],
      { encoding: "utf8", timeout: 30000 },
    ),
    actual = gateQuerySchema.parse(JSON.parse(output));
  fs.writeFileSync(path.join(directory, "query-result.json"), output, { flag: "wx" });
  if (actual.rows.length !== targets.length) throw new Error("missing actual semantic query row");
  const readEntrypoint = entrypointReads(root, context, stage);
  actual.rows.forEach((actualRow, index) => {
    const target = targets[index];
    if (actualRow.symbol !== target?.row.candidate?.symbol)
      throw new Error("changed query declaration symbol");
    target.binding.reads = actualRow.reads.map((read) => {
      try {
        return sharedUnusedSemanticPoint(context, stage, read.start, read.end);
      } catch {
        return readEntrypoint(read.start, read.end);
      }
    });
  });
  return { nodeProcessCount: 1, elapsedMs: performance.now() - started };
}
