using System;
using UnityEngine;

namespace VirtualLab.Networking
{
    /// <summary>
    /// Message types, builders and parsers for the simulation WebSocket protocol
    /// (<c>/ws/simulation</c>). The schema is documented in <c>Backend/session.py</c>.
    /// </summary>
    public static class SimulationSocketProtocol
    {
        /// <summary>Protocol version this client implements.</summary>
        public const int PROTOCOL_VERSION = 1;

        /// <summary>Path of the WebSocket endpoint, relative to the backend root.</summary>
        public const string SOCKET_PATH = "/ws/simulation";

        /// <summary>Experiment the backend runs when a message names none.</summary>
        public const string DEFAULT_EXPERIMENT = "grangier_hwp";

        public const string TYPE_SESSION_STARTED = "session_started";
        public const string TYPE_STATE = "state";
        public const string TYPE_PONG = "pong";
        public const string TYPE_ERROR = "error";
        public const string TYPE_RESULT = "result";
        public const string TYPE_START = "start";
        public const string TYPE_PROGRESS = "progress";
        public const string TYPE_END = "end";

        public const string MESSAGE_PING = "ping";
        public const string MESSAGE_UPDATE = "update";
        public const string MESSAGE_TABLE_STATE = "table_state";
        public const string MESSAGE_RUN = "run";
        public const string MESSAGE_MEASURE = "measure";
        public const string MESSAGE_CANCEL = "cancel";

        public const string COMPONENT_HWP = "hwp";

        private const string HTTP_SCHEME = "http://";
        private const string HTTPS_SCHEME = "https://";
        private const string WS_SCHEME = "ws://";
        private const string WSS_SCHEME = "wss://";
        private const string EMPTY_PARAMETERS = "{}";
        private const string STATUS_ERROR = "error";

        /// <summary>
        /// Converts the backend base URL used for HTTP requests into the WebSocket URL.
        /// </summary>
        /// <param name="backendUrl">Base URL such as <c>http://192.168.1.50:8000</c>.</param>
        /// <returns>The matching <c>ws://</c> or <c>wss://</c> URL including the endpoint path.</returns>
        public static string BuildSocketUrl(string backendUrl)
        {
            string url = (backendUrl ?? string.Empty).Trim().TrimEnd('/');

            if (url.StartsWith(HTTPS_SCHEME, StringComparison.OrdinalIgnoreCase))
            {
                url = WSS_SCHEME + url.Substring(HTTPS_SCHEME.Length);
            }
            else if (url.StartsWith(HTTP_SCHEME, StringComparison.OrdinalIgnoreCase))
            {
                url = WS_SCHEME + url.Substring(HTTP_SCHEME.Length);
            }
            else if (!url.StartsWith(WS_SCHEME, StringComparison.OrdinalIgnoreCase)
                     && !url.StartsWith(WSS_SCHEME, StringComparison.OrdinalIgnoreCase))
            {
                url = WS_SCHEME + url;
            }

            return url + SOCKET_PATH;
        }

        /// <summary>Builds a <c>ping</c> message. The server echoes the token in its <c>pong</c>.</summary>
        public static string BuildPing(string token)
        {
            return JsonUtility.ToJson(new PingMessageWire { type = MESSAGE_PING, token = token });
        }

        /// <summary>Builds an <c>update</c> message that sets the half-wave plate angle.</summary>
        /// <param name="angleDeg">Angle in degrees, within [-360, 360].</param>
        public static string BuildHwpUpdate(float angleDeg)
        {
            return JsonUtility.ToJson(new HwpUpdateMessageWire
            {
                type = MESSAGE_UPDATE,
                component = COMPONENT_HWP,
                value = angleDeg
            });
        }

        /// <summary>Builds a <c>table_state</c> message.</summary>
        public static string BuildTableState(bool isValid)
        {
            return JsonUtility.ToJson(new TableStateMessageWire { type = MESSAGE_TABLE_STATE, valid = isValid });
        }

        /// <summary>Builds a <c>cancel</c> message.</summary>
        public static string BuildCancel()
        {
            return JsonUtility.ToJson(new TypeOnlyMessageWire { type = MESSAGE_CANCEL });
        }

        /// <summary>Builds a <c>run</c> or <c>measure</c> message.</summary>
        /// <param name="messageType"><see cref="MESSAGE_RUN"/> or <see cref="MESSAGE_MEASURE"/>.</param>
        /// <param name="experiment">Experiment name; <see cref="DEFAULT_EXPERIMENT"/> if empty.</param>
        /// <param name="parametersJson">A JSON object with the experiment parameters; <c>{}</c> if empty.</param>
        public static string BuildRun(string messageType, string experiment, string parametersJson)
        {
            string experimentName = string.IsNullOrEmpty(experiment) ? DEFAULT_EXPERIMENT : experiment;
            string head = JsonUtility.ToJson(new RunMessageHeadWire { type = messageType, experiment = experimentName });
            string parameters = string.IsNullOrWhiteSpace(parametersJson) ? EMPTY_PARAMETERS : parametersJson;
            return head.Substring(0, head.Length - 1) + ",\"parameters\":" + parameters + "}";
        }

        /// <summary>Reads the <c>type</c> field of a server message.</summary>
        /// <returns>The type, or <c>null</c> if the text is not a JSON object with a type.</returns>
        public static string ReadMessageType(string json)
        {
            MessageTypeWire wire = TryParse<MessageTypeWire>(json);
            return wire != null ? wire.type : null;
        }

        /// <summary>Parses a <c>session_started</c> message.</summary>
        /// <returns>The parsed information, or <c>null</c> if the message is not valid JSON.</returns>
        public static SessionStartedInfo ParseSessionStarted(string json)
        {
            SessionStartedWire wire = TryParse<SessionStartedWire>(json);
            if (wire == null) return null;

            return new SessionStartedInfo
            {
                sessionId = wire.session_id,
                protocolVersion = wire.protocol_version
            };
        }

        /// <summary>Parses a <c>state</c> message.</summary>
        /// <returns>The session state, or <c>null</c> if the message is not valid JSON.</returns>
        public static SimulationSessionState ParseState(string json)
        {
            StateMessageWire wire = TryParse<StateMessageWire>(json);
            if (wire == null || wire.state == null) return null;

            return new SimulationSessionState
            {
                hwpAngleDeg = wire.state.hwp_angle_deg,
                tableValid = wire.state.table_valid,
                running = wire.state.running
            };
        }

        /// <summary>Parses the token of a <c>pong</c> message.</summary>
        /// <returns>The echoed token, or <c>null</c> if absent.</returns>
        public static string ParsePongToken(string json)
        {
            PongMessageWire wire = TryParse<PongMessageWire>(json);
            return wire != null ? wire.token : null;
        }

        /// <summary>Parses an <c>error</c> message.</summary>
        /// <param name="json">The raw message.</param>
        /// <param name="code">Stable error identifier.</param>
        /// <param name="message">Human-readable description.</param>
        /// <param name="request">Type of the client message that caused the error; empty if unknown.</param>
        /// <returns>True if the message could be parsed.</returns>
        public static bool TryParseError(string json, out string code, out string message, out string request)
        {
            ErrorMessageWire wire = TryParse<ErrorMessageWire>(json);
            code = wire != null ? wire.code : null;
            message = wire != null ? wire.message : null;
            request = wire != null ? wire.request : null;
            return wire != null;
        }

        /// <summary>
        /// Inspects a <c>result</c> message and reports whether the experiment envelope carries an error.
        /// </summary>
        /// <param name="json">The raw message.</param>
        /// <param name="errorMessage">The envelope message when it reports an error; otherwise <c>null</c>.</param>
        /// <returns>True if the envelope status is <c>error</c>.</returns>
        public static bool IsErrorResult(string json, out string errorMessage)
        {
            ResultStatusWire wire = TryParse<ResultStatusWire>(json);
            bool isError = wire != null && wire.status == STATUS_ERROR;
            errorMessage = isError ? wire.message : null;
            return isError;
        }

        private static T TryParse<T>(string json) where T : class
        {
            if (string.IsNullOrEmpty(json)) return null;

            try
            {
                return JsonUtility.FromJson<T>(json);
            }
            catch (Exception)
            {
                return null;
            }
        }

        [Serializable]
        private class MessageTypeWire
        {
            public string type;
        }

        [Serializable]
        private class SessionStartedWire
        {
            public string type;
            public string session_id;
            public int protocol_version;
        }

        [Serializable]
        private class SessionStateWire
        {
            public float hwp_angle_deg;
            public bool table_valid;
            public bool running;
        }

        [Serializable]
        private class StateMessageWire
        {
            public string type;
            public SessionStateWire state;
        }

        [Serializable]
        private class PongMessageWire
        {
            public string type;
            public string token;
        }

        [Serializable]
        private class ErrorMessageWire
        {
            public string type;
            public string code;
            public string message;
            public string request;
        }

        [Serializable]
        private class ResultStatusWire
        {
            public string type;
            public string status;
            public string message;
        }

        [Serializable]
        private class PingMessageWire
        {
            public string type;
            public string token;
        }

        [Serializable]
        private class HwpUpdateMessageWire
        {
            public string type;
            public string component;
            public float value;
        }

        [Serializable]
        private class TableStateMessageWire
        {
            public string type;
            public bool valid;
        }

        [Serializable]
        private class TypeOnlyMessageWire
        {
            public string type;
        }

        [Serializable]
        private class RunMessageHeadWire
        {
            public string type;
            public string experiment;
        }
    }
}
