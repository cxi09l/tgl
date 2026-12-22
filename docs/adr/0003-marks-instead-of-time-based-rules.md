# Marks separate tracked from adjusted time, not elapsed time

Time entries are edited late for two different reasons: to correct a mistake (a forgotten timer) and to adjust them afterwards, for example for an invoice. We looked for a rule such as "edits within 24 hours are corrections" and dropped it, because both kinds happen weeks later and often in the same sitting. Instead the user sets a mark between correcting and adjusting, and all versions are kept so a mark can also be set for a past moment.

## Considered Options

- **Cut-off by elapsed time**: needs no action from the user, but files late corrections under adjustments.
- **First version seen is the original**: simple, but turns every forgotten timer into the truth.

## Consequences

- Without a mark there is no difference to show; the current version stands for both.
- A time entry is covered by the first mark after its end. A mark set before the end of a period therefore leaves the remaining days to the next mark.
- A mark set for a past moment is only as exact as the versions seen by then.
