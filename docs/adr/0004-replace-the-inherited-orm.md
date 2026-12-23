# Replace the inherited ORM instead of refactoring it

Most of `tgl` is inherited code built around an ORM modelled on Django's. Its core idea is that an object fetches what it lacks, so reading the project of a time entry sends requests to Toggl. That hides the requests (listing five time entries with their project takes twelve, and Toggl's Free plan allows 30 per hour), it keeps decisions from being tested without a simulated network, and type checkers cannot follow it. Agents maintain this repo and copy the patterns they find in it. We therefore replace the ORM, one group of commands at a time, with a small Toggl client made of explicit functions that take and return Pydantic models. `tgl/history` is the reference for new code; its dataclasses become Pydantic models first.

## Considered Options

- **Refactor the ORM in place**: keeps the Python API, but the hidden requests are its design, not a flaw in it.
- **Rewrite everything at once**: ends the coexistence of two styles soonest, but most commands are only tested against the live Toggl and not in CI, so nothing would show what broke.
- **Leave the old code and only write new code differently**: the least work, but agents would keep finding two patterns and copying the wrong one.

## Consequences

- The ORM is also the documented Python API (`tgl.api`), which disappears with it. That is a breaking change. Other tools read the history through its views and write through Toggl, as in ADR-0002.
- A group of commands moves only once its behaviour is tested against a simulated Toggl.
- Until the last group has moved, both styles exist. The old code only gets bug fixes, and new code does not build on it.
