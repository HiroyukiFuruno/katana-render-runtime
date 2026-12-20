import { z } from "zod";
import { rendererSource } from "./official-browser-callbacks";
import { sharedSvgCaptureRoute } from "./runtime-unused-origin";

export const strictCaptureSource = "scripts/mermaid/raster-capture-observation.ts";
export const strictImageSource = "scripts/mermaid/strict-svg-external-images.ts";
export const officialStrictConsumerRoute = [
  ...sharedSvgCaptureRoute,
  {
    sourcePath: strictImageSource,
    sourceSha256: "fce80ffe2c30649308fcabe1f47ac65250bfb03085506e7d3bc9f58fcefe9515",
  },
  {
    sourcePath: "scripts/mermaid/official-renderer-asset-inputs.ts",
    sourceSha256: "ec55f7a3de65b06a8c1bbd3e4ec80b2e97c7ae39f7d41db2bfbdca9c961ef90d",
  },
  {
    sourcePath: "scripts/mermaid/diagram-update.ts",
    sourceSha256: "697d79751ef214cc68ff13efee2da4764b932608fb740d3697bdac78fdd4820c",
  },
] as const;

const strictSourceBindingSchema = z
  .object({
    sourcePath: z.string(),
    sourceSha256: z.string().regex(/^[a-f0-9]{64}$/u),
  })
  .strict();
const strictRangeSchema = z
  .object({ start: z.number().int().nonnegative(), end: z.number().int().positive() })
  .strict();
export const officialStrictProgramSchema = strictSourceBindingSchema
  .extend({
    method: z.literal("renderVendorOriginalSvg").optional(),
    role: z.literal("callback"),
    mode: z.literal("strictVendorOriginal"),
    start: z.number().int().nonnegative(),
    end: z.number().int().positive(),
    removals: z.array(strictRangeSchema),
    data: z.string().nullable(),
    runtimeAstSha256: z.string().regex(/^[a-f0-9]{64}$/u),
    callAstSha256: z.string().regex(/^[a-f0-9]{64}$/u),
    consumerRoute: z
      .array(strictSourceBindingSchema)
      .refine(
        (route) =>
          route.map((binding) => binding.sourcePath).join("/") ===
          officialStrictConsumerRoute.map((binding) => binding.sourcePath).join("/"),
        "unknown official strict consumer route",
      ),
  })
  .strict()
  .refine((program) => program.start < program.end, "unknown official strict callback span")
  .refine(
    (program) =>
      officialStrictConsumerRoute.some((binding) => binding.sourcePath === program.sourcePath) &&
      program.consumerRoute.some(
        (binding) =>
          binding.sourcePath === program.sourcePath &&
          binding.sourceSha256 === program.sourceSha256,
      ),
    "unknown official strict program source pin",
  );

// 全sourceの再構成ではなく、既存の正規caller/branchを有限のAST registryで照合する。
export const officialStrictCallerMethods = {
  [rendererSource]: {
    renderPage: "a79336ff2fa62ffdab55b35e3a05f3f76c0943a06cece2fb0243dbe259ef00c5",
    installModeRuntime: "6bc1b915ac208e68f94619c42daa935adb438d87187b51f8cc6f9abb330c5de8",
    isStrictMode: "e39e8e91a3f433430ed395504ed991cc8345e13722a8191002200cb105b8e89c",
    capture: "b5f80f0c3517f7c57ba2e6ca6d5fb34da43e2f97066be15809a60c12ffab5bc9",
    renderSvg: "752c43d5ca595bb6659d0396b54691f7bd96b5beae145ae36ba490ccf669a176",
    renderVendorOriginalSvg: "92b9b0ee782111a5c2f84d27b3a950f8eeddaa288a66e3e6b023fab9e7916995",
    resizeCapture: "14e5a286e27378bd59229322c046e991c43ad1bb6050b18543f46e177ea8c694",
    waitForSvgImages: "612669970b33f1cb5fd8df340700576e328ab09c0bbcad7cff19da21f2505877",
  },
  "scripts/mermaid/rasterize-svg-dir.ts": {
    capture: "d3ef7901531d28f2af2701c142faf5641e38a44fbff6b0eb9b740975b772530f",
    waitUntilReady: "8471a9070aa4a4b931e36999cca0c5af88fe63c773fa78d236f2320269cd98c4",
  },
} as const;
export const officialStrictHelperFunctions = {
  prepareStrictSvgCapture: "653ba9e1a673dd741c035cfa3205da9b38120638f09dc21ba602ba5c2468b718",
  assignStrictSvg: "65d171841d33751fad405b751dc7e2591ed833a5dd9a76efd9d11f06333237a6",
  observeCaptureSnapshot: "bda9006f824aca086c5d461c3cc42bf9b6af4fe95e59c250c5e1949173f0fe8b",
  waitForStrictSvgExternalImages:
    "6ba0cc16e1533d6120ce1c975a2da3c992946febbf196a6cff909d3a5d60027a",
} as const;
