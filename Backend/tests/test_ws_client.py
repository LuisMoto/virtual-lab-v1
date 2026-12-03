"""Integration tests for WS /ws/simulation against a running server.

The server must already be running on http://127.0.0.1:8000:

    cd Backend
    uvicorn server:app --host 0.0.0.0

The module uses only the standard library: it ships a minimal RFC 6455 client
(handshake, masked text frames, fragmentation, ping/pong, close), so no extra
dependency is required to test the endpoint.

Run from Backend/:

    python tests/test_ws_client.py
    python -m pytest tests/test_ws_client.py -v

The two framing tests need no server and always run.
"""

import base64
import hashlib
import json
import os
import socket
import struct

HOST = "127.0.0.1"
PORT = 8000
PATH = "/ws/simulation"
TIMEOUT_S = 20
HANDSHAKE_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

OPCODE_CONTINUATION = 0x0
OPCODE_TEXT = 0x1
OPCODE_CLOSE = 0x8
OPCODE_PING = 0x9
OPCODE_PONG = 0xA

SMALL_PARAMETERS = {
    "num_pulses": 200,
    "num_runs": 1,
    "hwp_start_angle_deg": 0,
    "hwp_end_angle_deg": 2,
    "hwp_step_angle_deg": 1,
}


def compute_accept_key(key):
    """Returns the Sec-WebSocket-Accept value for a client key."""
    digest = hashlib.sha1((key + HANDSHAKE_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def encode_frame(opcode, payload, mask_key):
    """Encodes a single masked client frame with FIN set."""
    header = bytearray([0x80 | opcode])
    length = len(payload)
    if length < 126:
        header.append(0x80 | length)
    elif length < 65536:
        header.append(0x80 | 126)
        header += struct.pack(">H", length)
    else:
        header.append(0x80 | 127)
        header += struct.pack(">Q", length)
    header += mask_key
    masked = bytes(byte ^ mask_key[index % 4]
                   for index, byte in enumerate(payload))
    return bytes(header) + masked


class WebSocketClient:
    """Minimal blocking WebSocket client."""

    def __init__(self, host=HOST, port=PORT, path=PATH, timeout=TIMEOUT_S):
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._buffer = b""
        self._handshake(host, port, path)

    def _handshake(self, host, port, path):
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._sock.sendall(request.encode("ascii"))
        head = self._read_until(b"\r\n\r\n").decode("latin-1")
        status_line, *header_lines = head.split("\r\n")
        assert " 101 " in status_line, f"handshake rejected: {status_line}"
        headers = {}
        for line in header_lines:
            if ":" in line:
                name, value = line.split(":", 1)
                headers[name.strip().lower()] = value.strip()
        assert headers.get("sec-websocket-accept") == compute_accept_key(key)

    def _read_until(self, marker):
        while marker not in self._buffer:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise ConnectionError("connection closed during handshake")
            self._buffer += chunk
        index = self._buffer.index(marker) + len(marker)
        data, self._buffer = self._buffer[:index], self._buffer[index:]
        return data

    def _read_exact(self, count):
        while len(self._buffer) < count:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise ConnectionError("connection closed")
            self._buffer += chunk
        data, self._buffer = self._buffer[:count], self._buffer[count:]
        return data

    def _read_frame(self):
        first, second = self._read_exact(2)
        fin = bool(first & 0x80)
        opcode = first & 0x0F
        length = second & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._read_exact(8))[0]
        payload = self._read_exact(length)
        return fin, opcode, payload

    def send_text(self, text):
        frame = encode_frame(OPCODE_TEXT, text.encode("utf-8"), os.urandom(4))
        self._sock.sendall(frame)

    def send_json(self, message):
        self.send_text(json.dumps(message))

    def receive_json(self):
        """Returns the next text message decoded as JSON."""
        fragments = []
        while True:
            fin, opcode, payload = self._read_frame()
            if opcode == OPCODE_PING:
                self._sock.sendall(
                    encode_frame(OPCODE_PONG, payload, os.urandom(4)))
                continue
            if opcode == OPCODE_PONG:
                continue
            if opcode == OPCODE_CLOSE:
                raise ConnectionError("server closed the connection")
            fragments.append(payload)
            if fin:
                return json.loads(b"".join(fragments).decode("utf-8"))

    def receive_until(self, message_type):
        """Returns all messages up to and including the first of a type."""
        messages = []
        while True:
            message = self.receive_json()
            messages.append(message)
            if message.get("type") == message_type:
                return messages

    def close(self):
        try:
            self._sock.sendall(
                encode_frame(OPCODE_CLOSE, b"", os.urandom(4)))
        except OSError:
            pass
        self._sock.close()


def open_session():
    """Connects and consumes the session_started announcement."""
    client = WebSocketClient()
    first = client.receive_json()
    assert first["type"] == "session_started", first
    return client, first


def open_validated_session():
    client, first = open_session()
    client.send_json({"type": "table_state", "valid": True})
    assert client.receive_json()["state"]["table_valid"] is True
    return client, first


def test_frame_encoding_matches_rfc_6455_example():
    """RFC 6455 section 5.7: masked single-frame text message "Hello"."""
    mask_key = bytes([0x37, 0xFA, 0x21, 0x3D])
    frame = encode_frame(OPCODE_TEXT, b"Hello", mask_key)
    expected = bytes([0x81, 0x85, 0x37, 0xFA, 0x21, 0x3D,
                      0x7F, 0x9F, 0x4D, 0x51, 0x58])
    assert frame == expected


def test_accept_key_matches_rfc_6455_example():
    """RFC 6455 section 1.3: handshake example."""
    key = "dGhlIHNhbXBsZSBub25jZQ=="
    assert compute_accept_key(key) == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="


def test_connect_announces_a_session():
    client, first = open_session()
    try:
        assert len(first["session_id"]) > 0
    finally:
        client.close()


def test_ping_returns_pong_with_token():
    client, _ = open_session()
    try:
        client.send_json({"type": "ping", "token": "latency-1"})
        assert client.receive_json() == {"type": "pong", "token": "latency-1"}
    finally:
        client.close()


def test_protocol_errors_keep_the_connection_open():
    client, _ = open_session()
    try:
        client.send_text("not json")
        reply = client.receive_json()
        assert reply["type"] == "error" and reply["code"] == "invalid_json"
        client.send_json({"type": "update", "component": "hwp", "value": "x"})
        reply = client.receive_json()
        assert reply["type"] == "error" and reply["code"] == "invalid_value"
        client.send_json({"type": "ping"})
        assert client.receive_json()["type"] == "pong"
    finally:
        client.close()


def test_run_is_rejected_until_the_table_is_validated():
    client, _ = open_session()
    try:
        client.send_json({"type": "run", "parameters": SMALL_PARAMETERS})
        reply = client.receive_json()
        assert reply["type"] == "error"
        assert reply["code"] == "table_not_validated"
    finally:
        client.close()


def test_run_streams_progress_then_a_single_result():
    client, _ = open_validated_session()
    try:
        client.send_json({"type": "run", "parameters": SMALL_PARAMETERS})
        messages = client.receive_until("result")
        types = [message["type"] for message in messages]
        assert types[0] == "start", types
        assert types[-2:] == ["end", "result"], types
        assert types.count("result") == 1
        assert types.count("progress") == 6
        assert messages[-1]["status"] == "ok"
        assert len(messages[-1]["results"]["hwp_sweep"]) == 1
    finally:
        client.close()


def test_measure_uses_the_angle_stored_in_the_session():
    client, _ = open_validated_session()
    try:
        client.send_json({"type": "update", "component": "hwp", "value": 45})
        assert client.receive_json()["state"]["hwp_angle_deg"] == 45.0
        client.send_json({"type": "measure", "parameters": {
            "num_pulses": 200, "num_runs": 1}})
        messages = client.receive_until("result")
        angles = {m["angle_deg"] for m in messages if m["type"] == "progress"}
        assert angles == {45.0}, angles
    finally:
        client.close()


def test_cancel_aborts_a_running_simulation():
    client, _ = open_validated_session()
    try:
        long_run = dict(SMALL_PARAMETERS, num_pulses=200000,
                        hwp_end_angle_deg=60)
        client.send_json({"type": "run", "parameters": long_run})
        assert client.receive_json()["type"] == "start"
        client.send_json({"type": "cancel"})
        messages = client.receive_until("result")
        assert messages[-1]["status"] == "error"
        assert "cancelled" in messages[-1]["message"]
    finally:
        client.close()


def test_a_second_connection_cannot_run_while_one_is_running():
    first, _ = open_validated_session()
    second, _ = open_validated_session()
    try:
        long_run = dict(SMALL_PARAMETERS, num_pulses=200000,
                        hwp_end_angle_deg=60)
        first.send_json({"type": "run", "parameters": long_run})
        assert first.receive_json()["type"] == "start"
        second.send_json({"type": "run", "parameters": SMALL_PARAMETERS})
        reply = second.receive_until("error")[-1]
        assert reply["code"] == "simulation_busy"
        first.send_json({"type": "cancel"})
        first.receive_until("result")
    finally:
        first.close()
        second.close()


_OFFLINE_TESTS = [
    test_frame_encoding_matches_rfc_6455_example,
    test_accept_key_matches_rfc_6455_example,
]

_SERVER_TESTS = [
    test_connect_announces_a_session,
    test_ping_returns_pong_with_token,
    test_protocol_errors_keep_the_connection_open,
    test_run_is_rejected_until_the_table_is_validated,
    test_run_streams_progress_then_a_single_result,
    test_measure_uses_the_angle_stored_in_the_session,
    test_cancel_aborts_a_running_simulation,
    test_a_second_connection_cannot_run_while_one_is_running,
]


def _run_all():
    failures = 0
    for test in _OFFLINE_TESTS + _SERVER_TESTS:
        name = test.__name__
        try:
            test()
            print(f"PASS   {name}")
        except AssertionError as error:
            failures += 1
            print(f"FAIL   {name}: {error}")
        except (OSError, ConnectionError) as error:
            failures += 1
            print(f"ERROR  {name}: cannot reach ws://{HOST}:{PORT}{PATH}; "
                  f"is the server running? ({error})")
    total = len(_OFFLINE_TESTS) + len(_SERVER_TESTS)
    print(f"\n{total - failures}/{total} tests passed.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_run_all())
