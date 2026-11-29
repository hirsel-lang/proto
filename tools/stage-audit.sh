#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
dest=$1
mkdir -p "$dest"
dest=$(realpath -- "$dest")

read -r _ _ proto_root < <(hirsel pack "$root/proto" --output "$dest/proto.hpkg")
read -r _ _ gen_root < <(hirsel pack "$root/protoc_gen" --output "$dest/protoc_gen.hpkg")
[[ $proto_root =~ ^sha256:[0-9a-f]{64}$ && $gen_root =~ ^sha256:[0-9a-f]{64}$ ]]
sed "s/@PROTO_ROOT@/$proto_root/; s/@GEN_ROOT@/$gen_root/" \
    "$root/examples/audit/hirsel.hcfg.in" > "$dest/hirsel.hcfg"
cp "$root/examples/audit/main.hirsel" "$dest/"
hirsel lock "$dest"
