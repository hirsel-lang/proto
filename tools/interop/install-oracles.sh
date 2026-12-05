#!/usr/bin/env bash
set -euo pipefail

mkdir -p "$1"
cd "$1"
fetch() {
    local url=$1 hash=$2 output=$3
    curl --proto '=https' --tlsv1.2 -fsSLo "$output" "$url"
    printf '%s  %s\n' "$hash" "$output" | sha256sum --check --strict -
}

fetch https://github.com/protocolbuffers/protobuf/releases/download/v36.2/protoc-36.2-linux-x86_64.zip \
    121f6c7afe1d4d0e3ea6aab9432038599250134cbf4474cb1167d2c7decd4278 protoc.zip
unzip -q protoc.zip

source_commit=424e1b0a184baa5a3c75061a1febd5f60a0a3707
fetch "https://codeload.github.com/protocolbuffers/protobuf/tar.gz/$source_commit" \
    626026222f38ad25d37f37ecc2d3bf04698addf92c9c5baa0e91710d92419a09 protobuf.tar.gz
tar -xOf protobuf.tar.gz \
    "protobuf-$source_commit/src/google/protobuf/test_messages_proto3.proto" \
    > include/google/protobuf/test_messages_proto3.proto

fetch https://files.pythonhosted.org/packages/e4/04/d52c7016b04b6c5108f26691f9d33ec82a9b65d041f1a9c771137693d618/protobuf-7.36.2-py3-none-any.whl \
    bdb3a345d48db958e6ce1f18e508beb0cc981d64f24088427549c866cd039f1e protobuf.whl
unzip -q protobuf.whl -d python

# hirsel.ai/grpc's interop fixtures exercise the generator's gRPC option.
grpc_commit=cd88c8506f2a71e4e9c45b34234dbc5b49243bd1
git init -q grpc
git -C grpc fetch -q --depth 1 https://github.com/hirsel-lang/grpc "$grpc_commit"
git -C grpc checkout -q FETCH_HEAD
