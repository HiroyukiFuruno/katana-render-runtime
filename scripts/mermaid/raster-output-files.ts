import { createHash } from "node:crypto";
import fs from "node:fs";

export function writeNewFile(filePath: string, value: string) {
  fs.writeFileSync(filePath, value, { encoding: "utf8", flag: "wx", mode: 0o600 });
}

export function pngDimensions(png: Buffer): { width: number; height: number } {
  if (png.length < 24 || png.subarray(0, 8).toString("hex") !== "89504e470d0a1a0a") {
    throw new Error("Neutral raster output is not a PNG");
  }
  return { width: png.readUInt32BE(16), height: png.readUInt32BE(20) };
}

export function digest(value: Buffer): string {
  return createHash("sha256").update(value).digest("hex");
}
