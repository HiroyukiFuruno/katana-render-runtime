import fs from "node:fs";
import path from "node:path";
import type { NeutralRasterInput } from "./neutral-raster-contract";

export function assertFreshDirectory(outputDirectory: string, inputs: NeutralRasterInput[]) {
  const resolved = path.resolve(outputDirectory);
  if (!path.isAbsolute(resolved) || fs.existsSync(resolved)) {
    throw new Error("Neutral derivative output must be a fresh owned directory");
  }
  if (
    inputs.length === 0 ||
    new Set(inputs.map((input) => input.outputPngPath)).size !== inputs.length ||
    new Set(inputs.map((input) => input.outputSvgPath)).size !== inputs.length ||
    new Set(inputs.map((input) => `${input.slug}/${input.role}`)).size !== inputs.length
  ) {
    throw new Error("Neutral raster input inventory is empty or duplicated");
  }
  fs.mkdirSync(resolved, { recursive: false, mode: 0o700 });
  for (const input of inputs) {
    if (
      path.dirname(path.resolve(input.outputPngPath)) !== resolved ||
      path.dirname(path.resolve(input.outputSvgPath)) !== resolved
    ) {
      throw new Error("Neutral derivative files must be direct children of their owned directory");
    }
  }
}
