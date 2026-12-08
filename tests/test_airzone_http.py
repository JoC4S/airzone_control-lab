from __future__ import annotations

import asyncio
import importlib.util
import json
from pathlib import Path
import unittest


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "airzone_control"
    / "airzone_http.py"
)
SPEC = importlib.util.spec_from_file_location("airzone_http_lab", MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Unable to load Airzone HTTP client from {MODULE_PATH}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

AirzoneHttpClient = MODULE.AirzoneHttpClient
AirzoneHttpError = MODULE.AirzoneHttpError


class AirzoneHttpClientTests(unittest.IsolatedAsyncioTestCase):
    async def _call_client(
        self,
        *,
        status: int = 200,
        response_payload: object | None = None,
        method: str = "POST",
        request_body: dict[str, object] | None = None,
        request_path: str = "/api/v1/hvac",
    ) -> tuple[object, dict[str, object]]:
        observed: dict[str, object] = {}

        async def handle(
            reader: asyncio.StreamReader,
            writer: asyncio.StreamWriter,
        ) -> None:
            try:
                request_line = (await reader.readline()).decode("ascii").rstrip("\r\n")
                headers: dict[str, str] = {}
                while True:
                    line = await reader.readline()
                    if line in (b"\r\n", b""):
                        break
                    key, value = line.decode("iso-8859-1").split(":", 1)
                    headers[key.strip().lower()] = value.strip()

                content_length = int(headers.get("content-length", "0"))
                request_bytes = await reader.readexactly(content_length)
                observed["request_line"] = request_line
                observed["headers"] = headers
                observed["body"] = (
                    json.loads(request_bytes.decode("utf-8"))
                    if request_bytes
                    else None
                )

                body = json.dumps(response_payload or {"ok": True}).encode("utf-8")
                reason = "OK" if status == 200 else "Forbidden"
                response = (
                    f"HTTP/1.1 {status} {reason}\r\n"
                    "Content-Type: text/json\r\n"
                    f"Content-Length: {len(body)}\r\n"
                    "Connection: close\r\n"
                    "\r\n"
                ).encode("ascii") + body
                writer.write(response)
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        try:
            address = server.sockets[0].getsockname()
            client = AirzoneHttpClient()
            result = await client.request_json(
                method,
                "127.0.0.1",
                int(address[1]),
                request_path,
                (
                    request_body
                    if request_body is not None
                    else (None if method.upper() == "GET" else {"systemID": 0, "zoneID": 0})
                ),
            )
            return result, observed
        finally:
            server.close()
            await server.wait_closed()

    async def test_post_matches_legacy_request_shape(self) -> None:
        expected = {"data": [{"systemID": 1, "zoneID": 1, "name": "Test"}]}
        result, observed = await self._call_client(response_payload=expected)

        self.assertEqual(result, expected)
        self.assertEqual(observed["request_line"], "POST /api/v1/hvac HTTP/1.1")
        headers = observed["headers"]
        self.assertEqual(headers["content-type"], "text/json")
        self.assertEqual(headers["user-agent"], "aioairzone")
        self.assertEqual(headers["accept"], "*/*")
        self.assertEqual(observed["body"], {"systemID": 0, "zoneID": 0})

    async def test_get_iaq_uses_query_path_without_json_body(self) -> None:
        expected = {
            "data": [
                {
                    "systemID": 1,
                    "iaqsensorID": 1,
                    "co2_value": 524,
                    "iaq_score": 96,
                }
            ]
        }
        result, observed = await self._call_client(
            method="GET",
            request_path="/api/v1/iaq?systemid=1&iaqsensorid=1",
            response_payload=expected,
        )

        self.assertEqual(result, expected)
        self.assertEqual(
            observed["request_line"],
            "GET /api/v1/iaq?systemid=1&iaqsensorid=1 HTTP/1.1",
        )
        headers = observed["headers"]
        self.assertEqual(headers["user-agent"], "aioairzone")
        self.assertEqual(headers["accept"], "*/*")
        self.assertEqual(headers["content-length"], "0")
        self.assertNotIn("content-type", headers)
        self.assertIsNone(observed["body"])

    async def test_put_matches_legacy_request_shape(self) -> None:
        body = {"systemID": 1, "zoneID": 2, "setpoint": 22.5}
        result, observed = await self._call_client(
            method="PUT",
            request_body=body,
            response_payload={"data": [body]},
        )

        self.assertEqual(result, {"data": [body]})
        self.assertEqual(observed["request_line"], "PUT /api/v1/hvac HTTP/1.1")
        headers = observed["headers"]
        self.assertEqual(headers["content-type"], "text/json")
        self.assertEqual(headers["user-agent"], "aioairzone")
        self.assertEqual(headers["accept"], "*/*")
        self.assertEqual(observed["body"], body)

    async def test_unsupported_http_method_is_rejected(self) -> None:
        client = AirzoneHttpClient()
        with self.assertRaises(ValueError):
            await client.request_json(
                "DELETE",
                "127.0.0.1",
                3000,
                "/api/v1/hvac",
                {},
            )

    async def test_non_200_status_raises(self) -> None:
        async def handle(
            reader: asyncio.StreamReader,
            writer: asyncio.StreamWriter,
        ) -> None:
            await reader.read()
            writer.write(
                b"HTTP/1.1 403 Forbidden\r\n"
                b"Content-Length: 0\r\n"
                b"Connection: close\r\n\r\n"
            )
            await writer.drain()
            writer.close()
            await writer.wait_closed()

        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        try:
            address = server.sockets[0].getsockname()
            client = AirzoneHttpClient()
            with self.assertRaises(AirzoneHttpError):
                await client.post_json(
                    "127.0.0.1",
                    int(address[1]),
                    "/api/v1/hvac",
                    {"systemID": 0, "zoneID": 0},
                )
        finally:
            server.close()
            await server.wait_closed()


if __name__ == "__main__":
    unittest.main()
