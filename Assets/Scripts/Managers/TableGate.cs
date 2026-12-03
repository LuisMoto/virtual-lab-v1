using UnityEngine;
using VirtualLab.Networking;

namespace VirtualLab.Table
{
    /// <summary>
    /// Connects the local table validation to the network session: the connection is opened only
    /// once the table layout is valid, the validity is reported to the server, and a simulation can
    /// be started only while both the table and the session are ready.
    /// </summary>
    public class TableGate : MonoBehaviour
    {
        [SerializeField] private TableValidator validator;
        [SerializeField] private SimulationSocketClient socketClient;

        [Tooltip("Open the network connection only once the table layout is valid.")]
        [SerializeField] private bool connectWhenValid = true;

        /// <summary>True when the table is valid and the server session is ready.</summary>
        public bool CanRun =>
            validator != null
            && socketClient != null
            && validator.IsValid
            && socketClient.IsSessionReady;

        /// <summary>
        /// Starts a simulation if <see cref="CanRun"/> is true.
        /// </summary>
        /// <param name="parametersJson">JSON object with the experiment parameters.</param>
        /// <param name="experiment">Experiment name.</param>
        /// <returns>True if the run was requested; false if the gate is closed.</returns>
        public bool TryRun(string parametersJson, string experiment = SimulationSocketProtocol.DEFAULT_EXPERIMENT)
        {
            if (!CanRun)
            {
                string reason = validator != null && !validator.IsValid
                    ? validator.DescribeProblems()
                    : "The server session is not ready.";
                Debug.LogWarning("[TableGate] Simulation not started. " + reason);
                return false;
            }

            socketClient.RunSimulation(parametersJson, experiment);
            return true;
        }

        private void OnEnable()
        {
            if (validator == null || socketClient == null)
            {
                Debug.LogError("[TableGate] The validator and the socket client must be assigned.");
                return;
            }

            validator.OnValidityChanged += HandleValidityChanged;
            socketClient.OnSessionStarted += HandleSessionStarted;

            if (validator.IsValid)
            {
                HandleValidityChanged(true);
            }
        }

        private void OnDisable()
        {
            if (validator != null)
            {
                validator.OnValidityChanged -= HandleValidityChanged;
            }

            if (socketClient != null)
            {
                socketClient.OnSessionStarted -= HandleSessionStarted;
            }
        }

        private void HandleValidityChanged(bool isValid)
        {
            if (isValid && connectWhenValid && !socketClient.IsActive)
            {
                socketClient.Connect();
            }

            if (socketClient.IsSessionReady)
            {
                socketClient.SetTableState(isValid);
            }
        }

        private void HandleSessionStarted(SessionStartedInfo info)
        {
            if (validator.IsValid)
            {
                socketClient.SetTableState(true);
            }
        }
    }
}
