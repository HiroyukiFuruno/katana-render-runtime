import { execFileSync } from "node:child_process";
import { z } from "zod";
import { object, type SourceCodeContext } from "./graph-foundation";
import { HTML_NATIVE_MANIFEST, HTML_NATIVE_MEMBER } from "./graph-mathjax-native";
import { sourceDigest } from "./graph-native-unit";

const owner = "katana-render-html";
const digest = z.string().regex(/^[a-f0-9]{64}$/);
const publication = z
  .object({
    version: z.string().min(1),
    checksum: digest,
    sources: z.record(z.string(), digest),
  })
  .strict();

type Read = SourceCodeContext["read"];
type Publication = z.infer<typeof publication>;
const inventories = new WeakMap<Read, Publication>();

function publishedSources(read: Read): Publication {
  const cached = inventories.get(read);
  if (cached) return cached;
  const source = execFileSync("python3", ["scripts/release/module_packages.py", "html-sources"], {
    encoding: "utf8",
  });
  const inventory = publication.parse(JSON.parse(source));
  inventories.set(read, inventory);
  return inventory;
}

function htmlProducer(read: Read, relative: string) {
  const manifest = object(Bun.TOML.parse(read(HTML_NATIVE_MANIFEST) ?? ""));
  const proof = object(JSON.parse(read("docs/release/module-proofs.json") ?? "{}"));
  const html = object(object(proof?.crates)?.[owner]);
  if (
    !html ||
    typeof html.version !== "string" ||
    object(manifest?.dependencies)?.[owner] !== `=${html.version}` ||
    !read("scripts/release/html_diagnostic_sources.py")
  )
    return undefined;
  const inventory = publishedSources(read);
  if (inventory.version !== html.version || inventory.checksum !== html.checksum) return undefined;
  const sourceSha256 = inventory.sources[relative];
  if (!sourceSha256) return undefined;
  return { path: `registry/${owner}-${html.version}/${relative}`, sourceSha256 };
}

export function nativeProducer(read: Read, entrypoint: string, relative: string) {
  if (entrypoint === "src/lib.rs") return htmlProducer(read, relative);
  const path = `${HTML_NATIVE_MEMBER}/${relative}`;
  const source = read(path);
  return source === undefined ? undefined : { path, sourceSha256: sourceDigest(source) };
}
