# Content Decoding

HTTPX automatically decodes response bodies according to the `Content-Encoding`
response header. The built-in decoders handle the common encodings:

* `identity`
* `gzip`
* `deflate`
* `br` (when the optional `brotli` or `brotlicffi` package is installed)
* `zstd` (when the optional `zstandard` package is installed)

Some services use a custom encoding name, or a variant that differs slightly
from the built-in implementation. In that case you can register your own
content decoder classes.

## Writing a decoder

A custom decoder is a subclass of `httpx.ContentDecoder` with two methods:

* `decode(data: bytes) -> bytes` is called for each chunk of the response body.
  It should return the decoded bytes available so far, which may be empty.
* `flush() -> bytes` is called once after the final chunk has been processed.
  It should return any remaining decoded bytes and finish the stream.

For example, a decoder for raw DEFLATE data (which omits the zlib header and
checksum) can be built with `zlib`:

```python
import zlib
import httpx


class RawDeflateDecoder(httpx.ContentDecoder):
    def __init__(self) -> None:
        self._decompressor = zlib.decompressobj(-zlib.MAX_WBITS)

    def decode(self, data: bytes) -> bytes:
        return self._decompressor.decompress(data)

    def flush(self) -> bytes:
        return self._decompressor.flush()
```

The decoder is instantiated once for each response that uses it, so one
instance's state never leaks into another response.

## Registering decoders

Pass a `decoders` mapping to `httpx.Response`, `httpx.Client`, or
`httpx.AsyncClient`. The mapping keys are `Content-Encoding` names and the
values are `httpx.ContentDecoder` subclasses.

```python
with httpx.Client(decoders={"deflate-raw": RawDeflateDecoder}) as client:
    response = client.get("https://example.org/data")
    print(response.content)
```

When using a client, the registry is applied to every response returned by the
client, including responses received while following redirects and responses
read from a streaming request.

```python
with httpx.Client(decoders={"deflate-raw": RawDeflateDecoder}) as client:
    with client.stream("GET", "https://example.org/large-file") as response:
        for chunk in response.iter_bytes():
            process(chunk)
```

The same works for `httpx.AsyncClient`:

```python
async with httpx.AsyncClient(
    decoders={"deflate-raw": RawDeflateDecoder}
) as client:
    response = await client.get("https://example.org/data")
```

For a single response created directly, pass the mapping to the response:

```python
response = httpx.Response(
    200,
    headers={"Content-Encoding": "deflate-raw"},
    content=compressed,
    decoders={"deflate-raw": RawDeflateDecoder},
)
```

## Merging and overriding

Custom decoders are merged over the built-in registry. Encodings you do not
mention keep their built-in decoder, and mentioning a built-in name replaces
that decoder for the response or client.

Encoding names are normalized by stripping surrounding whitespace and folding
case, both when registering a decoder and when reading the `Content-Encoding`
header. Registering `"X-My-Encoding"` therefore matches a response header of
`x-my-encoding`.

Multiple encodings are split on commas and decoded in reverse order, matching
the order in which they were applied. Custom and built-in decoders can be
mixed in the same header.

## Replacing the registry at runtime

The active registry on a client can be read and replaced through the
`decoders` property:

```python
with httpx.Client() as client:
    client.decoders = {"deflate-raw": RawDeflateDecoder}
    ...
```

Reading `client.decoders` returns a copy of the current mapping, including the
built-in entries. Assigning `None` restores the built-in registry only.

## Validation

The value passed as `decoders` must be a mapping of non-empty string encoding
names to classes that subclass `httpx.ContentDecoder`. Invalid mappings raise
`TypeError` or `ValueError` when the response or client is created, so mistakes
are reported early rather than while reading a response body.
