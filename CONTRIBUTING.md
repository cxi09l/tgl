# Contributing

Any contribution are welcomed.

For submitting PRs, they need to have test coverage. GitHub Actions runs the unit tests and the pre-commit hooks (except the trivy scan) on every PR and they must pass. Integration tests run against the live Toggl API and are triggered manually via workflow dispatch.

## Developing

If you want to run the `tgl` CLI during development, set up the project with [uv](https://docs.astral.sh/uv/):

```shell
uv sync --extra test
uv run prek install
```

`prek install` registers the pre-commit hooks (`.pre-commit-config.yaml`): ruff, ty, loq (file size), complexipy (complexity) and a trivy dependency scan when `uv.lock` changes (needs `brew install trivy`). Oversized files and complex functions that predate the hooks are baselined in `loq.toml` and `complexipy-snapshot.json`; new code must stay under the limits.

This creates a virtualenv at `.venv` with the package installed in editable mode plus the test dependencies. Run the CLI via `uv run tgl ls`, or activate the venv (`source .venv/bin/activate`) and call `tgl` directly. If you have `tgl` installed globally (e.g. via `uv tool install tgl`), source your shell profile again to pick up the new symlinked version.

Also, if you find yourself with non-descriptive exception, you can set env. variable `export TGL_EXCEPTIONS=1` which
 will then give you the full stack trace.

## Tests

For running integration tests you need dummy account on Toggl, where **you don't have any important data** as the data
will be messed up with and eventually **deleted**! Get API token for this test account and set it as an environmental variable
`TOGGL_API_TOKEN`. Also figure out the Workspace ID of your account (`tgl workspaces ls`) and set it as `TOGGL_DEFAULT_WORKSPACE_ID`
environmental variable.

The local history (`tgl sync`) belongs to one Toggl account, and by default it is your own in `~/.tgl/tgl.db`. Wherever you
export the credentials of the test account, also set `TGL_DB` to a file of its own, for example
`export TGL_DB=~/.tgl/test-account.db`. Otherwise `tgl sync` is refused, or if there is no history yet, it creates yours
with the test account. The tests themselves always use a temporary file and never touch `~/.tgl`.

There are two sets of integration tests: normal and premium. To be able to run the premium set you have to have a paid
workspace; premium tests are skipped otherwise and are not run in CI.

Tests are written using `pytest` framework and are split into three categories (each having its own pytest mark):

* **unit** - unit tests testing mostly the framework around building the API wrappers
* **integration** - Integration tests which tests end to end coherence of API wrapper. Requires connectivity to Toggl API.
* **premium**: Subcategory of Integration tests that requires to have Premium/Paid workspace for the tests.

## Running tests

In order to run tests, install the test dependencies into the project's virtualenv with `uv sync --extra test`, then run the unit tests with `uv run pytest`. They need no network and ignore any `TOGGL_*` variables you have exported.

The integration tests only run when you ask for them, because they empty the account and use up its hourly request quota:

```shell
uv run pytest -m "integration and not premium" --no-cov
```
