import path from "node:path";

const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
const JPEG_SIGNATURE = Buffer.from([0xff, 0xd8, 0xff]);

function startsWith(content: Buffer, signature: Buffer): boolean {
  return content.subarray(0, signature.length).equals(signature);
}

function rasterFormatMatches(extension: string, content: Buffer): boolean {
  switch (extension) {
    case ".png":
      return startsWith(content, PNG_SIGNATURE);
    case ".jpg":
    case ".jpeg":
      return startsWith(content, JPEG_SIGNATURE);
    case ".gif":
      return ["GIF87a", "GIF89a"].includes(content.subarray(0, 6).toString("ascii"));
    case ".webp":
      return (
        content.subarray(0, 4).toString("ascii") === "RIFF" &&
        content.subarray(8, 12).toString("ascii") === "WEBP"
      );
    default:
      return true;
  }
}

export function assertDrawioImageFormat(logicalPath: string, content: Buffer): void {
  const extension = path.extname(logicalPath).toLowerCase();
  if (!rasterFormatMatches(extension, content)) {
    throw new Error(`Draw.io resource content does not match its image extension: ${logicalPath}`);
  }
}
