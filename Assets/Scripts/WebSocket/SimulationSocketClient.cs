using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Globalization;
using System.Threading.Tasks;
using UnityEngine;

namespace VirtualLab.Networking
{
    /// <summary>
    /// Persistent WebSocket session with the simulation backend (<c>/ws/simulation</c>).
    /// </summary>
    /// <remarks>
    /// All events are raised on the Unity main thread. Outgoing messages are sent one at a time,
    /// in the order they were requested. The message schema is documented in
    /// <c>Backend/session.py</c>. The default transport requires the NativeWebSocket package and the
    /// scripting define symbol <c>VIRTUALLAB_NATIVE_WEBSOCKET</c>; without them <see cref="Connect"/>
    /// reports an error instead of failing to compile.
    /// </remarks>
    [DisallowMultipleComponent]
    public class SimulationSocketClient : MonoBehaviour
    {
        private const float MILLISECONDS_PER_SECOND = 1000f;
        private const string FALLBACK_BACKEND_URL = "http://localhost:8000";
        private const string CLOSED_BY_CLIENT_REASON = "Closed by client.";
        private const string MISSING_PACKAGE_MESSAGE =
            "NativeWebSocket is not available. Install the package com.endel.nativewebsocket and add "
            + "the scripting define symbol VIRTUALLAB_NATIVE_WEBSOCKET.";

        [Tooltip(
            "Optional backend base URL, without trailing slash. When empty, the backendUrl of the " +
            "SimulationClient on the same GameObject is used. A standalone headset needs the LAN IP " +
            "of the machine running the backend, printed in its console at startup.")]
        [SerializeField]
        private string backendUrlOverride = "";

        [Tooltip("Log every connection event and every message sent or received to the Unity console.")]
        [SerializeField]
        private bool logTraffic;

        private readonly ConcurrentQueue<Action> _mainThreadActions = new ConcurrentQueue<Action>();
        private readonly Queue<string> _outbox = new Queue<string>();

        private Func<string, IWebSocketTransport> _transportFactory = CreateDefaultTransport;

        private IWebSocketTransport _transport;
        private bool _isSending;
        private int _pingCounter;
        private string _pendingPingToken;
        private double _pingSentAtSecs;

        /// <summary>Raised when the socket opens, before the server announces the session.</summary>
        public event Action OnConnected;

        /// <summary>Raised when the connection ends. Parameter: reason.</summary>
        public event Action<string> OnDisconnected;

        /// <summary>Raised on transport-level errors. Parameter: description.</summary>
        public event Action<string> OnConnectionError;

        /// <summary>Raised when the server announces the session.</summary>
        public event Action<SessionStartedInfo> OnSessionStarted;

        /// <summary>Raised whenever the server reports the session state.</summary>
        public event Action<SimulationSessionState> OnStateChanged;

        /// <summary>
        /// Raised for every progress payload (<c>start</c>, <c>progress</c>, <c>end</c>), with the raw JSON.
        /// The schema is the same as on the SSE stream, so the same parser can be used.
        /// </summary>
        public event Action<string> OnProgressLine;

        /// <summary>Raised when a simulation finishes successfully. Parameter: raw result JSON.</summary>
        public event Action<string> OnSimulationResult;

        /// <summary>
        /// Raised when a simulation fails, is cancelled, or is rejected. Parameter: description.
        /// </summary>
        public event Action<string> OnSimulationError;

        /// <summary>
        /// Raised for every error message sent by the server. Parameters: code, message, and the type
        /// of the request that caused it (empty if unknown).
        /// </summary>
        public event Action<string, string, string> OnServerError;

        /// <summary>Raised when a ping round trip completes. Parameter: latency in milliseconds.</summary>
        public event Action<float> OnLatencyMeasured;

        /// <summary>True while the socket is open.</summary>
        public bool IsConnected => _transport != null && _transport.IsOpen;

        /// <summary>True while a connection exists or is being established.</summary>
        public bool IsActive => _transport != null;

        /// <summary>True once the socket is open and the server has announced the session.</summary>
        public bool IsSessionReady => IsConnected && !string.IsNullOrEmpty(SessionId);

        /// <summary>Identifier of the current session, or <c>null</c> until the server announces it.</summary>
        public string SessionId { get; private set; }

        /// <summary>Last session state reported by the server, or <c>null</c> if none was received.</summary>
        public SimulationSessionState State { get; private set; }

        /// <summary>The WebSocket URL this component connects to.</summary>
        public string SocketUrl => SimulationSocketProtocol.BuildSocketUrl(ResolveBackendUrl());

        /// <summary>
        /// Replaces the factory used to create the transport. Intended for tests and for alternative
        /// implementations of <see cref="IWebSocketTransport"/>.
        /// </summary>
        /// <param name="factory">Creates a transport for a WebSocket URL.</param>
        public void SetTransportFactory(Func<string, IWebSocketTransport> factory)
        {
            _transportFactory = factory ?? throw new ArgumentNullException(nameof(factory));
        }

        /// <summary>Opens the connection. Ignored with a warning if one already exists.</summary>
        public void Connect()
        {
            if (_transport != null)
            {
                Debug.LogWarning("[SimulationSocketClient] Connect() ignored: a connection already exists.");
                return;
            }

            WarnIfBackendUrlLooksLocalOnDevice();

            IWebSocketTransport transport = _transportFactory(SocketUrl);
            if (transport == null)
            {
                Debug.LogError("[SimulationSocketClient] " + MISSING_PACKAGE_MESSAGE);
                OnConnectionError?.Invoke(MISSING_PACKAGE_MESSAGE);
                return;
            }

            _transport = transport;
            transport.OnOpened += () => _mainThreadActions.Enqueue(() => HandleOpened(transport));
            transport.OnClosed += reason => Post(transport, () => FinishClose(transport, reason));
            transport.OnError += error => Post(transport, () => HandleTransportError(error));
            transport.OnTextMessage += message => Post(transport, () => HandleMessage(message));

            _ = RunConnection(transport);
        }

        /// <summary>Closes the connection. Does nothing if there is none.</summary>
        public void Disconnect()
        {
            IWebSocketTransport transport = _transport;
            if (transport == null) return;

            _ = CloseTransport(transport);
        }

        /// <summary>Sets the half-wave plate angle in the session.</summary>
        /// <param name="angleDeg">Angle in degrees, within [-360, 360].</param>
        public void SetHwpAngle(float angleDeg)
        {
            TrySend(SimulationSocketProtocol.BuildHwpUpdate(angleDeg));
        }

        /// <summary>
        /// Reports whether the physical table layout is valid. The server refuses to run simulations
        /// while it is not.
        /// </summary>
        public void SetTableState(bool isValid)
        {
            TrySend(SimulationSocketProtocol.BuildTableState(isValid));
        }

        /// <summary>Runs the full parameter sweep.</summary>
        /// <param name="parametersJson">JSON object with the experiment parameters.</param>
        /// <param name="experiment">Experiment name.</param>
        public void RunSimulation(string parametersJson, string experiment = SimulationSocketProtocol.DEFAULT_EXPERIMENT)
        {
            TrySend(SimulationSocketProtocol.BuildRun(SimulationSocketProtocol.MESSAGE_RUN, experiment, parametersJson));
        }

        /// <summary>Runs a single measurement at the half-wave plate angle stored in the session.</summary>
        /// <param name="parametersJson">JSON object with the experiment parameters.</param>
        /// <param name="experiment">Experiment name.</param>
        public void MeasureAtCurrentAngle(string parametersJson, string experiment = SimulationSocketProtocol.DEFAULT_EXPERIMENT)
        {
            TrySend(SimulationSocketProtocol.BuildRun(SimulationSocketProtocol.MESSAGE_MEASURE, experiment, parametersJson));
        }

        /// <summary>Requests cancellation of the running simulation.</summary>
        public void CancelSimulation()
        {
            TrySend(SimulationSocketProtocol.BuildCancel());
        }

        /// <summary>Starts a latency measurement. The result is delivered by <see cref="OnLatencyMeasured"/>.</summary>
        public void Ping()
        {
            _pingCounter++;
            _pendingPingToken = _pingCounter.ToString(CultureInfo.InvariantCulture);
            _pingSentAtSecs = Time.realtimeSinceStartupAsDouble;

            if (!TrySend(SimulationSocketProtocol.BuildPing(_pendingPingToken)))
            {
                _pendingPingToken = null;
            }
        }

        private static IWebSocketTransport CreateDefaultTransport(string url)
        {
#if VIRTUALLAB_NATIVE_WEBSOCKET
            return new NativeWebSocketTransport(url);
#else
            return null;
#endif
        }

        private void Update()
        {
            IWebSocketTransport transport = _transport;
            if (transport != null)
            {
                transport.DispatchMessages();
            }

            while (_mainThreadActions.TryDequeue(out Action action))
            {
                try
                {
                    action();
                }
                catch (Exception exception)
                {
                    Debug.LogException(exception);
                }
            }
        }

        private void OnDestroy()
        {
            IWebSocketTransport transport = _transport;
            _transport = null;
            _outbox.Clear();

            if (transport != null)
            {
                _ = CloseQuietly(transport);
            }
        }

        private string ResolveBackendUrl()
        {
            if (!string.IsNullOrWhiteSpace(backendUrlOverride))
            {
                return backendUrlOverride;
            }

            SimulationClient sibling = GetComponent<SimulationClient>();
            return sibling != null ? sibling.BackendUrl : FALLBACK_BACKEND_URL;
        }

        private void WarnIfBackendUrlLooksLocalOnDevice()
        {
            string url = ResolveBackendUrl();
            bool isStandaloneAndroidBuild = Application.platform == RuntimePlatform.Android && !Application.isEditor;
            bool looksLocal = url.Contains("localhost") || url.Contains("127.0.0.1");

            if (isStandaloneAndroidBuild && looksLocal)
            {
                Debug.LogWarning(
                    "[SimulationSocketClient] The backend URL is " + url + " in a standalone Android build; "
                    + "'localhost' is the headset itself. Use the LAN IP of the machine running the backend.");
            }
        }

        private void Post(IWebSocketTransport source, Action action)
        {
            _mainThreadActions.Enqueue(() =>
            {
                if (ReferenceEquals(source, _transport))
                {
                    action();
                }
            });
        }

        private async Task RunConnection(IWebSocketTransport transport)
        {
            try
            {
                await transport.Connect();
            }
            catch (Exception exception)
            {
                if (ReferenceEquals(transport, _transport))
                {
                    OnConnectionError?.Invoke(exception.Message);
                    FinishClose(transport, exception.Message);
                }
            }
        }

        private async Task CloseTransport(IWebSocketTransport transport)
        {
            try
            {
                await transport.Close();
            }
            catch (Exception exception)
            {
                Debug.LogWarning("[SimulationSocketClient] Close failed: " + exception.Message);
            }

            FinishClose(transport, CLOSED_BY_CLIENT_REASON);
        }

        private static async Task CloseQuietly(IWebSocketTransport transport)
        {
            try
            {
                await transport.Close();
            }
            catch (Exception)
            {
                // The component is being destroyed; there is nobody left to report to.
            }
        }

        private void FinishClose(IWebSocketTransport transport, string reason)
        {
            if (!ReferenceEquals(transport, _transport)) return;

            _transport = null;
            _outbox.Clear();
            _pendingPingToken = null;
            SessionId = null;
            State = null;
            Trace("Disconnected: " + reason);
            OnDisconnected?.Invoke(reason);
        }

        private bool TrySend(string message)
        {
            IWebSocketTransport transport = _transport;
            if (transport == null || !transport.IsOpen)
            {
                Debug.LogWarning("[SimulationSocketClient] Message not sent: the socket is not connected.");
                return false;
            }

            Trace("-> " + message);
            _outbox.Enqueue(message);
            if (!_isSending)
            {
                _ = FlushOutbox();
            }

            return true;
        }

        private async Task FlushOutbox()
        {
            _isSending = true;
            IWebSocketTransport sendingTransport = null;
            try
            {
                while (_outbox.Count > 0)
                {
                    sendingTransport = _transport;
                    if (sendingTransport == null || !sendingTransport.IsOpen)
                    {
                        _outbox.Clear();
                        break;
                    }

                    await sendingTransport.SendText(_outbox.Dequeue());
                }
            }
            catch (Exception exception)
            {
                // A failure on a connection that was already replaced must not discard the
                // messages queued for the new one.
                if (ReferenceEquals(sendingTransport, _transport))
                {
                    _outbox.Clear();
                    OnConnectionError?.Invoke("Send failed: " + exception.Message);
                }
            }
            finally
            {
                _isSending = false;
            }
        }

        private void Trace(string text)
        {
            if (logTraffic)
            {
                Debug.Log("[SimulationSocketClient] " + text);
            }
        }

        private void HandleOpened(IWebSocketTransport transport)
        {
            if (!ReferenceEquals(transport, _transport))
            {
                // Disconnect() ran while this connection was still being established. Some
                // transports ignore Close() until the socket is open, so it is closed here.
                _ = CloseQuietly(transport);
                return;
            }

            Trace("Connected to " + SocketUrl);
            OnConnected?.Invoke();
        }

        private void HandleTransportError(string error)
        {
            Trace("Transport error: " + error);
            OnConnectionError?.Invoke(error);
        }

        private void HandleMessage(string json)
        {
            Trace("<- " + json);

            switch (SimulationSocketProtocol.ReadMessageType(json))
            {
                case SimulationSocketProtocol.TYPE_SESSION_STARTED:
                    HandleSessionStarted(json);
                    break;
                case SimulationSocketProtocol.TYPE_STATE:
                    HandleState(json);
                    break;
                case SimulationSocketProtocol.TYPE_START:
                case SimulationSocketProtocol.TYPE_PROGRESS:
                case SimulationSocketProtocol.TYPE_END:
                    OnProgressLine?.Invoke(json);
                    break;
                case SimulationSocketProtocol.TYPE_RESULT:
                    HandleResult(json);
                    break;
                case SimulationSocketProtocol.TYPE_ERROR:
                    HandleServerError(json);
                    break;
                case SimulationSocketProtocol.TYPE_PONG:
                    HandlePong(json);
                    break;
                default:
                    Debug.LogWarning("[SimulationSocketClient] Ignoring a message with an unknown type.");
                    break;
            }
        }

        private void HandleSessionStarted(string json)
        {
            SessionStartedInfo info = SimulationSocketProtocol.ParseSessionStarted(json);
            if (info == null) return;

            if (info.protocolVersion != SimulationSocketProtocol.PROTOCOL_VERSION)
            {
                Debug.LogWarning(
                    "[SimulationSocketClient] Protocol version mismatch: server "
                    + info.protocolVersion + ", client " + SimulationSocketProtocol.PROTOCOL_VERSION + ".");
            }

            SessionId = info.sessionId;
            OnSessionStarted?.Invoke(info);
        }

        private void HandleState(string json)
        {
            SimulationSessionState state = SimulationSocketProtocol.ParseState(json);
            if (state == null) return;

            State = state;
            OnStateChanged?.Invoke(state);
        }

        private void HandleResult(string json)
        {
            if (SimulationSocketProtocol.IsErrorResult(json, out string errorMessage))
            {
                OnSimulationError?.Invoke(string.IsNullOrEmpty(errorMessage)
                    ? "The backend reported an error without a message."
                    : errorMessage);
                return;
            }

            OnSimulationResult?.Invoke(json);
        }

        private void HandleServerError(string json)
        {
            if (!SimulationSocketProtocol.TryParseError(json, out string code, out string message, out string request))
            {
                return;
            }

            OnServerError?.Invoke(code ?? string.Empty, message ?? string.Empty, request ?? string.Empty);

            bool isRunRequest = request == SimulationSocketProtocol.MESSAGE_RUN
                                || request == SimulationSocketProtocol.MESSAGE_MEASURE;
            if (isRunRequest)
            {
                OnSimulationError?.Invoke(message ?? string.Empty);
            }
        }

        private void HandlePong(string json)
        {
            string token = SimulationSocketProtocol.ParsePongToken(json);
            if (string.IsNullOrEmpty(token) || token != _pendingPingToken) return;

            _pendingPingToken = null;
            float latencyMs = (float)((Time.realtimeSinceStartupAsDouble - _pingSentAtSecs) * MILLISECONDS_PER_SECOND);
            OnLatencyMeasured?.Invoke(latencyMs);
        }

        [ContextMenu("Test: Connect")]
        private void DebugConnect()
        {
            logTraffic = true;
            Connect();
        }

        [ContextMenu("Test: Ping")]
        private void DebugPing()
        {
            logTraffic = true;
            OnLatencyMeasured += LogLatency;
            Ping();
        }

        [ContextMenu("Test: Validate table and run a small sweep")]
        private void DebugRunSmallSweep()
        {
            logTraffic = true;
            SetTableState(true);
            RunSimulation(
                "{\"num_pulses\": 200, \"num_runs\": 1, \"hwp_start_angle_deg\": 0, "
                + "\"hwp_end_angle_deg\": 2, \"hwp_step_angle_deg\": 1}");
        }

        [ContextMenu("Test: Disconnect")]
        private void DebugDisconnect()
        {
            Disconnect();
        }

        private void LogLatency(float latencyMs)
        {
            OnLatencyMeasured -= LogLatency;
            Debug.Log("[SimulationSocketClient] Round trip: " + latencyMs.ToString("F1", CultureInfo.InvariantCulture) + " ms");
        }
    }
}
