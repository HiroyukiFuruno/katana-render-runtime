import { z } from "zod";
import { strings, TOMLI_ROOT } from "./owned-input-paths";

const TOMLI_WHEEL = {
  filename: "tomli-2.5.0-py3-none-any.whl",
  url: "https://files.pythonhosted.org/packages/60/3f/3e3f8fd0919249b0200c80fbc4f9a1e70be19f9883da71dfb7f8b9ab8aca/tomli-2.5.0-py3-none-any.whl",
  sha256: "32a7b79ac57a2e83670ce329ccf675798bc5a2094783a63676866b70503f2e2b",
} as const;
export const TOMLI_FILES = {
  [`${TOMLI_ROOT}/__init__.py`]: "7182927b251660b7d649eec79e0dcaf03a59973793400990a693d9f6f8b73eca",
  [`${TOMLI_ROOT}/_parser.py`]: "3e782f1bc85639ecef630ae686df3d849f2bedd2e9c987d8f5109a5a154df131",
  [`${TOMLI_ROOT}/_re.py`]: "a12359fe294523a72112e434d58452a14c9d050affa2417f9927474e4166bfdd",
  [`${TOMLI_ROOT}/_types.py`]: "f864c6d9552a929c7032ace654ee05ef26ca75d21b027b801d77e65907138b74",
  [`${TOMLI_ROOT}/py.typed`]: "f0f8f2675695a10a5156fb7bd66bafbaae6a13e8d315990af862c792175e6e67",
  [`${TOMLI_ROOT}/LICENSE`]: "b80816b0d530b8accb4c2211783790984a6e3b61922c2b5ee92f3372ab2742fe",
} as const;
export const tomliRuffConfiguration = z.strictObject({
  "target-version": z.literal("py38"),
  "required-version": z.literal("==0.16.10"),
});
export const tomliProvenance = z.strictObject({
  distribution: z.literal("tomli"),
  version: z.literal("2.5.0"),
  requiresPython: z.literal(">=3.8"),
  source: z.literal("https://pypi.org/pypi/tomli/2.5.0/json"),
  wheel: z.strictObject({
    filename: z.literal(TOMLI_WHEEL.filename),
    url: z.literal(TOMLI_WHEEL.url),
    sha256: z.literal(TOMLI_WHEEL.sha256),
  }),
  files: z.record(z.string(), z.string()),
  licenseSHA256: z.literal(TOMLI_FILES[`${TOMLI_ROOT}/LICENSE`]),
  preservation: z.literal(
    "Unmodified official package bytes; import package directory named _tomli uses upstream relative imports.",
  ),
});
export const moonOwnerAstResult = z.strictObject({
  schema: z.literal(1),
  contract: z.literal("moon-owner-host-evidence-barrier-v3"),
  valid: z.boolean(),
  limitations: z.tuple([z.string(), z.string()]),
  schedulerTasks: z
    .record(
      z.string(),
      z.strictObject({
        deps: strings,
        leaf: z.string().nullable(),
        options: z.record(z.string(), z.union([z.string(), z.boolean()])),
      }),
    )
    .nullable(),
});
type MoonOwnerSchedulerTasks = NonNullable<z.infer<typeof moonOwnerAstResult>["schedulerTasks"]>;
export type MoonOwnerSchedulerTask = MoonOwnerSchedulerTasks[string];
export const packageContract = z.object({
  scripts: z.record(z.string(), z.string()),
  devDependencies: z.record(z.string(), z.string()).default({}),
});
export const biomeContract = z.object({
  files: z.object({ includes: strings }),
  linter: z.object({ enabled: z.boolean().optional() }).optional(),
  overrides: z
    .array(
      z.object({
        includes: strings,
        linter: z.object({ enabled: z.boolean().optional() }).optional(),
      }),
    )
    .default([]),
});
export const pythonRecords = z.array(
  z.strictObject({
    path: z.string(),
    kind: z.enum(["unittest", "none", "unknown"]),
    entry: z.string().optional(),
  }),
);
