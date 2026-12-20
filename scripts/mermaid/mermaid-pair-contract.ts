export type JsonValue =
  string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue };

export interface MermaidPairInput {
  directory: string;
  attemptDirectory?: string;
  slug: string;
  role: "official" | "candidate";
  sourceSvg: Buffer;
  renderedSvg: Buffer;
  png: Buffer;
  provenance: {
    path: string;
    sha256: string;
    document: JsonValue;
  };
  config: JsonValue;
  runtimeAssets: Array<{ path: string; sha256: string }>;
}

export interface MermaidPairManifest {
  schema: "katana-mermaid-image-pair-v1";
  diagnosticOnly: true;
  accepted: false;
  slug: string;
  role: "official" | "candidate";
  sourceSvgSha256: string;
  renderedSvgSha256: string;
  renderedSvgMatchesSource: boolean;
  pngSha256: string;
  png: { width: number; height: number };
  provenance: MermaidPairInput["provenance"];
  config: JsonValue;
  configSha256: string;
  runtimeAssets: MermaidPairInput["runtimeAssets"];
}
