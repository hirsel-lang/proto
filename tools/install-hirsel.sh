#!/usr/bin/env bash
set -euo pipefail

prefix=$1
version=v0.4.2-pre
archive=hirsel-$version-x86_64-unknown-linux-gnu.tar.gz
sha256=13c8f8901449d49c1cb628b9911444247d2eb418ab15bc5c08c4446557246272
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

curl --proto '=https' --tlsv1.2 -fsSLo "$work/$archive" \
    "https://github.com/hirsel-lang/hirsel/releases/download/$version/$archive"
printf '%s  %s\n' "$sha256" "$work/$archive" | sha256sum --check --strict -
mkdir -p "$prefix"
tar -xzf "$work/$archive" -C "$prefix"
test -x "$prefix/hirsel"
