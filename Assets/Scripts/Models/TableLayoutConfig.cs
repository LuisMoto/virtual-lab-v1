using System.Collections.Generic;
using UnityEngine;

namespace VirtualLab.Table
{
    /// <summary>
    /// Data-driven description of the optical table an experiment requires: which piece must sit
    /// in which slot. A new experiment is supported by creating another asset, not by changing code.
    /// </summary>
    [CreateAssetMenu(fileName = "SO_TableLayout", menuName = "VirtualLab/Table Layout Config")]
    public class TableLayoutConfig : ScriptableObject
    {
        [Tooltip("Experiment name sent to the backend, for example grangier_hwp.")]
        [SerializeField] private string experiment = "grangier_hwp";

        [Tooltip("One entry per slot that must hold a specific piece before the experiment can run.")]
        [SerializeField] private List<TableSlotRequirement> slots = new List<TableSlotRequirement>();

        /// <summary>Experiment this layout belongs to.</summary>
        public string Experiment => experiment;

        /// <summary>Slots that must be filled for the layout to be valid.</summary>
        public IReadOnlyList<TableSlotRequirement> Slots => slots;
    }
}
