using System;
using UnityEngine;

namespace VirtualLab.Table
{
    /// <summary>
    /// A slot of the table and the piece it must hold.
    /// </summary>
    [Serializable]
    public class TableSlotRequirement
    {
        [Tooltip("Identifier of the slot. Must match the slot id of a socket binding in TableValidator.")]
        [SerializeField] private string slotId;

        [Tooltip("Identifier of the piece the slot must hold. Must match the piece id of a TablePiece.")]
        [SerializeField] private string requiredPieceId;

        /// <summary>Creates an empty requirement, as needed by Unity serialization.</summary>
        public TableSlotRequirement()
        {
        }

        /// <summary>Creates a requirement for a slot.</summary>
        /// <param name="slotId">Identifier of the slot.</param>
        /// <param name="requiredPieceId">Identifier of the piece the slot must hold.</param>
        public TableSlotRequirement(string slotId, string requiredPieceId)
        {
            this.slotId = slotId;
            this.requiredPieceId = requiredPieceId;
        }

        /// <summary>Identifier of the slot.</summary>
        public string SlotId => slotId;

        /// <summary>Identifier of the piece the slot must hold.</summary>
        public string RequiredPieceId => requiredPieceId;
    }
}
