import fs from "node:fs";
import path from "node:path";
import {
  officialStrictConsumerRoute,
  officialStrictUnusedContext,
} from "./runtime-unused-contexts";
import { type physicalUnusedSource, sharedSvgCaptureRoute } from "./runtime-unused-origin";
import { browserRoot } from "./unused-browser-fixture";
import { directory } from "./unused-source-fixture";

export function strictPhysicalFixture() {
  const root = fs.mkdtempSync(path.join(directory, "official-strict-"));
  const fixtureSources = new Set([
    ...sharedSvgCaptureRoute.map(({ sourcePath }) => sourcePath),
    ...officialStrictConsumerRoute.map(({ sourcePath }) => sourcePath),
  ]);
  for (const sourcePath of fixtureSources) {
    const target = path.join(root, sourcePath);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.copyFileSync(path.join(browserRoot, sourcePath), target);
  }
  const mermaid = path.join(root, "chosen-mermaid.js"),
    zenuml = path.join(root, "chosen-zenuml.js");
  fs.writeFileSync(mermaid, "window.mermaid = {};\n");
  fs.writeFileSync(zenuml, 'window["mermaid-zenuml"] = {};\n');
  const inputs = {
    argv: ["--mermaid-js", mermaid, "--mermaid-zenuml-js", zenuml],
    env: { MERMAID_JS: "wrong-env-mermaid.js", MERMAID_ZENUML_JS: "wrong-env-zenuml.js" },
    cwd: root,
    home: path.join(root, "home"),
  };
  const raw = new Map<string, ReturnType<typeof physicalUnusedSource>>();
  const context = officialStrictUnusedContext(root, raw, inputs);
  return { root, mermaid, zenuml, inputs, raw, context };
}
