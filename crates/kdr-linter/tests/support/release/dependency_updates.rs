use super::{assert_moon_quality_dag, recipe_body, workspace_root};

#[test]
fn dependency_update_all_keeps_direct_transitive_and_strict_quality_gates()
-> Result<(), Box<dyn std::error::Error>> {
    let root = workspace_root()?;
    let justfile = std::fs::read_to_string(root.join("Justfile"))?;
    let recipe = recipe_body(&justfile, "depends-update-all")?;
    let commands = recipe_body(&justfile, "depends-update-mutations")?
        .lines()
        .map(str::trim)
        .filter(|line| !line.is_empty())
        .collect::<Vec<_>>();
    let positions = dependency_update_command_positions(&commands)?;

    assert_dependency_update_command_order(&commands, positions)?;
    let scheduler = std::fs::read_to_string(root.join("scripts/hooks/run_parallel_checks.py"))?;
    let moon = std::fs::read_to_string(root.join("moon.yml"))?;
    let moon_workspace = std::fs::read_to_string(root.join(".moon/workspace.yml"))?;
    assert_dependency_update_quality_gates(recipe, &commands, &scheduler, &moon, &moon_workspace);
    Ok(())
}

fn dependency_update_command_positions(
    commands: &[&str],
) -> Result<(usize, usize, usize), std::io::Error> {
    let broad_upgrade = commands
        .iter()
        .position(|line| line.starts_with("{{CARGO}} upgrade "))
        .ok_or_else(|| std::io::Error::other("broad Cargo upgrade command is missing"))?;
    let html_pair_update = commands
        .iter()
        .position(|line| line.contains("scripts/release/update_html5ever_pair.py"))
        .ok_or_else(|| std::io::Error::other("html5ever pair update command is missing"))?;
    let lockfile_update = commands
        .iter()
        .position(|line| *line == "{{CARGO}} update")
        .ok_or_else(|| std::io::Error::other("Cargo lockfile update command is missing"))?;
    Ok((broad_upgrade, html_pair_update, lockfile_update))
}

fn assert_dependency_update_command_order(
    commands: &[&str],
    positions: (usize, usize, usize),
) -> Result<(), std::io::Error> {
    let (broad_upgrade, html_pair_update, lockfile_update) = positions;
    assert_eq!(
        commands[broad_upgrade],
        "{{CARGO}} upgrade -i allow --pinned allow --exclude skrifa --exclude harfrust --exclude skia-safe --exclude katana-ast-lint --exclude image-webp"
    );
    assert_eq!(
        commands[html_pair_update],
        "python3 scripts/release/update_html5ever_pair.py --cargo \"{{CARGO}}\""
    );
    assert!(broad_upgrade < html_pair_update && html_pair_update < lockfile_update);
    let harness_lock_update = commands
        .iter()
        .position(|line| {
            *line == "python3 scripts/release/update_html_performance_harness_lock.py --cargo \"{{CARGO}}\""
        })
        .ok_or_else(|| std::io::Error::other("HTML performance harness lock update command is missing"))?;
    let bun_update = commands
        .iter()
        .position(|line| *line == "bun update --latest '!@moonrepo/*'")
        .ok_or_else(|| std::io::Error::other("Bun dependency update command is missing"))?;
    assert!(
        lockfile_update < harness_lock_update && harness_lock_update < bun_update,
        "dependency updates must synchronize the Cargo lock and harness lock before Bun"
    );
    Ok(())
}

fn assert_dependency_update_quality_gates(
    recipe: &str,
    mutations: &[&str],
    scheduler: &str,
    moon: &str,
    moon_workspace: &str,
) {
    assert_ordered_dependency_update_stages(recipe);
    assert_dependency_mutation_commands(mutations);
    assert_eq!(recipe.matches("just check").count(), 1);
    assert!(!recipe.contains("just coverage"));
    assert_moon_quality_dag(moon, scheduler, moon_workspace);
}

fn assert_ordered_dependency_update_stages(recipe: &str) {
    let ordered_stages = [
        "python3 scripts/hooks/run_locked_command.py --protect-root-producer -- just depends-update-mutations",
        "just check",
        "just mermaid-compare-full",
        "just drawio-compare-full",
    ]
    .map(|stage| recipe.find(stage));
    assert!(
        ordered_stages.iter().all(Option::is_some),
        "depends-update-all is missing a required stage: {ordered_stages:?}"
    );
    assert!(
        ordered_stages.windows(2).all(|pair| pair[0] < pair[1]),
        "dependency mutations, quality checks, and full comparisons must stay ordered"
    );
}

fn assert_dependency_mutation_commands(mutations: &[&str]) {
    for required in [
        "{{CARGO}} update",
        "bun update --latest",
        "runtime-assets/depends-update-all.ts",
        "scripts/drawio/resource-update.ts",
        "runtime-package-asset-compressor.ts --write",
        "just fmt",
        "just runtime-bundle-build",
    ] {
        assert!(
            mutations.iter().any(|command| command.contains(required)),
            "depends-update-mutations must require {required}"
        );
    }
}
