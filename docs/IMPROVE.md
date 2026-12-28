# Improve the harness

Run this at Deploy, after the review fixes and before the merge. Do it before the last review, because a new commit makes an approval out of date.

1. Look at what went wrong on this change: the review's findings, what the person corrected and what the checks caught. Compare each figure in the documents with its raw output, over the same period.
2. For a mistake that has happened twice, add the correction to AGENTS.md or docs/REVIEW.md, or suggest a change to docs/CODE_STANDARDS.md for the person to make. If a tool can catch it, add it to the checks instead.
3. A protected path needs its owner's approval (R-PROC-03). Write the exact words you propose in the change's `plan.md`, and list them as Pending in `docs/specs/governance.md`.
4. Remove anything out of date.
5. Ask for every approval the change still needs, and record the answers, with the commit each one covers, before the last review, because recording one is a new commit too.
6. Improve this file, so that the next round makes a better change. Keep this as the last step.
