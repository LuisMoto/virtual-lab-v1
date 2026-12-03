using System.Collections.Generic;

namespace VirtualLab.Table
{
    /// <summary>
    /// Outcome of evaluating a table layout.
    /// </summary>
    public sealed class TableValidationResult
    {
        /// <summary>Creates a result from the list of problems found.</summary>
        /// <param name="problems">Descriptions of every problem found; empty when the layout is valid.</param>
        public TableValidationResult(IReadOnlyList<string> problems)
        {
            Problems = problems;
        }

        /// <summary>True when no problems were found.</summary>
        public bool IsValid => Problems.Count == 0;

        /// <summary>Human-readable descriptions of every problem found.</summary>
        public IReadOnlyList<string> Problems { get; }
    }
}
