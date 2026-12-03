using System;
using System.Collections.Generic;

namespace VirtualLab.Table
{
    /// <summary>
    /// Pure layout rules, independent of Unity scene objects and of the XR Interaction Toolkit.
    /// </summary>
    public static class TableLayoutEvaluator
    {
        /// <summary>
        /// Checks that every required slot holds the piece it requires.
        /// </summary>
        /// <param name="requirements">Slots the layout requires.</param>
        /// <param name="getPieceIdAtSlot">
        /// Returns the id of the piece currently held by a slot, or <c>null</c> or an empty string
        /// when the slot is empty.
        /// </param>
        /// <returns>The validation result, with one problem per violated requirement.</returns>
        public static TableValidationResult Evaluate(
            IReadOnlyList<TableSlotRequirement> requirements,
            Func<string, string> getPieceIdAtSlot)
        {
            if (requirements == null) throw new ArgumentNullException(nameof(requirements));
            if (getPieceIdAtSlot == null) throw new ArgumentNullException(nameof(getPieceIdAtSlot));

            if (requirements.Count == 0)
            {
                return new TableValidationResult(new[] { "The layout declares no slots." });
            }

            List<string> problems = new List<string>();
            HashSet<string> seenSlots = new HashSet<string>(StringComparer.Ordinal);

            foreach (TableSlotRequirement requirement in requirements)
            {
                if (requirement == null || string.IsNullOrEmpty(requirement.SlotId))
                {
                    problems.Add("The layout contains a slot without an id.");
                    continue;
                }

                if (!seenSlots.Add(requirement.SlotId))
                {
                    problems.Add($"The layout declares slot '{requirement.SlotId}' more than once.");
                    continue;
                }

                string actualPieceId = getPieceIdAtSlot(requirement.SlotId);

                if (string.IsNullOrEmpty(actualPieceId))
                {
                    problems.Add($"Slot '{requirement.SlotId}' is empty; it requires '{requirement.RequiredPieceId}'.");
                }
                else if (!string.Equals(actualPieceId, requirement.RequiredPieceId, StringComparison.Ordinal))
                {
                    problems.Add(
                        $"Slot '{requirement.SlotId}' holds '{actualPieceId}'; it requires '{requirement.RequiredPieceId}'.");
                }
            }

            return new TableValidationResult(problems);
        }
    }
}
