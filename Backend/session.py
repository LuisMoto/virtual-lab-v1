"""In-memory state and message handling for one simulation WebSocket session.

The module does not depend on any web framework: it consumes decoded JSON
messages and produces decoded JSON replies. The asynchronous connection loop
that moves those messages over a socket lives in ``ws_handler.py``.

Client messages (JSON objects with a ``type`` field)::

    ping         {"type": "ping", "token": "abc"}
    update       {"type": "update", "component": "hwp", "value": 22.5}
    table_state  {"type": "table_state", "valid": true}
    run          {"type": "run", "experiment": "grangier_hwp",
                  "parameters": {"num_pulses": 2000, "num_runs": 5}}
    measure      {"type": "measure", "experiment": "grangier_hwp",
                  "parameters": {"num_pulses": 2000, "num_runs": 5}}
    cancel       {"type": "cancel"}

``run`` executes the full half-wave plate sweep. ``measure`` executes a single
measurement at the angle currently stored in the session. Both require the
table to have been reported as valid with ``table_state``.

Server messages::

    session_started  {"type": "session_started", "session_id": "...",
                      "protocol_version": 1}
    state            {"type": "state", "state": {"hwp_angle_deg": 0.0,
                      "table_valid": false, "running": false}}
    pong             {"type": "pong", "token": "abc"}
    error            {"type": "error", "code": "...", "message": "...",
                      "request": "run"}
    result           the experiment response envelope plus {"type": "result"}

The progress payloads emitted by the experiment module (``start``,
``progress`` and ``end``) are forwarded unchanged, so their schema is the same
as on the SSE stream. A cancelled run produces no ``end`` payload: its
``result`` message carries an error envelope instead.

Error codes are stable identifiers meant for clients; messages are
human-readable English text. ``request`` echoes the ``type`` of the client
message that caused the error and is omitted when the message could not be
decoded.
"""

from __future__ import annotations

import math
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterator, Mapping

import utils

PROTOCOL_VERSION = 1
DEFAULT_EXPERIMENT = "grangier_hwp"
HWP_COMPONENT = "hwp"
HWP_MIN_ANGLE_DEG = -360.0
HWP_MAX_ANGLE_DEG = 360.0
SINGLE_ANGLE_STEP_DEG = 1.0

RUN_MESSAGE_TYPE = "run"
MEASURE_MESSAGE_TYPE = "measure"
RUN_MESSAGE_TYPES = (RUN_MESSAGE_TYPE, MEASURE_MESSAGE_TYPE)

ERROR_INVALID_JSON = "invalid_json"
ERROR_INVALID_MESSAGE = "invalid_message"
ERROR_UNKNOWN_MESSAGE_TYPE = "unknown_message_type"
ERROR_UNKNOWN_COMPONENT = "unknown_component"
ERROR_INVALID_VALUE = "invalid_value"
ERROR_INVALID_FIELD = "invalid_field"
ERROR_TABLE_NOT_VALIDATED = "table_not_validated"
ERROR_UNKNOWN_EXPERIMENT = "unknown_experiment"
ERROR_SIMULATION_BUSY = "simulation_busy"
ERROR_SESSION_CLOSED = "session_closed"
ERROR_INTERNAL = "internal_error"

ProgressCallback = Callable[[Dict[str, Any]], None]

# Experiment modules keep a single module-level progress callback, so at most
# one simulation may execute at a time in the whole process.
RUN_LOCK = threading.Lock()


class SessionError(Exception):
    """Raised when a client message is invalid or cannot be honored.

    Attributes:
        code: Stable identifier for clients.
        message: Human-readable description.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class SimulationBusy(SessionError):
    """Raised when a simulation is already running in the process."""

    def __init__(self) -> None:
        super().__init__(ERROR_SIMULATION_BUSY,
                         "A simulation is already running.")


class RunCancelled(Exception):
    """Raised from the progress callback to abort a running simulation."""


@contextmanager
def exclusive_run() -> Iterator[None]:
    """Grants exclusive use of the experiment modules for one simulation.

    Used by every transport (HTTP and WebSocket), because the experiment
    modules keep a single module-level progress callback.

    Raises:
        SimulationBusy: If another simulation is already running.
    """
    if not RUN_LOCK.acquire(blocking=False):
        raise SimulationBusy()
    try:
        yield
    finally:
        RUN_LOCK.release()


@dataclass(frozen=True)
class RunRequest:
    """A validated simulation request, ready to execute.

    Attributes:
        experiment: Experiment name.
        module: Module implementing ``run(params)`` and
            ``set_progress_callback(fn)``.
        params: Parameters passed to ``module.run``.
    """

    experiment: str
    module: Any
    params: Dict[str, Any]


class SimulationSession:
    """State of a single WebSocket connection.

    Args:
        experiments: Mapping from experiment name to the module that
            implements the experiment.
    """

    def __init__(self, experiments: Mapping[str, Any]) -> None:
        self.session_id: str = uuid.uuid4().hex
        self._experiments = experiments
        self._hwp_angle_deg = 0.0
        self._table_valid = False
        self._running = False
        self._closed = False
        self._cancelled = threading.Event()

    def snapshot(self) -> Dict[str, Any]:
        """Returns a copy of the session state."""
        return {
            "hwp_angle_deg": self._hwp_angle_deg,
            "table_valid": self._table_valid,
            "running": self._running,
        }

    def start_message(self) -> Dict[str, Any]:
        """Returns the message announcing the session to the client."""
        return {
            "type": "session_started",
            "session_id": self.session_id,
            "protocol_version": PROTOCOL_VERSION,
        }

    def handle(self, message: Mapping[str, Any]) -> Dict[str, Any]:
        """Handles a client message that does not start a simulation.

        Args:
            message: Decoded client message.

        Returns:
            The reply to send to the client.

        Raises:
            SessionError: If the message is unknown or invalid.
        """
        message_type = message.get("type")
        if message_type == "ping":
            return self._pong(message)
        if message_type == "update":
            return self._update(message)
        if message_type == "table_state":
            return self._table_state(message)
        if message_type == "cancel":
            self.cancel()
            return self._state_message()
        raise SessionError(ERROR_UNKNOWN_MESSAGE_TYPE,
                           f"Unknown message type: {message_type!r}.")

    def prepare_run(self, message: Mapping[str, Any]) -> RunRequest:
        """Validates a ``run`` or ``measure`` message.

        Args:
            message: Decoded client message.

        Returns:
            A request that can be passed to :meth:`execute`.

        Raises:
            SessionError: If the table is not valid or the message is invalid.
        """
        if self._closed:
            raise SessionError(ERROR_SESSION_CLOSED, "Session is closed.")
        if not self._table_valid:
            raise SessionError(ERROR_TABLE_NOT_VALIDATED,
                               "Table layout has not been validated.")

        experiment = message.get("experiment", DEFAULT_EXPERIMENT)
        module = (self._experiments.get(experiment)
                  if isinstance(experiment, str) else None)
        if module is None:
            raise SessionError(ERROR_UNKNOWN_EXPERIMENT,
                               f"Unknown experiment: {experiment!r}.")

        parameters = message.get("parameters", {})
        if not isinstance(parameters, dict):
            raise SessionError(ERROR_INVALID_FIELD,
                               "'parameters' must be an object.")
        params = dict(parameters)
        if message.get("type") == MEASURE_MESSAGE_TYPE:
            params.update({
                "hwp_start_angle_deg": self._hwp_angle_deg,
                "hwp_end_angle_deg": self._hwp_angle_deg,
                "hwp_step_angle_deg": SINGLE_ANGLE_STEP_DEG,
            })

        self._cancelled.clear()
        return RunRequest(experiment=experiment, module=module, params=params)

    def execute(self, request: RunRequest,
                on_progress: ProgressCallback) -> Dict[str, Any]:
        """Executes a request. Blocks until it finishes; call from a thread.

        Args:
            request: Request returned by :meth:`prepare_run`.
            on_progress: Called with every progress payload, from the thread
                executing this method.

        Returns:
            The experiment response envelope, with ``status`` ``ok`` or
            ``error``.

        Raises:
            SessionError: If the session is closed.
            SimulationBusy: If another simulation is already running in the
                process.
        """
        if self._closed:
            raise SessionError(ERROR_SESSION_CLOSED, "Session is closed.")
        with exclusive_run():
            return self._execute_locked(request, on_progress)

    def cancel(self) -> None:
        """Aborts the running simulation at its next progress emission."""
        self._cancelled.set()

    def close(self) -> None:
        """Closes the session, aborting any running simulation."""
        self._closed = True
        self._cancelled.set()

    def _execute_locked(self, request: RunRequest,
                        on_progress: ProgressCallback) -> Dict[str, Any]:
        module = request.module
        previous_callback = getattr(module, "progress_callback", None)
        self._running = True
        try:
            module.set_progress_callback(self._guard(on_progress))
            return module.run(request.params)
        except RunCancelled:
            return utils.build_error_response(
                "Simulation cancelled.", experiment=request.experiment)
        except Exception as exc:
            return utils.build_error_response(
                f"Unexpected error running '{request.experiment}': {exc}",
                experiment=request.experiment)
        finally:
            module.set_progress_callback(previous_callback)
            self._running = False

    def _guard(self, on_progress: ProgressCallback) -> ProgressCallback:
        def callback(payload: Dict[str, Any]) -> None:
            if self._cancelled.is_set():
                raise RunCancelled()
            on_progress(payload)

        return callback

    def _state_message(self) -> Dict[str, Any]:
        return {"type": "state", "state": self.snapshot()}

    @staticmethod
    def _pong(message: Mapping[str, Any]) -> Dict[str, Any]:
        reply: Dict[str, Any] = {"type": "pong"}
        if "token" in message:
            reply["token"] = message["token"]
        return reply

    def _update(self, message: Mapping[str, Any]) -> Dict[str, Any]:
        component = message.get("component")
        if component != HWP_COMPONENT:
            raise SessionError(ERROR_UNKNOWN_COMPONENT,
                               f"Unknown component: {component!r}.")
        self._hwp_angle_deg = _parse_angle(message.get("value"))
        return self._state_message()

    def _table_state(self, message: Mapping[str, Any]) -> Dict[str, Any]:
        valid = message.get("valid")
        if not isinstance(valid, bool):
            raise SessionError(ERROR_INVALID_FIELD,
                               "'valid' must be a boolean.")
        self._table_valid = valid
        return self._state_message()


def _parse_angle(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SessionError(ERROR_INVALID_VALUE, "'value' must be a number.")
    try:
        angle = float(value)
    except OverflowError:
        raise SessionError(
            ERROR_INVALID_VALUE, "'value' is too large.") from None
    if not math.isfinite(angle) or not (
            HWP_MIN_ANGLE_DEG <= angle <= HWP_MAX_ANGLE_DEG):
        raise SessionError(
            ERROR_INVALID_VALUE,
            f"'value' must be within [{HWP_MIN_ANGLE_DEG}, "
            f"{HWP_MAX_ANGLE_DEG}] degrees.")
    return angle
