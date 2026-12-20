import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export function decodePng(bytes: Buffer): { width: number; height: number } {
  const temp = path.join(fs.mkdtempSync(path.join(os.tmpdir(), ".katana-png-check-")), "image.png");
  try {
    fs.writeFileSync(temp, bytes, { flag: "wx" });
    return identifyPng(temp);
  } finally {
    fs.rmSync(path.dirname(temp), { recursive: true, force: true });
  }
}

export function verifyPngFile(filePath: string, expected: { width: number; height: number }) {
  const actual = identifyPng(filePath);
  if (actual.width !== expected.width || actual.height !== expected.height) {
    throw new Error(`Mermaid PNG dimensions changed during publication: ${filePath}`);
  }
}

function identifyPng(filePath: string): { width: number; height: number } {
  const result = execFileSync("magick", ["identify", "-format", "%m %w %h", filePath], {
    encoding: "utf8",
  }).trim();
  const match = /^PNG\s+(\d+)\s+(\d+)$/.exec(result);
  if (match === null) throw new Error(`Mermaid capture is not a decodable PNG: ${filePath}`);
  const width = Number(match[1]);
  const height = Number(match[2]);
  if (width < 1 || height < 1) throw new Error(`Mermaid PNG has invalid dimensions: ${filePath}`);
  return { width, height };
}
