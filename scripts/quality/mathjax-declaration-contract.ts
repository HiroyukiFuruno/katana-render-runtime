import path from "node:path";
import { z } from "zod";
import { publishedInputs, registryConsumerRoot } from "../runtime-bundles/published-inputs";
import {
  closure,
  compilerFiles,
  installed,
  lockEntry,
  MATHJAX_RUNTIME,
  profileFlags,
  requireBoundary,
  samePaths,
  sha,
} from "./mathjax-declaration-compiler";

export const MATHJAX_TYPE_PROFILE = "scripts/quality/tsconfig-owned-native-mathjax.json";
export const MATHJAX_DECL_PROFILE = "scripts/quality/tsconfig-owned-native-mathjax-decls.json";
export const MATHJAX_PROVENANCE = "scripts/quality/mathjax-declaration-provenance.json";
// 資源はrender_bundleへ借用するが、リクエスト直列化とMathJax入口のABI境界は維持する。
const MATHJAX_RUST_REQUEST_SHA256 =
  "51a88f81c92076dc82ae41aaead41741b84128885f0ff74acc01e2684ba2f807";
const MATHJAX_RUST_SCRIPTS_SHA256 =
  "cd24a56b27e96d0050eedd814ecce3fa973f480852247f358e5b99d1a4c43e10";

const renderer = "crates/katana-render-runtime/src/markdown/mathjax_renderer/";
const request = `${renderer}js_runtime.rs`;
const scripts = `${renderer}js_runtime_scripts.rs`;
// 公開版は色設定とスクリプト実行を分離先に委譲し、名前をアクセサーで取得する。
const publishedRequest = "87cc44547e2921202bbf6a7e88f5d2700440b81b04d64ddccd335067d10ae003";
const publishedScripts = "504f53afbd929292351a8adf32510dad091f2535c44679067bd5acce625f5582";

export { MATHJAX_RUNTIME } from "./mathjax-declaration-compiler";
export const MATHJAX_ABI =
  "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime/host_mathjax.d.ts";
// 公式型と注釈境界のレビュー後だけ更新し、検査対象から期待値を自動生成しない。
const PROVENANCE_SHA256 = "985794f8413337d0c86b0bbe4f2881095ad3b95b3ea63d039cab61e56baea7ea";
const digestSchema = z.string().regex(/^[a-f0-9]{64}$/);
const provenanceSchema = z.strictObject({
  schema: z.literal(1),
  library: z.strictObject({
    name: z.literal("@mathjax/src"),
    version: z.literal("4.1.3"),
    packageSHA256: digestSchema,
    lockEntrySHA256: digestSchema,
  }),
  compiler: z.strictObject({
    version: z.literal("7.1.2"),
    packageSHA256: digestSchema,
    lockEntrySHA256: digestSchema,
    libs: z.array(z.strictObject({ name: z.string(), sha256: digestSchema })).length(69),
  }),
  owned: z.strictObject({
    runtimeSHA256: digestSchema,
    abiSHA256: digestSchema,
    consumerConfigSHA256: digestSchema,
    companionConfigSHA256: digestSchema,
    rustRequestSHA256: digestSchema,
    rustScriptsSHA256: digestSchema,
  }),
  declarations: z.array(z.strictObject({ path: z.string(), sha256: digestSchema })).length(77),
});

export interface MathJaxTypeProject {
  name: string;
  files: ReadonlySet<string>;
  options: Readonly<Record<string, unknown>>;
}

export function inspectMathJaxDeclarations(
  root: string,
  projects: readonly MathJaxTypeProject[],
  read: (name: string) => string,
): { inputDigest: string; issues: string[] } {
  const pins: string[] = [];
  const observed = new Map<string, string>();
  const canonical = path.resolve(root) === registryConsumerRoot;
  let published: ReturnType<typeof publishedInputs> | undefined;
  const source = (name: string): string => {
    let value: string;
    if (canonical && (name === request || name === scripts)) {
      published ??= publishedInputs("mathjax");
      value = published(name).source;
    } else value = read(name);
    const prior = observed.get(name);
    requireBoundary(prior === undefined || prior === sha(value), `MathJax input changed: ${name}`);
    observed.set(name, sha(value));
    return value;
  };
  try {
    const consumer = projects.find((project) => project.name === MATHJAX_TYPE_PROFILE);
    const companion = projects.find((project) => project.name === MATHJAX_DECL_PROFILE);
    requireBoundary(
      consumer !== undefined && companion !== undefined,
      "MathJax paired profiles are missing",
    );
    if (!consumer || !companion) throw new Error("MathJax paired profiles are missing");
    profileFlags(consumer, true);
    profileFlags(companion, false);
    requireBoundary(
      samePaths(consumer.files, [MATHJAX_RUNTIME, MATHJAX_ABI]),
      "MathJax consumer source set changed",
    );
    const manifest = source(MATHJAX_PROVENANCE);
    requireBoundary(sha(manifest) === PROVENANCE_SHA256, "unreviewed MathJax provenance");
    const provenance = provenanceSchema.parse(JSON.parse(manifest));
    requireBoundary(
      sha(source(MATHJAX_RUNTIME)) === provenance.owned.runtimeSHA256,
      "unreviewed MathJax runtime annotations or API use",
    );
    requireBoundary(
      sha(source(MATHJAX_ABI)) === provenance.owned.abiSHA256,
      "unreviewed Rust MathJax ABI declaration",
    );
    requireBoundary(
      sha(source(MATHJAX_TYPE_PROFILE)) === provenance.owned.consumerConfigSHA256 &&
        sha(source(MATHJAX_DECL_PROFILE)) === provenance.owned.companionConfigSHA256,
      "unreviewed MathJax profile configuration",
    );
    requireBoundary(
      sha(source(request)) === (canonical ? publishedRequest : MATHJAX_RUST_REQUEST_SHA256) &&
        sha(source(scripts)) === (canonical ? publishedScripts : MATHJAX_RUST_SCRIPTS_SHA256),
      "Rust MathJax request/call origin changed",
    );
    const pkg = source("node_modules/@mathjax/src/package.json");
    requireBoundary(
      sha(pkg) === provenance.library.packageSHA256,
      "MathJax package identity changed",
    );
    requireBoundary(
      sha(installed("node_modules/typescript/package.json")) === provenance.compiler.packageSHA256,
      "compiler package identity changed",
    );
    const lock = source("bun.lock");
    requireBoundary(
      lockEntry(lock, "@mathjax/src") === provenance.library.lockEntrySHA256 &&
        lockEntry(lock, "typescript") === provenance.compiler.lockEntrySHA256,
      "MathJax/compiler lock entry changed",
    );
    const vendor = new Map(provenance.declarations.map((file) => [file.path, file.sha256]));
    const libs = new Map(provenance.compiler.libs.map((file) => [file.name, file.sha256]));
    requireBoundary(vendor.size === 77 && libs.size === 69, "duplicate declaration provenance");
    const own = closure(root, compilerFiles(root, consumer.name), source, vendor, libs, pins);
    const companionOwned = closure(
      root,
      compilerFiles(root, companion.name),
      source,
      new Map(),
      libs,
      pins,
    );
    requireBoundary(
      samePaths(own, companion.files) && samePaths(own, companionOwned),
      "ALL owned declarations must have equal strict companion coverage",
    );
    requireBoundary(
      projects.some(
        (project) =>
          project.name !== consumer.name &&
          project.name !== companion.name &&
          project.options.skipLibCheck !== true &&
          Array.isArray(project.options.lib) &&
          project.options.lib.includes("es2024"),
      ),
      "compiler ES libraries lack ordinary strict coverage",
    );
    for (const name of observed.keys()) source(name);
    pins.push(...[...observed].map(([name, hash]) => `${name}\0${hash}\n`));
    return { inputDigest: sha(pins.sort().join("")), issues: [] };
  } catch (error) {
    return {
      inputDigest: sha(pins.sort().join("")),
      issues: [error instanceof Error ? error.message : String(error)],
    };
  }
}
