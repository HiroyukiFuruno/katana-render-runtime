import fs from "node:fs";
import path from "node:path";
import { sha256 } from "./mermaid-pair-checksum";
import type { MermaidPairInput, MermaidPairManifest } from "./mermaid-pair-contract";
import { parsePairManifest } from "./mermaid-pair-decoder";
import { assertSafeSlug, pairPaths, validateRuntimeAssets } from "./mermaid-pair-invariants";
import { decodePng, verifyPngFile } from "./mermaid-pair-png";
import {
  assertPairTargetsSafe,
  commitPair,
  createAttemptWorkspace,
  rollbackPair,
  writeStagedPair,
} from "./mermaid-pair-transaction";

export function publishMermaidPair(input: MermaidPairInput): MermaidPairManifest {
  assertSafeSlug(input.slug);
  fs.mkdirSync(input.directory, { recursive: true });
  const paths = pairPaths(input.directory, input.slug);
  assertPairTargetsSafe(paths);
  validateRuntimeAssets(input.runtimeAssets);
  const widthHeight = decodePng(input.png);
  const manifest: MermaidPairManifest = {
    schema: "katana-mermaid-image-pair-v1",
    diagnosticOnly: true,
    accepted: false,
    slug: input.slug,
    role: input.role,
    sourceSvgSha256: sha256(input.sourceSvg),
    renderedSvgSha256: sha256(input.renderedSvg),
    renderedSvgMatchesSource: input.sourceSvg.equals(input.renderedSvg),
    pngSha256: sha256(input.png),
    png: widthHeight,
    provenance: input.provenance,
    config: input.config,
    configSha256: sha256(Buffer.from(JSON.stringify(input.config))),
    runtimeAssets: input.runtimeAssets,
  };
  const parent = createAttemptWorkspace(input);
  const staged = {
    svg: path.join(parent, `${input.slug}.svg`),
    renderedSvg: path.join(parent, `${input.slug}.rendered.svg`),
    png: path.join(parent, `${input.slug}.png`),
    manifest: path.join(parent, `${input.slug}.pair.json`),
  };
  const backups = new Map<string, string | null>();
  let committed = false;
  try {
    writeStagedPair(staged, input, manifest);
    verifyPngFile(staged.png, widthHeight);
    commitPair(paths, staged, parent, backups);
    verifyMermaidPair(input.directory, input.slug, input.role);
    committed = true;
    return manifest;
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    try {
      rollbackPair(paths, backups, parent);
    } catch (rollbackError) {
      const rollbackDetail =
        rollbackError instanceof Error ? rollbackError.message : String(rollbackError);
      throw new Error(
        `Mermaid pair publication failed; rollback failed and attempt is retained at ${parent}: ${detail}; ${rollbackDetail}`,
      );
    }
    throw new Error(
      `Mermaid pair publication failed; previous pair restored and attempt retained at ${parent}: ${detail}`,
    );
  } finally {
    if (committed) fs.rmSync(parent, { recursive: true, force: true });
  }
}

export function verifyMermaidPair(
  directory: string,
  slug: string,
  role: MermaidPairManifest["role"],
): MermaidPairManifest {
  assertSafeSlug(slug);
  if (fs.lstatSync(directory).isSymbolicLink()) {
    throw new Error(`Mermaid pair directory must not be a symlink: ${directory}`);
  }
  const paths = pairPaths(directory, slug);
  for (const filePath of Object.values(paths)) {
    if (!fs.existsSync(filePath) || fs.lstatSync(filePath).isSymbolicLink()) {
      throw new Error(`Mermaid pair is incomplete or unsafe for ${slug}: ${filePath}`);
    }
  }
  const manifest = parsePairManifest(fs.readFileSync(paths.manifest, "utf8"));
  if (!manifest.provenance.path.startsWith("embedded:")) {
    throw new Error(`Mermaid pair provenance must be embedded for ${slug}`);
  }
  validateRuntimeAssets(manifest.runtimeAssets);
  const svg = fs.readFileSync(paths.svg);
  const renderedSvg = fs.readFileSync(paths.renderedSvg);
  const png = fs.readFileSync(paths.png);
  if (
    manifest.schema !== "katana-mermaid-image-pair-v1" ||
    manifest.slug !== slug ||
    manifest.role !== role ||
    manifest.diagnosticOnly !== true ||
    manifest.accepted !== false ||
    manifest.sourceSvgSha256 !== sha256(svg) ||
    manifest.renderedSvgSha256 !== sha256(renderedSvg) ||
    manifest.renderedSvgMatchesSource !== svg.equals(renderedSvg) ||
    manifest.pngSha256 !== sha256(png) ||
    manifest.configSha256 !== sha256(Buffer.from(JSON.stringify(manifest.config))) ||
    manifest.provenance.sha256 !== sha256(Buffer.from(JSON.stringify(manifest.provenance.document)))
  ) {
    throw new Error(`Mermaid pair manifest does not match its files for ${slug}`);
  }
  verifyPngFile(paths.png, manifest.png);
  return manifest;
}

export function requireStrictRenderedPair(manifest: MermaidPairManifest) {
  if (!manifest.renderedSvgMatchesSource) {
    throw new Error(`Mermaid strict pair rejected ${manifest.slug}: rendered SVG bytes differ`);
  }
}

export function requireReferenceMode(manifest: MermaidPairManifest, mode: string, scope: string) {
  const config = manifest.config;
  if (
    typeof config !== "object" ||
    config === null ||
    Array.isArray(config) ||
    config.referenceMode !== mode ||
    config.referenceScope !== scope
  ) {
    throw new Error(`Mermaid pair has incompatible reference mode or scope: ${manifest.slug}`);
  }
}

export { fileSha256, sha256 } from "./mermaid-pair-checksum";
export type { JsonValue, MermaidPairInput, MermaidPairManifest } from "./mermaid-pair-contract";
export { parseJsonValue } from "./mermaid-pair-decoder";
