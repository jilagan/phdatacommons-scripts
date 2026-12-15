# Dataset stages

Every dataset is in one of three stages. Joben decides every move up. The checks below say when a dataset is ready to be considered; passing them does not move it.

## Sandbox
New data. Not shown on the public site.
Required to enter:
- The raw source is saved unchanged, with a SHA-256 checksum, in the lab's snapshots folder.
- The provenance record names every step: original publisher (and whether it is an official government body), any intermediary, the exact URL or repository commit, the retrieval time, and the licence as the source states it.

## Review
Shown on the site with its known problems listed. Moved here by Joben.
Ready to be considered when:
- The release check passes: no personal names of private individuals, no credentials, no client names, paths or host names; licence or terms known and allow republishing (or only derived figures are published, with a link to the source).
- Every row is accounted for from source to file (record counts at each step add up).
- Every column is described.
- Known problems are written down, each with a count.

## Core
Moved here by Joben.
Ready to be considered when:
- An audit is done and written up: a rule check over all rows, or a hand-checked sample with the result and its confidence interval.
- Every known problem is either fixed or flagged on the row itself.
- Rerunning the script on the saved raw source gives the same output checksum.
- Where an intermediary was used, the figures were checked against the official publisher's own files.

## Not official
BetterGov.ph is a volunteer civic-tech group, not a government body. Data that came through BetterGov is labelled with the official publisher as the source and BetterGov as the intermediary.
