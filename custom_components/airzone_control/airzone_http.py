"""Minimal HTTP/1.1 client for legacy Airzone Local API devices."""

from __future__ import annotations

import asyncio
import json
from typing import Any


class AirzoneHttpError(RuntimeError):
    """Raised when an Airzone HTTP exchange fails."""


class _HttpResponse:
    """Parse an HTTP response containing a JSON body."""

    def __init__(self) -> None:
        self.status: int | None = None
        self.headers: dict[str, str] = {}
        self.body: bytes = b""

    def parse(self, raw: bytes) -> None:
        separator = b"\r\n\r\n"
        header_end = raw.find(separator)
        if header_end < 0:
            raise AirzoneHttpError("HTTP response has no header terminator")

        header_block = raw[:header_end].decode("iso-8859-1")
        body = raw[header_end + len(separator):]
        lines = header_block.split("\r\n")
        if not lines:
            raise AirzoneHttpError("HTTP response is empty")

        status_parts = lines[0].split(" ", 2)
        if len(status_parts) < 2:
            raise AirzoneHttpError("HTTP status line is malformed")
        try:
            self.status = int(status_parts[1])
        except ValueError as err:
            raise AirzoneHttpError("HTTP status code is malformed") from err

        for line in lines[1:]:
            if ":" in line:
                key, value = line.split(":", 1)
                self.headers[key.strip().lower()] = value.strip()

        if "chunked" in self.headers.get("transfer-encoding", "").lower():
            body = self._decode_chunked(body)
        else:
            content_length = self.headers.get("content-length")
            if content_length is not None:
                try:
                    body = body[:int(content_length)]
                except ValueError as err:
                    raise AirzoneHttpError("HTTP Content-Length is malformed") from err
        self.body = body

    @staticmethod
    def _decode_chunked(data: bytes) -> bytes:
        decoded = bytearray()
        offset = 0
        while True:
            line_end = data.find(b"\r\n", offset)
            if line_end < 0:
                raise AirzoneHttpError("Incomplete chunked response")
            size_text = data[offset:line_end].split(b";", 1)[0].strip()
            try:
                chunk_size = int(size_text, 16)
            except ValueError as err:
                raise AirzoneHttpError("Invalid HTTP chunk size") from err
            offset = line_end + 2
            if chunk_size == 0:
                return bytes(decoded)
            chunk_end = offset + chunk_size
            if len(data) < chunk_end + 2:
                raise AirzoneHttpError("Incomplete HTTP chunk")
            decoded.extend(data[offset:chunk_end])
            offset = chunk_end + 2

    def json(self) -> Any:
        if not self.body:
            return None
        charset = "utf-8"
        content_type = self.headers.get("content-type", "")
        for part in content_type.split(";")[1:]:
            key, separator, value = part.strip().partition("=")
            if separator and key.lower() == "charset":
                charset = value.strip().strip('"') or "utf-8"
        try:
            return json.loads(self.body.decode(charset))
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            raise AirzoneHttpError("Airzone response is not valid JSON") from err


class _HttpProtocol(asyncio.Protocol):
    """Send headers and body in one write operation."""

    def __init__(
        self,
        request: bytes,
        response: _HttpResponse,
        completed: asyncio.Future[None],
    ) -> None:
        self.request = request
        self.response = response
        self.completed = completed
        self.buffer = bytearray()
        self.error: Exception | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        transport.write(self.request)
        transport.write_eof()

    def data_received(self, data: bytes) -> None:
        self.buffer.extend(data)

    def eof_received(self) -> bool | None:
        try:
            self.response.parse(bytes(self.buffer))
        except Exception as err:  # noqa: BLE001 - response parser boundary
            self.error = err
        return False

    def connection_lost(self, exc: Exception | None) -> None:
        if exc is not None and self.error is None:
            self.error = exc
        if not self.completed.done():
            self.completed.set_result(None)


class AirzoneHttpClient:
    """Serialized raw-HTTP client for the experimental local profile."""

    def __init__(self) -> None:
        self.loop = asyncio.get_running_loop()

    async def request_json(
        self,
        method: str,
        host: str,
        port: int,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        timeout: int = 10,
    ) -> Any:
        """Send an allow-listed HTTP request using the legacy aioairzone framing."""
        method = method.upper()
        if method not in {"GET", "POST", "PUT"}:
            raise ValueError("Only GET, POST and PUT are supported by the lab HTTP client")
        if not path.startswith("/"):
            raise ValueError("Airzone API path must start with '/'")
        if method == "GET" and body not in (None, {}):
            raise ValueError("GET requests must not contain a body")
        if method in {"POST", "PUT"} and body is None:
            raise ValueError(f"{method} requests require a JSON body")

        body_bytes = b"" if method == "GET" else json.dumps(body).encode("utf-8")
        header_lines = [
            f"{method} {path} HTTP/1.1",
            f"Host: {host}:{int(port)}",
            "User-Agent: aioairzone",
            "Accept: */*",
        ]
        if method in {"POST", "PUT"}:
            header_lines.append("Content-Type: text/json")
        header_lines.extend(
            [
                f"Content-Length: {len(body_bytes)}",
                "Connection: close",
                "",
                "",
            ]
        )
        headers = ("\r\n".join(header_lines)).encode("ascii")
        request = headers + body_bytes

        response = _HttpResponse()
        completed: asyncio.Future[None] = self.loop.create_future()
        protocol: _HttpProtocol | None = None
        transport: asyncio.Transport | None = None
        try:
            async with asyncio.timeout(timeout):
                transport, protocol = await self.loop.create_connection(
                    lambda: _HttpProtocol(request, response, completed),
                    host,
                    int(port),
                )
                await completed
        except (OSError, TimeoutError, asyncio.TimeoutError) as err:
            raise AirzoneHttpError(
                f"HTTP request to {host}:{port}{path} failed: {type(err).__name__}"
            ) from err
        finally:
            if transport is not None:
                transport.close()

        if protocol is not None and protocol.error is not None:
            raise AirzoneHttpError(
                f"HTTP response parsing failed: {type(protocol.error).__name__}"
            ) from protocol.error
        if response.status != 200:
            raise AirzoneHttpError(f"Airzone returned HTTP {response.status}")
        return response.json()

    async def post_json(
        self,
        host: str,
        port: int,
        path: str,
        body: dict[str, Any],
        *,
        timeout: int = 10,
    ) -> Any:
        return await self.request_json(
            "POST", host, port, path, body, timeout=timeout
        )

    async def put_json(
        self,
        host: str,
        port: int,
        path: str,
        body: dict[str, Any],
        *,
        timeout: int = 10,
    ) -> Any:
        return await self.request_json(
            "PUT", host, port, path, body, timeout=timeout
        )
