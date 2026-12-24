import { createHash } from "node:crypto";
import { z } from "zod";
import { REVIEWED_MOON_VERSION } from "./harness-contract-graph";
import moonAuthorityInputs from "./moon-authority-inputs.json";

export const sha256 = z.string().regex(/^[0-9a-f]{64}$/);
export const moonAuthorityRegistry = z.strictObject({
  schema: z.literal(1),
  inputs: z
    .record(z.string().min(1), z.literal(true))
    .refine((inputs) => Object.keys(inputs).length > 0),
});
export type MoonAuthorityName = keyof typeof moonAuthorityInputs.inputs;
export const moonAuthorityNames = Object.keys(moonAuthorityInputs.inputs) as MoonAuthorityName[];
export const inputSha256 = z.strictObject(
  Object.fromEntries(moonAuthorityNames.map((name) => [name, sha256])) as Record<
    MoonAuthorityName,
    typeof sha256
  >,
);

export const moonEntry = z.enum(["coverage", "runtime-bundle-check"]);
const nanoseconds = z.string().regex(/^(?:0|[1-9][0-9]*)$/);
export const head = z.string().regex(/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/);
export const moonTask = z.strictObject({
  deps: z.array(z.string()).refine((deps) => new Set(deps).size === deps.length),
  leaf: z.string().nullable(),
  options: z.looseObject({
    cache: z.union([z.boolean(), z.literal("local")]),
    shell: z.literal(false),
    allowFailure: z.literal(false),
    expectFailure: z.literal(false),
    runInCI: z.literal("always"),
  }),
});
export const runContract = z.strictObject({
  schema: z.literal(1),
  project: z.literal("krr"),
  entry: moonEntry,
  version: z.literal(REVIEWED_MOON_VERSION),
  inputSha256,
  tasks: z.record(z.string().min(1), moonTask),
});
export const preflightContract = z.strictObject({
  schema: z.literal(1),
  staticContractOnly: z.literal(true),
  errors: z.array(z.string()).length(0),
  moonRunContract: runContract,
});
export const verificationRequest = z.strictObject({
  schema: z.literal(1),
  entry: moonEntry.default("coverage"),
  preflightText: z.string(),
  reportText: z.string(),
  reportSha256: sha256,
  inputSha256Before: inputSha256,
  inputSha256After: inputSha256,
  headBefore: head,
  headAfter: head,
  startedNs: nanoseconds,
  finishedNs: nanoseconds,
  reportMtimeNs: nanoseconds,
});
export const verificationSuccess = z.strictObject({
  schema: z.literal(1),
  status: z.literal("verified"),
  reportSha256: sha256,
  inputSha256,
  head,
  startedNs: nanoseconds,
  finishedNs: nanoseconds,
  reportMtimeNs: nanoseconds,
});

export type MoonRunContract = z.infer<typeof runContract>;

export function bytesSha256(bytes: Uint8Array): string {
  return createHash("sha256").update(bytes).digest("hex");
}

export function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("expected object");
  return value as Record<string, unknown>;
}
