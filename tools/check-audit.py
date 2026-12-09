#!/usr/bin/env python3
import json
import sys
from pathlib import Path


def check(package, expected_pure, expected_live, ceiling):
    bindings = package["bindings"]
    explicit = [row["authority"] for row in bindings if row["authority"] is not None]
    if len(explicit) != 1 or set(explicit[0]) != ceiling:
        raise SystemExit(f"{package['id']} consumer authority changed: {bindings}")
    card = package["card"]
    verdict = "pure" if not ceiling else ceiling
    actual = set(card["verdict"]) if isinstance(card["verdict"], list) else card["verdict"]
    carried = {
        name: {"takes": set(row["takes"]), "returns": set(row["returns"])}
        for name, row in card["carried"].items()
    }
    expected_carried = {
        name: {"takes": kinds, "returns": set()} for name, kinds in expected_live.items()
    }
    if actual != verdict or carried != expected_carried:
        raise SystemExit(f"{package['id']} authority changed: {card}")
    reached = card["reached"]
    expected = dict.fromkeys(expected_pure, set()) | expected_live
    if reached.keys() != expected.keys():
        raise SystemExit(f"{package['id']} exports changed: {sorted(reached.keys() ^ expected.keys())}")
    for name, kinds in expected.items():
        actual = reached[name]
        if (
            set(actual["kinds"]) != kinds
            or actual["contained"]
            or actual["provided"]
            or actual["unresolved"] is not None
        ):
            raise SystemExit(f"{name} has unexpected authority: {actual}")


def exports(module, names):
    return {f"{module}/{name}" for name in names.split()}


packages = {p["id"]: p for p in json.loads(Path(sys.argv[1]).read_text())["result"]["packages"]}
if packages.keys() != {"hirsel.ai/bitpack@1", "hirsel.ai/proto@1", "hirsel.ai/protoc_gen@1"}:
    raise SystemExit(f"unexpected audited packages: {sorted(packages)}")

bitpack = packages["hirsel.ai/bitpack@1"]
if bitpack["bindings"] != [{"authority": None, "row": "hirsel.ai/proto@1: dependencies.bitpack"}]:
    raise SystemExit(f"unexpected bitpack binding: {bitpack['bindings']}")
card = bitpack["card"]
if card["verdict"] != "pure" or card["carried"] or any(
    row["kinds"] or row["contained"] or row["provided"] or row["unresolved"] is not None
    for row in card["reached"].values()
):
    raise SystemExit("bitpack must remain pure")

varint = "bool int32 int64 sint32 sint64 uint32 uint64".split()
numeric = varint + "double fixed32 fixed64 float sfixed32 sfixed64".split()
runtime = exports(
    "proto", "check_range defaults descend length_size map_get put_length read_bytes "
    "read_string tag_size write_bytes write_string"
)
runtime |= {f"proto/{name}_len" for name in varint}
runtime |= {f"proto/{operation}_{name}" for name in numeric for operation in ("read", "put")}
runtime |= exports(
    "wire", "length_end put_fixed32 put_fixed64 put_tag put_varint read_fixed32 "
    "read_fixed64 read_tag read_varint skip unzigzag32 unzigzag64 varint_len zigzag32 zigzag64"
)
check(packages["hirsel.ai/proto@1"], runtime, {}, set())

generator = (
    exports("descriptor", "read_request")
    | exports("fields", "default_atom default_field field_type group_type packable payload_type plan")
    | exports("generator", "generate")
    | exports("layout", "canonical")
    | exports("names", "camel escaped join module_name qualified signed snake unsigned valid")
    | exports("schema", "build enumeration message recursive reserve_name")
    | exports("services", "emit")
    | exports("wire_read", "message")
    | exports("wire_write", "message")
)
stdio = {"Stdout", "Stdin"}
check(packages["hirsel.ai/protoc_gen@1"], generator, {"main/main": stdio}, stdio)
print("Exact authority verified for the runtime and the plugin")
