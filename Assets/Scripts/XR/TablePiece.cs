using UnityEngine;

namespace VirtualLab.Table
{
    /// <summary>
    /// Identifies a grabbable optical component so a <see cref="TableValidator"/> can tell which
    /// piece sits in which socket. Add it to the same GameObject as the XR interactable.
    /// </summary>
    public class TablePiece : MonoBehaviour
    {
        [Tooltip("Identifier of this piece, for example laser, bbo_crystal or beam_splitter.")]
        [SerializeField] private string pieceId;

        /// <summary>Identifier of this piece.</summary>
        public string PieceId => pieceId;
    }
}
