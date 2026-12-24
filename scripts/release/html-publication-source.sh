#!/usr/bin/env bash
set -euo pipefail

version="${1:-}"
component='(0|[1-9][0-9]*)'
if [[ $# != 1 || ! "$version" =~ ^v?$component\.$component\.$component$ ]]; then
    echo "invalid release version: $version" >&2
    exit 2
fi

# 0.4.27 で HTML を分離した。数値変換の桁あふれで旧経路に戻さない。
case "${version#v}" in
    0.[0-3].*|0.4.[0-9]|0.4.1[0-9]|0.4.2[0-6]) printf '%s\n' legacy-performance ;;
    *) printf '%s\n' html-package-owner ;;
esac
