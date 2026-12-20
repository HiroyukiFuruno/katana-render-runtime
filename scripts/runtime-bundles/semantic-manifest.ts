import { createHash } from "node:crypto";
import { z } from "zod";
import type { RuntimeUnusedContext } from "./runtime-unused-contexts";
import {
  type EntrypointOwner,
  type entrypointReads,
  generatedEntrypointReadSchema,
} from "./runtime-unused-entrypoint-owner";
import {
  type browserAstNodes,
  type inspectSequenceVmOwner,
  RuntimeUnusedOrigin,
} from "./runtime-unused-origin";

export const sha = (value: string) => createHash("sha256").update(value).digest("hex");
const hash = z.string().regex(/^[a-f0-9]{64}$/u);
const rawPoint = z
  .object({
    sourcePath: z.string(),
    sourceSha256: hash,
    occurrence: z.number().int().nonnegative(),
    start: z.number().int().nonnegative(),
    end: z.number().int().positive(),
  })
  .strict();
export const point = rawPoint
  .extend({
    kind: z.literal("raw"),
    generatedStart: z.number().int().nonnegative(),
    generatedEnd: z.number().int().positive(),
  })
  .strict();
export const readPoint = z.discriminatedUnion("kind", [point, generatedEntrypointReadSchema]);
export const realm = z.enum([
  "mermaid",
  "drawio",
  "zenuml",
  "official-mermaid-browser",
  "rust-native-width-test-result",
  "sequence-vm-test",
]);
const contextPin = z
  .object({
    realm,
    stage: z.enum(["assembled", "normalized"]),
    codeSha256: hash,
    originSha256: hash,
  })
  .strict();
export const sharedUnusedSemanticManifestSchema = z
  .object({
    typescriptVersion: z.literal("7.1.2"),
    api: z.literal("typescript/sync"),
    sources: z.array(z.object({ sourcePath: z.string(), sourceSha256: hash }).strict()).nonempty(),
    contexts: z.array(contextPin).nonempty(),
    candidates: z.array(
      z
        .object({
          diagnosticIndex: z.number().int().nonnegative(),
          symbol: z.string().min(1),
          raw: rawPoint.omit({ occurrence: true }),
          bindings: z
            .array(
              z
                .object({
                  realm,
                  stage: contextPin.shape.stage,
                  declaration: point,
                  reads: z.array(readPoint),
                })
                .strict(),
            )
            .nonempty(),
        })
        .strict(),
    ),
  })
  .strict();
export type SharedUnusedSemanticManifest = z.infer<typeof sharedUnusedSemanticManifestSchema>;
export type SemanticGroup = {
  code: string;
  nodes: ReturnType<typeof browserAstNodes>;
  readEntrypoint: ReturnType<typeof entrypointReads>;
  owner: EntrypointOwner | null;
  vmOwner: ReturnType<typeof inspectSequenceVmOwner> | null;
  targets: {
    symbol: string;
    reads: z.infer<typeof readPoint>[];
    declaration: z.infer<typeof point>;
    result: { realm: string; stage: string; readCount: number };
  }[];
};

export function semanticContextPin(
  context: RuntimeUnusedContext,
  stage: "assembled" | "normalized",
) {
  if (!context.stages.includes(stage)) throw new Error("missing semantic context stage");
  return {
    realm: realm.parse(context.name),
    stage,
    codeSha256: sha(
      stage === "assembled" ? context.origin.assembled : context.origin.provenance.code,
    ),
    originSha256: sha(
      context.origin instanceof RuntimeUnusedOrigin
        ? JSON.stringify(context.origin.provenance)
        : context.origin.map,
    ),
  };
}
