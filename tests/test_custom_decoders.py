from __future__ import annotations

import asyncio
import typing

import pytest

import httpx
from httpx._decoders import GZipDecoder, IdentityDecoder


class UpperDecoder(httpx.ContentDecoder):
    def decode(self, data: bytes) -> bytes:
        return data.upper()

    def flush(self) -> bytes:
        return b""


class ReverseDecoder(httpx.ContentDecoder):
    def decode(self, data: bytes) -> bytes:
        return data[::-1]

    def flush(self) -> bytes:
        return b""


def test_client_uses_custom_decoder_for_response_content() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Encoding": "x-upper"},
            stream=httpx.ByteStream(b"hello, custom decoders!"),
        )

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport, decoders={"x-upper": UpperDecoder}) as client:
        response = client.get("https://example.org/")

    assert response.text == "HELLO, CUSTOM DECODERS!"


def test_async_client_uses_custom_decoder_for_streamed_content() -> None:
    class AsyncBody(httpx.AsyncByteStream):
        async def __aiter__(self) -> typing.AsyncIterator[bytes]:
            yield b"Hello, "
            yield b"async decoders!"

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Encoding": "x-upper"},
            stream=AsyncBody(),
        )

    async def run() -> str:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            transport=transport, decoders={"x-upper": UpperDecoder}
        ) as client:
            response = await client.get("https://example.org/")
            return response.text

    assert asyncio.run(run()) == "HELLO, ASYNC DECODERS!"


def test_client_decoders_property_replaces_registry() -> None:
    client = httpx.Client()
    try:
        assert client.decoders["identity"] is IdentityDecoder
        assert client.decoders["gzip"] is GZipDecoder

        client.decoders = {"x-custom": ReverseDecoder}
        assert client.decoders["x-custom"] is ReverseDecoder
        assert client.decoders["gzip"] is GZipDecoder

        client.decoders = None
        assert "x-custom" not in client.decoders
        assert client.decoders["gzip"] is GZipDecoder
    finally:
        client.close()


def test_client_rejects_invalid_decoder_registry() -> None:
    with pytest.raises(TypeError):
        httpx.Client(decoders=["x-test"])  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        httpx.Client(decoders={"x-test": object})  # type: ignore[dict-item]

    with pytest.raises(ValueError):
        httpx.Client(decoders={"": UpperDecoder})

    with pytest.raises(TypeError):
        httpx.Client(decoders={123: UpperDecoder})  # type: ignore[dict-item]


def test_client_decoder_names_are_case_insensitive() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Encoding": "X-Mixed-Case"},
            stream=httpx.ByteStream(b"decoded"),
        )

    transport = httpx.MockTransport(handler)
    with httpx.Client(
        transport=transport, decoders={" X-Mixed-Case ": UpperDecoder}
    ) as client:
        response = client.get("https://example.org/")

    assert response.text == "DECODED"


def test_client_custom_decoder_used_across_redirects() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/start":
            return httpx.Response(
                302,
                headers={"Location": "/final"},
                stream=httpx.ByteStream(b"redirect"),
            )
        return httpx.Response(
            200,
            headers={"Content-Encoding": "x-upper"},
            stream=httpx.ByteStream(b"redirected body"),
        )

    transport = httpx.MockTransport(handler)
    with httpx.Client(
        transport=transport,
        follow_redirects=True,
        decoders={"x-upper": UpperDecoder},
    ) as client:
        response = client.get("https://example.org/start")

    assert response.status_code == 200
    assert response.text == "REDIRECTED BODY"
    assert len(response.history) == 1


def test_custom_decoder_instances_are_created_per_response() -> None:
    class CountingDecoder(httpx.ContentDecoder):
        instances = 0

        def __init__(self) -> None:
            type(self).instances += 1

        def decode(self, data: bytes) -> bytes:
            return data

        def flush(self) -> bytes:
            return b""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Encoding": "x-count"},
            stream=httpx.ByteStream(b"body"),
        )

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport, decoders={"x-count": CountingDecoder}) as client:
        assert client.get("https://example.org/").content == b"body"
        assert client.get("https://example.org/").content == b"body"

    assert CountingDecoder.instances == 2
