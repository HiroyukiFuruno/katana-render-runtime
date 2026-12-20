import { createHash } from "node:crypto";
import fs from "node:fs";

export function sha256(bytes: Buffer): string {
  return createHash("sha256").update(bytes).digest("hex");
}

export function fileSha256(filePath: string): string {
  return sha256(fs.readFileSync(filePath));
}
