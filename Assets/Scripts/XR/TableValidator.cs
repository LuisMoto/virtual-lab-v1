using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.XR.Interaction.Toolkit;
using UnityEngine.XR.Interaction.Toolkit.Interactables;

namespace VirtualLab.Table
{
    /// <summary>
    /// Validates locally, from the state of the XR sockets, that the optical table matches a
    /// <see cref="TableLayoutConfig"/>. The result gates a simulation run before any network
    /// traffic is sent.
    /// </summary>
    public class TableValidator : MonoBehaviour
    {
        private const string UNIDENTIFIED_PIECE_ID = "unidentified";

        [Tooltip("Layout the table must match.")]
        [SerializeField] private TableLayoutConfig layout;

        [Tooltip("Maps each slot id of the layout to the socket that represents it on the table.")]
        [SerializeField] private List<TableSocketBinding> sockets = new List<TableSocketBinding>();

        private IReadOnlyList<string> _problems = Array.Empty<string>();

        /// <summary>True when every required slot holds its required piece.</summary>
        public bool IsValid { get; private set; }

        /// <summary>Problems found by the last validation; empty when the table is valid.</summary>
        public IReadOnlyList<string> Problems => _problems;

        /// <summary>Raised whenever <see cref="IsValid"/> changes. Parameter: the new value.</summary>
        public event Action<bool> OnValidityChanged;

        /// <summary>
        /// Returns the problems of the last validation as a single text, or an empty string when valid.
        /// </summary>
        public string DescribeProblems()
        {
            return string.Join(" ", _problems);
        }

        /// <summary>Evaluates the table now and raises <see cref="OnValidityChanged"/> if the result changed.</summary>
        public void Revalidate()
        {
            bool wasValid = IsValid;

            if (layout == null)
            {
                Debug.LogError("[TableValidator] No TableLayoutConfig is assigned.");
                _problems = new[] { "No table layout is assigned." };
                IsValid = false;
            }
            else
            {
                TableValidationResult result = TableLayoutEvaluator.Evaluate(layout.Slots, GetPieceIdAtSlot);
                _problems = result.Problems;
                IsValid = result.IsValid;
            }

            if (IsValid != wasValid)
            {
                OnValidityChanged?.Invoke(IsValid);
            }
        }

        private void OnEnable()
        {
            foreach (TableSocketBinding binding in sockets)
            {
                if (binding == null || binding.Socket == null) continue;

                binding.Socket.selectEntered.AddListener(HandleSelectEntered);
                binding.Socket.selectExited.AddListener(HandleSelectExited);
            }

            Revalidate();
        }

        private void OnDisable()
        {
            foreach (TableSocketBinding binding in sockets)
            {
                if (binding == null || binding.Socket == null) continue;

                binding.Socket.selectEntered.RemoveListener(HandleSelectEntered);
                binding.Socket.selectExited.RemoveListener(HandleSelectExited);
            }
        }

        private void HandleSelectEntered(SelectEnterEventArgs args)
        {
            Revalidate();
        }

        private void HandleSelectExited(SelectExitEventArgs args)
        {
            Revalidate();
        }

        private string GetPieceIdAtSlot(string slotId)
        {
            foreach (TableSocketBinding binding in sockets)
            {
                if (binding == null || binding.Socket == null) continue;
                if (!string.Equals(binding.SlotId, slotId, StringComparison.Ordinal)) continue;

                List<IXRSelectInteractable> selected = binding.Socket.interactablesSelected;
                if (selected.Count == 0) return null;

                TablePiece piece = selected[0].transform.GetComponent<TablePiece>();
                return piece != null && !string.IsNullOrEmpty(piece.PieceId)
                    ? piece.PieceId
                    : UNIDENTIFIED_PIECE_ID;
            }

            return null;
        }
    }
}
