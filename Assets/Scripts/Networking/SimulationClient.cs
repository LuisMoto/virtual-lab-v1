using UnityEngine;
using UnityEngine.Networking;
using System;
using System.Collections;

namespace VirtualLab.Networking
{
    /// <summary>
    /// HTTP client for the simulation backend: runs a simulation with <c>POST /simulate</c>.
    /// </summary>
    public class SimulationClient : MonoBehaviour
    {
        [Tooltip(
            "Backend base URL, without trailing slash. 'localhost' only works when the backend " +
            "runs on this same machine (Editor or Quest Link). For a standalone headset on Wi-Fi " +
            "use the LAN IP of the machine running the backend, for example http://192.168.1.50:8000; " +
            "it is printed in the backend console at startup. See Docs/02_Backend_Python.md section 10.")]
        [SerializeField]
        private string backendUrl = "http://localhost:8000";

        /// <summary>Request timeout in seconds. Long experiments need a generous value.</summary>
        [SerializeField]
        private float requestTimeoutSecs = 300f;

        /// <summary>Base URL of the backend, without trailing slash.</summary>
        public string BackendUrl => backendUrl;


        /// <summary>Raised right before the request is sent. Parameter: descriptive message.</summary>
        public event Action<string> OnSimulationStart;

        /// <summary>
        /// Raised when the backend answers successfully (HTTP 2xx and a status other than "error").
        /// Parameter: the full response body as raw JSON.
        /// </summary>
        public event Action<string> OnSimulationComplete;

        /// <summary>
        /// Raised on any failure: a network or HTTP error, or an HTTP 200 whose body carries
        /// <c>"status": "error"</c>.
        /// </summary>
        public event Action<string> OnSimulationError;

        private void Awake()
        {
            WarnIfBackendUrlLooksLocalOnDevice();
        }

        /// <summary>
        /// Logs a warning when a standalone Android build still points at localhost, which there
        /// is the headset itself. The Editor and Quest Link report the PC platform, so they are
        /// not affected.
        /// </summary>
        private void WarnIfBackendUrlLooksLocalOnDevice()
        {
            bool isStandaloneAndroidBuild = Application.platform == RuntimePlatform.Android && !Application.isEditor;
            bool looksLocal = backendUrl.Contains("localhost") || backendUrl.Contains("127.0.0.1");

            if (isStandaloneAndroidBuild && looksLocal)
            {
                Debug.LogWarning(
                    "[SimulationClient] backendUrl is " + backendUrl
                    + " in a standalone Android build; 'localhost' is the headset itself. "
                    + "Use the LAN IP of the machine running the backend. "
                    + "See Docs/02_Backend_Python.md section 10.");
            }
        }


        /// <summary>
        /// Runs a simulation with <c>POST /simulate</c>.
        /// </summary>
        /// <param name="parameters">Parameters as a JSON object, for example <c>{"num_pulses": 1000, "num_runs": 5}</c>.</param>
        /// <param name="experiment">Experiment name, for example <c>grangier_hwp</c>.</param>
        public void StartSimulation(string parameters, string experiment = "grangier_hwp")
        {
            StartCoroutine(SimulateCoroutine(parameters, experiment));
        }


        private IEnumerator SimulateCoroutine(string parameters, string experiment)
        {
            string requestBody = BuildRequestBody(parameters, experiment);
            string url = $"{backendUrl}/simulate";

            using (UnityWebRequest request = new UnityWebRequest(url, "POST"))
            {
                byte[] bodyRaw = System.Text.Encoding.UTF8.GetBytes(requestBody);
                request.uploadHandler = new UploadHandlerRaw(bodyRaw);
                request.downloadHandler = new DownloadHandlerBuffer();
                request.SetRequestHeader("Content-Type", "application/json");
                request.timeout = (int)requestTimeoutSecs;

                OnSimulationStart?.Invoke($"Running {experiment}...");

                yield return request.SendWebRequest();

                if (request.result == UnityWebRequest.Result.Success)
                {
                    string responseBody = request.downloadHandler.text;

                    // The backend can answer HTTP 200 with "status": "error", so the
                    // envelope must be checked before reporting success.
                    SimulationResponseEnvelopeWire envelope = TryParseEnvelope(responseBody);

                    if (envelope != null && envelope.status == "error")
                    {
                        string message = !string.IsNullOrEmpty(envelope.message)
                            ? envelope.message
                            : "The backend reported an error without a message.";
                        OnSimulationError?.Invoke(message);
                    }
                    else
                    {
                        OnSimulationComplete?.Invoke(responseBody);
                    }
                }
                else
                {
                    string detail = TryExtractDetail(request.downloadHandler?.text);
                    string error = !string.IsNullOrEmpty(detail)
                        ? $"HTTP {request.responseCode}: {detail}"
                        : $"HTTP Error: {request.responseCode} - {request.error}";
                    OnSimulationError?.Invoke(error);
                }
            }
        }

        /// <summary>
        /// Builds the flat request body expected by <c>POST /simulate</c>:
        /// <c>{"experiment": "...", "parameters": {...}}</c>. See
        /// <c>Backend/server.py::SimulationRequest</c>.
        /// </summary>
        private string BuildRequestBody(string parameters, string experiment)
        {
            return $"{{\"experiment\": \"{experiment}\", \"parameters\": {parameters}}}";
        }

        private static SimulationResponseEnvelopeWire TryParseEnvelope(string json)
        {
            if (string.IsNullOrEmpty(json)) return null;
            try
            {
                return JsonUtility.FromJson<SimulationResponseEnvelopeWire>(json);
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static string TryExtractDetail(string json)
        {
            if (string.IsNullOrEmpty(json)) return null;
            try
            {
                HttpErrorDetailWire wire = JsonUtility.FromJson<HttpErrorDetailWire>(json);
                return wire?.detail;
            }
            catch (Exception)
            {
                return null;
            }
        }


        [ContextMenu("Test: POST /simulate")]
        public void DebugPost()
        {
            string testParams = "{\"num_pulses\": 100, \"num_runs\": 1}";
            StartSimulation(testParams);
        }
    }

    /// <summary>
    /// Minimal envelope of the <c>/simulate</c> response, used only to tell success from an
    /// application error without depending on the experiment-specific <c>results</c> shape.
    /// </summary>
    [Serializable]
    internal class SimulationResponseEnvelopeWire
    {
        public string status;
        public string message;
    }

    /// <summary>
    /// Standard FastAPI error body for an HTTPException, for example
    /// <c>{"detail": "..."}</c> when the experiment name is not registered.
    /// </summary>
    [Serializable]
    internal class HttpErrorDetailWire
    {
        public string detail;
    }
}
