import { expect, spyOn, test } from "bun:test";
import {
  type DependencyCommandRunner,
  DependencyUpdateAllCommand,
  runtimeAssetNeedsRepair,
} from "./depends-update-all";
import {
  RuntimeAssetCatalog,
  type RuntimeAssetDefinition,
  runtimeAssetUpstreamVersion,
} from "./runtime-asset-common";

class LatestVersionStub {
  constructor(private readonly versions: ReadonlyMap<string, string>) {}

  async latest(definition: RuntimeAssetDefinition): Promise<string> {
    const version = this.versions.get(definition.kind);
    if (version === undefined) {
      throw new Error(`Latest version is not configured: ${definition.kind}`);
    }
    return version;
  }
}

async function withDefaultRunner(
  exit: number,
  check: (run: DependencyCommandRunner, launches: unknown[][]) => Promise<void>,
): Promise<void> {
  const launches: unknown[][] = [];
  const spawn = spyOn(Bun, "spawn").mockImplementation(
    new Proxy<typeof Bun.spawn>(
      () => {
        throw new Error("Non-executing unit mock target");
      },
      {
        apply(_target, _receiver, args) {
          launches.push(args);
          return { exited: Promise.resolve(exit) };
        },
      },
    ),
  );
  try {
    const command = new DependencyUpdateAllCommand([]);
    const runner: unknown = Reflect.get(command, "runner");
    if (typeof runner !== "function") throw new Error("Default runner is not a function");
    await check(async (command, args) => {
      const result: unknown = Reflect.apply(runner, undefined, [command, args]);
      if (!(result instanceof Promise)) throw new Error("Default runner is not asynchronous");
      await result;
    }, launches);
  } finally {
    spawn.mockRestore();
  }
}

test.each(
  [[], ["mermaid", "12.1.0"], ["日本語", "space quote '\"", "--data", ""]].map((suffix) => [
    suffix,
  ]),
)("default updater forwards suffix data unchanged: %j", async (suffix) => {
  await withDefaultRunner(0, async (run, launches) => {
    const args = ["run", "scripts/runtime-assets/update.ts", ...suffix];
    await run("bun", args);
    expect(launches).toEqual([[["bun", ...args], { stdout: "inherit", stderr: "inherit" }]]);
  });
});

test.each([
  ["node", ["run", "scripts/runtime-assets/update.ts"]],
  ["bun", ["eval", "scripts/runtime-assets/update.ts"]],
  ["bun", ["run", "scripts/hidden.ts"]],
  ["bun", []],
])("default updater rejects an unknown prefix: %s %j", async (command, args) => {
  await withDefaultRunner(0, async (run, launches) => {
    await expect(run(command, args)).rejects.toThrow(
      `Unsupported dependency update command: ${command} ${args.join(" ")}`,
    );
    expect(launches).toEqual([]);
  });
});

test("default updater preserves nonzero exit errors", async () => {
  await withDefaultRunner(7, async (run, launches) => {
    const args = ["run", "scripts/runtime-assets/update.ts", "mermaid", "12.1.0"];
    await expect(run("bun", args)).rejects.toThrow(`Command failed: bun ${args.join(" ")}`);
    expect(launches).toHaveLength(1);
  });
});

test("更新が必要なランタイム資産だけを最新バージョンへ更新する", async () => {
  const { source: _patchedSource, ...ordinaryMermaid } = RuntimeAssetCatalog.byKind("mermaid");
  const mermaid: RuntimeAssetDefinition = { ...ordinaryMermaid, version: "11.17.2" };
  const mathjax = RuntimeAssetCatalog.byKind("mathjax");
  const commands: string[][] = [];
  const runner: DependencyCommandRunner = async (command, args) => {
    commands.push([command, ...args]);
  };

  await new DependencyUpdateAllCommand(
    [mermaid, mathjax],
    new LatestVersionStub(
      new Map([
        ["mermaid", "11.18.0"],
        ["mathjax", mathjax.version],
      ]),
    ),
    runner,
    () => undefined,
  ).run();

  expect(commands).toEqual([
    ["bun", "run", "scripts/runtime-assets/update.ts", "mermaid", "11.18.0"],
  ]);
});

test("Draw.io の同一version更新はvendor LICENSE欠落を修復する", async () => {
  const drawio = RuntimeAssetCatalog.byKind("drawio");
  expect(runtimeAssetNeedsRepair(drawio, () => false)).toBe(true);
  expect(runtimeAssetNeedsRepair(drawio, () => true)).toBe(false);

  const commands: string[][] = [];
  await new DependencyUpdateAllCommand(
    [drawio],
    new LatestVersionStub(new Map([["drawio", drawio.version]])),
    async (command, args) => {
      commands.push([command, ...args]);
    },
    () => undefined,
    () => false,
  ).run();

  expect(commands).toEqual([
    ["bun", "run", "scripts/runtime-assets/update.ts", "drawio", drawio.version],
  ]);

  const existingCommands: string[][] = [];
  await new DependencyUpdateAllCommand(
    [drawio],
    new LatestVersionStub(new Map([["drawio", drawio.version]])),
    async (command, args) => {
      existingCommands.push([command, ...args]);
    },
    () => undefined,
    () => true,
  ).run();
  expect(existingCommands).toEqual([]);
});

test("patched Mermaid は upstream latest と一致しても通常更新しない", async () => {
  const commands: string[][] = [];
  const mermaid = RuntimeAssetCatalog.byKind("mermaid");
  await new DependencyUpdateAllCommand(
    [mermaid],
    new LatestVersionStub(new Map([["mermaid", runtimeAssetUpstreamVersion(mermaid)]])),
    async (command, args) => {
      commands.push([command, ...args]);
    },
    () => undefined,
  ).run();
  expect(commands).toEqual([]);
});

test("patched Mermaid は upstream の新しい latest に通常更新しない", async () => {
  const mermaid = RuntimeAssetCatalog.byKind("mermaid");
  const upstream = runtimeAssetUpstreamVersion(mermaid);
  const match = /^(0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$/u.exec(upstream);
  if (!match?.[1]) throw new Error("Mermaid upstream version is not a stable semver");
  const nextVersion = `${BigInt(match[1]) + 1n}.0.0`;
  const commands: string[][] = [];
  await expect(
    new DependencyUpdateAllCommand(
      [mermaid],
      new LatestVersionStub(new Map([["mermaid", nextVersion]])),
      async (command, args) => {
        commands.push([command, ...args]);
      },
      () => undefined,
    ).run(),
  ).rejects.toThrow("use explicit patched adoption");
  expect(commands).toEqual([]);
});
