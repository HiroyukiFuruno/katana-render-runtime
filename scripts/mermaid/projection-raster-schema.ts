import { z } from "zod";

export const projectedRasterBoundsFields = {
  roi: z
    .object({
      x: z.number().int().nonnegative(),
      y: z.number().int().nonnegative(),
      width: z.number().int().positive(),
      height: z.number().int().positive(),
    })
    .strict(),
  width: z.number().int().positive(),
  height: z.number().int().positive(),
};

const fixedInitialViewportSchema = z
  .object({
    width: z.literal(1520),
    height: z.literal(845),
    deviceScaleFactor: z.literal(1),
  })
  .strict();

export const actualCaptureViewportSchema = z
  .object({
    width: z.number().int().positive(),
    height: z.number().int().positive(),
    deviceScaleFactor: z.literal(1),
  })
  .strict();

export const projectedBrowserSchema = z
  .object({
    version: z.string().min(1),
    executablePath: z.string().min(1),
    executableSha256: z.string().regex(/^[a-f0-9]{64}$/),
    viewport: fixedInitialViewportSchema.optional(),
    captureViewportPolicy: z
      .literal("browser-candidate-paint-projected-onto-official-geometry-raw-viewport-v2")
      .optional(),
    initialViewport: fixedInitialViewportSchema.optional(),
  })
  .strict()
  .superRefine((browser, context) => {
    const isCurrent = browser.captureViewportPolicy !== undefined;
    if (isCurrent && (browser.initialViewport === undefined || browser.viewport !== undefined)) {
      context.addIssue({
        code: "custom",
        message: "Current projected raster must bind its initial viewport",
      });
    }
    if (!isCurrent && (browser.viewport === undefined || browser.initialViewport !== undefined)) {
      context.addIssue({
        code: "custom",
        message: "Legacy projected raster must retain its fixed viewport",
      });
    }
  });
