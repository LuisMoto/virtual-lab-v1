using System;

namespace VirtualLab.Networking
{
    /// <summary>
    /// Session identification announced by the server right after the connection opens.
    /// </summary>
    [Serializable]
    public class SessionStartedInfo
    {
        /// <summary>Unique identifier of the session.</summary>
        public string sessionId;

        /// <summary>Protocol version implemented by the server.</summary>
        public int protocolVersion;
    }
}
