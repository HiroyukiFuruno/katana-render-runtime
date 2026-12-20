import crypto from "node:crypto";
import fs from "node:fs";
import type { RuntimeAssetDefinition } from "./runtime-asset-common";
import { RuntimeAssetPaths } from "./runtime-asset-paths";

export const RuntimeAssetChecksum = {
  digestFile(filePath: string): string {
    return crypto.createHash("sha256").update(fs.readFileSync(filePath)).digest("hex");
  },
  readChecksumFile(filePath: string): string {
    const checksum = fs.readFileSync(filePath, "utf8").trim().split(/\s+/).at(0);
    if (checksum === undefined)
      throw new Error(`Runtime asset checksum file is empty: ${filePath}`);
    return checksum;
  },
  writeChecksumFile(definition: RuntimeAssetDefinition, version: string): string {
    const checksum = RuntimeAssetChecksum.digestFile(
      RuntimeAssetPaths.assetFile(definition, version),
    );
    fs.writeFileSync(
      RuntimeAssetPaths.checksumFile(definition, version),
      `${checksum}  ${definition.fileName}\n`,
      "utf8",
    );
    return checksum;
  },
};
