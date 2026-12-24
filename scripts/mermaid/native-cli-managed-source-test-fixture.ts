import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { hostFixtureSources } from "../runtime-bundles/runtime-rust-facts-host-test-fixture";
import { sha256 } from "./mermaid-pair-manifest";
import { digestFileRecords } from "./native-build-receipt";
import { writeFile } from "./native-classic-capture-test-fixture";
import { managedControlNames } from "./native-cli-managed-inputs";

// Gitのオブジェクトだけを再利用し、作業ツリーとインデックスは毎回実ファイルから作る。
let readerObjects: Buffer | undefined;

function stageReaderSource(cwd: string): string[] {
  execFileSync("git", ["init", "--quiet", "--template="], { cwd });
  if (readerObjects) {
    execFileSync("git", ["index-pack", "--stdin"], { cwd, input: readerObjects });
  }
  execFileSync("git", ["add", "."], { cwd });
  if (!readerObjects) {
    const input = execFileSync("git", ["ls-files", "--format=%(objectname)"], { cwd });
    readerObjects = execFileSync("git", ["pack-objects", "--stdout"], { cwd, input });
  }
  return execFileSync("git", ["ls-files", "-z"], { cwd }).toString().split("\0").filter(Boolean);
}

function pythonHostSources(directory: string): string[] {
  const files: string[] = [];
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const file = path.join(directory, entry.name);
    if (entry.isDirectory()) files.push(...pythonHostSources(file));
    else if (entry.isFile() && file.endsWith(".py")) files.push(file);
  }
  return files;
}

export function prepareReaderSource(root: string) {
  const token = "f".repeat(64);
  const save = (name: string, bytes: string) => {
    const file = path.join(root, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    return writeFile(file, bytes);
  };
  const json = (name: string, value: unknown) => save(name, JSON.stringify(value));
  const control = managedControlNames.map((name) =>
    save(name, fs.readFileSync(path.join(process.cwd(), name), "utf8")),
  );
  save(".gitignore", "tmp/\ntarget/\n");
  save("Cargo.lock", "version = 4\n");
  save("Cargo.toml", '[workspace]\nmembers=["crates/katana-render-runtime-cli"]\n');
  const copyHostSourceTree = (directory: string) => {
    const source = path.join(process.cwd(), directory);
    for (const file of pythonHostSources(source)) {
      const relative = path.relative(process.cwd(), file);
      if (fs.existsSync(path.join(root, relative))) continue;
      save(relative, `unit Rust facts host input: ${relative}\n`);
    }
  };
  copyHostSourceTree("scripts/build");
  copyHostSourceTree("scripts/release");
  for (const name of hostFixtureSources) {
    if (!fs.existsSync(path.join(root, name))) save(name, `unit Rust facts host input: ${name}\n`);
  }
  const manifest = save(
    "crates/katana-render-runtime-cli/Cargo.toml",
    '[package]\nname="katana-render-runtime-cli"\n',
  );
  const main = save("crates/katana-render-runtime-cli/src/main.rs", "fn main() {}\n");
  const runtime = save("runtime.js", "unit runtime data");
  const names = stageReaderSource(root);
  const files = names
    .map((name) => {
      const raw = fs.readFileSync(path.join(root, name));
      return { path: path.join(root, name), sha256: sha256(raw), size: raw.length };
    })
    .sort((a, b) => Buffer.compare(Buffer.from(a.path), Buffer.from(b.path)));
  const source = {
    schema: "krr-native-build-source-manifest-v1",
    digest: digestFileRecords(files),
    files,
  };
  const sourcePin = json(`tmp/${token}/source-manifest.json`, source);
  const expectedSource = json("tmp/expected-source.json", source);
  return {
    root,
    token,
    save,
    json,
    source,
    sourcePin,
    expectedSource,
    manifest,
    main,
    runtime,
    control,
  };
}

export type ReaderSource = ReturnType<typeof prepareReaderSource>;
