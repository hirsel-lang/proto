# Notices

The Hirsel source in this repository is distributed under the MIT license.

The interoperability job downloads Protocol Buffers and its upstream conformance
schema, `proto/conformance_laws.hirsel` embeds binary wire conformance vectors
derived from `protocolbuffers/protobuf` (`conformance/binary_json_conformance_suite.cc`),
and `conformance/cases.hirsel` carries that suite's proto3 binary rows, names and
expectations at revision `424e1b0a184baa5a3c75061a1febd5f60a0a3707`.
`conformance/google/protobuf/` is generated from that revision's
`test_messages_proto3.proto` and the well-known type schemas.
Protocol Buffers is distributed under the BSD 3-Clause license. The repository does
not vendor the tool, Python runtime, or conformance schema.
