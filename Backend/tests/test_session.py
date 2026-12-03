"""Unit tests for session.SimulationSession.

Run from Backend/:

    python -m unittest tests.test_session -v
"""

import math
import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from session import (  # noqa: E402
    ERROR_INVALID_FIELD,
    ERROR_INVALID_VALUE,
    ERROR_SESSION_CLOSED,
    ERROR_SIMULATION_BUSY,
    ERROR_TABLE_NOT_VALIDATED,
    ERROR_UNKNOWN_COMPONENT,
    ERROR_UNKNOWN_EXPERIMENT,
    ERROR_UNKNOWN_MESSAGE_TYPE,
    SessionError,
    SimulationBusy,
    SimulationSession,
    exclusive_run,
)

ENVELOPE_OK = {"status": "ok", "experiment": "fake", "results": {}, "meta": {}}


class FakeExperiment:
    """Experiment module double with the same interface as simulator.py."""

    def __init__(self, event_count=3, on_event=None):
        self.progress_callback = None
        self.received_params = None
        self.observed_running_flag = None
        self.event_count = event_count
        self.on_event = on_event

    def set_progress_callback(self, fn):
        self.progress_callback = fn

    def run(self, params):
        self.received_params = params
        for index in range(self.event_count):
            self.progress_callback({"type": "progress", "index": index})
            if self.on_event is not None:
                self.on_event(index)
        return dict(ENVELOPE_OK)


class RaisingExperiment(FakeExperiment):
    def run(self, params):
        raise RuntimeError("boom")


def make_session(experiment=None):
    experiment = experiment if experiment is not None else FakeExperiment()
    return SimulationSession({"fake": experiment}), experiment


def make_valid_session(experiment=None):
    session, experiment = make_session(experiment)
    session.handle({"type": "table_state", "valid": True})
    return session, experiment


def run_message(**overrides):
    message = {"type": "run", "experiment": "fake", "parameters": {"num_pulses": 10}}
    message.update(overrides)
    return message


class MessageHandlingTests(unittest.TestCase):
    def test_start_message_carries_unique_session_id(self):
        first, _ = make_session()
        second, _ = make_session()
        reply = first.start_message()
        self.assertEqual(reply["type"], "session_started")
        self.assertEqual(reply["session_id"], first.session_id)
        self.assertNotEqual(first.session_id, second.session_id)

    def test_ping_echoes_token_when_present(self):
        session, _ = make_session()
        self.assertEqual(session.handle({"type": "ping", "token": "abc"}),
                         {"type": "pong", "token": "abc"})
        self.assertEqual(session.handle({"type": "ping"}), {"type": "pong"})

    def test_update_stores_hwp_angle(self):
        session, _ = make_session()
        reply = session.handle({"type": "update", "component": "hwp", "value": 22.5})
        self.assertEqual(reply["type"], "state")
        self.assertEqual(reply["state"]["hwp_angle_deg"], 22.5)
        self.assertEqual(session.snapshot()["hwp_angle_deg"], 22.5)

    def test_update_accepts_integer_and_boundary_values(self):
        session, _ = make_session()
        for value in (-360, 0, 360):
            reply = session.handle({"type": "update", "component": "hwp", "value": value})
            self.assertEqual(reply["state"]["hwp_angle_deg"], float(value))

    def test_update_rejects_invalid_input_and_keeps_state(self):
        session, _ = make_session()
        invalid_messages = (
            ({"type": "update", "component": "laser", "value": 1}, ERROR_UNKNOWN_COMPONENT),
            ({"type": "update", "value": 1}, ERROR_UNKNOWN_COMPONENT),
            ({"type": "update", "component": "hwp", "value": "10"}, ERROR_INVALID_VALUE),
            ({"type": "update", "component": "hwp", "value": True}, ERROR_INVALID_VALUE),
            ({"type": "update", "component": "hwp", "value": None}, ERROR_INVALID_VALUE),
            ({"type": "update", "component": "hwp", "value": 360.5}, ERROR_INVALID_VALUE),
            ({"type": "update", "component": "hwp", "value": -361}, ERROR_INVALID_VALUE),
            ({"type": "update", "component": "hwp", "value": math.nan}, ERROR_INVALID_VALUE),
            ({"type": "update", "component": "hwp", "value": math.inf}, ERROR_INVALID_VALUE),
        )
        for message, code in invalid_messages:
            with self.subTest(message=message):
                with self.assertRaises(SessionError) as context:
                    session.handle(message)
                self.assertEqual(context.exception.code, code)
        self.assertEqual(session.snapshot()["hwp_angle_deg"], 0.0)

    def test_table_state_requires_boolean(self):
        session, _ = make_session()
        reply = session.handle({"type": "table_state", "valid": True})
        self.assertTrue(reply["state"]["table_valid"])
        reply = session.handle({"type": "table_state", "valid": False})
        self.assertFalse(reply["state"]["table_valid"])
        for bad in ("true", 1, None):
            with self.subTest(valid=bad):
                with self.assertRaises(SessionError) as context:
                    session.handle({"type": "table_state", "valid": bad})
                self.assertEqual(context.exception.code, ERROR_INVALID_FIELD)

    def test_unknown_message_type_is_rejected(self):
        session, _ = make_session()
        for message in ({"type": "nope"}, {}, {"type": None}):
            with self.subTest(message=message):
                with self.assertRaises(SessionError) as context:
                    session.handle(message)
                self.assertEqual(context.exception.code, ERROR_UNKNOWN_MESSAGE_TYPE)

    def test_cancel_message_returns_state(self):
        session, _ = make_session()
        self.assertEqual(session.handle({"type": "cancel"})["type"], "state")


class PrepareRunTests(unittest.TestCase):
    def test_requires_validated_table(self):
        session, _ = make_session()
        with self.assertRaises(SessionError) as context:
            session.prepare_run(run_message())
        self.assertEqual(context.exception.code, ERROR_TABLE_NOT_VALIDATED)
        self.assertIn("validated", context.exception.message)

    def test_validation_can_be_revoked(self):
        session, _ = make_valid_session()
        session.handle({"type": "table_state", "valid": False})
        with self.assertRaises(SessionError) as context:
            session.prepare_run(run_message())
        self.assertEqual(context.exception.code, ERROR_TABLE_NOT_VALIDATED)

    def test_rejects_unknown_experiment(self):
        session, _ = make_valid_session()
        for experiment in ("other", 5, None):
            with self.subTest(experiment=experiment):
                with self.assertRaises(SessionError) as context:
                    session.prepare_run(run_message(experiment=experiment))
                self.assertEqual(context.exception.code, ERROR_UNKNOWN_EXPERIMENT)

    def test_rejects_non_object_parameters(self):
        session, _ = make_valid_session()
        for parameters in ("x", [1], 3, None):
            with self.subTest(parameters=parameters):
                with self.assertRaises(SessionError) as context:
                    session.prepare_run(run_message(parameters=parameters))
                self.assertEqual(context.exception.code, ERROR_INVALID_FIELD)

    def test_missing_experiment_uses_default_name(self):
        default_module = FakeExperiment()
        session = SimulationSession({"grangier_hwp": default_module})
        session.handle({"type": "table_state", "valid": True})
        request = session.prepare_run({"type": "run"})
        self.assertEqual(request.experiment, "grangier_hwp")
        self.assertEqual(request.params, {})

    def test_run_keeps_client_parameters_untouched(self):
        session, _ = make_valid_session()
        request = session.prepare_run(run_message(parameters={"num_pulses": 7, "hwp_step_angle_deg": 5}))
        self.assertEqual(request.params, {"num_pulses": 7, "hwp_step_angle_deg": 5})

    def test_measure_overrides_sweep_with_stored_angle(self):
        session, _ = make_valid_session()
        session.handle({"type": "update", "component": "hwp", "value": 33.0})
        request = session.prepare_run(run_message(
            type="measure",
            parameters={"num_pulses": 7, "hwp_start_angle_deg": 0, "hwp_end_angle_deg": 180}))
        self.assertEqual(request.params["hwp_start_angle_deg"], 33.0)
        self.assertEqual(request.params["hwp_end_angle_deg"], 33.0)
        self.assertEqual(request.params["hwp_step_angle_deg"], 1.0)
        self.assertEqual(request.params["num_pulses"], 7)

    def test_closed_session_rejects_requests(self):
        session, _ = make_valid_session()
        session.close()
        with self.assertRaises(SessionError) as context:
            session.prepare_run(run_message())
        self.assertEqual(context.exception.code, ERROR_SESSION_CLOSED)


class ExecuteTests(unittest.TestCase):
    def test_forwards_progress_and_returns_envelope(self):
        session, experiment = make_valid_session(FakeExperiment(event_count=4))
        events = []
        request = session.prepare_run(run_message())
        envelope = session.execute(request, events.append)
        self.assertEqual(envelope["status"], "ok")
        self.assertEqual([event["index"] for event in events], [0, 1, 2, 3])
        self.assertEqual(experiment.received_params, {"num_pulses": 10})

    def test_restores_previous_progress_callback(self):
        experiment = FakeExperiment()
        previous = lambda payload: None  # noqa: E731
        experiment.progress_callback = previous
        session, _ = make_valid_session(experiment)
        session.execute(session.prepare_run(run_message()), lambda payload: None)
        self.assertIs(experiment.progress_callback, previous)

    def test_running_flag_is_true_only_while_executing(self):
        experiment = FakeExperiment()
        session, _ = make_valid_session(experiment)
        observed = []
        experiment.on_event = lambda index: observed.append(session.snapshot()["running"])
        self.assertFalse(session.snapshot()["running"])
        session.execute(session.prepare_run(run_message()), lambda payload: None)
        self.assertEqual(observed, [True, True, True])
        self.assertFalse(session.snapshot()["running"])

    def test_unexpected_exception_becomes_error_envelope(self):
        session, experiment = make_valid_session(RaisingExperiment())
        envelope = session.execute(session.prepare_run(run_message()), lambda payload: None)
        self.assertEqual(envelope["status"], "error")
        self.assertIn("boom", envelope["message"])
        self.assertFalse(session.snapshot()["running"])
        self.assertIsNone(experiment.progress_callback)
        with exclusive_run():
            pass

    def test_cancel_aborts_at_next_progress_emission(self):
        holder = {}
        experiment = FakeExperiment(
            event_count=10,
            on_event=lambda index: holder["session"].cancel() if index == 1 else None)
        session, _ = make_valid_session(experiment)
        holder["session"] = session
        events = []
        envelope = session.execute(session.prepare_run(run_message()), events.append)
        self.assertEqual(envelope["status"], "error")
        self.assertIn("cancelled", envelope["message"])
        self.assertEqual(len(events), 2)

    def test_stale_cancel_does_not_affect_next_run(self):
        session, _ = make_valid_session()
        session.cancel()
        envelope = session.execute(session.prepare_run(run_message()), lambda payload: None)
        self.assertEqual(envelope["status"], "ok")

    def test_closed_session_refuses_to_execute(self):
        session, _ = make_valid_session()
        request = session.prepare_run(run_message())
        session.close()
        with self.assertRaises(SessionError) as context:
            session.execute(request, lambda payload: None)
        self.assertEqual(context.exception.code, ERROR_SESSION_CLOSED)

    def test_closing_during_a_run_cancels_it(self):
        holder = {}
        experiment = FakeExperiment(
            event_count=10,
            on_event=lambda index: holder["session"].close() if index == 2 else None)
        session, _ = make_valid_session(experiment)
        holder["session"] = session
        events = []
        envelope = session.execute(session.prepare_run(run_message()), events.append)
        self.assertEqual(envelope["status"], "error")
        self.assertEqual(len(events), 3)

    def test_concurrent_execution_is_rejected_while_lock_is_held(self):
        session, _ = make_valid_session()
        request = session.prepare_run(run_message())
        with exclusive_run():
            with self.assertRaises(SimulationBusy) as context:
                session.execute(request, lambda payload: None)
            self.assertEqual(context.exception.code, ERROR_SIMULATION_BUSY)
        self.assertEqual(session.execute(request, lambda payload: None)["status"], "ok")

    def test_lock_is_exclusive_across_threads(self):
        entered = threading.Event()
        release = threading.Event()

        def hold():
            with exclusive_run():
                entered.set()
                release.wait(5)

        holder = threading.Thread(target=hold)
        holder.start()
        try:
            self.assertTrue(entered.wait(5))
            with self.assertRaises(SimulationBusy):
                with exclusive_run():
                    pass
        finally:
            release.set()
            holder.join(5)
        with exclusive_run():
            pass


if __name__ == "__main__":
    unittest.main()
