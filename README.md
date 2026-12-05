# Protobuf for Hirsel

`hirsel.ai/proto` is a pure proto3 wire runtime. `hirsel.ai/protoc_gen` builds the
`protoc-gen-hirsel` plugin, which reads a descriptor request on stdin and writes
its response on stdout. The plugin generates message types and codecs.

## Generate message codecs

Build with Hirsel `v0.4.2-pre` and put the generated sources in your package.

```sh
hirsel build protoc_gen --locked -o "$PWD/protoc-gen-hirsel"
mkdir -p gen
protoc -I schemas --plugin=protoc-gen-hirsel="$PWD/protoc-gen-hirsel" \
  --hirsel_out=gen hello.proto common.proto
```

Pass the source files for any imported types you also want to generate. Each
output file has a `sources` row in its header. Adjust the path relative to your
manifest and keep the module name. For a descriptor set, give protoc
`--descriptor_set_in=app.binpb` and list the files to generate.

Pack the runtime with `hirsel pack proto --output proto.hpkg`. Put the archive
in your consumer package and use the SHA-256 root printed by `hirsel pack`.

```text
("proto", Published(package: "hirsel.ai/proto", major: 1,
    root: "sha256:<root>", locator: Archive("proto.hpkg"), authority: []))
```

The generated constructor supplies proto3 defaults. For a message named `Hello`,
use `hello()`, `hello_size(message)`, `hello_encode(message, mut out)`, and
`hello_decode(input, at, end, proto.defaults())`. Decode takes a byte range and
limits. The defaults allow 4 MiB per message and 100 levels of nesting.

Singular messages and explicitly optional fields use `Option`. Recursive singular
messages use `Option[Box[T]]`. Repeated values use `List`. A map is a list of key
and value pairs in wire order, including duplicates. `proto.map_get` reads the last
entry for a key. Oneofs are an optional variant, and enum codecs preserve unknown
numeric values as `Unrecognized(i32)`.

The encoder writes fields in ascending number order and honors the schema's packed
option. The decoder accepts interleaved packed and unpacked scalars and merges
repeated occurrences of a singular message. Unknown fields are dropped during
decode, including fields whose wire type mismatches the schema. Use the original
bytes when forwarding a message whose unknown fields must survive.

The plugin supports proto3 message descriptors and refuses proto2, editions
and unsupported generator options. The wire runtime refuses groups. Extensions,
reflection, and JSON and text-format codecs are outside this release.

## Generate gRPC services

With `--hirsel_opt=grpc` the plugin also writes, for each service, typed client
stubs and a server dispatcher over the bytes API of `hirsel.ai/grpc`. The
generated file then needs `grpc` beside `proto` in the consumer's dependencies.
Without the option, services are skipped.

For `service Greeter` with `rpc Greet(Hello) returns (Reply)` in package
`demo`, the client calls `greeter_greet(channel, request, options)`. The other
call kinds follow the same names:

| Kind | Client | Server helpers |
| --- | --- | --- |
| unary | `greeter_m(ch, req, o)` | none |
| server streaming | `greeter_m(ch, req, o)`, `greeter_m_next(mut s)` | `greeter_m_reply(mut s, resp)` |
| client streaming | `greeter_m(ch, o)`, `greeter_m_send(mut s, req)`, `greeter_m_finish(mut s)` | `greeter_m_receive(mut s)` |
| bidirectional | `greeter_m(ch, o)`, `greeter_m_send`, `greeter_m_next` | `greeter_m_receive`, `greeter_m_reply` |

A server fills a `GreeterHandlers[S]` record with one plain function per method
and registers one function of its own for the whole service:

```text
fn greeter(app: App, mut s: grpc.ServerStream, ctx: grpc.Context) -> Result[(), grpc.Status] waits {
    demo.greeter_dispatch(demo.GreeterHandlers(greet: greet), app, mut s, ctx)
}

demo.greeter_register(mut router, greeter)
```

`greeter_dispatch` routes by `ctx.path`, decodes the request and encodes the
response; a path outside the service is `UNIMPLEMENTED`, and a request
that does not decode is `INTERNAL`. The function between `register` and
`dispatch` is where a service reads metadata or checks the caller before any
method runs. Handlers are plain functions because a Hirsel function value
captures nothing; what they need arrives in the server's state `S`.

`hirsel.ai/grpc` checks the generated code against grpc-go and tonic with the
gRPC interoperability test service (its `examples/interop`).

## Verification

```sh
hirsel test proto --locked --rerun --test-timeout 300 -j 2
hirsel laws check proto
tools/stage-audit.sh /path/to/audit-workspace
hirsel audit /path/to/audit-workspace --json > audit.json
python3 tools/check-audit.py audit.json
```

The interop job pins protoc and the Python runtime and compares native Hirsel
outputs with the generated Python codecs. It uses the upstream proto3 conformance
schema and selected upstream binary inputs for refusal and merge behavior.
It also checks that `hirsel fmt` leaves the generator's output unchanged for every
schema under `examples/` and for `hirsel.ai/grpc`'s interop fixtures.
