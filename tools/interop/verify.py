#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STORE = ("--package-store", os.environ["HIRSEL_PACKAGE_STORE"])
EXAMPLE = ROOT / "examples" / "interop"
CONFORMANCE = (
    "any", "duration", "empty", "field_mask", "struct", "timestamp", "wrappers", "test_messages_proto3",
)


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def stage(oracles, work):
    work.mkdir(parents=True)
    generated = work / "generated"
    repeated = work / "repeat"
    python = work / "python"
    for directory in (generated, repeated, python):
        directory.mkdir()

    plugin = work / "protoc-gen-hirsel"
    run("hirsel", "build", ".", *STORE, "--frozen", "-o", "protoc-gen-hirsel", cwd=ROOT / "protoc_gen")
    shutil.move(ROOT / "protoc_gen" / "protoc-gen-hirsel", plugin)
    verify_layout(oracles, plugin, work)
    protoc = oracles / "bin" / "protoc"
    well_known = oracles / "include"
    includes = [f"-I{EXAMPLE / 'schemas'}", f"-I{well_known}"]
    options = [*includes, f"--plugin=protoc-gen-hirsel={plugin}"]
    demo = ["demo.proto", "shared.proto"]
    conformance = [f"google/protobuf/{name}.proto" for name in CONFORMANCE]
    run(protoc, *options, f"--hirsel_out={generated}", *demo, *conformance)
    run(protoc, *options, f"--hirsel_out={repeated}", *demo, *conformance)
    run(protoc, *includes, f"--python_out={python}", *demo, conformance[-1])

    for source in sorted(generated.rglob("*.hirsel")):
        relative = source.relative_to(generated)
        assert source.read_bytes() == (repeated / relative).read_bytes(), f"{relative} is nondeterministic"

    manifest = (EXAMPLE / "hirsel.hdata.in").read_text()
    sources = []
    for path in sorted(generated.rglob("*.hirsel")):
        row = re.search(r'^// sources: (\("[^"]+", "[^"]+"\))$', path.read_text(), re.M)
        assert row, f"missing manifest row in {path}"
        sources.append(row[1])
    packed = run(
        "hirsel", "pack", "proto", *STORE, "--frozen", "-o", "proto.hpkg",
        capture_output=True, text=True, cwd=ROOT,
    )
    shutil.move(ROOT / "proto.hpkg", generated / "proto.hpkg")
    digest = packed.stdout.split()[2]
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", digest), packed.stdout
    (generated / "hirsel.hdata").write_text(
        manifest.replace("@GENERATED@", ", ".join(sources)).replace("@PROTO_ROOT@", digest)
    )
    for path in ("main.hirsel", "laws.hirsel"):
        shutil.copy(EXAMPLE / path, generated / path)
    run("hirsel", "lock", ".", *STORE, cwd=generated)
    run("hirsel", "check", ".", *STORE, "--frozen", cwd=generated)
    run("hirsel", "test", ".", "--all", *STORE, "--frozen", "--rerun", "--test-timeout", "300", "-j", "2", cwd=generated)
    run("hirsel", "build", ".", *STORE, "--frozen", "-o", "proto-interop", cwd=generated)
    executable = generated / "proto-interop"
    return protoc, options, python, executable


def varint(number):
    encoded = bytearray()
    while number >= 128:
        encoded.append((number & 127) | 128)
        number >>= 7
    encoded.append(number)
    return bytes(encoded)


def field(number, wire, payload):
    tag = varint(number * 8 + wire)
    return tag + (varint(len(payload)) if wire == 2 else b"") + payload


def verify_refusals(executable, all_types):
    from google.protobuf.message import DecodeError

    # Ported from the binary paths in upstream TestPrematureEOFForType,
    # TestUnknownWireType and the proto3 string validation tests.
    truncated = [(1, 0, b"\x80"), (8, 1, b"abcdefg"), (14, 2, b"\x80"), (7, 5, b"abc")]
    for number, wire, tail in truncated:
        for tag in (number, 1000):
            for payload in (b"", tail):
                encoded = varint(tag * 8 + wire) + payload
                refuse(executable, all_types, encoded, 20, DecodeError)
    for wire in (6, 7):
        for number in range(4):
            for payload in range(4):
                encoded = bytes((number * 8 + wire, payload))
                refuse(executable, all_types, encoded, 22, DecodeError)
    refuse(executable, all_types, b"\x00\x01", 22, DecodeError)
    refuse(executable, all_types, field(14, 2, b"\xff"), 26, DecodeError)
    refuse(executable, all_types, b"\x72\x04x", 24, DecodeError)
    for encoded, status in ((b"\x08" + b"\x80" * 10 + b"\x00", 21), (b"\x0b\x0c", 23)):
        assert subprocess.run([executable, "roundtrip"], input=encoded).returncode == status


def refuse(executable, all_types, encoded, status, decode_error):
    try:
        all_types.FromString(encoded)
    except (decode_error, UnicodeDecodeError):
        pass
    else:
        raise AssertionError(f"Python accepted {encoded.hex()}")
    result = subprocess.run([executable, "roundtrip"], input=encoded, capture_output=True)
    assert result.returncode == status and not result.stdout, (encoded.hex(), result.returncode)


def verify_messages(executable, demo, all_types):
    def transform(mode, payload=b""):
        return run(executable, mode, input=payload, capture_output=True).stdout

    scalars = all_types(
        optional_int32=-(2**31),
        optional_int64=-(2**63),
        optional_uint32=2**32 - 1,
        optional_uint64=2**64 - 1,
        optional_sint32=-(2**31),
        optional_sint64=-(2**63),
        optional_fixed32=0x87654321,
        optional_fixed64=0x0123456789ABCDEF,
        optional_sfixed32=-2023406815,
        optional_sfixed64=-81985529216486895,
        optional_float=1.25,
        optional_double=-0.125,
        optional_bool=True,
        optional_string="Hirsel ☀",
        optional_bytes=b"\x00\xff\x80",
        optional_nested_enum=-33,
    )
    reference = scalars.SerializeToString(deterministic=True)
    assert transform("expect-scalars", reference) == reference
    assert all_types.FromString(transform("emit-scalars")) == scalars

    scalars.repeated_int32.extend([0, -1, 2**31 - 1])
    scalars.repeated_sfixed64.extend([0, -(2**63), 2**63 - 1])
    scalars.repeated_nested_message.add(a=123).corecursive.CopyFrom(all_types(optional_int32=42))
    scalars.optional_bytes_wrapper.value = b"\xff"
    scalars.map_string_nested_message["four"].a = 192
    scalars.oneof_nested_message.a = 345
    assert all_types.FromString(transform("roundtrip", scalars.SerializeToString())) == scalars

    fixture = demo(present=0, packed_values=[-1, 0, 5], unpacked_values=[-3, 4], mood=4321,
                   match="type", price=-0.0, bytes=b"\x00\x80")
    fixture.values["one"].x = 42
    fixture.values["two"].y = 19
    fixture.item.next.x = 91
    fixture.partner.name = "cross-file"
    for arm, value in (("text", ""), ("empty", None), ("child", None)):
        if value is None:
            getattr(fixture, arm).SetInParent()
        else:
            setattr(fixture, arm, value)
        expected = fixture.SerializeToString(deterministic=True)
        observed = transform("demo", expected)
        assert demo.FromString(observed).SerializeToString(deterministic=True) == expected
        assert transform("demo", observed) == observed

    # Two occurrences of the same recursive singular field must merge even
    # when the enclosing message also occurs twice.
    for outer_field in (4, 5):
        first = field(2, 2, b"\x08\x03")
        second = field(2, 2, b"\x18\x04")
        payload = field(outer_field, 2, first) + field(outer_field, 2, second)
        expected = demo.FromString(payload)
        nested = expected.item.next if outer_field == 4 else expected.child.next
        assert (nested.x, nested.y) == (3, 4)
        assert transform("demo", payload) == expected.SerializeToString(deterministic=True)

    interleaved = bytes.fromhex("1001120202031008320201023003")
    expected = demo.FromString(interleaved)
    assert list(expected.packed_values) == [-1, 1, -2, 4]
    assert list(expected.unpacked_values) == [1, 2, 3]
    assert transform("demo", interleaved) == expected.SerializeToString(deterministic=True)

    wire_types = {0: b"\x01", 1: b"12345678", 2: b"abc", 5: b"abcd"}
    unknown = b"".join(field(1000, kind, data) for kind, data in wire_types.items())
    assert transform("roundtrip", unknown + reference) == reference

    # A known field with an incompatible wire type takes the unknown-field path.
    mismatched_wire = field(1, 2, b"\x00")
    oracle = all_types.FromString(mismatched_wire + reference)
    oracle.DiscardUnknownFields()
    assert transform("roundtrip", mismatched_wire + reference) == oracle.SerializeToString(
        deterministic=True
    )


def verify_rejections(protoc, options, work):
    # Protoc reaches the plugin, which must report explicit failures in the
    # CodeGeneratorResponse error field.
    cases = [
        ("old.proto", 'syntax="proto2"; message Old {}', "unsupported syntax proto2 in old.proto"),
        ("edition.proto", 'edition="2023"; message Old {}', "unsupported syntax editions in edition.proto"),
        ("collision.proto", 'syntax="proto3"; message AB {} message A {message B {}}',
         "generated name collision: .AB and .A.B"),
    ]
    for name, schema, reason in cases:
        (work / name).write_text(schema)
        result = subprocess.run(
            [protoc, *options, f"-I{work}", f"--hirsel_out={work}", name],
            capture_output=True, text=True,
        )
        assert result.returncode != 0 and reason in result.stderr, result.stderr
    result = subprocess.run(
        [protoc, *options, f"--hirsel_out=json:{work}", "demo.proto"],
        capture_output=True, text=True,
    )
    assert result.returncode != 0 and "unsupported Hirsel generator option: json" in result.stderr


def verify_layout(oracles, plugin, work):
    """The generator emits canonical layout: `hirsel fmt` leaves every output unchanged."""
    protoc = oracles / "bin" / "protoc"
    corpora = [
        (EXAMPLE / "schemas", "", ["demo.proto", "shared.proto"]),
        (oracles / "include", "", [f"google/protobuf/{name}.proto" for name in CONFORMANCE]),
        (oracles / "grpc" / "examples" / "interop" / "schemas", "grpc", [
            "health.proto", "grpc/testing/empty.proto", "grpc/testing/messages.proto",
            "grpc/testing/test.proto",
        ]),
    ]
    for schemas in sorted(ROOT.glob("examples/*/schemas")):
        if schemas != EXAMPLE / "schemas":
            files = sorted(str(path.relative_to(schemas)) for path in schemas.rglob("*.proto"))
            corpora.append((schemas, "grpc", files))
    for index, (include, option, files) in enumerate(corpora):
        output = work / "layout" / str(index)
        output.mkdir(parents=True)
        run(protoc, f"-I{include}", f"-I{oracles / 'include'}", f"--plugin=protoc-gen-hirsel={plugin}",
            f"--hirsel_out={option}:{output}" if option else f"--hirsel_out={output}", *files)
        run("hirsel", "fmt", "--check", ".", cwd=output)


def main():
    oracles, work = (Path(arg).resolve() for arg in sys.argv[1:])
    sys.path.insert(0, str(oracles / "python"))
    protoc, options, python, executable = stage(oracles, work)
    sys.path.insert(0, str(python))
    from demo_pb2 import Demo
    sys.path.insert(0, str(python / "google" / "protobuf"))
    from test_messages_proto3_pb2 import TestAllTypesProto3

    verify_messages(executable, Demo, TestAllTypesProto3)
    verify_refusals(executable, TestAllTypesProto3)
    verify_rejections(protoc, options, work)
    print("Pinned protoc, Python differential, binary conformance vectors and canonical layout passed")


if __name__ == "__main__":
    main()
