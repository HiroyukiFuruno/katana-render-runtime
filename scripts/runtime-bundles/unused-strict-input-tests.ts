import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { resolveOfficialRendererAssetInputs } from "../mermaid/official-renderer-asset-inputs";
import { unusedProgramMetadata } from "./runtime-unused-check";
import {
  incompleteUnusedConsumers,
  inspectOfficialStrictPrograms,
  officialStrictConsumerRoute,
  officialStrictUnusedContext,
  verifyOfficialStrictExternalInputs,
} from "./runtime-unused-contexts";
import { BrowserUnusedOrigin, physicalUnusedSource } from "./runtime-unused-origin";
import { directory } from "./unused-source-fixture";
import { strictPhysicalFixture } from "./unused-strict-fixture";

export function unusedStrictInputTests(): void {
  test("official strict resolver preserves direct and Justfile defaults and explicit home", () => {
    const cwd = path.join(directory, "resolver-cwd"),
      home = path.join(directory, "resolver-home");
    const direct = resolveOfficialRendererAssetInputs([], {}, cwd, home);
    expect(direct).toEqual({
      mermaidJs: path.join(
        cwd,
        "crates/katana-render-runtime/vendor/mermaid/12.3.0-krr.pr6823.1/mermaid.min.js",
      ),
      mermaidZenumlJs: path.join(
        cwd,
        "crates/katana-render-runtime/vendor/mermaid-zenuml/1.0.1/mermaid-zenuml.min.js",
      ),
    });
    const tracked = "explicit-mermaid.js";
    expect(
      resolveOfficialRendererAssetInputs(["--mermaid-js", tracked], {}, cwd, home).mermaidJs,
    ).toBe(path.join(cwd, tracked));
    expect(direct.mermaidJs).not.toBe(path.join(cwd, tracked));
    expect(resolveOfficialRendererAssetInputs([], {}, cwd, home).mermaidJs).toBe(
      resolveOfficialRendererAssetInputs([], {}, cwd, `${home}-other`).mermaidJs,
    );
  });

  test.each(["mermaidJs", "mermaidZenumlJs"] as const)(
    "official strict resolver applies CLI/env/default precedence for %s",
    (option) => {
      const flag = option === "mermaidJs" ? "--mermaid-js" : "--mermaid-zenuml-js";
      const key = option === "mermaidJs" ? "MERMAID_JS" : "MERMAID_ZENUML_JS";
      const cwd = path.join(directory, "cwd"),
        home = path.join(directory, "home");
      expect(
        resolveOfficialRendererAssetInputs([flag, "~/cli.js"], { [key]: "env.js" }, cwd, home)[
          option
        ],
      ).toBe(path.join(home, "cli.js"));
      expect(
        resolveOfficialRendererAssetInputs([`${flag}=cli.js`], { [key]: "env.js" }, cwd, home)[
          option
        ],
      ).toBe(path.join(cwd, "env.js"));
      expect(resolveOfficialRendererAssetInputs([], { [key]: "env.js" }, cwd, home)[option]).toBe(
        path.join(cwd, "env.js"),
      );
      expect(resolveOfficialRendererAssetInputs([], { [key]: "" }, cwd, home)[option]).toBe(
        resolveOfficialRendererAssetInputs([], {}, cwd, home)[option],
      );
    },
  );

  test("official strict physical producer binds browser callbacks and external bytes without vendor ownership", () => {
    const { raw, context, mermaid, zenuml } = strictPhysicalFixture();
    const programs = context.programs,
      inputs = context.externalInputs;
    if (!programs || !inputs || !(context.origin instanceof BrowserUnusedOrigin))
      throw new Error("missing strict fixture metadata");
    expect(programs).toHaveLength(5);
    expect(programs.map((program) => program.sourcePath)).toEqual([
      officialStrictConsumerRoute[0].sourcePath,
      officialStrictConsumerRoute[2].sourcePath,
      officialStrictConsumerRoute[2].sourcePath,
      officialStrictConsumerRoute[4].sourcePath,
      officialStrictConsumerRoute[4].sourcePath,
    ]);
    expect(
      programs.every(
        (program) => program.role === "callback" && program.mode === "strictVendorOriginal",
      ),
    ).toBe(true);
    expect(inputs.map((input) => input.absolutePath)).toEqual([mermaid, zenuml]);
    for (const input of inputs) {
      const bytes = fs.readFileSync(input.absolutePath);
      expect(input.sha256).toBe(physicalUnusedSource(bytes).sha256);
      expect(input.byteLength).toBe(bytes.length);
      expect(raw.has(input.absolutePath)).toBe(false);
    }
    expect(context.origin.assembled).not.toContain("dimensionAt");
    expect(inspectOfficialStrictPrograms(raw)).toEqual([...programs]);
    expect(() => verifyOfficialStrictExternalInputs(inputs)).not.toThrow();
    const metadata = unusedProgramMetadata(context.name, programs, inputs);
    expect(metadata).toMatchObject({
      projectionOnly: true,
      acceptedConsumerClosure: false,
      externalRuntimeConfigObserved: false,
      nativeRuntimeVerified: false,
      browserExecutionVerified: false,
      executionVerified: false,
      artifactVerified: false,
      fullSourceClosure: false,
    });
    expect(() => unusedProgramMetadata(context.name, [...programs].reverse(), inputs)).toThrow(
      "wrong official strict",
    );
    expect(incompleteUnusedConsumers).toHaveLength(3);
  });

  test.each(["same-length", "longer", "missing", "directory", "symlink"])(
    "official strict external post-diagnostics boundary rejects %s",
    (kind) => {
      const { context, mermaid, root } = strictPhysicalFixture();
      const inputs = context.externalInputs;
      if (!inputs) throw new Error("missing external inputs");
      expect(() => verifyOfficialStrictExternalInputs(inputs)).not.toThrow();
      alterExternalInput(kind, mermaid, root);
      expect(() => verifyOfficialStrictExternalInputs(inputs)).toThrow(
        kind === "missing"
          ? "ENOENT"
          : kind === "directory" || kind === "symlink"
            ? "not a regular file"
            : "external input changed",
      );
    },
  );

  test.each(["missing", "directory", "symlink"])(
    "official strict external before-projection boundary rejects %s",
    (kind) => {
      const { root, inputs, mermaid } = strictPhysicalFixture();
      fs.renameSync(mermaid, path.join(root, "saved-mermaid.js"));
      if (kind === "directory") fs.mkdirSync(mermaid);
      if (kind === "symlink") fs.symlinkSync(path.join(root, "saved-mermaid.js"), mermaid);
      expect(() => officialStrictUnusedContext(root, new Map(), inputs)).toThrow(
        kind === "missing" ? "ENOENT" : "not a regular file",
      );
    },
  );
}

function alterExternalInput(kind: string, mermaid: string, root: string): void {
  if (kind === "same-length")
    fs.writeFileSync(mermaid, fs.readFileSync(mermaid, "utf8").replace("mermaid", "mermaix"));
  else if (kind === "longer") fs.appendFileSync(mermaid, "changed");
  else {
    fs.renameSync(mermaid, path.join(root, "saved-mermaid.js"));
    if (kind === "directory") fs.mkdirSync(mermaid);
    if (kind === "symlink") fs.symlinkSync(path.join(root, "saved-mermaid.js"), mermaid);
  }
}
