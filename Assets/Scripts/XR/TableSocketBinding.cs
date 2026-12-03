using System;
using UnityEngine;
using UnityEngine.XR.Interaction.Toolkit.Interactors;

namespace VirtualLab.Table
{
    /// <summary>
    /// Associates a slot id of a <see cref="TableLayoutConfig"/> with the socket that represents it.
    /// </summary>
    [Serializable]
    public class TableSocketBinding
    {
        [Tooltip("Slot id declared in the TableLayoutConfig.")]
        [SerializeField] private string slotId;

        [Tooltip("Socket that represents the slot on the table.")]
        [SerializeField] private XRSocketInteractor socket;

        /// <summary>Identifier of the slot.</summary>
        public string SlotId => slotId;

        /// <summary>Socket that represents the slot on the table.</summary>
        public XRSocketInteractor Socket => socket;
    }
}
