"""FastAPI dispatcher for the optical simulation backend.

Exposes the experiment modules used by ``main.py`` over the network:

- ``POST /simulate``: runs an experiment and returns its response envelope.
- ``GET /simulate/stream``: Server-Sent Events stream with live progress.
- ``WS /ws/simulation``: persistent WebSocket session for continuous
  manipulation; the message protocol is documented in ``session.py``.

Run locally with::

    uvicorn server:app --host 0.0.0.0 --reload

``--host 0.0.0.0`` makes the server reachable from other devices on the local
network, such as a standalone VR headset. WebSocket support requires
``uvicorn[standard]``, which ``requirements.txt`` already lists.

The SSE endpoint reads a single process-wide progress queue shared by all HTTP
requests. Simulations are serialized by ``session.exclusive_run`` for every
transport, so at most one simulation runs at a time in the process.
"""

from __future__ import annotations

import asyncio
import json
import queue
import socket
from typing import Any, AsyncGenerator, Dict, Optional

from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import simulator
import utils
from session import SimulationBusy, SimulationSession, exclusive_run
from ws_handler import serve_websocket

app = FastAPI(
    title="VR Optical Simulator - Backend API",
    description=(
        "Network API for the optical simulation backend: HTTP and "
        "Server-Sent Events for batch runs, WebSocket for continuous "
        "manipulation."
    ),
    version="0.2.0",
)


class SimulationParameters(BaseModel):
    """Mirror of ``configuration.parameters`` in the legacy input.json."""

    num_pulses: int = Field(..., gt=0, description="Number of pulses to simulate.")
    num_runs: int = Field(..., gt=0, description="Number of runs per angle.")


class SimulationRequest(BaseModel):
    """Body of ``POST /simulate``."""

    experiment: str = Field(
        default="grangier_hwp",
        description="Experiment name; see EXPERIMENTS in this module.",
    )
    parameters: SimulationParameters


def _model_to_dict(model: BaseModel) -> Dict[str, Any]:
    """Converts a model to a dict on both Pydantic v1 and v2.

    ``requirements.txt`` does not pin a Pydantic version, and ``model_dump``
    exists only on v2 while ``dict`` is deprecated there.
    """
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


# Experiments exposed over the network. A module registered here must
# implement ``run(params)`` and ``set_progress_callback(fn)``.
EXPERIMENTS = {
    "grangier_hwp": simulator,
}


_progress_queue: Optional["queue.Queue"] = None


def init_progress_system() -> None:
    """Creates the shared progress queue and registers it on every experiment.

    Runs once at startup rather than per request, because the queue must
    outlive the independent ``POST /simulate`` and ``GET /simulate/stream``
    requests that share it.
    """
    global _progress_queue
    _progress_queue, callback = utils.create_progress_queue()
    for module in EXPERIMENTS.values():
        module.set_progress_callback(callback)


def _drain_progress_queue() -> None:
    """Discards progress left unconsumed by a previous run."""
    if _progress_queue is None:
        return
    while True:
        try:
            _progress_queue.get_nowait()
        except queue.Empty:
            break


def _get_lan_ip() -> Optional[str]:
    """Returns this machine's LAN IP address, or None if it cannot be found.

    Connecting a UDP socket sends no packet; it only asks the operating
    system which local interface it would use to reach an external address.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return None


def _print_lan_banner() -> None:
    """Prints the URL a standalone headset must use as ``backendUrl``."""
    lan_ip = _get_lan_ip()
    print("=" * 70)
    if lan_ip:
        print(f"  Backend reachable on your local network at: http://{lan_ip}:8000")
        print("  -> Use that URL as 'backendUrl' (SimulationClient and")
        print("     SSEStreamReader, Unity Inspector) to connect the")
        print("     VR headset over Wi-Fi.")
    else:
        print("  Could not determine the local IP address automatically.")
        print("  Look up this machine's IP by hand (ipconfig / ifconfig) and")
        print("  use it as http://<that-IP>:8000 in 'backendUrl' in Unity.")
    print("  'http://localhost:8000' only works if Unity runs on THIS")
    print("  same machine (Editor or Quest Link), not from a standalone")
    print("  headset connected only over Wi-Fi.")
    print("=" * 70)


@app.on_event("startup")
def _on_startup() -> None:
    init_progress_system()
    _print_lan_banner()


def _run_experiment(module: Any, experiment: str,
                    params: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return module.run(params)
    except Exception as exc:  # pragma: no cover - same catch-all as main.py
        return utils.build_error_response(
            message=f"Unexpected error running '{experiment}': {exc}",
            experiment=experiment,
        )


@app.post("/simulate")
def run_simulation(request: SimulationRequest) -> Dict[str, Any]:
    """Runs an experiment and returns its response envelope."""
    module = EXPERIMENTS.get(request.experiment)
    if module is None:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown experiment: '{request.experiment}'. Valid: {', '.join(EXPERIMENTS)}.",
        )

    params = _model_to_dict(request.parameters)
    try:
        with exclusive_run():
            _drain_progress_queue()
            return _run_experiment(module, request.experiment, params)
    except SimulationBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


_STREAM_POLL_TIMEOUT_S = 1.0


async def _progress_stream() -> AsyncGenerator[str, None]:
    """Translates the progress queue into SSE frames.

    ``queue.Queue.get`` blocks, so it runs in a worker thread through
    ``asyncio.to_thread``; calling it directly would block the event loop and
    stall every concurrent request. When no progress arrives within
    ``_STREAM_POLL_TIMEOUT_S`` a comment frame is sent as a keep-alive.
    """
    if _progress_queue is None:
        payload = {"type": "end", "status": "error",
                   "message": "Progress system not initialized (init_progress_system did not run)."}
        yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        return

    while True:
        try:
            payload = await asyncio.to_thread(
                _progress_queue.get, True, _STREAM_POLL_TIMEOUT_S)
        except queue.Empty:
            yield ": keep-alive\n\n"
            continue

        yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

        if payload.get("type") == "end":
            break


@app.get("/simulate/stream")
async def stream_simulation_progress() -> StreamingResponse:
    """Streams live progress of the running simulation as SSE."""
    return StreamingResponse(
        _progress_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.websocket("/ws/simulation")
async def simulation_ws(websocket: WebSocket) -> None:
    """Serves one persistent simulation session over WebSocket."""
    await serve_websocket(websocket, SimulationSession(EXPERIMENTS))


if __name__ == "__main__":
    import uvicorn

    # 0.0.0.0 keeps the server reachable from the headset; 127.0.0.1 would
    # only accept connections from this machine.
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
