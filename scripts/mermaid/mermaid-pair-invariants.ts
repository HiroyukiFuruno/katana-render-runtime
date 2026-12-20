import fs from "node:fs";
import path from "node:path";
import { fileSha256 } from "./mermaid-pair-checksum";
import type { MermaidPairInput } from "./mermaid-pair-contract";

export function pairPaths(directory: string, slug: string) {
  return {
    svg: path.join(directory, `${slug}.svg`),
    renderedSvg: path.join(directory, `${slug}.rendered.svg`),
    png: path.join(directory, `${slug}.png`),
    manifest: path.join(directory, `${slug}.pair.json`),
  };
}

export function validateRuntimeAssets(assets: MermaidPairInput["runtimeAssets"]) {
  for (const asset of assets) {
    if (asset.path.trim() === "" || !/^[a-f0-9]{64}$/.test(asset.sha256)) {
      throw new Error(`Invalid Mermaid runtime asset binding: ${asset.path}`);
    }
    const sourcePath = path.resolve(asset.path);
    if (
      fs.lstatSync(sourcePath).isSymbolicLink() ||
      !fs.statSync(sourcePath).isFile() ||
      fileSha256(sourcePath) !== asset.sha256
    ) {
      throw new Error(`Mermaid runtime asset hash changed: ${sourcePath}`);
    }
  }
}

export function assertSafeSlug(slug: string) {
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(slug) || slug === "." || slug === "..") {
    throw new Error(`Unsafe Mermaid fixture slug: ${slug}`);
  }
}
