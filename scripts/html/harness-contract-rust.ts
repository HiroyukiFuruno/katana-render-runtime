import { shellWords } from "./harness-contract-graph";
import { type RegisteredSnapshot, recipeRegistered } from "./harness-contract-types";

export function rustRegistered(name: string, snapshot: RegisteredSnapshot): boolean {
  const policy = snapshot.policy.rust;
  if (!policy || !recipeRegistered(policy.lintRecipe, snapshot)) return false;
  const workspace = Bun.TOML.parse(snapshot.read(policy.workspace) ?? "") as Record<
    string,
    unknown
  >;
  const value = workspace.workspace as { members?: unknown; exclude?: unknown } | undefined;
  const members = Array.isArray(value?.members) ? value.members : [];
  const excludes = Array.isArray(value?.exclude) ? value.exclude : [];
  if (
    excludes.some(
      (pattern) => typeof pattern === "string" && new Bun.Glob(`${pattern}/**`).match(name),
    )
  )
    return false;
  const member = members.find(
    (entry) =>
      typeof entry === "string" && name.startsWith(`${entry}/`) && !name.includes("/target/"),
  );
  if (typeof member !== "string") return false;
  const manifest = Bun.TOML.parse(snapshot.read(`${member}/Cargo.toml`) ?? "") as Record<
    string,
    unknown
  >;
  if (!manifest.package) return false;
  if (!rustTarget(name, member, manifest) || snapshot.read(name) === undefined) return false;
  const lint = shellWords(snapshot.recipes.get(policy.lintRecipe) ?? "");
  return (
    ["clippy", "--workspace", "--all-targets", "--all-features"].every((word) =>
      lint.includes(word),
    ) &&
    lint.some((word, index) => word === "-D" && lint[index + 1] === "warnings") &&
    !lint.some((word) => ["--exclude", "--no-default-features"].includes(word))
  );
}

function rustTarget(name: string, member: string, manifest: Record<string, unknown>): boolean {
  const packageOptions = manifest.package as Record<string, unknown>;
  const library = manifest.lib as Record<string, unknown> | undefined;
  if (
    (library || packageOptions.autolib !== false) &&
    name === `${member}/${library?.path ?? "src/lib.rs"}`
  )
    return true;
  if (packageOptions.autobins !== false && name === `${member}/src/main.rs`) return true;
  return [
    ["bin", "src/bin"],
    ["test", "tests"],
    ["bench", "benches"],
    ["example", "examples"],
  ].some(([kind, directory]) => {
    const automatic =
      packageOptions[kind === "bin" ? "autobins" : `auto${directory}`] !== false &&
      new Bun.Glob(`${member}/${directory}/*.rs`).match(name);
    const targets = manifest[kind ?? ""];
    return (
      automatic ||
      (Array.isArray(targets) &&
        targets.some((target) => target.path && name === `${member}/${target.path}`))
    );
  });
}
