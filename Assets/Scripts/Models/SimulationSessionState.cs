using System;

namespace VirtualLab.Networking
{
    /// <summary>
    /// Snapshot of the backend simulation session, as reported by the server.
    /// </summary>
    [Serializable]
    public class SimulationSessionState
    {
        /// <summary>Half-wave plate angle stored in the session, in degrees.</summary>
        public float hwpAngleDeg;

        /// <summary>True when the server considers the table layout valid.</summary>
        public bool tableValid;

        /// <summary>True while a simulation is running.</summary>
        public bool running;
    }
}
