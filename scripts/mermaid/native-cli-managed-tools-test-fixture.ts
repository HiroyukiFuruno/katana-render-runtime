import fs from "node:fs";
import path from "node:path";
import { sha256 } from "./mermaid-pair-manifest";
import { writeFile } from "./native-classic-capture-test-fixture";
import type { ReaderSource } from "./native-cli-managed-source-test-fixture";

export function toolPin(file: string) {
  const canonicalPath = fs.realpathSync(file);
  const raw = fs.readFileSync(canonicalPath);
  return { path: canonicalPath, sha256: sha256(raw), size: raw.length };
}

let runningBunPin: ReturnType<typeof toolPin> | undefined;

function createJustDispatcher(root: string, enabled: boolean, nativeJustPath: string) {
  if (!enabled) return undefined;
  fs.chmodSync(nativeJustPath, 0o700);
  const dispatcherPath = path.join(root, "tmp/toolchain/bin/just-dispatcher.py");
  fs.mkdirSync(path.dirname(dispatcherPath), { recursive: true });
  const dispatcher = writeFile(dispatcherPath, "unit Just dispatcher");
  fs.chmodSync(dispatcher.path, 0o700);
  const aliasPath = path.join(path.dirname(dispatcher.path), "just");
  fs.symlinkSync(dispatcher.path, aliasPath);
  return {
    path: aliasPath,
    resolvedPath: dispatcher.path,
    sha256: sha256(fs.readFileSync(dispatcher.path)),
    resolutionArgv: [aliasPath, "--evaluate", "NATIVE_JUST_EXECUTABLE"],
  };
}

export function prepareReaderTools({ root, save }: ReaderSource, withJustDispatcher: boolean) {
  const tools = Object.fromEntries(
    ["cargo", "rustc", "rtk", "just", "git", "bash"].map((name) => [
      name,
      save(`tmp/toolchain/${name}`, `unexecuted unit ${name} data`),
    ]),
  );
  const nativeJust = tools.just;
  if (nativeJust === undefined) throw new Error("Unit native Just fixture missing");
  const python = process.env.PATH?.split(path.delimiter)
    .map((base) => path.join(base, "python3"))
    .find((file) => fs.existsSync(file) && (fs.statSync(file).mode & 0o111) !== 0);
  if (python === undefined) throw new Error("Unit PATH python3 unavailable");
  tools.python3 = toolPin(python);
  // 起動済みBunの期待値だけを共有し、検証側は毎回実ファイルを読み直す。
  runningBunPin ??= toolPin(process.execPath);
  tools.bun = { ...runningBunPin };
  tools.lsof = toolPin(process.platform === "darwin" ? "/usr/sbin/lsof" : "/usr/bin/lsof");
  const git = process.env.PATH?.split(path.delimiter)
    .map((base) => path.join(base, "git"))
    .find((file) => fs.existsSync(file) && (fs.statSync(file).mode & 0o111) !== 0);
  if (git === undefined) throw new Error("Unit actual Git unavailable");
  tools.git = toolPin(git);
  const tool = (name: string) => {
    const pin = tools[name];
    if (pin === undefined) throw new Error("unit tool missing");
    return pin;
  };
  const rustup = save("tmp/toolchain/bin/rustup", "unexecuted unit Rustup dispatcher");
  fs.chmodSync(rustup.path, 0o700);
  const launcherDirectory = path.dirname(rustup.path);
  fs.chmodSync(tool("rtk").path, 0o700);
  fs.symlinkSync(tool("rtk").path, path.join(launcherDirectory, "rtk"));
  const toolLauncher = (name: "cargo" | "rustc") => {
    const launcher = path.join(launcherDirectory, name);
    fs.symlinkSync(rustup.path, launcher);
    return {
      path: launcher,
      resolvedPath: rustup.path,
      sha256: sha256(fs.readFileSync(rustup.path)),
      resolutionArgv: [rustup.path, "which", name],
    };
  };
  const justLauncher = createJustDispatcher(root, withJustDispatcher, nativeJust.path);
  const toolLaunchers = {
    cargo: toolLauncher("cargo"),
    rustc: toolLauncher("rustc"),
    ...(justLauncher === undefined ? {} : { just: justLauncher }),
  };
  return { tools, tool, toolLaunchers, python, launcherDirectory };
}
