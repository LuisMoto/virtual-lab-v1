using System;
using System.Threading.Tasks;

namespace VirtualLab.Networking
{
    /// <summary>
    /// Text-oriented WebSocket connection used by <see cref="SimulationSocketClient"/>.
    /// </summary>
    public interface IWebSocketTransport
    {
        /// <summary>Raised when the connection is established.</summary>
        event Action OnOpened;

        /// <summary>Raised when the connection is closed. Parameter: close reason.</summary>
        event Action<string> OnClosed;

        /// <summary>Raised on transport errors. Parameter: error description.</summary>
        event Action<string> OnError;

        /// <summary>Raised for every received text message. Parameter: the message.</summary>
        event Action<string> OnTextMessage;

        /// <summary>True while the connection is open.</summary>
        bool IsOpen { get; }

        /// <summary>Opens the connection. The task completes when the connection ends.</summary>
        Task Connect();

        /// <summary>Sends a text message.</summary>
        /// <param name="message">Message to send.</param>
        Task SendText(string message);

        /// <summary>Closes the connection.</summary>
        Task Close();

        /// <summary>Delivers queued events on the calling thread. Call once per frame.</summary>
        void DispatchMessages();
    }
}
