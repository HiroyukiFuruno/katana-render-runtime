#!/usr/bin/env bash
set -euo pipefail

readonly version="${1#v}"
case "$version" in
    0.4.25) readonly release_input_head=598b0dc0adf74fda1b91609c9a279882ef55577d ;;
    0.4.26) readonly release_input_head=699ee14e89f9af81554bb3bdb4135cde7f81e61e ;;
    *) printf '%s\n' required; exit 0 ;;
esac
render_inputs=(Cargo.toml Cargo.lock rust-toolchain.toml crates scripts/build scripts/html tests/fixtures/html package.json bun.lock)

if git --no-replace-objects merge-base --is-ancestor "$release_input_head" HEAD &&
    git --no-replace-objects diff --quiet "$release_input_head" HEAD -- "${render_inputs[@]}" &&
    status="$(git --no-replace-objects status --porcelain --untracked-files=all -- "${render_inputs[@]}")" &&
    [[ -z "$status" ]]; then
    printf '%s\n' deferred-to-issue-106
else
    printf '%s\n' required
fi
