#!/usr/bin/env bash
set -euo pipefail

readonly release_input_head=cac6ebd4026fcd53f53e420e4b6d29fd2b202c72
readonly version="${1#v}"
render_inputs=(Cargo.toml Cargo.lock rust-toolchain.toml crates scripts/build scripts/html tests/fixtures/html package.json bun.lock)

if [[ "$version" == 0.4.25 ]] &&
    git --no-replace-objects merge-base --is-ancestor "$release_input_head" HEAD &&
    git --no-replace-objects diff --quiet "$release_input_head" HEAD -- "${render_inputs[@]}" &&
    status="$(git --no-replace-objects status --porcelain --untracked-files=all -- "${render_inputs[@]}")" &&
    [[ -z "$status" ]]; then
    printf '%s\n' deferred-to-issue-106
else
    printf '%s\n' required
fi
