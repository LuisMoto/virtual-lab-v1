"""Tests for ws_handler.serve_connection using an in-memory fake transport.

No web server is involved: the receive and send callables are backed by
asyncio queues, so the real asynchronous loop and the worker thread are
exercised. The physics module is used for protocol-level tests; a slow
experiment double makes cancellation and disconnection timing deterministic.

Run from Backend/:

    python -m unittest tests.test_ws_handler -v
"""

import asyncio
import json
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import simulator  # noqa: E402
from session import (  # noqa: E402
    ERROR_INTERNAL,
    ERROR_INVALID_JSON,
    ERROR_INVALID_MESSAGE,
    ERROR_INVALID_VALUE,
    ERROR_SIMULATION_BUSY,
    ERROR_TABLE_NOT_VALIDATED,
    ERROR_UNKNOWN_MESSAGE_TYPE,
    PROTOCOL_VERSION,
    SimulationSession,
    exclusive_run,
)
from ws_handler import (  # noqa: E402
    ConnectionClosed,
    serve_connection,
    serve_websocket,
)

TIMEOUT_S = 5
SMALL_RUN = {"num_pulses": 200, "num_runs": 1,
             "hwp_start_angle_deg": 0, "hwp_end_angle_deg": 2,
             "hwp_step_angle_deg": 1}
ENVELOPE_OK = {"status": "ok", "experiment": "slow", "results": {}, "meta": {}}


class SlowExperiment:
    """Experiment double that emits one progress event per time step."""

    def __init__(self, steps=100, step_s=0.05):
        self.progress_callback = None
        self.steps = steps
        self.step_s = step_s
        self.emitted = 0
        self.completed = False

    def set_progress_callback(self, fn):
        self.progress_callback = fn

    def run(self, params):
        for index in range(self.steps):
            time.sleep(self.step_s)
            self.progress_callback({"type": "progress", "index": index})
            self.emitted += 1
        self.completed = True
        return dict(ENVELOPE_OK)


class FakeClient:
    """In-memory counterpart of a WebSocket peer."""

    def __init__(self, experiments):
        self.incoming = asyncio.Queue()
        self.outgoing = asyncio.Queue()
        self.session = SimulationSession(experiments)
        self.task = None

    async def receive(self):
        item = await self.incoming.get()
        if item is ConnectionClosed:
            raise ConnectionClosed()
        return item

    async def send(self, message):
        await self.outgoing.put(message)

    def start(self):
        self.task = asyncio.create_task(
            serve_connection(self.receive, self.send, self.session))

    def push(self, message):
        if message is None or isinstance(message, str):
            self.incoming.put_nowait(message)
        else:
            self.incoming.put_nowait(json.dumps(message))

    async def next(self):
        return await asyncio.wait_for(self.outgoing.get(), TIMEOUT_S)

    async def collect_until(self, message_type):
        collected = []
        while True:
            message = await self.next()
            collected.append(message)
            if message["type"] == message_type:
                return collected

    async def disconnect(self):
        self.incoming.put_nowait(ConnectionClosed)
        await asyncio.wait_for(self.task, TIMEOUT_S)

    async def validate_table(self):
        self.push({"type": "table_state", "valid": True})
        await self.next()


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = FakeClient({"grangier_hwp": simulator})
        self.client.start()

    async def test_announces_session_first(self):
        first = await self.client.next()
        self.assertEqual(first["type"], "session_started")
        self.assertEqual(first["session_id"], self.client.session.session_id)
        self.assertEqual(first["protocol_version"], PROTOCOL_VERSION)
        await self.client.disconnect()

    async def test_ping_and_state_updates(self):
        await self.client.next()
        self.client.push({"type": "ping", "token": "t1"})
        self.assertEqual(await self.client.next(), {"type": "pong", "token": "t1"})
        self.client.push({"type": "update", "component": "hwp", "value": 15})
        reply = await self.client.next()
        self.assertEqual(reply["state"]["hwp_angle_deg"], 15.0)
        await self.client.disconnect()

    async def test_protocol_errors_carry_codes_and_keep_the_connection_open(self):
        await self.client.next()
        cases = (
            ("not json", ERROR_INVALID_JSON),
            ("[1, 2]", ERROR_INVALID_MESSAGE),
            ("42", ERROR_INVALID_MESSAGE),
            (None, ERROR_INVALID_MESSAGE),
            ({"type": "unknown"}, ERROR_UNKNOWN_MESSAGE_TYPE),
            ({"type": "update", "component": "hwp", "value": "x"}, ERROR_INVALID_VALUE),
        )
        for payload, code in cases:
            with self.subTest(payload=payload):
                self.client.push(payload)
                reply = await self.client.next()
                self.assertEqual(reply["type"], "error")
                self.assertEqual(reply["code"], code)
                self.assertTrue(reply["message"])
        self.client.push({"type": "ping"})
        self.assertEqual((await self.client.next())["type"], "pong")
        await self.client.disconnect()

    async def test_hostile_payloads_do_not_close_the_connection(self):
        await self.client.next()
        hostile = {
            "huge integer literal": '{"type":"update","component":"hwp","value":' + "9" * 5000 + "}",
            "integer too large for a float": '{"type":"update","component":"hwp","value":1' + "0" * 400 + "}",
            "deep nesting": "[" * 100000 + "]" * 100000,
            "non finite literal": '{"type":"update","component":"hwp","value":NaN}',
        }
        expected_codes = {
            "huge integer literal": ERROR_INVALID_JSON,
            "integer too large for a float": ERROR_INVALID_VALUE,
            "deep nesting": ERROR_INVALID_JSON,
            "non finite literal": ERROR_INVALID_VALUE,
        }
        for label, payload in hostile.items():
            with self.subTest(payload=label):
                self.client.push(payload)
                reply = await self.client.next()
                self.assertEqual(reply["type"], "error")
                self.assertEqual(reply["code"], expected_codes[label])
        self.client.push({"type": "ping", "token": "alive"})
        self.assertEqual(await self.client.next(), {"type": "pong", "token": "alive"})
        await self.client.disconnect()

    async def test_unexpected_exception_in_a_handler_is_reported_and_survived(self):
        await self.client.next()
        original = self.client.session.handle

        def exploding_handle(message):
            if message.get("type") == "ping" and message.get("token") == "boom":
                raise RuntimeError("unexpected")
            return original(message)

        self.client.session.handle = exploding_handle
        self.client.push({"type": "ping", "token": "boom"})
        reply = await self.client.next()
        self.assertEqual(reply["type"], "error")
        self.assertEqual(reply["code"], ERROR_INTERNAL)
        self.client.push({"type": "ping", "token": "after"})
        self.assertEqual(await self.client.next(), {"type": "pong", "token": "after"})
        await self.client.disconnect()

    async def test_run_is_rejected_until_table_is_valid(self):
        await self.client.next()
        self.client.push({"type": "run", "parameters": SMALL_RUN})
        reply = await self.client.next()
        self.assertEqual(reply["type"], "error")
        self.assertEqual(reply["code"], ERROR_TABLE_NOT_VALIDATED)
        await self.client.disconnect()

    async def test_errors_echo_the_type_of_the_request_that_caused_them(self):
        await self.client.next()
        self.client.push({"type": "measure", "parameters": SMALL_RUN})
        reply = await self.client.next()
        self.assertEqual(reply["request"], "measure")
        self.client.push({"type": "update", "component": "hwp", "value": "x"})
        reply = await self.client.next()
        self.assertEqual(reply["request"], "update")
        self.client.push("not json")
        reply = await self.client.next()
        self.assertNotIn("request", reply)
        self.client.push({"type": 7})
        reply = await self.client.next()
        self.assertNotIn("request", reply)
        await self.client.disconnect()

    async def test_run_streams_progress_before_the_result(self):
        await self.client.next()
        await self.client.validate_table()
        self.client.push({"type": "run", "parameters": SMALL_RUN})
        messages = await self.client.collect_until("result")

        types = [message["type"] for message in messages]
        self.assertEqual(types[0], "start")
        self.assertEqual(types[-1], "result")
        self.assertEqual(types[-2], "end")
        self.assertEqual(types.count("result"), 1)
        self.assertEqual(messages[-1]["status"], "ok")
        self.assertEqual(len(messages[-1]["results"]["hwp_sweep"]), 1)

        progress = [m for m in messages if m["type"] == "progress"]
        angle_count, run_count, detector_modes = 3, 1, 2
        self.assertEqual(len(progress), angle_count * run_count * detector_modes)
        for key in ("angle_deg", "detector_mode", "num_test", "g2",
                    "triple_coincidence_count", "insufficient_statistics"):
            self.assertIn(key, progress[0])
        await self.client.disconnect()

    async def test_measure_uses_the_stored_angle(self):
        await self.client.next()
        await self.client.validate_table()
        self.client.push({"type": "update", "component": "hwp", "value": 45})
        await self.client.next()
        self.client.push({"type": "measure",
                          "parameters": {"num_pulses": 200, "num_runs": 1}})
        messages = await self.client.collect_until("result")
        angles = {m["angle_deg"] for m in messages if m["type"] == "progress"}
        self.assertEqual(angles, {45.0})
        await self.client.disconnect()

    async def test_invalid_parameters_yield_an_error_envelope_in_the_result(self):
        await self.client.next()
        await self.client.validate_table()
        self.client.push({"type": "run", "parameters": {"num_pulses": -5, "num_runs": 1}})
        messages = await self.client.collect_until("result")
        self.assertEqual(messages[-1]["status"], "error")
        await self.client.disconnect()

    async def test_cancel_aborts_a_running_simulation_and_keeps_the_session_usable(self):
        await self.client.next()
        await self.client.validate_table()
        long_run = dict(SMALL_RUN, num_pulses=200000, hwp_end_angle_deg=60)
        self.client.push({"type": "run", "parameters": long_run})
        await self.client.next()
        self.client.push({"type": "cancel"})
        messages = await self.client.collect_until("result")
        self.assertEqual(messages[-1]["status"], "error")
        self.assertIn("cancelled", messages[-1]["message"])
        self.assertLess(len([m for m in messages if m["type"] == "progress"]), 60 * 2)

        self.client.push({"type": "run", "parameters": SMALL_RUN})
        messages = await self.client.collect_until("result")
        self.assertEqual(messages[-1]["status"], "ok")
        await self.client.disconnect()

    async def test_progress_callback_is_restored_after_a_run(self):
        sentinel = lambda payload: None  # noqa: E731
        simulator.set_progress_callback(sentinel)
        try:
            await self.client.next()
            await self.client.validate_table()
            self.client.push({"type": "run", "parameters": SMALL_RUN})
            await self.client.collect_until("result")
            self.assertIs(simulator.progress_callback, sentinel)
            await self.client.disconnect()
        finally:
            simulator.set_progress_callback(None)


class RunLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.experiment = SlowExperiment()
        self.client = FakeClient({"slow": self.experiment})
        self.client.start()
        await self.client.next()
        await self.client.validate_table()
        self.client.push({"type": "run", "experiment": "slow", "parameters": {}})
        first = await self.client.next()
        self.assertEqual(first["type"], "progress")

    async def test_second_run_is_rejected_while_one_is_active(self):
        self.client.push({"type": "run", "experiment": "slow", "parameters": {}})
        messages = await self.client.collect_until("error")
        self.assertEqual(messages[-1]["code"], ERROR_SIMULATION_BUSY)
        self.assertEqual(messages[-1]["request"], "run")
        self.client.push({"type": "cancel"})
        await self.client.collect_until("result")
        await self.client.disconnect()

    async def test_disconnect_aborts_the_run_promptly_and_waits_for_the_worker(self):
        started = time.monotonic()
        await self.client.disconnect()
        elapsed = time.monotonic() - started
        self.assertFalse(self.experiment.completed)
        self.assertLess(self.experiment.emitted, self.experiment.steps // 2)
        self.assertLess(elapsed, 2.0)
        with exclusive_run():
            pass

    async def test_disconnect_after_a_rejected_second_run_still_waits_for_the_first(self):
        self.client.push({"type": "run", "experiment": "slow", "parameters": {}})
        await self.client.collect_until("error")
        await self.client.disconnect()
        with exclusive_run():
            pass
        self.assertFalse(self.experiment.completed)

    async def test_result_is_the_last_message_of_a_cancelled_run(self):
        self.client.push({"type": "cancel"})
        messages = await self.client.collect_until("result")
        self.assertEqual(messages[-1]["status"], "error")
        self.assertNotIn("result", [m["type"] for m in messages[:-1]])
        await self.client.disconnect()


class FakeStarletteWebSocket:
    """Double with the Starlette WebSocket surface used by serve_websocket."""

    def __init__(self, fail_sends_after=None):
        self.events = []
        self.sent = []
        self.inbox = asyncio.Queue()
        self.accepted = False
        self.fail_sends_after = fail_sends_after

    async def accept(self):
        self.events.append("accept")
        self.accepted = True

    async def receive(self):
        return await self.inbox.get()

    async def send_json(self, data):
        if not self.accepted:
            raise RuntimeError('WebSocket is not connected. Need to call "accept" first.')
        if self.fail_sends_after is not None and len(self.sent) >= self.fail_sends_after:
            raise RuntimeError('Cannot call "send" once a close message has been sent.')
        self.events.append("send")
        self.sent.append(data)

    def deliver_text(self, text):
        self.inbox.put_nowait({"type": "websocket.receive", "text": text})

    def deliver_bytes(self, data):
        self.inbox.put_nowait({"type": "websocket.receive", "bytes": data})

    def deliver_disconnect(self):
        self.inbox.put_nowait({"type": "websocket.disconnect", "code": 1000})

    async def wait_for_sent(self, count):
        deadline = time.monotonic() + TIMEOUT_S
        while len(self.sent) < count:
            if time.monotonic() > deadline:
                raise AssertionError(f"expected {count} messages, got {self.sent}")
            await asyncio.sleep(0.01)


class StarletteAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.socket = FakeStarletteWebSocket()
        self.session = SimulationSession({"grangier_hwp": simulator})
        self.task = asyncio.create_task(serve_websocket(self.socket, self.session))

    async def finish(self):
        self.socket.deliver_disconnect()
        await asyncio.wait_for(self.task, TIMEOUT_S)

    async def test_accepts_before_sending_anything(self):
        await self.socket.wait_for_sent(1)
        self.assertEqual(self.socket.events[0], "accept")
        self.assertEqual(self.socket.sent[0]["type"], "session_started")
        await self.finish()

    async def test_text_frames_are_dispatched(self):
        await self.socket.wait_for_sent(1)
        self.socket.deliver_text(json.dumps({"type": "ping", "token": "x"}))
        await self.socket.wait_for_sent(2)
        self.assertEqual(self.socket.sent[1], {"type": "pong", "token": "x"})
        await self.finish()

    async def test_binary_frames_are_rejected_without_closing(self):
        await self.socket.wait_for_sent(1)
        self.socket.deliver_bytes(b"\x00\x01")
        await self.socket.wait_for_sent(2)
        self.assertEqual(self.socket.sent[1]["code"], ERROR_INVALID_MESSAGE)
        self.socket.deliver_text(json.dumps({"type": "ping"}))
        await self.socket.wait_for_sent(3)
        self.assertEqual(self.socket.sent[2]["type"], "pong")
        await self.finish()

    async def test_disconnect_message_ends_the_session(self):
        await self.socket.wait_for_sent(1)
        await self.finish()
        self.assertTrue(self.task.done())
        self.assertIsNone(self.task.exception())

    async def test_failing_send_does_not_leak_an_exception(self):
        failing = FakeStarletteWebSocket(fail_sends_after=1)
        session = SimulationSession({"grangier_hwp": simulator})
        task = asyncio.create_task(serve_websocket(failing, session))
        await failing.wait_for_sent(1)
        failing.deliver_text(json.dumps({"type": "ping"}))
        await asyncio.sleep(0.1)
        failing.deliver_disconnect()
        await asyncio.wait_for(task, TIMEOUT_S)
        self.assertIsNone(task.exception())
        self.assertEqual(len(failing.sent), 1)


if __name__ == "__main__":
    unittest.main()
