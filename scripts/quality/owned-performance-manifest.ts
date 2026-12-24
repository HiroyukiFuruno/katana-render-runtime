import { z } from "zod";
import type { ContractContext } from "./owned-context";
import { PERFORMANCE_MANIFEST } from "./owned-input-paths";

export function parsePerformanceManifest(context: ContractContext) {
  const dependency = z.object({
    package: z.literal("katana-render-runtime"),
    optional: z.literal(true),
  });
  const manifest = z
    .object({
      package: z
        .object({
          name: z.literal("krr-html-performance-harness"),
          version: z.string(),
          edition: z.literal("2021"),
          publish: z.literal(false),
          "default-run": z.literal("krr-html-performance-harness"),
        })
        .strict(),
      bin: z.tuple([
        z
          .object({
            name: z.literal("diagram_resource_probe"),
            path: z.literal("src/bin/diagram_resource_probe.rs"),
          })
          .strict(),
      ]),
      workspace: z.object({}).strict(),
      profile: z
        .object({
          dev: z.object({ debug: z.literal(1) }).strict(),
          "krr-coverage": z
            .object({
              inherits: z.literal("dev"),
              debug: z.literal(0),
              incremental: z.literal(false),
            })
            .strict(),
        })
        .strict(),
      features: z
        .object({
          baseline: z.tuple([z.literal("dep:baseline")]),
          candidate: z.tuple([
            z.literal("dep:candidate"),
            z.literal("dep:image"),
            z.literal("dep:url"),
          ]),
        })
        .strict(),
      dependencies: z
        .object({
          baseline: dependency
            .extend({ version: z.literal("=0.4.23"), registry: z.literal("crates-io") })
            .strict(),
          candidate: dependency
            .extend({ path: z.literal("../../../crates/katana-render-runtime") })
            .strict(),
          image: z
            .object({
              version: z.literal("0.25.10"),
              optional: z.literal(true),
              "default-features": z.literal(false),
              features: z.tuple([z.literal("png")]),
            })
            .strict(),
          url: z.object({ version: z.literal("2.5.8"), optional: z.literal(true) }).strict(),
          sha2: z.string(),
          nix: z
            .object({
              version: z.literal("0.32.0"),
              "default-features": z.literal(false),
              features: z.tuple([z.literal("resource")]),
            })
            .strict(),
          serde_json: z.string(),
          serde: z
            .object({ version: z.string(), features: z.tuple([z.literal("derive")]) })
            .strict(),
        })
        .strict(),
      "dev-dependencies": z.object({ tempfile: z.literal("3") }).strict(),
    })
    .strict()
    .parse(Bun.TOML.parse(context.read(PERFORMANCE_MANIFEST)));
  return manifest;
}
