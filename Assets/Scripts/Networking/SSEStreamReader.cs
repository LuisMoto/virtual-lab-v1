using UnityEngine;
using UnityEngine.Networking;
using System;
using System.Collections;
using System.Text;

namespace VirtualLab.Networking
{
    /// <summary>
    /// Reads Server-Sent Events from <c>GET /simulate/stream</c> and raises an event for every
    /// progress line as it arrives, without waiting for the response to finish.
    /// </summary>
    /// <remarks>
    /// Streaming is done with a custom <see cref="DownloadHandlerScript"/>, which reuses the
    /// UnityWebRequest HTTP stack (headers, chunked transfer, timeouts, <c>Abort</c>).
    /// </remarks>
    public class SSEStreamReader : MonoBehaviour
    {
        [Tooltip(
            "Backend base URL, without trailing slash. It must match the backendUrl of the " +
            "SimulationClient on the same GameObject. 'localhost' only works when the backend " +
            "runs on this same machine (Editor or Quest Link); for a standalone headset on Wi-Fi " +
            "use the LAN IP of the machine running the backend. See Docs/02_Backend_Python.md section 10.")]
        [SerializeField]
        private string backendUrl = "http://localhost:8000";


        /// <summary>Raised for every <c>data:</c> line received. Parameter: the JSON without the prefix.</summary>
        public event Action<string> OnProgressLine;

        /// <summary>Raised when the stream request is started.</summary>
        public event Action OnStreamConnected;

        /// <summary>Raised when the stream fails. Parameter: error description.</summary>
        public event Action<string> OnStreamError;

        private void Awake()
        {
            WarnIfBackendUrlLooksLocalOnDevice();
        }

        /// <summary>
        /// Same check as <c>SimulationClient.WarnIfBackendUrlLooksLocalOnDevice</c>: warns when a
        /// standalone Android build still points at localhost.
        /// </summary>
        private void WarnIfBackendUrlLooksLocalOnDevice()
        {
            bool isStandaloneAndroidBuild = Application.platform == RuntimePlatform.Android && !Application.isEditor;
            bool looksLocal = backendUrl.Contains("localhost") || backendUrl.Contains("127.0.0.1");

            if (isStandaloneAndroidBuild && looksLocal)
            {
                Debug.LogWarning(
                    "[SSEStreamReader] backendUrl is " + backendUrl
                    + " in a standalone Android build; 'localhost' is the headset itself. "
                    + "Use the LAN IP of the machine running the backend. "
                    + "See Docs/02_Backend_Python.md section 10.");
            }
        }


        /// <summary>
        /// Opens the SSE stream and starts reading events. Ignored with a warning if a stream is
        /// already active.
        /// </summary>
        public void StartListening()
        {
            if (_currentRequest != null)
            {
                Debug.LogWarning("[SSEStreamReader] A stream is already active; the duplicate StartListening() call is ignored.");
                return;
            }

            StartCoroutine(ListenCoroutine());
        }

        /// <summary>
        /// Stops reading the stream. A manual stop does not raise <see cref="OnStreamError"/>.
        /// </summary>
        public void StopListening()
        {
            if (_currentRequest == null) return;

            _stoppedManually = true;
            _currentRequest.Abort();
        }


        private UnityWebRequest _currentRequest;
        private bool _stoppedManually;

        private IEnumerator ListenCoroutine()
        {
            string url = $"{backendUrl}/simulate/stream";

            _currentRequest = new UnityWebRequest(url, "GET");
            _currentRequest.downloadHandler = new SseDownloadHandler(OnLineReceived);
            _currentRequest.disposeDownloadHandlerOnDispose = true;

            OnStreamConnected?.Invoke();

            yield return _currentRequest.SendWebRequest();

            bool wasStoppedManually = _stoppedManually;

            // Abort() also leaves the result as not successful; that is expected and is
            // not reported as an error.
            if (_currentRequest.result != UnityWebRequest.Result.Success && !wasStoppedManually)
            {
                OnStreamError?.Invoke($"Stream Error: {_currentRequest.error}");
            }

            _currentRequest.Dispose();
            _currentRequest = null;
            _stoppedManually = false;
        }

        private void OnLineReceived(string rawLine)
        {
            if (string.IsNullOrEmpty(rawLine))
                return;

            if (rawLine.StartsWith(":"))
                return;

            if (rawLine.StartsWith("data: "))
            {
                OnProgressLine?.Invoke(rawLine.Substring(6));
            }
            else if (rawLine.StartsWith("data:"))
            {
                // "data:" without a following space is valid SSE.
                OnProgressLine?.Invoke(rawLine.Substring(5).TrimStart());
            }
        }


        [ContextMenu("Test: GET /simulate/stream")]
        public void DebugStream()
        {
            StartListening();
        }
    }

    /// <summary>
    /// Download handler that delivers every complete line as soon as it arrives. A line can be
    /// split across two <c>ReceiveData</c> calls, so incomplete text is buffered until its
    /// newline arrives.
    /// </summary>
    internal class SseDownloadHandler : DownloadHandlerScript
    {
        private readonly Action<string> _onLine;
        private string _pendingBuffer = "";

        public SseDownloadHandler(Action<string> onLine) : base()
        {
            _onLine = onLine;
        }

        protected override bool ReceiveData(byte[] data, int dataLength)
        {
            if (data == null || dataLength == 0)
                return false;

            _pendingBuffer += Encoding.UTF8.GetString(data, 0, dataLength);

            int newlineIndex;
            while ((newlineIndex = _pendingBuffer.IndexOf('\n')) >= 0)
            {
                string line = _pendingBuffer.Substring(0, newlineIndex);
                _pendingBuffer = _pendingBuffer.Substring(newlineIndex + 1);

                if (line.EndsWith("\r"))
                    line = line.Substring(0, line.Length - 1);

                _onLine?.Invoke(line);
            }

            return true;
        }
    }
}
