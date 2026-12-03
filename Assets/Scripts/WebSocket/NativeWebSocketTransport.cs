#if VIRTUALLAB_NATIVE_WEBSOCKET
using System;
using System.Text;
using System.Threading.Tasks;
using NativeWebSocket;

namespace VirtualLab.Networking
{
    /// <summary>
    /// <see cref="IWebSocketTransport"/> backed by the NativeWebSocket package
    /// (com.endel.nativewebsocket). Compiled only when the scripting define symbol
    /// <c>VIRTUALLAB_NATIVE_WEBSOCKET</c> is set.
    /// </summary>
    public sealed class NativeWebSocketTransport : IWebSocketTransport
    {
        private readonly WebSocket _socket;

        /// <summary>
        /// Creates a transport for the given WebSocket URL. The connection is not opened until
        /// <see cref="Connect"/> is called.
        /// </summary>
        /// <param name="url">Absolute ws:// or wss:// URL.</param>
        public NativeWebSocketTransport(string url)
        {
            _socket = new WebSocket(url);
            _socket.OnOpen += HandleOpen;
            _socket.OnClose += HandleClose;
            _socket.OnError += HandleError;
            _socket.OnMessage += HandleMessage;
        }

        /// <inheritdoc />
        public event Action OnOpened;

        /// <inheritdoc />
        public event Action<string> OnClosed;

        /// <inheritdoc />
        public event Action<string> OnError;

        /// <inheritdoc />
        public event Action<string> OnTextMessage;

        /// <inheritdoc />
        public bool IsOpen => _socket.State == WebSocketState.Open;

        /// <inheritdoc />
        public Task Connect()
        {
            return _socket.Connect();
        }

        /// <inheritdoc />
        public Task SendText(string message)
        {
            return _socket.SendText(message);
        }

        /// <inheritdoc />
        public Task Close()
        {
            return _socket.Close();
        }

        /// <inheritdoc />
        public void DispatchMessages()
        {
#if !UNITY_WEBGL || UNITY_EDITOR
            _socket.DispatchMessageQueue();
#endif
        }

        private void HandleOpen()
        {
            OnOpened?.Invoke();
        }

        private void HandleClose(WebSocketCloseCode closeCode)
        {
            OnClosed?.Invoke(closeCode.ToString());
        }

        private void HandleError(string errorMessage)
        {
            OnError?.Invoke(errorMessage);
        }

        private void HandleMessage(byte[] data)
        {
            OnTextMessage?.Invoke(Encoding.UTF8.GetString(data));
        }
    }
}
#endif
