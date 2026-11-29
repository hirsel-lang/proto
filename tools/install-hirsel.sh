#!/usr/bin/env bash
set -euo pipefail

prefix=$1
version=v0.4.1-pre
archive=hirsel-$version-x86_64-unknown-linux-gnu.tar.gz
sha256=b76dd38595a96503bc855869fa6056da7689e2a66c73b075cf6ecc3e8d09a302
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

curl --proto '=https' --tlsv1.2 -fsSLo "$work/$archive" \
    "https://github.com/hirsel-lang/hirsel/releases/download/$version/$archive"
printf '%s  %s\n' "$sha256" "$work/$archive" | sha256sum --check --strict -
mkdir -p "$prefix"
tar -xzf "$work/$archive" -C "$prefix"
test -x "$prefix/hirsel"
