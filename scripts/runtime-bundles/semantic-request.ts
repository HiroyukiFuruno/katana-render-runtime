import { z } from "zod";

const range = z
  .object({ start: z.number().int().nonnegative(), end: z.number().int().positive() })
  .strict();
export const requestSchema = z
  .object({
    cwd: z.string(),
    config: z.string(),
    file: z.string(),
    codeSha256: z.string().regex(/^[a-f0-9]{64}$/u),
    declarations: z.array(range.extend({ symbol: z.string().min(1) }).strict()),
    vmOwner: z
      .object({
        config: z.string(),
        pins: z
          .array(
            z
              .object({ sourcePath: z.string(), sourceSha256: z.string().regex(/^[a-f0-9]{64}$/u) })
              .strict(),
          )
          .length(2),
        sourceBindingStart: range.shape.start,
        readFileStart: range.shape.start,
        urlConstructorStart: range.shape.start,
        createContextStart: range.shape.start,
        loadCalleeStart: range.shape.start,
        lookupCalleeStart: range.shape.start,
        loadSourceStart: range.shape.start,
        loadContextStart: range.shape.start,
        lookupContextStart: range.shape.start,
        literalSpan: range,
        callerRange: range,
      })
      .strict()
      .optional(),
    owner: z
      .object({
        config: z.string(),
        pins: z
          .array(
            z
              .object({ sourcePath: z.string(), sourceSha256: z.string().regex(/^[a-f0-9]{64}$/u) })
              .strict(),
          )
          .length(5),
        argumentStart: range.shape.start,
        constructorStart: range.shape.start,
        exportStart: range.shape.start,
        registryStart: range.shape.start,
        literalSpan: range,
      })
      .strict()
      .optional(),
  })
  .strict();
